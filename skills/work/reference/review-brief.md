# Phiếu review (ĐIỂM DỪNG 2)

Người dùng đọc phiếu thay cho diff. Hai file, dùng cho mọi repo và mọi ngôn ngữ:
- `<task>/review.md`: phiếu, tối đa 20 dòng, đọc trong 2 phút.
- `<task>/review-detail.md`: chi tiết, không bắt buộc đọc.

## Phiếu
```
# <task>: MERGE ĐƯỢC | CHƯA MERGE
Diff: `<sha gốc>`...`<sha đầu>`

**Agent phải sửa** (tối đa 3, nặng nhất trước)
1. <hậu quả, một câu>

**Bạn trả lời** (tối đa 3)
1. <câu hỏi có/không> → `file:dòng`

**Đủ ý:** <n> đủ, <n> một phần, <n> thiếu. Làm thêm: <việc không ai yêu cầu, hoặc không có>
**Cách lùi:** <lệnh hoặc cờ>, <đã thử | chưa thử>
**Chưa kiểm:** <tối đa 2, kèm hậu quả>

[Chi tiết](review-detail.md)
```
Mục nào không có gì thì bỏ cả mục, trừ ba dòng Đủ ý, Cách lùi, Chưa kiểm.

## Luật
1. **Chỉ hỏi điều mà code không trả lời được**: ý muốn của người dùng, dữ liệu prod, bên thứ ba. Lỗi rõ ràng thì giao developer sửa, không hỏi. "Agent phải sửa" chỉ ghi lỗi còn lại sau vòng sửa.
2. **"Đủ"** cần code làm điều đó và một test đã chạy qua. Test bị bỏ qua (skip) không tính là qua. Thiếu một trong hai thì là "một phần". Tiêu chí thuộc bước chưa làm thì đếm riêng, không gọi là thiếu.
3. **Mọi đoạn đổi sau đây** phải có mặt trong phiếu hoặc chi tiết, kèm `file:dòng`, kể cả khi thấy ổn: tiền, quyền, dữ liệu khó lấy lại, lời gọi ra ngoài không rút lại được, hợp đồng với bên khác, hành vi cũ đổi mà không có cờ tắt, vùng rủi ro trong project.md. Lý do: AI tự xếp hạng thì hay bỏ sót, nên chọn theo loại thay đổi.
4. Quá 3 lỗi hoặc 3 câu hỏi thì ghi "còn <n>, xem chi tiết" và đề xuất tách PR. Không giấu.
5. Trước khi đưa phiếu, tự mở lại `file:dòng` của từng mục, và xem branch khác của task đã sửa chưa. Diff đổi thì viết lại phiếu.

## Chi tiết
Đọc riêng các tiêu đề cũng phải hiểu được kết luận. Số thứ tự khớp với phiếu. Bảng chỉ dùng để so trước và sau.

```
## Sửa <n>. <hậu quả, viết thành câu>
Chuyện gì xảy ra: <kể như một tình huống, tối đa 4 câu>
<đoạn code tối đa 8 dòng, chú thích ngay dòng sai>, `file:dòng`
Sửa: <một câu>

## Hỏi <n>. <câu hỏi có/không>
<bảng Trước | Sau, hoặc query chỉ đọc để người dùng tự chạy>, `file:dòng`
Đề xuất: <trả lời, một câu lý do>

## Test: <n> qua, <n> fail, <n> bỏ qua
| Tiêu chí | Test | Kiểm điều gì | Kết quả |
```
Bảng Test lấy kết quả từ `tests/<repo>/report.md` (hoặc output test khi không cất), không gõ theo trí nhớ. Người dùng đọc bảng này thay cho file test, nên cột "Kiểm điều gì" viết thành câu: đầu vào nào, phải ra gì. Tiêu chí không có test vẫn có một dòng, ghi "không có test".

Sau đó, mỗi ý một dòng: cách lùi; việc phải xong trước khi bật cho người dùng thật; tiêu chí mới đạt một phần (tách thiếu code và thiếu test); chỗ khác kế hoạch; đoạn đã kiểm thấy ổn, gom theo loại ở luật 3. Cuối file là lệnh xem diff từng file thân.
