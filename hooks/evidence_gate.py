#!/usr/bin/env python3
"""Stop hook for the lead (a main session that edited a TASK.md): block the stop while that task's Phase is review,
ship or done and a checked code step of the Kế hoạch has no PASS line from skills/work/verify_step.py, or its PASS line
no longer matches the step folder's diff. /work says the lead checks for itself instead of trusting an agent's report;
this makes it a check. Tasks of type small or spike, workers, helpers, reviewers and subagents are not gated.
After MAX_BLOCKS blocks in a row it allows with a warning. Env: DEVKIT_EVIDENCE=0 disables."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidencelib  # noqa: E402
import tasklib  # noqa: E402

GATED_PHASES = {"review", "ship", "done"}
SKIP_TYPES = ("small", "spike")
MAX_BLOCKS = 3
SCRIPT = "~/.claude/skills/work/verify_step.py"


def edited_task(data):
    task = tasklib.find_task(data)
    if not task:
        return None
    text = tasklib.tail(data.get("transcript_path") or "")
    for line in text.splitlines():
        if '"tool_use"' not in line or "TASK.md" not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        for part in (entry.get("message") or {}).get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool_use" and \
                    part.get("name") in ("Edit", "Write", "MultiEdit"):
                p = (part.get("input") or {}).get("file_path") or ""
                if p and Path(p).expanduser().resolve() == task.resolve():
                    return task
    return None


def missing(text):
    out = []
    recs = evidencelib.records(text)
    for sid, step in evidencelib.code_steps(text).items():
        if not step["done"]:
            continue
        rec = recs.get(sid)
        if not rec:
            out.append(f"bước {sid}: chưa có dòng {evidencelib.TAG}")
            continue
        status, folder, base, digest = rec
        if status != "PASS":
            out.append(f"bước {sid}: lần kiểm gần nhất là FAIL")
        elif folder and base and digest and os.path.isdir(folder):
            top = evidencelib.git(folder, "rev-parse", "--show-toplevel").strip()
            if top and evidencelib.diff_hash(top, base) != digest:
                out.append(f"bước {sid}: diff ở {folder} đã đổi sau lần kiểm")
    return out


def state_path(data):
    sid = "".join(c for c in str(data.get("session_id") or "none") if c.isalnum() or c in "-_")
    return os.path.join(tempfile.gettempdir(), f"devkit-evidence-{sid}")


def main():
    data = tasklib.read_input()
    if os.environ.get("DEVKIT_EVIDENCE") == "0" or os.environ.get("DEVKIT_ROLE"):
        return
    if data.get("agent_id") or data.get("agent_transcript_path"):
        return
    path = state_path(data)
    count = 0
    if data.get("stop_hook_active"):
        try:
            count = int(Path(path).read_text().strip() or 0)
        except (OSError, ValueError):
            count = 0
    else:
        Path(path).unlink(missing_ok=True)
    task = edited_task(data)
    if not task:
        return
    text = task.read_text(encoding="utf-8")
    phase = evidencelib.header(text, "Phase").split()[0].lower() if evidencelib.header(text, "Phase") else ""
    kind = evidencelib.header(text, "Loại").lower()
    if phase not in GATED_PHASES or any(kind.startswith(k) for k in SKIP_TYPES):
        return
    gaps = missing(text)
    if not gaps:
        return
    if count >= MAX_BLOCKS:
        print(f"evidence_gate: đã chặn {count} lần, cho dừng; còn thiếu: {'; '.join(gaps)}", file=sys.stderr)
        return
    Path(path).write_text(str(count + 1))
    print(json.dumps({"decision": "block", "reason":
                      f"{task.parent.name}/TASK.md đang ở Phase {phase} nhưng chưa có bằng chứng tự kiểm cho: "
                      f"{'; '.join(gaps)}. Với mỗi bước, chạy `python3 {SCRIPT} {task} <bước> <thư mục repo hoặc "
                      f"worktree> --base <commit gốc> --write`. FAIL thì gửi lại worker/developer kèm output và "
                      f"đặt Phase về build."}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"evidence_gate: {e!r}", file=sys.stderr)
