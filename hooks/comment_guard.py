#!/usr/bin/env python3
"""PostToolUse hook for Edit|Write|MultiEdit: exit 2 when the edit adds comment lines that rules/comments.md
does not allow. The filter lives in commentlib, shared with verify_before_stop's check of the whole diff."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commentlib  # noqa: E402


def texts(data):
    tool, ti = data.get("tool_name"), data.get("tool_input") or {}
    if tool == "Edit":
        return ti.get("new_string") or "", ti.get("old_string") or ""
    if tool == "MultiEdit":
        edits = ti.get("edits") or []
        return ("\n".join(e.get("new_string") or "" for e in edits),
                "\n".join(e.get("old_string") or "" for e in edits))
    if tool == "Write":
        resp = data.get("tool_response")
        old = resp.get("originalFile") if isinstance(resp, dict) else None
        if not old and "create" not in json.dumps(resp or "").lower():
            return "", ""
        return ti.get("content") or "", old or ""
    return "", ""


def main():
    data = json.load(sys.stdin)
    path = (data.get("tool_input") or {}).get("file_path") or ""
    if not path or not commentlib.checked(path):
        return 0
    new, old = texts(data)
    if not new:
        return 0
    lines = new.split("\n")
    old_set = {ln.strip() for ln in old.split("\n")}
    docs_go, docs_js = commentlib.docs_flags(path)
    found = commentlib.flag(lines, lambda k: lines[k].strip() not in old_set, path, docs_go, docs_js)
    if not found:
        return 0
    print(f"comment-guard: new comment lines in {path}", file=sys.stderr)
    for _, text in found[:8]:
        print(f"  {text}", file=sys.stderr)
    print(commentlib.ADVICE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"comment-guard: {e!r}", file=sys.stderr)
