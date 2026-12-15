package service

import (
	"example.com/acme/example-service/internal/repo"
	"github.com/andyle182810/gframework/httpserver"
	"github.com/labstack/echo/v5"
	"github.com/rs/zerolog"
)

type ListWidgetsRequest struct {
	TenantID int    `example:"10"   param:"tenantId" validate:"required"`
	Search   string `example:"main" query:"search"   validate:"max=255"`
	Page     int    `example:"1"    query:"page"     validate:"min=0"`
	PageSize int    `example:"20"   query:"pageSize" validate:"min=0,max=100"`
}

// ListWidgets godoc
//
//	@Summary		List widgets
//	@Description	List the widgets of a tenant, newest first.
//	@Tags			widgets
//	@Produce		json
//	@Param			X-Request-Id	header		string										true	"Request ID (UUID)"
//	@Param			tenantId		path		int											true	"Tenant ID"
//	@Param			search			query		string										false	"Part of the label"
//	@Param			page			query		int											false	"Page, from 1"
//	@Param			pageSize		query		int											false	"Page size, at most 100"
//	@Success		200				{object}	httpserver.APIResponse[[]WidgetResponse]	"Widgets"
//	@Failure		400				{object}	httpserver.ErrorResponse					"Invalid input"
//	@Failure		500				{object}	httpserver.ErrorResponse					"Internal server error"
//	@Router			/v2/tenants/{tenantId}/widgets [get]
func (s *Service) ListWidgets(ctx *echo.Context, req *ListWidgetsRequest) (any, *echo.HTTPError) {
	delegator := func(
		_ zerolog.Logger,
		ctx *echo.Context,
		req *ListWidgetsRequest,
	) (*httpserver.HandlerResponse[[]WidgetResponse], *echo.HTTPError) {
		handler := NewListWidgetsHandler(s.repo)

		return handler.Handle(ctx, req)
	}

	return httpserver.ExecuteStandardized(ctx, req, "ListWidgets", delegator)
}

type ListWidgetsHandler struct {
	repo *repo.PostgresRepo
}

func NewListWidgetsHandler(repository *repo.PostgresRepo) *ListWidgetsHandler {
	return &ListWidgetsHandler{repo: repository}
}

func (h *ListWidgetsHandler) Handle(
	ctx *echo.Context,
	req *ListWidgetsRequest,
) (*httpserver.HandlerResponse[[]WidgetResponse], *echo.HTTPError) {
	page, pageSize, offset := httpserver.NormalizePage(req.Page, req.PageSize)

	widgets, total, err := h.repo.ListWidgets(ctx.Request().Context(), repo.ListWidgetsFilter{
		TenantID: req.TenantID,
		Search:   req.Search,
		Offset:   offset,
		Limit:    pageSize,
	})
	if err != nil {
		return nil, toHTTPError(err)
	}

	resp := make([]WidgetResponse, 0, len(widgets))
	for _, widget := range widgets {
		resp = append(resp, toWidgetResponse(widget))
	}

	return httpserver.NewPaginatedResponse(resp, httpserver.NewPagination(page, pageSize, total)), nil
}
