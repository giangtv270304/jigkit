#!/usr/bin/env python3
"""Lead's own check of one step a worker or developer reported done; prints the result and, with --write, records it in
TASK.md so hooks/evidence_gate.py lets the task reach review.

Usage: verify_step.py <TASK.md> <step id> <repo or worktree folder> [--base SHA] [--write] [--timeout SEC]

Checks, from the step's base commit (--base, else DEVKIT_BASE, else merge-base with the default branch):
  - the folder has changes, and every changed file is in this step of the Kế hoạch (tests and generated files are ok;
    a file of another step is shown, a file in no step fails),
  - no new comment lines rules/comments.md forbids, no go-service convention breaks (a line quoted verbatim in
    TASK.md, as a decision to keep it, is let through),
  - go build/vet/test, golangci-lint --new-from-rev, Node type-check/test of the changed packages.
Skipped tests do not fail the step, but their count goes into the record, because a suite that skips everything for lack
of a database still exits 0.
Exit 0 PASS, 1 FAIL, 2 usage error.
"""
import argparse
import datetime
import os
import re
import sys
import time
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "hooks"
sys.path.insert(0, str(HOOKS))
import commentlib  # noqa: E402
import evidencelib  # noqa: E402
import verify_before_stop as vbs  # noqa: E402

ALWAYS_OK = re.compile(r"(_test\.go|\.(test|spec)\.[cm]?[jt]sx?|/testdata/.*|/__snapshots__/.*)$")


def in_plan(f, paths):
    return any(f == p or f.endswith("/" + p) or p.endswith("/" + f) or f.startswith(p + "/") for p in paths)


def classify(files, plan, step):
    rows, bad = [], 0
    mine = plan[step]["files"]
    for f in files:
        if in_plan(f, mine):
            rows.append((f, f"bước {step}"))
        elif ALWAYS_OK.search("/" + f) or commentlib.GENERATED.search("/" + f):
            rows.append((f, "test/generated"))
        else:
            other = [k for k, v in plan.items() if k != step and in_plan(f, v["files"])]
            if other:
                rows.append((f, f"bước khác ({', '.join(other)})"))
            else:
                rows.append((f, "NGOÀI Kế hoạch"))
                bad += 1
    return rows, bad


GO_SKIP = re.compile(r"^\s*--- SKIP: (\S+)", re.M)
GO_NOISE = re.compile(r"^\s*(=== |--- (PASS|SKIP): )")
OTHER_SKIP = re.compile(r"\b(\d+) skipped\b")


def is_go_test(cmd):
    return cmd[:2] == ["go", "test"]


def skipped_tests(cmd, out):
    if is_go_test(cmd):
        names = GO_SKIP.findall(out)
        return len(names), names
    return max((int(n) for n in OTHER_SKIP.findall(out)), default=0), []


def append_record(task, line):
    text = task.read_text(encoding="utf-8")
    lines = text.split("\n")
    start = next((i for i, ln in enumerate(lines)
                  if ln.startswith("## ") and ln[3:].strip().lower() == evidencelib.EVIDENCE), None)
    if start is None:
        lines += ["", "## Quyết định và bằng chứng", line]
    else:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        lines.insert(end, line)
    task.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("step")
    ap.add_argument("folder")
    ap.add_argument("--base")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--timeout", type=float, default=600)
    a = ap.parse_args()

    task = Path(a.task).expanduser().resolve()
    if not task.is_file():
        sys.exit(f"no TASK.md at {task}")
    plan = evidencelib.steps(task.read_text(encoding="utf-8"))
    if a.step not in plan:
        print(f"bước {a.step} không có trong Kế hoạch (có: {', '.join(plan) or 'không'})", file=sys.stderr)
        return 2
    top = vbs.git(os.path.expanduser(a.folder), "rev-parse", "--show-toplevel").strip()
    if not top:
        print(f"{a.folder} không phải git repo", file=sys.stderr)
        return 2
    if a.base:
        os.environ["DEVKIT_BASE"] = a.base
    base = vbs.base_commit(top)
    base = vbs.git(top, "rev-parse", base).strip() or base
    _, _, files = vbs.changed_files(top)
    head = vbs.git(top, "rev-parse", "--short", "HEAD").strip()

    print(f"TASK:   {task}\nbước:   {a.step}\nfolder: {top} @ {head}\nbase:   {base[:12]}\n")
    problems = []
    if not files:
        problems.append("không có thay đổi nào từ base")
    rows, outside = classify(files, plan, a.step)
    width = max([len(f) for f, _ in rows] + [4])
    for f, where in rows:
        print(f"  {f:<{width}}  {where}")
    if outside:
        problems.append(f"{outside} file ngoài Kế hoạch")

    kept = task.read_text(encoding="utf-8")
    for label, found in (("comment mới", vbs.comment_findings(top, base, files, kept)),
                         ("lệch go-service", vbs.convention_findings(top, base, files, kept))):
        if found:
            problems.append(f"{len(found)} dòng {label}")
            print(f"\n{label}:\n  " + "\n  ".join(found[:20]))

    ran, skipped = [], 0
    deadline = time.monotonic() + a.timeout
    checks = vbs.go_checks(top, files) + vbs.lint_checks(top, files, base) + vbs.node_checks(top, files)
    for label, cmd, cwd in checks:
        try:
            run = ["go", "test", "-v", *cmd[2:]] if is_go_test(cmd) else cmd
            code, out = vbs.run_limited(run, cwd, deadline)
        except vbs.Timeout:
            problems.append(f"quá {a.timeout:g}s ở `{label}`")
            break
        count, names = skipped_tests(cmd, out)
        skipped += count
        ran.append(f"`{label}` exit {code}")
        if count:
            print(f"\n{label}: {count} test bị bỏ qua, không tính là qua: {', '.join(names[:10])}")
        if code != 0:
            problems.append(f"`{label}` exit {code}")
            shown = [ln for ln in out.rstrip().split("\n") if not (is_go_test(cmd) and GO_NOISE.match(ln))]
            print(f"\n{label} (exit {code}):\n" + "\n".join(shown[-vbs.TAIL:]))

    status = "FAIL" if problems else "PASS"
    digest = evidencelib.diff_hash(top, base)
    detail = "; ".join(problems) if problems else (", ".join(ran) or "không có lệnh kiểm tra cho file đã đổi")
    if skipped:
        detail += f"; {skipped} test BỊ BỎ QUA"
    line = (f"- {datetime.date.today().isoformat()} {evidencelib.TAG} bước {a.step} {status}: {detail}; "
            f"{len(files)} file, folder:{top} head:{head} base:{base[:12]} diff:{digest}")
    print(f"\n{line}")
    if a.write:
        append_record(task, line)
        print(f"đã ghi vào {task}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
