package repo

import (
	"context"
	"errors"
	"fmt"

	"github.com/georgysavva/scany/v2/pgxscan"
	"github.com/jackc/pgerrcode"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/shopspring/decimal"
)

type CreateOrderParams struct {
	TenantID       int
	IdempotencyKey string
	WidgetID       string
	Amount         decimal.Decimal
	Fee            decimal.Decimal
	Total          decimal.Decimal
	CreatedBy      string
}

func (r *PostgresRepo) CreateOrder(ctx context.Context, params CreateOrderParams) (*Order, error) {
	const query = `
		INSERT INTO widget_order (tenant_id, idempotency_key, widget_id, amount, fee, total, created_by)
		VALUES ($1, $2, $3, $4, $5, $6, $7)
		RETURNING ` + orderColumns

	var inserted Order

	err := pgxscan.Get(ctx, r.db, &inserted, query,
		params.TenantID, params.IdempotencyKey, params.WidgetID, params.Amount, params.Fee, params.Total, params.CreatedBy)
	if err != nil {
		var pgErr *pgconn.PgError
		if errors.As(err, &pgErr) && pgErr.Code == pgerrcode.UniqueViolation {
			return nil, ErrDuplicateOrder
		}

		return nil, fmt.Errorf("failed to create order: %w", err)
	}

	return &inserted, nil
}
