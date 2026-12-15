package scheduler

import (
	"context"
	"time"

	"github.com/rs/zerolog"
)

const (
	recoverReceiptsLock     = "example-service:lock:recover_receipts"
	recoverReceiptsInterval = time.Minute
	recoverReceiptsLockTTL  = 30 * time.Second
	receiptStaleAfter       = 2 * time.Minute
)

type Locker interface {
	TryWithLock(ctx context.Context, key string, ttl time.Duration, handler func() error) error
}

type StaleQueue interface {
	RecoverStale(ctx context.Context, maxAge time.Duration) (int, error)
}

type RecoverReceipts struct {
	log    zerolog.Logger
	locker Locker
	queue  StaleQueue
}

func NewRecoverReceipts(log zerolog.Logger, locker Locker, queue StaleQueue) *RecoverReceipts {
	return &RecoverReceipts{
		log:    log,
		locker: locker,
		queue:  queue,
	}
}

func (s *RecoverReceipts) Name() string {
	return "recover-receipts"
}

func (s *RecoverReceipts) Start(ctx context.Context) error {
	ticker := time.NewTicker(recoverReceiptsInterval)
	defer ticker.Stop()

	for {
		s.run(ctx)

		select {
		case <-ctx.Done():
			return nil
		case <-ticker.C:
		}
	}
}

func (s *RecoverReceipts) Stop() error {
	return nil
}

func (s *RecoverReceipts) run(ctx context.Context) {
	ctx, cancel := context.WithTimeout(ctx, recoverReceiptsLockTTL)
	defer cancel()

	err := s.locker.TryWithLock(ctx, recoverReceiptsLock, recoverReceiptsLockTTL, func() error {
		_, err := s.queue.RecoverStale(ctx, receiptStaleAfter)

		return err
	})
	if err != nil {
		s.log.Error().Err(err).Msg("stale receipts not recovered; next try in a minute")
	}
}
