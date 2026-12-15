package service

import (
	"context"

	"example.com/acme/example-service/internal/config"
	"example.com/acme/example-service/internal/repo"
	"github.com/andyle182810/gframework/taskqueue"
)

type TaskQueue interface {
	Push(ctx context.Context, tasks ...taskqueue.Task) error
}

type Service struct {
	cfg      *config.Config
	repo     *repo.PostgresRepo
	receipts TaskQueue
}

func New(cfg *config.Config, repository *repo.PostgresRepo, receipts TaskQueue) *Service {
	return &Service{
		cfg:      cfg,
		repo:     repository,
		receipts: receipts,
	}
}
