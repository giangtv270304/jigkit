# Sửa repo đã có sẵn code (go-service)

- Giữ cấu trúc thư mục của repo. Chỉ áp dụng 5 quy tắc ở đầu SKILL.md cho code mới. Không chuyển file cũ, không sửa code cũ cho giống skill, trừ khi người dùng yêu cầu.
- Không nâng phiên bản gframework, Go hay golangci-lint trong một task khác.

## Theo kiểu của repo

Ba quy ước theo **đa số code của repo đó**, để một repo không bị trộn hai kiểu: khóa log, cách báo "không tìm thấy", cách bọc lỗi. Ví dụ có repo dùng khóa camelCase, trả `(nil, false, nil)` và bọc lỗi ngắn (`"get card: %w"`). Xem "Go notes" trong `.claude/project.md` của dự án, hoặc đếm nhanh bằng grep (`grep -rc 'nil, false, nil' internal/repo`). Nói ra lựa chọn này khi bàn giao.

Đa số không thắng một điều cấm: code mới vẫn không để `pgx.ErrNoRows` lọt ra khỏi repo, và không trả `err.Error()` cho người gọi.

## Repo dùng `baseHandler`

Không thêm trường vào `baseHandler`. Endpoint mới có struct riêng, nhận đúng thứ nó dùng.

Ngoại lệ: endpoint cần một quy tắc đang là method của `baseHandler` (điều kiện thẻ, cách tính phí) thì nhúng `baseHandler` như các handler bên cạnh. Không chép quy tắc đó ra chỗ thứ hai, vì hai bản sẽ lệch nhau.

## Repo trả `(nil, false, nil)`

Không có lỗi để đưa vào `toHTTPError`, và đưa `nil` vào sẽ ra 500. Khai báo lỗi trong `service/errors.go`:

```go
if !found {
	return nil, toHTTPError(errCardNotFound)
}
```

## gframework dưới v1.10.0

gframework không log lỗi mà handler trả về. Handler tự log lỗi 5xx đúng một lần:

```go
func (h *CreateCardHandler) fail(err error) *echo.HTTPError {
	httpErr := toHTTPError(err)
	if httpErr.Code >= http.StatusInternalServerError {
		h.log.Error().Err(err).Msg("create card failed")
	}

	return httpErr
}
```

`Handle` khi đó viết `return nil, h.fail(err)`.

Dưới v1.7.0 chưa có `httpserver.ErrorResponse`: trong swag ghi `{object} echo.HTTPError`.
