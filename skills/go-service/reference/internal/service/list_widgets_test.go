package service_test

import (
	"encoding/json"
	"net/http"
	"testing"

	"example.com/acme/example-service/internal/config"
	"example.com/acme/example-service/internal/repo"
	"example.com/acme/example-service/internal/service"
	"example.com/acme/example-service/internal/testutil"
	"github.com/andyle182810/gframework/httpserver"
	gtestutil "github.com/andyle182810/gframework/testutil"
)

func TestListWidgets(t *testing.T) {
	t.Parallel()

	repository := repo.New(testutil.NewPostgres(t))
	svc := service.New(&config.Config{}, repository, nil) //nolint:exhaustruct // handler under test reads no config

	for _, params := range []repo.CreateWidgetParams{
		{TenantID: 7, Label: "main one", CreatedBy: "andy"},
		{TenantID: 7, Label: "main two", CreatedBy: "andy"},
		{TenantID: 7, Label: "spare", CreatedBy: "andy"},
		{TenantID: 8, Label: "main of another tenant", CreatedBy: "andy"},
	} {
		if _, err := repository.CreateWidget(t.Context(), params); err != nil {
			t.Fatalf("create widget: %v", err)
		}
	}

	tests := []struct {
		name       string
		query      map[string]string
		wantStatus int
		wantItems  int
		wantTotal  int
	}{
		{name: "only own widgets", query: nil, wantStatus: http.StatusOK, wantItems: 3, wantTotal: 3},
		{name: "search by label", query: map[string]string{"search": "main"}, wantStatus: http.StatusOK, wantItems: 2, wantTotal: 2},
		{
			name:       "second page",
			query:      map[string]string{"page": "2", "pageSize": "2"},
			wantStatus: http.StatusOK, wantItems: 1, wantTotal: 3,
		},
		{
			name:       "page size over the limit returns 400",
			query:      map[string]string{"pageSize": "101"},
			wantStatus: http.StatusBadRequest, wantItems: 0, wantTotal: 0,
		},
	}

	for _, testCase := range tests {
		t.Run(testCase.name, func(t *testing.T) {
			t.Parallel()

			ctx, rec, _ := gtestutil.SetupEchoContext(t, &gtestutil.Options{ //nolint:exhaustruct // only the fields this request needs
				Method:      http.MethodGet,
				Path:        "/v2/tenants/7/widgets",
				PathParams:  map[string]string{"tenantId": "7"},
				QueryParams: testCase.query,
			})

			err := httpserver.Wrapper(svc.ListWidgets)(ctx)

			if got := statusOf(rec.Code, err); got != testCase.wantStatus {
				t.Fatalf("status = %d, want %d (err: %v)", got, testCase.wantStatus, err)
			}

			if testCase.wantStatus != http.StatusOK {
				return
			}

			var body httpserver.APIResponse[[]service.WidgetResponse]
			if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
				t.Fatalf("decode body: %v", err)
			}

			if len(body.Data) != testCase.wantItems || body.Pagination.TotalCount != testCase.wantTotal {
				t.Errorf("items = %d, pagination = %+v, want %d of %d",
					len(body.Data), body.Pagination, testCase.wantItems, testCase.wantTotal)
			}
		})
	}
}
