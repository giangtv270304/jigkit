package middleware

import (
	"errors"
	"slices"

	"github.com/andyle182810/gframework/httpserver"
	"github.com/andyle182810/gframework/middleware"
	"github.com/labstack/echo/v5"
)

var errClientNotAllowed = errors.New("client is not in the allowed list")

func RequireAllowedClient(allowedClients []string) echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(ctx *echo.Context) error {
			claims, err := middleware.GetExtendedClaimsFromContext(ctx)
			if err != nil {
				return httpserver.UnauthorizedError(err, "unauthorized")
			}

			if !slices.Contains(allowedClients, claims.GetAzp()) {
				return httpserver.ForbiddenError(errClientNotAllowed, "client not allowed")
			}

			return next(ctx)
		}
	}
}
