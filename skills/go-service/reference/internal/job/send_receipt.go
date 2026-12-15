package job

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"example.com/acme/example-service/internal/provider/notifier"
	"example.com/acme/example-service/internal/repo"
	"github.com/andyle182810/gframework/taskqueue"
	"github.com/rs/zerolog"
)

const (
	SendReceiptQueue   = "example-service:send_receipt"
	SendReceiptTimeout = 30 * time.Second
	SendReceiptBuffer  = 1
)

type SendReceiptPayload struct {
	RequestID string `json:"requestId"`
	TenantID  int    `json:"tenantId"`
	OrderID   string `json:"orderId"`
}

func NewSendReceiptTask(payload SendReceiptPayload) (taskqueue.Task, error) {
	body, err := json.Marshal(payload)
	if err != nil {
		return taskqueue.Task{ID: "", Payload: nil}, fmt.Errorf("failed to encode receipt task: %w", err)
	}

	return taskqueue.Task{ID: payload.OrderID, Payload: body}, nil
}

type SendReceipt struct {
	log    zerolog.Logger
	repo   *repo.PostgresRepo
	sender notifier.Sender
}

func NewSendReceipt(log zerolog.Logger, repository *repo.PostgresRepo, sender notifier.Sender) *SendReceipt {
	return &SendReceipt{
		log:    log,
		repo:   repository,
		sender: sender,
	}
}

func (j *SendReceipt) Execute(ctx context.Context, taskID string, body taskqueue.Payload) error {
	var payload SendReceiptPayload
	if err := json.Unmarshal(body, &payload); err != nil {
		return fmt.Errorf("failed to decode receipt task: %w", err)
	}

	log := j.log.With().
		Str("provider", "notifier").
		Str("op", "send_receipt").
		Str("request_id", payload.RequestID).
		Str("task_id", taskID).
		Int("tenant_id", payload.TenantID).
		Str("order_id", payload.OrderID).
		Logger()
	startedAt := time.Now()

	err := j.send(ctx, payload)
	if err != nil && errors.Is(ctx.Err(), context.Canceled) {
		log.Warn().Msg("receipt interrupted by shutdown; stale recovery runs it again")

		return err
	}

	if err != nil {
		log.Error().
			Err(err).
			Int64("duration_ms", time.Since(startedAt).Milliseconds()).
			Msg("receipt failed; the queue does not retry, resend it by hand")

		return err
	}

	log.Info().Int64("duration_ms", time.Since(startedAt).Milliseconds()).Msg("receipt sent")

	return nil
}

func (j *SendReceipt) send(ctx context.Context, payload SendReceiptPayload) error {
	order, err := j.repo.GetOrder(ctx, payload.TenantID, payload.OrderID)
	if err != nil {
		return err
	}

	return j.sender.SendReceipt(ctx, notifier.Receipt{OrderID: order.ID, Total: order.Total})
}
