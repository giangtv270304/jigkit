package middleware

import (
	gfmiddleware "github.com/andyle182810/gframework/middleware"
	"github.com/labstack/echo/v5"
	"github.com/rs/zerolog"
)

func ContextLogger(base zerolog.Logger) echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(ctx *echo.Context) error {
			log := base.With().Str("request_id", gfmiddleware.GetRequestID(ctx)).Logger()
			ctx.SetRequest(ctx.Request().WithContext(log.WithContext(ctx.Request().Context())))

			return next(ctx)
		}
	}
}
