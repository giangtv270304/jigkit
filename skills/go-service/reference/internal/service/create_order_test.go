package service_test

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"testing"

	"example.com/acme/example-service/internal/config"
	"example.com/acme/example-service/internal/job"
	"example.com/acme/example-service/internal/repo"
	"example.com/acme/example-service/internal/service"
	"example.com/acme/example-service/internal/testutil"
	"github.com/andyle182810/gframework/httpserver"
	"github.com/andyle182810/gframework/taskqueue"
	gtestutil "github.com/andyle182810/gframework/testutil"
	"github.com/shopspring/decimal"
)

var errQueueDown = errors.New("queue is down")

type fakeQueue struct {
	tasks []taskqueue.Task
	err   error
}

func (q *fakeQueue) Push(_ context.Context, tasks ...taskqueue.Task) error {
	if q.err != nil {
		return q.err
	}

	q.tasks = append(q.tasks, tasks...)

	return nil
}

func orderConfig() *config.Config {
	return &config.Config{ //nolint:exhaustruct // handler under test reads only the order rule
		OrderMinAmount: decimal.RequireFromString("10"),
		OrderMaxAmount: decimal.RequireFromString("1000"),
		OrderFeeBps:    150,
	}
}

func postOrder(t *testing.T, svc *service.Service, tenantID int, key, widgetID, amount string) (int, service.OrderResponse) {
	t.Helper()

	reqBody, err := json.Marshal(map[string]any{
		"tenantId": tenantID, "idempotencyKey": key, "widgetId": widgetID, "amount": amount, "createdBy": "andy",
	})
	if err != nil {
		t.Fatalf("encode request: %v", err)
	}

	ctx, rec, _ := gtestutil.SetupEchoContext(t, &gtestutil.Options{ //nolint:exhaustruct // only the fields this request needs
		Method: http.MethodPost,
		Path:   "/v2/orders",
		Body:   reqBody,
	})

	err = httpserver.Wrapper(svc.CreateOrder)(ctx)

	status := statusOf(rec.Code, err)
	if status != http.StatusOK {
		return status, service.OrderResponse{} //nolint:exhaustruct // no body on failure
	}

	var body httpserver.APIResponse[service.OrderResponse]
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode body: %v", err)
	}

	return status, body.Data
}

func newRepoWithWidget(t *testing.T) (*repo.PostgresRepo, *repo.Widget) {
	t.Helper()

	repository := repo.New(testutil.NewPostgres(t))

	widget, err := repository.CreateWidget(t.Context(), repo.CreateWidgetParams{TenantID: 7, Label: "main", CreatedBy: "andy"})
	if err != nil {
		t.Fatalf("create widget: %v", err)
	}

	return repository, widget
}

func TestCreateOrder(t *testing.T) {
	t.Parallel()

	repository, widget := newRepoWithWidget(t)

	t.Run("order is priced, stored and its receipt is queued", func(t *testing.T) {
		t.Parallel()

		queue := &fakeQueue{tasks: nil, err: nil}

		status, order := postOrder(t, service.New(orderConfig(), repository, queue), 7, "priced", widget.ID, "100")
		if status != http.StatusOK || !order.Total.Equal(decimal.RequireFromString("101.5")) {
			t.Fatalf("status = %d, total = %s, want 200 and 101.5", status, order.Total)
		}

		stored, err := repository.GetOrder(t.Context(), 7, order.ID)
		if err != nil || !stored.Fee.Equal(decimal.RequireFromString("1.5")) {
			t.Fatalf("stored order = %+v, err = %v, want fee 1.5", stored, err)
		}

		if len(queue.tasks) != 1 {
			t.Fatalf("queued tasks = %d, want 1", len(queue.tasks))
		}

		var payload job.SendReceiptPayload
		if err := json.Unmarshal(queue.tasks[0].Payload, &payload); err != nil {
			t.Fatalf("decode payload: %v", err)
		}

		if payload.OrderID != order.ID || payload.TenantID != 7 || payload.RequestID == "" {
			t.Errorf("payload = %+v, want order %s, tenant 7 and a request id", payload, order.ID)
		}
	})

	t.Run("order is kept when the receipt cannot be queued", func(t *testing.T) {
		t.Parallel()

		queue := &fakeQueue{tasks: nil, err: errQueueDown}

		status, order := postOrder(t, service.New(orderConfig(), repository, queue), 7, "kept", widget.ID, "100")
		if status != http.StatusOK {
			t.Fatalf("status = %d, want 200", status)
		}

		if _, err := repository.GetOrder(t.Context(), 7, order.ID); err != nil {
			t.Errorf("get order: %v", err)
		}
	})
}

func TestCreateOrderTwice(t *testing.T) {
	t.Parallel()

	repository, widget := newRepoWithWidget(t)
	queue := &fakeQueue{tasks: nil, err: nil}
	svc := service.New(orderConfig(), repository, queue)

	_, first := postOrder(t, svc, 7, "key-1", widget.ID, "100")

	status, second := postOrder(t, svc, 7, "key-1", widget.ID, "100.00")
	if status != http.StatusOK || first.ID == "" || second.ID != first.ID {
		t.Errorf("same request: status = %d, id = %q, want 200 and %q", status, second.ID, first.ID)
	}

	if status, _ := postOrder(t, svc, 7, "key-1", widget.ID, "200"); status != http.StatusConflict {
		t.Errorf("same key with another amount: status = %d, want 409", status)
	}

	if len(queue.tasks) != 1 {
		t.Errorf("queued tasks = %d, want 1", len(queue.tasks))
	}

	_, err := repository.CreateOrder(t.Context(), repo.CreateOrderParams{
		TenantID:       7,
		IdempotencyKey: "key-1",
		WidgetID:       widget.ID,
		Amount:         first.Amount,
		Fee:            first.Fee,
		Total:          first.Total,
		CreatedBy:      "andy",
	})
	if !errors.Is(err, repo.ErrDuplicateOrder) {
		t.Errorf("second insert error = %v, want ErrDuplicateOrder", err)
	}
}

func TestCreateOrderRejects(t *testing.T) {
	t.Parallel()

	repository, widget := newRepoWithWidget(t)

	tests := []struct {
		name       string
		tenantID   int
		amount     string
		wantStatus int
	}{
		{name: "widget of another tenant returns 404", tenantID: 8, amount: "100", wantStatus: http.StatusNotFound},
		{name: "amount below the minimum returns 400", tenantID: 7, amount: "9", wantStatus: http.StatusBadRequest},
		{name: "amount above the maximum returns 400", tenantID: 7, amount: "1001", wantStatus: http.StatusBadRequest},
		{name: "fraction of a cent returns 400", tenantID: 7, amount: "10.001", wantStatus: http.StatusBadRequest},
		{name: "huge exponent returns 400", tenantID: 7, amount: "1e-2000000000", wantStatus: http.StatusBadRequest},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			queue := &fakeQueue{tasks: nil, err: nil}
			svc := service.New(orderConfig(), repository, queue)

			status, _ := postOrder(t, svc, testCase.tenantID, testCase.name, widget.ID, testCase.amount)
			if status != testCase.wantStatus || len(queue.tasks) != 0 {
				t.Errorf("status = %d, queued = %d, want %d and 0", status, len(queue.tasks), testCase.wantStatus)
			}
		})
	}
}
