package repo

import (
	"context"
	"errors"
	"fmt"

	"github.com/georgysavva/scany/v2/pgxscan"
	"github.com/jackc/pgx/v5"
)

func (r *PostgresRepo) GetOrderByIdempotencyKey(ctx context.Context, tenantID int, idempotencyKey string) (*Order, error) {
	const query = `
		SELECT ` + orderColumns + `
		FROM widget_order
		WHERE tenant_id = $1 AND idempotency_key = $2
	`

	var order Order

	if err := pgxscan.Get(ctx, r.db, &order, query, tenantID, idempotencyKey); err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return nil, ErrOrderNotFound
		}

		return nil, fmt.Errorf("failed to get order by idempotency key: %w", err)
	}

	return &order, nil
}
