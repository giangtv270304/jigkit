package service

import (
	"errors"

	"example.com/acme/example-service/internal/pricing"
	"example.com/acme/example-service/internal/repo"
	"github.com/andyle182810/gframework/httpserver"
	"github.com/labstack/echo/v5"
)

var errIdempotencyKeyReused = errors.New("idempotency key was used for another order")

func toHTTPError(err error) *echo.HTTPError {
	switch {
	case errors.Is(err, repo.ErrWidgetNotFound):
		return httpserver.NotFoundError(err, "widget not found")
	case errors.Is(err, repo.ErrDuplicateLabel):
		return httpserver.ConflictError(err, "widget with this label already exists for tenant")
	case errors.Is(err, repo.ErrDuplicateOrder):
		return httpserver.ConflictError(err, "order with this idempotency key is being created, retry the same request")
	case errors.Is(err, errIdempotencyKeyReused):
		return httpserver.ConflictError(err, "idempotency key was already used for a different order")
	case errors.Is(err, pricing.ErrAmountInvalid):
		return httpserver.BadRequestError(err, "amount must be a plain decimal number")
	case errors.Is(err, pricing.ErrAmountTooHigh):
		return httpserver.BadRequestError(err, "amount is above the maximum")
	case errors.Is(err, pricing.ErrAmountTooLow):
		return httpserver.BadRequestError(err, "amount is below the minimum")
	case errors.Is(err, pricing.ErrAmountTooPrecise):
		return httpserver.BadRequestError(err, "amount must have at most 2 decimal places")
	default:
		return httpserver.InternalError(err, "internal server error")
	}
}
