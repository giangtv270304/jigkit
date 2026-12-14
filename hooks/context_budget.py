#!/usr/bin/env python3
"""UserPromptSubmit hook: warn when the session's context gets long, because every turn re-reads all of it.

Measured over a week of sessions, the main session spent most of the tokens, almost all as cache reads of a long
context. Reads the last assistant usage in the transcript; at DEVKIT_CONTEXT_WARN tokens (default 150000) and at each
further 50000, it tells the user and Claude once. Anything it cannot read, it ignores."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tasklib import read_input, tail  # noqa: E402

STEP = 50_000


def context_tokens(transcript):
    last = None
    for line in tail(transcript).splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        usage = (d.get("message") or {}).get("usage") or {}
        part = (usage.get("iterations") or [usage])[-1]
        size = sum(part.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if size:
            last = size
    return last


def main():
    data = read_input()
    transcript, session = data.get("transcript_path"), data.get("session_id") or "x"
    if not transcript:
        return
    size = context_tokens(transcript)
    limit = int(os.environ.get("DEVKIT_CONTEXT_WARN") or 150_000)
    state = os.path.join(tempfile.gettempdir(), f"devkit-context-{session}")
    if not size or size < limit:
        if size and os.path.exists(state):
            os.remove(state)
        return
    level = (size - limit) // STEP
    try:
        warned = int(open(state).read())
    except (OSError, ValueError):
        warned = -1
    if level <= warned:
        return
    with open(state, "w") as f:
        f.write(str(level))
    k = size // 1000
    print(json.dumps({
        "systemMessage": f"Ngữ cảnh đã khoảng {k}k token: mỗi lượt gửi lại toàn bộ. Xong việc đang làm thì /clear hoặc mở session mới.",
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                f"Ngữ cảnh session này khoảng {k}k token, mỗi lượt đọc lại toàn bộ nên tốn nhất. Làm xong yêu cầu "
                "hiện tại, không cắt ngang. Nếu đang ở /work: cập nhật TASK.md (Tóm tắt, Quyết định và bằng chứng) "
                "để session sau đọc tiếp được, rồi đề nghị người dùng /clear và chạy lại /work <slug>. Không thì "
                "đề nghị session mới cho việc tiếp theo. Nói một dòng, không lặp lại ở lượt sau."),
        },
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"context_budget: {e!r}", file=sys.stderr)
