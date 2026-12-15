package middleware_test

import (
	"errors"
	"net/http"
	"testing"

	mw "example.com/acme/example-service/internal/middleware"
	"github.com/andyle182810/gframework/middleware"
	gtestutil "github.com/andyle182810/gframework/testutil"
	"github.com/labstack/echo/v5"
)

func claimsOf(client string) *middleware.ExtendedClaims {
	return &middleware.ExtendedClaims{Azp: client} //nolint:exhaustruct // middleware under test reads only the client
}

func TestRequireAllowedClient(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name       string
		claims     any
		wantStatus int
	}{
		{name: "listed client passes", claims: claimsOf("order-service"), wantStatus: http.StatusOK},
		{name: "other client of the realm is refused", claims: claimsOf("other"), wantStatus: http.StatusForbidden},
		{name: "token without a client is refused", claims: claimsOf(""), wantStatus: http.StatusForbidden},
		{name: "missing claims are refused", claims: nil, wantStatus: http.StatusUnauthorized},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			ctx, _, _ := gtestutil.SetupEchoContext(t, &gtestutil.Options{ //nolint:exhaustruct // only the fields this request needs
				Method: http.MethodGet,
				Path:   "/",
			})
			ctx.Set(middleware.ContextKeyClaims, testCase.claims)

			handler := mw.RequireAllowedClient([]string{"order-service"})(func(*echo.Context) error { return nil })

			status := http.StatusOK

			var httpErr *echo.HTTPError
			if errors.As(handler(ctx), &httpErr) {
				status = httpErr.Code
			}

			if status != testCase.wantStatus {
				t.Errorf("status = %d, want %d", status, testCase.wantStatus)
			}
		})
	}
}
