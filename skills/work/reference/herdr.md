# /work trong Herdr

Skill `work` trỏ tới file này khi session chạy trong Herdr, hoặc khi ngoài Herdr mà máy có `herdr-task`. Người không dùng Herdr không cần đọc.

## Trong Herdr (`HC_TERMINAL_ID` có giá trị)
Mỗi bước ghi code mở thành một pane bằng skill `herdr-dispatch` với `--template worker`, kể cả khi chỉ có một bước. Worker tự viết test trước, nên tester và developer của cùng một bước gộp vào một pane. Review cũng mở thành một pane `--template reviewer` (mục 6). Subagent (Agent tool) chỉ dùng cho architect và tìm kiếm, vì bạn cần kết quả của chúng ngay để viết Kế hoạch. Lý do: người dùng cần thấy agent đang làm và chen vào được, còn subagent chạy nền thì không, và bạn bị khóa trong lúc chờ nó. Hook `herdr_agent_gate` chặn subagent tester, developer, reviewer và security-reviewer trong Herdr.

Review (mục 6 của skill): mỗi repo một pane review, `dispatch.py <repo> review-<slug> "<TASK.md>, branch <b>, commit gốc <sha>" --template reviewer`. Mỗi agent review thêm của mục 6 (security-reviewer, data-reviewer, ops-reviewer) là một pane cùng template, tên `security-<slug>`, `data-<slug>` hoặc `ops-<slug>`, câu giao việc có `lens: <tên agent>`. Mỗi pane tự review theo luật trong `~/.claude/agents/`, không gọi subagent, rồi báo về bằng `hc send`. Bạn chờ bằng `hc wait --children any` chạy nền, nên vẫn nhận tin của người dùng trong lúc chờ.

## Ngoài Herdr mà có `herdr-task` (ĐIỂM DỪNG 1)
Session chạy ngoài Herdr (`HC_TERMINAL_ID` trống) mà `command -v herdr-task` có kết quả: câu hỏi duyệt ở điểm dừng này gộp luôn chỗ chạy code. Hai lựa chọn là "Đồng ý, chạy trong Herdr" (đề xuất) và "Đồng ý, chạy ở đây". Branch, commit và các chi tiết khác nằm trong nội dung câu hỏi, không chiếm chỗ của hai lựa chọn này. Lý do: một lời "đồng ý" không nói chỗ chạy sẽ được hiểu là bắt đầu code ngay tại chỗ, và đề nghị chuyển hỏi sau đó bị bỏ qua.

Chuyển sang Herdr: người dùng chọn "chạy trong Herdr" thì, trước khi tạo branch hay sửa code:
1. Ghi vào "Quyết định và bằng chứng" mọi quyết định đã chốt trong cuộc trò chuyện mà TASK.md chưa có (lựa chọn lúc brainstorm, có commit hay không). Lead trong Herdr chỉ đọc TASK.md, không thấy cuộc trò chuyện này.
2. Đặt Phase là `build`, rồi chạy `herdr-task <slug> --root <gốc dự án>`. Lệnh mở một space trong Herdr với lead chạy `/work <slug>`. Thư mục chưa từng chạy Claude thì lead dừng ở câu hỏi có tin thư mục không, lựa chọn mặc định là thoát: nói người dùng mở space `<slug>` trong Herdr và chọn "Yes, I trust this folder". Bạn không tự trả lời câu đó.
3. Từ đó chỉ lead ghi TASK.md. Session này dừng ghi, chỉ đọc TASK.md để trả lời người dùng. Hai nơi cùng ghi thì đè nhau.
