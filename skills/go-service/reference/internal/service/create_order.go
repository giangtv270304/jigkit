package service

import (
	"context"
	"errors"
	"strings"
	"time"

	"example.com/acme/example-service/internal/job"
	"example.com/acme/example-service/internal/pricing"
	"example.com/acme/example-service/internal/repo"
	"github.com/andyle182810/gframework/httpserver"
	"github.com/andyle182810/gframework/middleware"
	"github.com/labstack/echo/v5"
	"github.com/rs/zerolog"
	"github.com/shopspring/decimal"
)

const enqueueTimeout = 5 * time.Second

type CreateOrderRequest struct {
	TenantID       int    `example:"10"                                   json:"tenantId"       validate:"required"`
	IdempotencyKey string `example:"order-2026-0001"                      json:"idempotencyKey" validate:"required,max=64"`
	WidgetID       string `example:"3e7a4923-0acb-4b1c-b97f-ddebb4dbfd9a" json:"widgetId"       validate:"required,uuid"`
	Amount         string `example:"100.50"                               json:"amount"         validate:"required,numeric,max=24"`
	CreatedBy      string `example:"andy"                                 json:"createdBy"      validate:"required,max=128"`
}

type OrderResponse struct {
	ID        string          `example:"8c5d2f0e-5a0f-4a53-9d38-0a7a4c1f7f11" json:"id"`
	WidgetID  string          `example:"3e7a4923-0acb-4b1c-b97f-ddebb4dbfd9a" json:"widgetId"`
	Amount    decimal.Decimal `example:"100.50"                               json:"amount"    swaggertype:"string"`
	Fee       decimal.Decimal `example:"1.51"                                 json:"fee"       swaggertype:"string"`
	Total     decimal.Decimal `example:"102.01"                               json:"total"     swaggertype:"string"`
	CreatedAt time.Time       `example:"2026-01-01T00:00:00Z"                 json:"createdAt"`
}

func toOrderResponse(order *repo.Order) OrderResponse {
	return OrderResponse{
		ID:        order.ID,
		WidgetID:  order.WidgetID,
		Amount:    order.Amount,
		Fee:       order.Fee,
		Total:     order.Total,
		CreatedAt: order.CreatedAt,
	}
}

// CreateOrder godoc
//
//	@Summary		Create an order
//	@Description	Price and store an order, then send its receipt. The same idempotencyKey returns the first order.
//	@Tags			orders
//	@Accept			json
//	@Produce		json
//	@Param			X-Request-Id	header		string									true	"Request ID (UUID)"
//	@Param			request			body		CreateOrderRequest						true	"Order to create"
//	@Success		200				{object}	httpserver.APIResponse[OrderResponse]	"Order created, or the order already created with this key"
//	@Failure		400				{object}	httpserver.ErrorResponse				"Invalid input"
//	@Failure		404				{object}	httpserver.ErrorResponse				"Widget not found"
//	@Failure		409				{object}	httpserver.ErrorResponse				"Idempotency key used for another order, or still in progress"
//	@Failure		500				{object}	httpserver.ErrorResponse				"Internal server error"
//	@Router			/v2/orders [post]
func (s *Service) CreateOrder(ctx *echo.Context, req *CreateOrderRequest) (any, *echo.HTTPError) {
	delegator := func(
		log zerolog.Logger,
		ctx *echo.Context,
		req *CreateOrderRequest,
	) (*httpserver.HandlerResponse[OrderResponse], *echo.HTTPError) {
		rule := pricing.Rule{MinAmount: s.cfg.OrderMinAmount, MaxAmount: s.cfg.OrderMaxAmount, FeeBps: s.cfg.OrderFeeBps}
		handler := NewCreateOrderHandler(log, s.repo, s.receipts, rule)

		return handler.Handle(ctx, req)
	}

	return httpserver.ExecuteStandardized(ctx, req, "CreateOrder", delegator)
}

type CreateOrderHandler struct {
	log      zerolog.Logger
	repo     *repo.PostgresRepo
	receipts TaskQueue
	rule     pricing.Rule
}

func NewCreateOrderHandler(
	log zerolog.Logger,
	repository *repo.PostgresRepo,
	receipts TaskQueue,
	rule pricing.Rule,
) *CreateOrderHandler {
	return &CreateOrderHandler{
		log:      log,
		repo:     repository,
		receipts: receipts,
		rule:     rule,
	}
}

func (h *CreateOrderHandler) Handle(
	ctx *echo.Context,
	req *CreateOrderRequest,
) (*httpserver.HandlerResponse[OrderResponse], *echo.HTTPError) {
	reqCtx := ctx.Request().Context()

	amount, err := pricing.ParseAmount(req.Amount)
	if err != nil {
		return nil, toHTTPError(err)
	}

	existing, err := h.findExisting(reqCtx, req, amount)
	if err == nil {
		return httpserver.NewResponse(toOrderResponse(existing)), nil
	}

	if !errors.Is(err, repo.ErrOrderNotFound) {
		return nil, toHTTPError(err)
	}

	if _, err := h.repo.GetWidget(reqCtx, req.TenantID, req.WidgetID); err != nil {
		return nil, toHTTPError(err)
	}

	quote, err := pricing.NewQuote(amount, h.rule)
	if err != nil {
		return nil, toHTTPError(err)
	}

	order, err := h.saveOrder(reqCtx, req, quote)
	if err != nil {
		return nil, toHTTPError(err)
	}

	h.enqueueReceipt(reqCtx, order, middleware.GetRequestID(ctx))

	return httpserver.NewResponse(toOrderResponse(order)), nil
}

func (h *CreateOrderHandler) findExisting(
	ctx context.Context,
	req *CreateOrderRequest,
	amount decimal.Decimal,
) (*repo.Order, error) {
	order, err := h.repo.GetOrderByIdempotencyKey(ctx, req.TenantID, req.IdempotencyKey)
	if err != nil {
		return nil, err
	}

	if !strings.EqualFold(order.WidgetID, req.WidgetID) || !order.Amount.Equal(amount) {
		return nil, errIdempotencyKeyReused
	}

	return order, nil
}

func (h *CreateOrderHandler) saveOrder(
	ctx context.Context,
	req *CreateOrderRequest,
	quote *pricing.Quote,
) (*repo.Order, error) {
	order, err := h.repo.CreateOrder(ctx, repo.CreateOrderParams{
		TenantID:       req.TenantID,
		IdempotencyKey: req.IdempotencyKey,
		WidgetID:       req.WidgetID,
		Amount:         quote.Amount,
		Fee:            quote.Fee,
		Total:          quote.Total,
		CreatedBy:      req.CreatedBy,
	})
	if err != nil {
		return nil, err
	}

	h.log.Info().Str("order_id", order.ID).Int("tenant_id", order.TenantID).Msg("order created")

	return order, nil
}

func (h *CreateOrderHandler) enqueueReceipt(ctx context.Context, order *repo.Order, requestID string) {
	ctx, cancel := context.WithTimeout(context.WithoutCancel(ctx), enqueueTimeout)
	defer cancel()

	task, err := job.NewSendReceiptTask(job.SendReceiptPayload{
		RequestID: requestID,
		TenantID:  order.TenantID,
		OrderID:   order.ID,
	})
	if err == nil {
		err = h.receipts.Push(ctx, task)
	}

	if err != nil {
		h.log.Error().
			Err(err).
			Int("tenant_id", order.TenantID).
			Str("order_id", order.ID).
			Msg("receipt not queued; order is kept, resend the receipt by hand")
	}
}
