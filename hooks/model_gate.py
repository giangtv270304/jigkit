#!/usr/bin/env python3
"""PreToolUse hook (Agent|Task): stop the lead from saving tokens on the wrong agent.

A call may pass `model` to run a subagent on a cheaper model. Allowed only where a weaker reader costs little:
- architect, reviewer, security-reviewer, data-reviewer, ops-reviewer, improver: never below opus, so an
  independent strong reader still checks the lead's own trunk/leaf labels.
- developer: sonnet only when the task's TASK.md classifies its files (at least one `lá:` line), has no `thân:`
  line naming a file, and its Loại has no high-risk, cross-repo, data or ops anywhere on the line. Never haiku.
- tester: never haiku.
Anything it cannot read (no model, unknown agent) it allows; a downgrade it cannot prove safe it denies."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tasklib import TASK_REF, find_task, resolve  # noqa: E402

STRONG = ("opus", "fable")
PINNED = {"architect", "reviewer", "security-reviewer", "data-reviewer", "ops-reviewer", "improver"}
LEAF_ONLY = {"developer"}
NO_HAIKU = {"tester"}
RISKY_KIND = re.compile(r"\b(high-risk|cross-repo|data|ops)\b")
TRUNK_LINE = re.compile(r"^\s*[-*]\s*thân\s*:\s*(.*)$", re.I)
LEAF_LINE = re.compile(r"^\s*[-*]\s*lá\s*:\s*\S", re.I)
NONE = re.compile(r"^(không|none|-)?\s*(\(.*\))?\s*$", re.I)
PLAN_HEADINGS = ("kế hoạch", "plan")


def task_for(data):
    prompt = (data.get("tool_input") or {}).get("prompt") or ""
    cwd = data.get("cwd") or "."
    for ref in TASK_REF.findall(prompt):
        task = resolve(ref, cwd)
        if task:
            return task
    return find_task(data)


def leaf_only(task):
    """Return None when the task is leaf-only, else the reason it is not."""
    inside, leaves, kind_seen = False, 0, False
    for line in task.read_text(encoding="utf-8").splitlines():
        if line.startswith("Loại:"):
            kind_seen = True
            hit = RISKY_KIND.search(line.split(":", 1)[1])
            if hit:
                return f"Loại có {hit.group(1)}"
        if line.startswith("## "):
            inside = line[3:].strip().lower().startswith(PLAN_HEADINGS)
        elif inside:
            m = TRUNK_LINE.match(line)
            if m and "path/to/" not in m.group(1) and not NONE.match(m.group(1).strip()):
                return f"Kế hoạch có file thân ({m.group(1).strip()[:80]})"
            if LEAF_LINE.match(line) and "path/to/" not in line:
                leaves += 1
    if not kind_seen:
        return "TASK.md chưa có dòng Loại"
    if not leaves:
        return "Kế hoạch chưa xếp file nào là lá"
    return None


def verdict(data):
    inp = data.get("tool_input") or {}
    kind, model = inp.get("subagent_type"), str(inp.get("model") or "").lower()
    if not isinstance(kind, str) or not model or model.startswith(STRONG):
        return None
    if kind in PINNED:
        return (f"{kind} luôn chạy opus: nó là người kiểm độc lập (kế hoạch, diff, migration, bảo mật, hạ tầng, rule), "
                "lỗi lọt qua tốn hơn số token tiết kiệm. Gọi lại không truyền model.")
    if kind in NO_HAIKU and model.startswith("haiku"):
        return f"{kind} không chạy haiku: viết test cần model đủ mạnh. Bỏ model hoặc dùng sonnet."
    if kind in LEAF_ONLY:
        if model.startswith("haiku"):
            return f"{kind} không chạy haiku. Bỏ model, hoặc dùng sonnet khi task chỉ có file lá."
        task = task_for(data)
        if not task:
            return (f"{kind} chạy {model} chỉ khi task chỉ có file lá, mà không tìm được TASK.md trong câu giao việc. "
                    "Đưa đường dẫn TASK.md vào câu giao việc, hoặc bỏ model.")
        why = leaf_only(task)
        if why:
            return f"{kind} không chạy {model} cho task này: {why}. Thân và high-risk cần opus; gọi lại không truyền model."
    return None


def main():
    reason = verdict(json.load(sys.stdin))
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"model_gate: {e!r}", file=sys.stderr)
