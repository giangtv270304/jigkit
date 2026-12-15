# Service mới (go-service)

1. `go mod init <module>`, rồi `go get github.com/andyle182810/gframework@v1.10.3` (cần Go 1.27.5).
2. Chép khung: `main.go`, `Makefile`, `.env.example`, `golangci.yaml` (đổi tên thành `.golangci.yaml`), `internal/config/`, `internal/middleware/`, `internal/testutil/`. Có API thì thêm `internal/service/service.go`, `errors.go`. Có database thì thêm `internal/repo/repo.go`.
3. Đổi `example.com/acme/example-service` và `example-service` thành tên thật ở mọi nơi, kể cả khóa Valkey.
4. **Xóa phần không dùng** trong `main.go`, `Config` và `.env.example`: `main.go` mẫu nối đủ mọi thứ. Biến `,required` còn sót lại làm service không khởi động được.
5. `go mod tidy`, `make lint`, `make test`.

Service chỉ có worker hoặc việc theo lịch, không có API: bỏ HTTP server, Keycloak và `internal/service`. Giữ metric server, vì nó có sẵn đường kiểm tra sức khỏe.
