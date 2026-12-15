package scheduler_test

import (
	"context"
	"errors"
	"testing"
	"testing/synctest"
	"time"

	"example.com/acme/example-service/internal/scheduler"
	"github.com/rs/zerolog"
)

var errLockDown = errors.New("lock store is down")

type fakeLocker struct {
	heldByOther bool
	failFirst   bool
	calls       int
}

func (l *fakeLocker) TryWithLock(_ context.Context, _ string, _ time.Duration, handler func() error) error {
	l.calls++

	if l.failFirst && l.calls == 1 {
		return errLockDown
	}

	if l.heldByOther {
		return nil
	}

	return handler()
}

type fakeStaleQueue struct {
	calls int
}

func (q *fakeStaleQueue) RecoverStale(context.Context, time.Duration) (int, error) {
	q.calls++

	return 0, nil
}

func TestRecoverReceipts(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name      string
		locker    *fakeLocker
		wantCalls int
	}{
		{
			name:      "runs at start and after each minute",
			locker:    &fakeLocker{heldByOther: false, failFirst: false, calls: 0},
			wantCalls: 3,
		},
		{
			name:      "skips while another instance holds the lock",
			locker:    &fakeLocker{heldByOther: true, failFirst: false, calls: 0},
			wantCalls: 0,
		},
		{
			name:      "keeps running after a failure",
			locker:    &fakeLocker{heldByOther: false, failFirst: true, calls: 0},
			wantCalls: 2,
		},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			synctest.Test(t, func(t *testing.T) {
				ctx, cancel := context.WithTimeout(t.Context(), 150*time.Second)
				defer cancel()

				queue := &fakeStaleQueue{calls: 0}

				if err := scheduler.NewRecoverReceipts(zerolog.Nop(), testCase.locker, queue).Start(ctx); err != nil {
					t.Fatalf("start: %v", err)
				}

				if queue.calls != testCase.wantCalls {
					t.Errorf("calls = %d, want %d", queue.calls, testCase.wantCalls)
				}
			})
		})
	}
}
