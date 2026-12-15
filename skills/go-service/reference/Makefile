SERVICE_NAME = example-service

GOLANGCI_LINT = go run github.com/golangci/golangci-lint/v2/cmd/golangci-lint@v2.16.0
SWAG = go run github.com/swaggo/swag/cmd/swag@v1.16.6

.PHONY: build
build:
	go build -ldflags="-s -w" -trimpath -o $(SERVICE_NAME)

.PHONY: test
test:
	go test ./...

.PHONY: lint
lint:
	go mod tidy
	go vet ./...
	$(GOLANGCI_LINT) run ./...

.PHONY: api-doc
api-doc:
	$(SWAG) init -d ./,./internal/service/ -q -o apispec -ot go,yaml --parseDependency --parseInternal

.PHONY: migrate-create
migrate-create:
	@test -n "$(MIGRATION)" || { echo "usage: make migrate-create MIGRATION=<name>"; exit 1; }
	migrate create -seq -ext sql -dir db/migrations $(MIGRATION)

MIGRATION_USER ?= postgres
MIGRATION_PASSWORD ?= password
LOCAL_DB = postgres://$(MIGRATION_USER):$(MIGRATION_PASSWORD)@localhost:5432/$(SERVICE_NAME)?sslmode=disable

.PHONY: migrate-up-local
migrate-up-local:
	migrate -path db/migrations -database "$(LOCAL_DB)" up

.PHONY: migrate-down-local
migrate-down-local:
	migrate -path db/migrations -database "$(LOCAL_DB)" down 1
