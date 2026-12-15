package job_test

import (
	"context"
	"errors"
	"testing"

	"example.com/acme/example-service/internal/job"
	"example.com/acme/example-service/internal/provider/notifier"
	"example.com/acme/example-service/internal/repo"
	"example.com/acme/example-service/internal/testutil"
	"github.com/rs/zerolog"
	"github.com/shopspring/decimal"
)

var errNotifierDown = errors.New("notifier is down")

type fakeSender struct {
	receipts []notifier.Receipt
	err      error
}

func (s *fakeSender) SendReceipt(_ context.Context, receipt notifier.Receipt) error {
	if s.err != nil {
		return s.err
	}

	s.receipts = append(s.receipts, receipt)

	return nil
}

func TestSendReceipt(t *testing.T) {
	t.Parallel()

	repository := repo.New(testutil.NewPostgres(t))

	widget, err := repository.CreateWidget(t.Context(), repo.CreateWidgetParams{TenantID: 7, Label: "main", CreatedBy: "andy"})
	if err != nil {
		t.Fatalf("create widget: %v", err)
	}

	order, err := repository.CreateOrder(t.Context(), repo.CreateOrderParams{
		TenantID:       7,
		IdempotencyKey: "order-1",
		WidgetID:       widget.ID,
		Amount:         decimal.RequireFromString("100"),
		Fee:            decimal.RequireFromString("1.5"),
		Total:          decimal.RequireFromString("101.5"),
		CreatedBy:      "andy",
	})
	if err != nil {
		t.Fatalf("create order: %v", err)
	}

	tests := []struct {
		name      string
		tenantID  int
		senderErr error
		wantErr   error
		wantSent  int
	}{
		{name: "receipt carries the stored total", tenantID: 7, senderErr: nil, wantErr: nil, wantSent: 1},
		{name: "order of another tenant is not sent", tenantID: 8, senderErr: nil, wantErr: repo.ErrOrderNotFound, wantSent: 0},
		{name: "notifier failure is returned", tenantID: 7, senderErr: errNotifierDown, wantErr: errNotifierDown, wantSent: 0},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			sender := &fakeSender{receipts: nil, err: testCase.senderErr}

			task, err := job.NewSendReceiptTask(job.SendReceiptPayload{RequestID: "req-1", TenantID: testCase.tenantID, OrderID: order.ID})
			if err != nil {
				t.Fatalf("new task: %v", err)
			}

			err = job.NewSendReceipt(zerolog.Nop(), repository, sender).Execute(t.Context(), task.ID, task.Payload)
			if !errors.Is(err, testCase.wantErr) {
				t.Fatalf("error = %v, want %v", err, testCase.wantErr)
			}

			if len(sender.receipts) != testCase.wantSent {
				t.Fatalf("sent = %d, want %d", len(sender.receipts), testCase.wantSent)
			}

			if testCase.wantSent == 1 && !sender.receipts[0].Total.Equal(order.Total) {
				t.Errorf("total = %s, want %s", sender.receipts[0].Total, order.Total)
			}
		})
	}
}
