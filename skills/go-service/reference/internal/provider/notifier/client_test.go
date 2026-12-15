package notifier_test

import (
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"example.com/acme/example-service/internal/provider/notifier"
	"github.com/shopspring/decimal"
)

func TestSendReceipt(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name    string
		status  int
		wantErr bool
	}{
		{name: "accepted receipt", status: http.StatusOK, wantErr: false},
		{name: "notifier is down", status: http.StatusBadGateway, wantErr: true},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			requests := make(chan string, 1)

			server := httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, req *http.Request) {
				body, err := io.ReadAll(req.Body)
				if err != nil {
					t.Errorf("read body: %v", err)
				}

				requests <- req.URL.Path + " " + string(body)

				writer.WriteHeader(testCase.status)
			}))
			t.Cleanup(server.Close)

			receipt := notifier.Receipt{OrderID: "order-1", Total: decimal.RequireFromString("101.5")}

			err := notifier.New(server.URL, time.Second).SendReceipt(t.Context(), receipt)
			if (err != nil) != testCase.wantErr {
				t.Fatalf("error = %v, want error: %t", err, testCase.wantErr)
			}

			if got, want := <-requests, `/receipts {"order_id":"order-1","total":"101.5"}`; got != want {
				t.Errorf("request = %s, want %s", got, want)
			}
		})
	}
}
