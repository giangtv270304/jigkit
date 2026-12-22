---
name: go-service
description: Quy ước bắt buộc khi viết hoặc sửa code Go trong một backend service. Gồm quy tắc chung cho mọi repo, khung thư mục tối thiểu và phần thêm theo nghiệp vụ, mẫu endpoint/repo/provider/job/test, cách xử lý lỗi, log, SQL, migration và các bẫy của linter. Dùng trước khi viết bất kỳ file .go nào, khi thêm endpoint, query, migration, test, hoặc khi tạo service Go mới.
---

# go-service: cách viết một backend service bằng Go

Mỗi repo có nghiệp vụ riêng, nên skill này **cố định quy tắc, không cố định cây thư mục**. Có 3 lớp:

1. **Bắt buộc** ở mọi repo: 5 quy tắc ngay dưới đây, và các mục 3 tới 12.
2. **Khung tối thiểu**: `main.go`, `internal/config`, cộng `internal/service` nếu có API và `internal/repo` nếu có database.
3. **Thêm khi cần**: một package nghiệp vụ cho cả service (mục 2).

Năm quy tắc bắt buộc:

1. **Gọi một chiều.** Endpoint và job gọi nghiệp vụ, repo, provider. Không gọi ngược. Package nghiệp vụ không import echo, `httpserver`, `repo` hay `provider`.
2. **Một file một việc, tên file nói việc đó.** Một endpoint một file, một query một file.
3. **`Handle` đọc như mục lục.** Các bước nghiệp vụ hiện rõ theo thứ tự, lỗi thì return ngay. Tách hàm theo tiêu chí ở mục 3, không theo số dòng.
4. **Lỗi đổi sang HTTP ở một chỗ**, trong `toHTTPError` (mục 4).
5. **Handler chỉ nhận thứ nó dùng.** Không có `baseHandler` hay struct chung chứa mọi client.

## Muốn thêm gì thì chép mảnh nào

Mỗi mẫu trong `reference/` là một mảnh rời. Chép đúng mảnh cần, không dựng cả service cho giống. Mẫu đã build, test trên Postgres thật và qua lint chặt với gframework v1.10.3. "widget", "order", "pricing", "notifier" là tên giả: đổi thành tên thật.

| Muốn thêm | Tạo file | Chép từ `reference/` |
|---|---|---|
| Endpoint đơn giản | `internal/service/<động_từ>_<vật>.go` | `internal/service/get_widget.go`, `create_widget.go` |
| Endpoint nhiều bước | như trên | `internal/service/create_order.go` |
| Endpoint danh sách, có phân trang | như trên | `internal/service/list_widgets.go` |
| Lỗi mới trả cho người gọi | thêm một `case` | `internal/service/errors.go` |
| Query | `internal/repo/<động_từ>_<vật>.go` | `internal/repo/get_widget.go`, `create_widget.go`, `list_widgets.go`; transaction: `rename_widget.go` |
| Quy tắc nghiệp vụ | `internal/<tên chính của service>/<khái niệm>.go`, thêm file vào package đã có | `internal/pricing/pricing.go` |
| Hệ thống bên ngoài | `internal/provider/<tên>/client.go` | `internal/provider/notifier/client.go` |
| Việc chạy nền | `internal/job/<động_từ>_<vật>.go` | `internal/job/send_receipt.go`; đọc `jobs.md` |
| Việc chạy theo lịch | `internal/scheduler/<động_từ>_<vật>.go` | `internal/scheduler/recover_receipts.go`; đọc `jobs.md` |
| Middleware | `internal/middleware/<tên>.go` | `internal/middleware/require_allowed_client.go` |
| Bảng hoặc cột | `db/migrations/` | `db/migrations/` |
| Biến môi trường | `internal/config/config.go`, `.env.example` | `internal/config/config.go` |
| Service mới | khung tối thiểu ở mục 2 | đọc `new-service.md` |
| Test | `<file>_test.go` cạnh file đó | file `_test.go` cùng tên, `internal/testutil/postgres.go` |

**Repo đã có sẵn code:** đọc `reference/existing-repo.md`. Tóm tắt: giữ cấu trúc của repo, 5 quy tắc trên chỉ áp dụng cho code mới, xem phiên bản gframework trong `go.mod` trước khi xử lý lỗi.

## 1. Thư viện

Chỉ dùng các thư viện sau. Muốn thêm thư viện khác thì hỏi người dùng trước.

| Việc | Thư viện |
|---|---|
| HTTP server, route, middleware, phân trang, lỗi HTTP, runner, metric | `github.com/andyle182810/gframework` (`httpserver`, `middleware`, `runner`, `metricserver`, `jwks`, `keycloak`). Repo mới: v1.10.3 trở lên, cần Go 1.27.5 |
| Web framework | `github.com/labstack/echo/v5` (repo cũ có thể còn echo v4: giữ nguyên bản đang dùng) |
| Postgres | `gframework/postgres` (pgx v5 bên dưới) + `github.com/georgysavva/scany/v2/pgxscan` |
| Mã lỗi Postgres | `github.com/jackc/pgerrcode` + `pgconn.PgError` |
| Migration | golang-migrate, file trong `db/migrations` |
| Cache, khóa phân tán | `gframework/valkey`, `gframework/distlock` |
| Hàng đợi việc chạy nền | `gframework/taskqueue` (repo đang dùng thư viện khác, ví dụ asynq: giữ nguyên) |
| Gọi HTTP ra ngoài | `gframework/httpclient` |
| Config | `github.com/caarlos0/env/v11` + `github.com/joho/godotenv/autoload` |
| Log | `github.com/rs/zerolog` |
| Tiền | `github.com/shopspring/decimal`. Không bao giờ dùng `float64` cho tiền |
| Validate request | tag `validate` (go-playground/validator, gframework đã gắn sẵn) |
| API doc | swag (`make api-doc`) |
| Test | `testing` của thư viện chuẩn + `gframework/testutil`. Không dùng testify, gomock hay pgxmock trong code của service |

Không thêm HTTP framework, ORM, query builder hay thư viện log khác.

## 2. Cách tổ chức file

Khung tối thiểu:

```
main.go              nối mọi thứ: config, client, repo, service, route, runner
internal/config/     một struct Config, đọc env
internal/service/    nếu có API: service.go, errors.go, mỗi endpoint một file
internal/repo/       nếu có database: repo.go (struct gốc và các lỗi Err...), mỗi query một file
db/migrations/       nếu có database
```

`internal/service` chỉ chứa handler, `service.go`, `errors.go` và test. Nghiệp vụ (apply, hoàn tiền, xử lý event của webhook, mã dùng một lần...) để ở package nghiệp vụ, vì job cũng cần gọi. Với repo có sẵn, luật này áp dụng cho file mới. Kế hoạch liệt kê file cũng theo luật này. Hook `verify_before_stop` chặn file mới trong `internal/service` không có handler.

**Mặc định một package nghiệp vụ cho cả service**, tên là thứ service đó quản lý (`internal/card`), mỗi khái niệm một file (`apply.go`, `deposit.go`, `event.go`). Thêm nghiệp vụ là thêm file, không thêm folder, vì nhiều folder nhỏ làm một luồng nằm rải rác: người đọc phải nhảy qua nhiều package, và các package phải khai báo interface chỉ để gọi nhau. Chỉ tách package thứ hai khi đủ cả ba: package đang có đã khó tìm file, phần tách ra gần như không dùng chung type hay hàm với phần còn lại, và Kế hoạch ghi lý do để người dùng duyệt.

Hai nhà cung cấp trở lên cho cùng một việc: khai báo một interface theo nghiệp vụ trong package nghiệp vụ (`Fund(order)` trả kết quả chung), không chép theo API của một bên. Mỗi nhà cung cấp cài nó ở `internal/provider/<tên>/`, và chọn bản cài ở đúng một chỗ. Không rải `if provider == X` trong handler và job, vì thêm bên thứ ba sẽ phải sửa từng chỗ.

Thêm khi có lý do, không tạo sẵn thư mục rỗng:

| Khi nào | Thêm |
|---|---|
| Quy tắc có tính tiền, đổi trạng thái, hoặc hai nơi cùng dùng | một file trong package nghiệp vụ; chưa có package thì tạo một cái, ví dụ `internal/pricing/` |
| Gọi hệ thống bên ngoài | `internal/provider/<tên>/`, kèm interface để test |
| Việc chạy nền từ hàng đợi | `internal/job/` |
| Việc chạy theo lịch | `internal/scheduler/` |
| Cache Valkey | `internal/cache/<tên>_cache.go` |
| Middleware riêng | `internal/middleware/` |
| Struct mang cả tag `json` và `db` | `internal/model/<tên>.go` (mục 7) |
| Helper cho test | `internal/testutil/` |
| Việc riêng của repo mà bảng này không có (proxy, chữ ký, khóa thẻ...) | `internal/<tên việc>/`. Tên nói nó làm gì |

Đặt tên:

- File: snake_case, bắt đầu bằng động từ: `create_widget.go`, `rotate_api_key.go`. Type và hàm theo tên file: `CreateWidget`, `CreateWidgetRequest`, `CreateWidgetHandler`, `NewCreateWidgetHandler`. Package nghiệp vụ thì đặt tên file theo khái niệm: `pricing.go`.
- Không tạo package `utils`, `helpers` hay `common`.
- Hàm có tối đa 4 tham số, không tính `ctx`. Nhiều hơn thì gom vào struct `XParams`, vì các `string` đứng liền nhau truyền nhầm thứ tự vẫn build được. Constructor `New...` được miễn.
- Hàm phụ vài dòng để trong file đang dùng nó nhiều nhất, không tách file riêng. Quy tắc nghiệp vụ thì ngược lại: không để trong file của một endpoint cho endpoint khác mượn.

Không chia `internal/service` hay `internal/repo` thành folder con chỉ vì nhiều file: tên file bắt đầu bằng động từ đã đủ để tìm. Khi người dùng duyệt việc tách, tách theo nghiệp vụ (`service/card/`), không theo loại kỹ thuật (`service/validators/`), và mỗi package tách ra có `service.go`, `errors.go` riêng. Tách hay gom package ở repo đang chạy là một task riêng, hỏi người dùng trước.

## 3. Endpoint (handler)

Mỗi endpoint là một file, gồm theo thứ tự:

1. `XRequest`: tag `json` (body), `param` (path), `query` (query string), `validate`, `example`. Tag xếp theo bảng chữ cái và thẳng cột (linter `tagalign`).
2. Khối swag `// X godoc`. `@Router` khớp đúng route trong `main.go`, kể cả `/v2`. Lỗi ghi là `{object} httpserver.ErrorResponse`; gframework dưới v1.7.0 chưa có type này thì ghi `echo.HTTPError`.
3. `func (s *Service) X(ctx *echo.Context, req *XRequest) (any, *echo.HTTPError)`: chỉ lấy đúng thứ handler cần ra khỏi `s`, tạo `delegator` rồi gọi `httpserver.ExecuteStandardized(ctx, req, "X", delegator)`. Không đặt logic ở đây.
4. `XHandler`, `NewXHandler` và `Handle`.

Route đăng ký trong `main.go`: `v2.POST("/widgets", httpserver.Wrapper(app.service.CreateWidget))`.

### `Handle` đọc như mục lục

```go
quote, err := pricing.NewQuote(amount, h.rule)
if err != nil {
	return nil, toHTTPError(err)
}

order, err := h.saveOrder(reqCtx, req, quote)
if err != nil {
	return nil, toHTTPError(err)
}

h.enqueueReceipt(reqCtx, order, middleware.GetRequestID(ctx))

return httpserver.NewResponse(toOrderResponse(order)), nil
```

- Luồng chính không thụt lề: gặp lỗi thì return, không dùng `else`.
- Các bước trả `error` thường, không trả `*echo.HTTPError`, để job cũng dùng lại được.
- Bước được phép hỏng mà request vẫn thành công (gửi biên nhận, báo tin) thì không trả lỗi. Nó tự log lỗi kèm việc cần làm tiếp.

Có phân trang: `page, pageSize, offset := httpserver.NormalizePage(req.Page, req.PageSize)`, rồi `httpserver.NewPaginatedResponse(resp, httpserver.NewPagination(page, pageSize, total))`.

### Khi nào tách hàm

Áp dụng cho mọi hàm, gồm `Handle`, `Execute` của job, lượt chạy của scheduler và hàm transaction trong repo.

**Mặc định viết thẳng.** Tách khi người đọc hiểu được đoạn đó qua tên hàm mà không cần mở thân hàm, và có ít nhất một điều sau, kể cả khi chỉ gọi một lần:

- Là một quyết định nghiệp vụ có tên: tính phí, có được hoàn tiền không.
- Cần test riêng nhiều nhánh mà không phải dựng database hay HTTP.
- Có cách xử lý lỗi hoặc vòng đời riêng: transaction, retry, khóa, "hỏng thì chỉ log".
- Khác mức chi tiết với luồng chính, ví dụ 30 dòng dựng nội dung cảnh báo nằm giữa các bước của đơn.
- Lặp ở nơi khác và phải luôn đổi cùng nhau. Giống nhau tình cờ thì để lặp.

Viết thẳng khi đoạn đó đơn giản và dùng một chỗ, khi tên hàm chỉ nhắc lại code, hoặc khi tách ra phải truyền nhiều biến và trả về nhiều giá trị (ranh giới cắt đang sai).

Hàm quá 60 dòng thì xem lại theo các tiêu chí trên. Không có tiêu chí nào đúng thì để nguyên: hàm dài mà tuần tự vẫn dễ đọc hơn nhiều hàm vụn. Repo có `funlen` thì vẫn phải dưới mức trần của linter.

### Đặt tên cho điều kiện

Điều kiện nghiệp vụ có từ 3 vế trở lên thì gán vào biến bool có tên. Điều kiện lặp ở hai nơi thì thành method của struct: `order.IsAwaitingFunding()` thay cho `order.Status == StatusSubmitted && order.AwaitingFunding`. Được phép đổi từ trạng thái nào sang trạng thái nào thì do một hàm trong package nghiệp vụ quyết định, không so sánh rải rác.

### Endpoint tạo đơn hoặc chuyển tiền

- **Có `idempotencyKey`** (gửi lại cùng một request vẫn chỉ tạo một kết quả). Client bị timeout sẽ gửi lại, và thiếu khóa này thì có hai đơn. Cần unique index `(tenant_id, idempotency_key)`. Gửi lại đúng request thì trả đơn cũ; cùng khóa mà khác nội dung thì trả 409. Mẫu: `create_order.go` và test `TestCreateOrderTwice`.
- **Số tiền trong request là `string`**, tag `validate:"required,numeric,max=24"`, rồi đổi sang `decimal.Decimal` bằng hàm như `pricing.ParseAmount`. Không dùng `decimal.Decimal` trong struct request: validator của gframework đổi nó sang `float64` trước khi handler chạy, nên handler không kịp kiểm tra giá trị lạ.
- Có mức tối thiểu và tối đa cho số tiền.

### Cách viết tên

Tên trong API do service cung cấp viết camelCase; mọi thứ nội bộ (database, tag `db`, khóa log, khóa Redis, tên file) viết snake_case; dữ liệu bên ngoài theo đúng bên đó; API đang chạy giữ nguyên tên. Bảng đầy đủ và cách dùng `//nolint:tagliatelle`: `reference/naming.md`.

Tenant và user: với API mà tenant gọi qua gateway, lấy tenant từ middleware/JWT, không bao giờ lấy từ body. Với API nội bộ chỉ service khác gọi (Keycloak JWT + danh sách client được phép), tenant có thể nằm trong request, như code mẫu.

## 4. Lỗi

Lỗi đi qua ba tầng:

| Tầng | Làm gì |
|---|---|
| Repo, nghiệp vụ, provider | Trả `error` thường. Không biết gì về HTTP |
| `Handle` | `return nil, toHTTPError(err)`. Không tự chọn status |
| gframework | Tạo response và log lỗi (từ v1.10.0) |

`toHTTPError` nằm trong `internal/service/errors.go`, là bảng duy nhất đổi lỗi sang HTTP. Lỗi không có trong bảng thành 500.

- **Tạo lỗi HTTP bằng `httpserver.NotFoundError`, `ConflictError`, `BadRequestError`, `ForbiddenError`, `InternalError`...** Không dùng `echo.NewHTTPError`. Kiểu `*echo.HTTPError` chỉ còn ở chữ ký hàm, vì `httpserver.Wrapper` bắt buộc.
- **Luôn truyền thông điệp thứ hai**, là câu tiếng Anh cố định, chữ thường: `httpserver.NotFoundError(err, "widget not found")`. Thiếu nó thì gframework trả `err.Error()` cho người gọi và lộ chi tiết bên trong (4xx ở mọi phiên bản, 5xx ở v1.4.4 trở xuống). Không đưa `err.Error()` vào thông điệp.
- **Log lỗi trả về: xem phiên bản gframework trong `go.mod`.**
  - v1.10.0 trở lên: gframework tự log, 4xx là Warn, 5xx là Error, kèm lỗi gốc và `request_id`. Handler **không** log lại. `main.go` phải gán `zlog.Logger = logger`, vì gframework ghi qua logger global đó.
  - Dưới v1.10.0: gframework không log. Handler tự log lỗi 5xx đúng một lần, theo mẫu `fail` trong `reference/existing-repo.md`.
- Mã không có hàm riêng (402, 429, 502...) thì dùng `httpserver.HTTPError(http.StatusTooManyRequests, err, "too many requests")`.
- Middleware chạy trước handler nên không dùng `toHTTPError`. Nó trả thẳng `httpserver.UnauthorizedError`, `ForbiddenError`...
- Lỗi so sánh được là biến `Err...` khai báo sẵn (linter `err113`). Không `errors.New` ngay trong câu `return`. Lỗi của repo nằm trong `repo/repo.go`, lỗi nghiệp vụ nằm trong package nghiệp vụ.
- Lỗi "không tìm thấy" đặt tên theo đối tượng: `ErrWidgetNotFound`, `ErrOrderNotFound`. Một `ErrNotFound` chung thì endpoint đọc hai bảng không biết thiếu cái nào. Repo cũ đã dùng kiểu khác thì theo repo đó. Không để `pgx.ErrNoRows` lọt ra ngoài repo.
- Vi phạm unique: bắt bằng `errors.As(err, &pgErr) && pgErr.Code == pgerrcode.UniqueViolation`, trả lỗi riêng (`ErrDuplicateLabel`).
- Bọc lỗi: `fmt.Errorf("failed to <động từ> <vật>: %w", err)`. Luôn dùng `%w`. So sánh bằng `errors.Is` / `errors.As`.
- Không `panic` trong code xử lý request. Không bỏ qua lỗi bằng `_ =`, trừ khi có comment giải thích vì sao.

## 5. Log

Dùng `h.log` trong handler, `zerolog.Logger` qua constructor ngoài handler. Khóa log snake_case, `Msg` chữ thường ngắn. Log lỗi một lần ở tầng xử lý nó, log mỗi lần gọi bên ngoài và mỗi quyết định làm đổi kết quả, dùng khóa chung (`request_id`, `tenant_id`, `user_id`, `duration_ms`...), mang `request_id` vào goroutine và job nền. Không bao giờ log secret, API key, token, header `Authorization`, số thẻ, dữ liệu cá nhân hay KYC. Log ở đâu, chọn level, bảng khóa, cách tra trên Loki: `reference/logging.md`.

## 6. Repo và SQL

SQL viết tay trong `const query`, tham số `$1..$n`; không `SELECT *`, không `RETURNING *`; lọc tenant ngay trong `WHERE`; nhiều lệnh ghi cùng thành bại thì dùng transaction. Repo chỉ đọc và ghi dữ liệu, không tính phí hay quyết định trạng thái. Chi tiết: `reference/sql.md`.

## 7. Model, config, main

Struct chỉ có tag `db` nằm trong `repo`; struct mang cả `json` và `db` nằm trong `internal/model`. Không trả struct bảng thẳng ra API. Config là một struct, secret dùng `,required`, mỗi biến mới có trong `.env.example`. Chỉ `main.go` và các method của `Service` biết cả `Config`; handler, package nghiệp vụ và provider nhận đúng giá trị cần. **Bẫy:** luôn điền đủ mọi trường của `postgres.Config` (`HealthCheckPeriod: 0` làm panic). Chi tiết: `reference/models-config.md`.

## 8. Migration

Không bao giờ sửa migration đã merge; `down.sql` đảo ngược đúng `up.sql`; thêm cột vào bảng lớn thì cho phép NULL hoặc có DEFAULT. Chi tiết: `reference/migrations.md`.

## 9. Test

Package nghiệp vụ test bằng bảng, không cần Docker. Repo, handler và job test trên Postgres thật (`testutil.NewPostgres(t)`), nhà cung cấp ngoài dùng fake viết tay, mọi test gọi `t.Parallel()`. Mỗi endpoint có ít nhất: thành công, lỗi do người gọi, sai tenant. Chi tiết: `reference/testing.md`.

File test mới không ở lại trong repo khi task xong: người dùng đọc kết quả test ở báo cáo, và diff chỉ còn code. Vẫn viết và chạy test như trên; sau review, người điều phối cất test bằng `~/.claude/skills/work/stash_tests.py` (mục 6 của `/work`). Worker và developer không tự cất hay xoá, vì reviewer cần đọc test. Test đã có sẵn trong repo thì giữ, và sửa khi hành vi đổi. SDK và thư viện giữ toàn bộ test.

## 10. Linter: những lỗi AI hay mắc

Lint theo cấu hình của chính repo đó, đúng phiên bản golangci-lint. Code mới phải qua lint của repo; không bật thêm linter cho repo cũ. Repo mới chép `reference/golangci.yaml` thành `.golangci.yaml` (v2). Viết theo kiểu chặt luôn an toàn. Danh sách lỗi hay mắc và cách chọn phiên bản: `reference/linters.md`.

## 11. Comment

Mặc định không viết comment. Theo ~/.claude/rules/comments.md: lý do của quyết định thiết kế ghi vào commit/PR/TASK.md; ý định thể hiện bằng tên hàm, tên biến; gợi ý cho người vận hành đặt trong log message. Comment chỉ được dùng cho: một dòng về điều kỳ lạ của hệ thống bên ngoài, một dòng cảnh báo điều trông như lỗi nhưng cố ý, lý do của `//nolint`, và khối swag. Không giải thích hành vi chuẩn của Go hay thư viện (`context.WithoutCancel`, `defer`, pgx). Một số code hiện có trong các repo có comment kiểu này: đừng chép chúng.

## 12. Trước khi nói "xong"

1. Lint của repo qua, với đúng phiên bản golangci-lint (mục 10).
2. `go test ./...` qua. Docker phải đang chạy cho test Postgres. Nếu không chạy được Docker, nói rõ là test database chưa chạy.
3. Handler hoặc khối swag thay đổi: chạy `make api-doc`, và kiểm tra `@Router` khớp route.
4. Có biến môi trường mới: đã thêm vào `.env.example` và `config.go`.
5. Có migration mới: có cả `up` và `down`, và đã chạy thử `make migrate-up-local` nếu có database trên máy.
6. Đọc lại diff theo 5 quy tắc ở đầu file. Ngoài ra: không có secret trong log, không có `SELECT *`, không có `err.Error()` trả cho người gọi, lỗi 5xx được log đúng một lần, không có comment nào trượt bài kiểm tra trong ~/.claude/rules/comments.md.
7. Task small, bạn tự làm từ đầu tới cuối, không có TASK.md: cất test mới bằng `python3 ~/.claude/skills/work/stash_tests.py stash --out <thư mục task>/<slug>/tests <repo>`, rồi chép bảng trong `report.md` vào câu trả lời. Có TASK.md thì để `/work` lo.
