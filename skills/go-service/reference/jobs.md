# Việc chạy nền và việc theo lịch (go-service)

## Hàng đợi

Dùng `gframework/taskqueue`. Mẫu: `internal/job/send_receipt.go` và `newReceiptQueue` trong `main.go`.

Những điều `taskqueue` **không** làm giúp (đọc source v1.10.3):

- **Không chạy lại job bị lỗi.** `Execute` trả lỗi khi service đang chạy thì task bị xóa khỏi hàng đợi. Việc không được phép mất (tiền, trạng thái đơn) thì ghi trạng thái vào database và có việc theo lịch quét lại. Không chỉ dựa vào hàng đợi.
- **Không tự lấy lại task dở dang** khi service sập hoặc tắt giữa chừng. Phải có người gọi `RecoverStale`. Mẫu: `internal/scheduler/recover_receipts.go`.
- **Không chặn chạy hai lần.** Task dở dang sẽ chạy lại, dù lần trước có thể đã gửi xong. Job phải chịu được việc đó: gửi kèm một id cố định cho bên nhận, hoặc kiểm tra trạng thái trong database trước.
- **Không giữ hai payload cho cùng một `Task.ID`.** Payload sau ghi đè payload trước. `Task.ID` phải là duy nhất cho mỗi việc, ví dụ id của đơn.

`RecoverStale` có hai bẫy, cả hai làm job đang bình thường bị chạy thêm lần nữa:

- **Tuổi của task tính từ lúc lấy khỏi hàng đợi, gồm cả lúc chờ worker rảnh.** Vì vậy `staleAfter` phải lớn hơn `(buffer / số worker + 2) x thời gian chạy tối đa`. Mặc định là buffer 100, 10 worker, 30 giây, tức là hơn 6 phút. Mẫu đặt `WithBufferSize(1)` để 2 phút là đủ.
- **Hai bản service cùng gọi thì một task bị đẩy vào hai lần.** Phải bọc bằng khóa `gframework/distlock`.

Cách viết job:

- Payload chỉ có id và `request_id`. Job tự đọc dữ liệu mới nhất từ database. Không đặt dữ liệu cá nhân hay secret vào payload.
- Job trả `error` thường và gọi cùng package nghiệp vụ với endpoint. Không chép lại quy tắc.
- Job tự log một dòng khi xong hoặc lỗi, có `request_id`, `task_id`, `duration_ms`. `taskqueue` cũng log một dòng "Task failed" nhưng dòng đó không có `request_id`.
- Phân biệt lỗi thật với service đang tắt (`ctx.Err()` là `context.Canceled`). Khi đang tắt thì task sẽ chạy lại, nên không được bảo người vận hành làm tay.
- Đưa việc vào hàng đợi từ handler thì dùng `context.WithoutCancel` kèm timeout, để client ngắt kết nối không làm mất việc.
- Khóa hàng đợi có tên service ở đầu (`example-service:send_receipt`), vì nhiều service có thể dùng chung một Valkey.
- Handler nhận hàng đợi qua interface `TaskQueue` trong `service.go`, để test dùng fake.

## Việc theo lịch

Mẫu: `internal/scheduler/recover_receipts.go`. Đăng ký trong `main.go` bằng `runner.WithCoreService`.

- Một việc một file. `Start` chạy một lần ngay khi khởi động, rồi lặp bằng `time.Ticker` tới khi context bị hủy.
- Bọc mỗi lượt bằng `distlock.TryWithLock`, để hai bản service không cùng làm. Cho lượt chạy một timeout không dài hơn thời hạn khóa.
- Một lượt lỗi thì log rồi chờ lượt sau. Không trả lỗi khỏi `Start`, vì trả lỗi làm cả service dừng.
- Khóa có thể hết hạn giữa chừng, nên việc đụng tới tiền vẫn phải an toàn khi chạy hai lần.

## Kết quả từ bên ngoài

Provider trả 4xx là bị từ chối. 5xx hoặc timeout là **chưa rõ kết quả**, bên kia có thể đã làm rồi. Tách hai lỗi này như `ErrRejected` và `ErrUnknownOutcome` trong `internal/provider/notifier/client.go`. Với tiền, chưa rõ kết quả thì tra lại trạng thái, không hoàn và không gửi lại bằng id mới.
