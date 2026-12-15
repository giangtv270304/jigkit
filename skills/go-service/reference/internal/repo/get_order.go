package repo

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/georgysavva/scany/v2/pgxscan"
	"github.com/jackc/pgx/v5"
	"github.com/shopspring/decimal"
)

type Order struct {
	ID             string          `db:"id"`
	TenantID       int             `db:"tenant_id"`
	IdempotencyKey string          `db:"idempotency_key"`
	WidgetID       string          `db:"widget_id"`
	Amount         decimal.Decimal `db:"amount"`
	Fee            decimal.Decimal `db:"fee"`
	Total          decimal.Decimal `db:"total"`
	CreatedBy      string          `db:"created_by"`
	CreatedAt      time.Time       `db:"created_at"`
	UpdatedAt      time.Time       `db:"updated_at"`
}

const orderColumns = `id, tenant_id, idempotency_key, widget_id, amount, fee, total, created_by, created_at, updated_at`

func (r *PostgresRepo) GetOrder(ctx context.Context, tenantID int, orderID string) (*Order, error) {
	const query = `
		SELECT ` + orderColumns + `
		FROM widget_order
		WHERE tenant_id = $1 AND id = $2
	`

	var order Order

	if err := pgxscan.Get(ctx, r.db, &order, query, tenantID, orderID); err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return nil, ErrOrderNotFound
		}

		return nil, fmt.Errorf("failed to get order: %w", err)
	}

	return &order, nil
}
