package notifier

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"time"

	"github.com/andyle182810/gframework/httpclient"
	"github.com/shopspring/decimal"
)

var (
	ErrRejected       = errors.New("notifier rejected the request")
	ErrUnknownOutcome = errors.New("notifier outcome is unknown")
)

type Sender interface {
	SendReceipt(ctx context.Context, receipt Receipt) error
}

type Receipt struct {
	OrderID string          `json:"order_id"` //nolint:tagliatelle // notifier API uses snake_case
	Total   decimal.Decimal `json:"total"`
}

type Client struct {
	http *httpclient.Client
}

func New(baseURL string, timeout time.Duration) *Client {
	return &Client{http: httpclient.New(baseURL, httpclient.WithTimeout(timeout))}
}

func (c *Client) SendReceipt(ctx context.Context, receipt Receipt) error {
	err := c.http.Post(ctx, "/receipts", receipt, nil)
	if err == nil {
		return nil
	}

	var serviceErr *httpclient.ServiceError
	if errors.As(err, &serviceErr) {
		if serviceErr.StatusCode >= http.StatusInternalServerError {
			return fmt.Errorf("%w: status %d", ErrUnknownOutcome, serviceErr.StatusCode)
		}

		return fmt.Errorf("%w: status %d", ErrRejected, serviceErr.StatusCode)
	}

	return fmt.Errorf("%w: %w", ErrUnknownOutcome, err)
}
