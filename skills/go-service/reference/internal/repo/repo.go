package repo

import (
	"errors"

	"github.com/andyle182810/gframework/postgres"
)

var (
	ErrWidgetNotFound = errors.New("widget not found")
	ErrOrderNotFound  = errors.New("order not found")
	ErrDuplicateOrder = errors.New("order already exists for idempotency key")
	ErrDuplicateLabel = errors.New("label already exists for tenant")
)

type PostgresRepo struct {
	db *postgres.Postgres
}

func New(db *postgres.Postgres) *PostgresRepo {
	return &PostgresRepo{db: db}
}
