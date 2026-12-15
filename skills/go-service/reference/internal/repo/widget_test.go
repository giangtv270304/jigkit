package repo_test

import (
	"errors"
	"testing"

	"example.com/acme/example-service/internal/repo"
	"example.com/acme/example-service/internal/testutil"
)

func TestWidgetRepo(t *testing.T) {
	t.Parallel()

	widgetRepo := repo.New(testutil.NewPostgres(t))

	t.Run("get returns the widget that create inserted", func(t *testing.T) {
		t.Parallel()

		created, err := widgetRepo.CreateWidget(t.Context(), repo.CreateWidgetParams{TenantID: 1, Label: "main", CreatedBy: "andy"})
		if err != nil {
			t.Fatalf("create widget: %v", err)
		}

		got, err := widgetRepo.GetWidget(t.Context(), 1, created.ID)
		if err != nil {
			t.Fatalf("get widget: %v", err)
		}

		if got.Label != "main" || got.TenantID != 1 || got.CreatedBy != "andy" {
			t.Errorf("got %+v, want label=main tenant=1 createdBy=andy", got)
		}
	})

	t.Run("same label for the same tenant returns ErrDuplicateLabel", func(t *testing.T) {
		t.Parallel()

		params := repo.CreateWidgetParams{TenantID: 2, Label: "dup", CreatedBy: "andy"}

		if _, err := widgetRepo.CreateWidget(t.Context(), params); err != nil {
			t.Fatalf("first create: %v", err)
		}

		_, err := widgetRepo.CreateWidget(t.Context(), params)
		if !errors.Is(err, repo.ErrDuplicateLabel) {
			t.Errorf("second create error = %v, want ErrDuplicateLabel", err)
		}
	})

	t.Run("rename to a label in use returns ErrDuplicateLabel", func(t *testing.T) {
		t.Parallel()

		first := repo.CreateWidgetParams{TenantID: 5, Label: "taken", CreatedBy: "andy"}
		if _, err := widgetRepo.CreateWidget(t.Context(), first); err != nil {
			t.Fatalf("create first widget: %v", err)
		}

		widget, err := widgetRepo.CreateWidget(t.Context(), repo.CreateWidgetParams{TenantID: 5, Label: "old", CreatedBy: "andy"})
		if err != nil {
			t.Fatalf("create second widget: %v", err)
		}

		if err := widgetRepo.RenameWidget(t.Context(), 5, widget.ID, "taken", "andy"); !errors.Is(err, repo.ErrDuplicateLabel) {
			t.Errorf("rename error = %v, want ErrDuplicateLabel", err)
		}

		if err := widgetRepo.RenameWidget(t.Context(), 5, widget.ID, "free", "andy"); err != nil {
			t.Errorf("rename to a free label: %v", err)
		}
	})

	t.Run("widget of another tenant returns ErrWidgetNotFound", func(t *testing.T) {
		t.Parallel()

		created, err := widgetRepo.CreateWidget(t.Context(), repo.CreateWidgetParams{TenantID: 3, Label: "mine", CreatedBy: "andy"})
		if err != nil {
			t.Fatalf("create widget: %v", err)
		}

		_, err = widgetRepo.GetWidget(t.Context(), 4, created.ID)
		if !errors.Is(err, repo.ErrWidgetNotFound) {
			t.Errorf("get error = %v, want ErrWidgetNotFound", err)
		}
	})
}
