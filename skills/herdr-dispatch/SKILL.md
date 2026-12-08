---
name: herdr-dispatch
description: Mở agent riêng trong Herdr app, mỗi agent một pane cạnh session hiện tại hoặc một tab. Hai cách dùng - việc lẻ (kiểm tra, tra cứu) với template helper, và các bước ghi code của một task đã duyệt với template worker (nhiều repo thì mỗi repo một agent, một repo thì mỗi bước một git worktree). Dùng khi session chạy trong Herdr (có biến HC_TERMINAL_ID) và người dùng nói "mở một agent khác", "mở agent", "agent riêng", "giao việc", "dispatch", "mở tab cho từng repo", "chia worktree", hoặc khi /lead, /work giao các bước song song.
---

# herdr-dispatch: lead giao việc, agent con làm, lead ghi lại

Bạn là session điều phối. Bạn không sửa code. Bạn mở agent cho từng bước, giao việc, nhận báo cáo và là người duy nhất ghi TASK.md.

## Việc lẻ: template helper
Người dùng bảo mở một agent cho một việc không thuộc kế hoạch nào (kiểm tra database, tra log, thử một lệnh): không cần TASK.md hay kế hoạch đã duyệt.
```sh
python3 ~/.claude/skills/herdr-dispatch/dispatch.py <thư mục> <tên> "<việc, chỉ đọc hay được ghi gì>" --template helper
```
Agent helper mặc định chỉ đọc và báo về bằng `hc send`. Pane mới lấy biến môi trường của Herdr, không lấy của shell nơi bạn đang chạy: việc cần biến kết nối thì nói tên biến trong câu giao việc, không chép giá trị. Phần còn lại của skill này dành cho các bước ghi code của một task.

## Điều kiện (bước ghi code của một task)
- `echo $HC_TERMINAL_ID` ra một địa chỉ (ví dụ `t3`). Nếu trống thì session không chạy trong Herdr: báo người dùng và dừng.
- Kế hoạch đã được người dùng duyệt: TASK.md đã qua ĐIỂM DỪNG 1 của `/work`, hoặc người dùng đã duyệt TASK.md ngắn do `/lead` viết, hoặc mục "Đồng ý sẵn" trong `LEAD.md` cho phép đúng loại việc này. Chưa duyệt thì không giao việc.
- Mục Kế hoạch ghi file của từng bước trong dấu backtick. Script đặt `DEVKIT_ROLE=worker` cho agent, nên hook `plan_gate` hỏi người dùng khi agent sửa file không có trong Kế hoạch, giống developer của `/work`. Script cũng đặt `DEVKIT_BASE=<commit gốc của bước>`, nên hook `verify_before_stop` chặn agent dừng khi diff từ commit đó còn comment mới, lệch go-service, hoặc build/test/lint đỏ, kể cả phần đã commit.
- Template `~/.config/herdr-core/templates/worker.md` có sẵn. Script tự chép luật trong đó vào câu giao việc, nên bạn không chép lại.

## Chọn chế độ
Đọc `Layout:` trong `.claude/project.md` của project, hoặc nhìn mục Kế hoạch.

| Trường hợp | Chế độ | Vì sao |
|---|---|---|
| Mặc định: mỗi repo một agent, các bước trong một repo nối tiếp nhau | Làm trong bản checkout chính, không có `--worktree`. Trước khi giao, chạy `python3 ~/.claude/skills/work/start_branch.py start <repo> <branch>` (về branch mặc định, pull, tạo branch). Bước sau giao cho cùng agent bằng `hc send` | Bản checkout chính đã có `.env` và `secrets/`; người dùng không muốn chép lại cho mỗi worktree |
| Nhiều bước độc lập chạy song song trong cùng một repo | Bước đầu ở checkout chính, mỗi bước song song thêm một worktree: `--worktree <branch> --base <branch của task>` | Hai agent ghi vào cùng một thư mục sẽ ghi đè nhau. `dispatch.py` tự tạo symlink `.env`, `.env.local`, `secrets` (hoặc các dòng trong `.worktreeinclude` của repo) trỏ về checkout chính |
| `start_branch.py` thoát mã 2 (checkout chính có file đã theo dõi đang sửa dở), hoặc `hc ls` có agent của task khác đang làm trong repo đó | Dừng, không tự tạo worktree. Hỏi người dùng, kèm danh sách file mà script in ra: commit, stash hay bỏ thay đổi đó, hay chờ task kia xong. Chỉ dùng worktree khi người dùng chọn giữ nguyên | Tự tạo worktree âm thầm để lại thay đổi dở trên checkout chính, và người dùng không biết vì sao lần nào cũng phải chép env |

Kế hoạch mà hai bước song song cùng sửa một file thì đừng chia worktree: gộp thành một bước, hoặc hỏi người dùng. Worktree chỉ tránh ghi đè trong lúc làm, không tránh xung đột khi gộp.

## Các bước
1. Đọc mục Kế hoạch của TASK.md. Lập danh sách: bước, repo, bước nào phụ thuộc bước nào. Với mỗi repo, chạy `start_branch.py start <repo> <branch của task>` và xem `hc ls` để chọn chế độ ở bảng trên. Ghi `base` mà script in ra làm commit gốc trong TASK.md. Nhiều repo thì repo cung cấp đi trước, repo sử dụng đi sau (xem skill `cross-repo-change`).
2. Giao các bước không phụ thuộc bước nào trước. Không chạy quá 3 agent ghi code cùng lúc, vì người dùng phải review kịp. Với mỗi bước, chạy:
   ```sh
   python3 ~/.claude/skills/herdr-dispatch/dispatch.py <đường dẫn repo> "<tên>" "<câu giao việc>" [--worktree <branch>] [--place auto|tab|right|down]
   ```
   - Tên: ngắn, ví dụ `user-svc`, hoặc `step-2` khi dùng worktree.
   - `--worktree <branch>`: chỉ dùng theo bảng trên. Script tạo worktree cho branch đó (hoặc dùng lại worktree đã có), bắt đầu từ HEAD của repo, đổi bằng `--base <ref>`, và tạo symlink file cục bộ (`linked` trong output). Đặt tên branch theo task, ví dụ `<slug>/step-2`. Thư mục worktree lấy từ `worktrees.directory` trong `~/.config/herdr-app/settings.json`, mặc định `~/.herdr/worktrees`.
   - Không có `--worktree`, agent được đọc thư mục cha của repo (các repo khác). Có `--worktree`, agent chỉ được đọc repo chính.
   - Mặc định `--place auto`: agent 1 đến 3 mở thành cột dọc cạnh bạn (4 cột bằng nhau), agent 4 đến 6 tách đôi từng cột worker theo thứ tự mở (pane mới ở dưới), agent 7 tách cột của bạn sau cùng, từ agent thứ 8 mở tab mới. Người dùng muốn thấy bạn và agent con cùng lúc, nhưng pane quá nhỏ thì không đọc được. Pane đã thoát vẫn được tính, nên đóng pane xong việc trước khi mở thêm. Người dùng nói "mở tab" thì dùng `--place tab`.
   - Câu giao việc: một hai câu, gồm đường dẫn tuyệt đối tới TASK.md, số bước, câu "chỉ làm bước N; các bước khác do agent khác hoặc lượt sau làm", có commit hay không, và branch chưa merge của phần khác nếu bước này cần. Thiếu câu giới hạn thì agent đọc cả Kế hoạch và tưởng mình làm luôn bước sau.
   - Script in ra `terminal`. Ghi lại để gửi tin sau.
3. Worktree mới: lần đầu Claude chạy ở đó, nó hỏi có tin thư mục này không. Agent hiện "Blocked" cho tới khi người dùng duyệt. Báo người dùng bấm vào agent đó để duyệt. Bạn không tự trả lời câu hỏi này.
4. Ghi vào TASK.md: bước nào giao cho terminal nào, branch nào, lúc nào.
5. Chờ báo cáo bằng `hc wait --children any` khi nhiều agent cùng chạy. Khi chỉ chờ một agent cụ thể (ví dụ pane review vừa mở) thì dùng `hc wait <terminal>`, vì `--children any` trả về ngay khi có tin cũ của agent khác. Không dùng `sleep`. Agent báo về bằng `hc send`, tin nhắn hiện trong ô nhập của bạn.
6. Agent báo về bằng một trong bốn trạng thái của developer (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_REPLAN`, `BLOCKED`) và xử lý theo bước 4 của `/work`. `NEEDS_REPLAN` thì dừng các bước phụ thuộc, sửa Kế hoạch, và hỏi người dùng nếu đổi tiêu chí, hợp đồng hoặc file thân. Agent cần sửa file ngoài Kế hoạch: gom vào lượt hỏi người dùng theo bước 7 (kèm file, lý do, đề xuất), thêm file vào bước đó khi người dùng đồng ý, rồi gửi lại agent. Không bảo người dùng sang pane của agent để duyệt. Khi agent báo xong, đừng tin ngay tin nhắn: chạy `python3 ~/.claude/skills/work/verify_step.py <TASK.md> <bước> <thư mục của agent> --base <base mà dispatch.py in ra> --write`. Script kiểm file đã đổi nằm trong bước đó, comment, quy ước go-service, build/vet/test/lint, rồi ghi dòng `[verify_step]` vào TASK.md. Hook `evidence_gate` không cho bạn dừng ở Phase `review` khi một bước `[x]` chưa có dòng PASS khớp diff hiện tại. FAIL thì gửi lại agent kèm output. Agent cố ý giữ một comment và bạn đồng ý: chép nguyên dòng vào "Quyết định và bằng chứng" kèm lý do, script sẽ cho qua. Thêm một dòng: branch, commit, còn thiếu gì. Rồi giao các bước đang chờ bước đó.
7. Khi agent hỏi hoặc báo kẹt: trả lời bằng `hc send <terminal> "..."` nếu TASK.md, luật của người dùng hoặc "Đồng ý sẵn" đã có câu trả lời, và nói đã dựa vào đâu. Còn lại thì hỏi người dùng, gom các câu của mọi agent vào một tin nhắn, tối đa 5 câu, theo mẫu:
   ```
   1. [user-svc] Chống trùng theo tx_hash hay (tx_hash, ví)? Đề xuất: (tx_hash, ví), vì một giao dịch có thể chuyển tới hai ví.
   2. [gateway] Route mới có qua rate limit không? Đề xuất: không, giống các webhook khác.
   Gõ "ok" để theo mọi đề xuất, hoặc "2: có" để đổi từng câu.
   ```
   Mỗi câu một dòng, có tên agent, có đề xuất và lý do ngắn, vì người dùng không đọc từng pane. Người dùng trả lời thì chuyển cho đúng agent và ghi quyết định vào TASK.md. Báo cáo có `người dùng quyết: ...` thì cũng chép vào TASK.md.
8. Hết bước:
   - Nhiều repo: tóm tắt trong TASK.md branch và commit của từng repo.
   - Worktree: gộp các branch vào branch của task theo thứ tự trong kế hoạch (`git merge --no-ff <branch>` trong repo chính). Có xung đột thì dừng và hỏi người dùng. Gộp xong mới dọn: hỏi người dùng rồi `git worktree remove <thư mục>` và `git branch -d <branch>`. Không dọn worktree của branch chưa gộp.
   - Rồi đi tiếp `/work` (kiểm tra, review). Review trong Herdr là pane `--template reviewer`, không phải subagent. Push và PR theo ~/.claude/rules/preferences.md.

## Lệnh hay dùng
- `hc ls`: các agent đang chạy.
- `hc read <terminal> --lines 80`: xem màn hình của một agent.
- `hc send <terminal> "..."`: gửi việc tiếp hoặc trả lời.
- `hc interrupt <terminal>`: dừng lượt hiện tại của agent.
- `dispatch.py <repo> review-<slug> "<TASK.md>, branch <b>, commit gốc <sha>" --template reviewer`: một phiên review chỉ đọc, tự review theo `~/.claude/agents/reviewer.md`. Agent review thêm (`security-reviewer` cho high-risk, `data-reviewer`, `ops-reviewer` theo tag `data`, `ops`) mỗi cái một pane `<lens>-<slug>` cùng template, câu giao việc có `lens: <tên agent>`, để pane đó theo đúng file agent. Luật review chỉ có một nguồn là `~/.claude/agents/`.
- `git -C <repo> worktree list`: các worktree đang có.

Agent trong tab do người dùng đóng thì coi như bước đó dừng. Ghi vào TASK.md và hỏi người dùng.
