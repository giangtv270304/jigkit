#!/usr/bin/env python3
"""Stop / SubagentStop hook: a code role (DEVKIT_ROLE worker|developer, or subagent developer|tester) may not stop
while its diff from the base commit has comments rules/comments.md does not allow, or while build, vet or tests of
the packages it changed are failing. The base is DEVKIT_BASE (set by herdr-dispatch), else the merge-base with the
default branch, so committed work is checked too, and edits made through Bash or python are caught like Edit.
In a go-service layout (internal/repo or internal/service) added lines are checked for env reads outside
internal/config, SQL or pgxpool outside internal/repo, and errors.New in a return.
Go: go build/vet/test per changed package, and golangci-lint --new-from-rev=<base> when the module has a config. Node: package.json scripts type-check/test when .ts files changed.
A tester only gets build/vet/type-check: its new tests are meant to fail before the code exists. A report that starts
with NEEDS_REPLAN or BLOCKED is let through, because the step stops on purpose. A comment line copied verbatim into
the final report is let through: the agent kept it on purpose and the lead sees it. After MAX_BLOCKS blocks in a row it
allows with a warning, so a broken toolchain cannot loop forever. Anything it cannot decide, it allows.
Env: DEVKIT_VERIFY=0 disables; DEVKIT_VERIFY_TIMEOUT seconds (default 240) after which it allows with a warning."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commentlib  # noqa: E402
import tasklib  # noqa: E402

ROLES = {"worker", "developer"}
AGENTS = {"developer", "tester"}
TAIL = 20
STOP_ON_PURPOSE = ("NEEDS_REPLAN", "BLOCKED")
MAX_BLOCKS = 3
DEFAULT_BRANCHES = ("origin/HEAD", "origin/main", "origin/master", "main", "master")


class Timeout(Exception):
    pass


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, "-c", "core.quotepath=off", *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def base_commit(top):
    env = os.environ.get("DEVKIT_BASE", "").strip()
    if env and git(top, "rev-parse", "--verify", "--quiet", env + "^{commit}").strip():
        return env
    for ref in DEFAULT_BRANCHES:
        mb = git(top, "merge-base", "HEAD", ref).strip()
        if mb:
            return mb
    return "HEAD"


def changed_files(cwd):
    top = git(cwd, "rev-parse", "--show-toplevel").strip()
    if not top:
        return None, None, []
    base = base_commit(top)
    names = set(git(top, "diff", "--name-only", base).split("\n"))
    names |= set(git(top, "ls-files", "--others", "--exclude-standard").split("\n"))
    return top, base, sorted(n for n in names if n and os.path.exists(os.path.join(top, n)))


def added_lines(top, base, files):
    """{file: set of 0-based line numbers added since base}; None means the whole file is new."""
    out = {f: None for f in git(top, "ls-files", "--others", "--exclude-standard", "--", *files).split("\n") if f}
    cur = None
    for line in git(top, "diff", "-U0", "--no-color", "--no-ext-diff", base, "--", *files).split("\n"):
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
            if cur:
                out.setdefault(cur, set())
        elif line.startswith("@@") and cur:
            m = line.split("+", 1)[1].split(" ", 1)[0].split(",")
            start, count = int(m[0]), int(m[1]) if len(m) > 1 else 1
            out[cur].update(range(start - 1, start - 1 + count))
    return out


def comment_findings(top, base, files, report):
    files = [f for f in files if commentlib.checked(f)]
    if not files:
        return []
    kept = {ln.strip() for ln in report.split("\n")}
    found = []
    for f, added in sorted(added_lines(top, base, files).items()):
        if f not in files:
            continue
        try:
            with open(os.path.join(top, f), encoding="utf-8", errors="replace") as fh:
                lines = fh.read().split("\n")
        except OSError:
            continue
        docs_go, docs_js = commentlib.docs_flags(os.path.join(top, f), top)
        is_new = (lambda k: True) if added is None else (lambda k, a=added: k in a)
        for k, text in commentlib.flag(lines, is_new, f, docs_go, docs_js):
            if text not in kept and not any(text in ln for ln in kept):
                found.append(f"{f}:{k + 1}: {text}")
    return found


GO_RULES = (
    (re.compile(r"\bos\.(Getenv|LookupEnv)\("), lambda f: "/internal/config/" not in "/" + f,
     "env chỉ đọc trong internal/config (struct Config), go-service mục 7"),
    (re.compile(r"\bpgxpool\.|\bpgx\.Connect\(|\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\s+\w"),
     lambda f: not re.search(r"(^|/)internal/(repo|testutil)/|(^|/)db/", f),
     "SQL và pool Postgres chỉ ở internal/repo, go-service mục 2 và 6"),
    (re.compile(r"\breturn\b.*\berrors\.New\("), lambda f: True,
     "lỗi so sánh được khai báo sẵn `var Err... = errors.New(...)`, không errors.New trong return, go-service mục 4"),
)


def go_service_repo(top, f):
    root = module_root(top, os.path.dirname(f))
    return os.path.isdir(os.path.join(top, root, "internal", "repo")) or \
        os.path.isdir(os.path.join(top, root, "internal", "service"))


def convention_findings(top, base, files, report):
    files = [f for f in files if f.endswith(".go") and not f.endswith("_test.go") and commentlib.checked(f)
             and go_service_repo(top, f)]
    if not files:
        return []
    kept = report
    found = []
    for f, added in sorted(added_lines(top, base, files).items()):
        if f not in files:
            continue
        try:
            with open(os.path.join(top, f), encoding="utf-8", errors="replace") as fh:
                lines = fh.read().split("\n")
        except OSError:
            continue
        for k, line in enumerate(lines):
            text = line.strip()
            if (added is not None and k not in added) or text.startswith("//") or text in kept:
                continue
            for pat, applies, why in GO_RULES:
                if applies(f) and pat.search(text):
                    found.append(f"{f}:{k + 1}: {text[:100]}  ({why})")
                    break
    return found


def state_path(data):
    sid = "".join(c for c in str(data.get("session_id") or "none") if c.isalnum() or c in "-_")
    agent = "".join(c for c in str(data.get("agent_id") or "") if c.isalnum() or c in "-_")
    return os.path.join(tempfile.gettempdir(), f"devkit-verify-{sid}{'-' + agent if agent else ''}")


def blocks_so_far(data):
    path = state_path(data)
    if not data.get("stop_hook_active"):
        try:
            os.remove(path)
        except OSError:
            pass
        return 0
    try:
        with open(path) as fh:
            return int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def block(data, count, reason):
    try:
        with open(state_path(data), "w") as fh:
            fh.write(str(count + 1))
    except OSError:
        pass
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


def run_limited(cmd, cwd, deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise Timeout
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             start_new_session=True)
    except OSError:
        return 0, ""
    try:
        out, _ = p.communicate(timeout=left)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        raise Timeout
    return p.returncode, out


def module_root(top, d):
    while True:
        if os.path.exists(os.path.join(top, d, "go.mod")):
            return d
        if not d:
            return ""
        d = os.path.dirname(d)


def last_text(data):
    text = data.get("last_assistant_message")
    if isinstance(text, str):
        return text
    path = tasklib.subagent_transcript(data) if data.get("agent_id") or data.get("agent_transcript_path") else None
    for line in reversed(tasklib.tail(path or data.get("transcript_path") or "", 200_000).splitlines()):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        msg = entry.get("message") or {}
        if entry.get("type") != "assistant" or not isinstance(msg, dict):
            continue
        parts = msg.get("content")
        if isinstance(parts, str):
            return parts
        texts = [c.get("text", "") for c in parts or [] if isinstance(c, dict) and c.get("type") == "text"]
        if texts:
            return "\n".join(texts)
    return ""


def stops_on_purpose(text):
    first = text.lstrip().lstrip("`*#> ").upper()
    return first.startswith(STOP_ON_PURPOSE)


def go_checks(top, files, with_tests=True):
    modules = {}
    for f in files:
        if f.endswith(".go"):
            d = os.path.dirname(f)
            root = module_root(top, d)
            modules.setdefault(root, set()).add(os.path.relpath(d, root or "."))
    checks = []
    for root in sorted(modules):
        pkgs = ["./" + d if d != "." else "." for d in sorted(modules[root])]
        where = f" (in {root})" if root else ""
        for sub in ("build", "vet", "test") if with_tests else ("build", "vet"):
            checks.append((f"go {sub} {' '.join(pkgs)}{where}", ["go", sub, *pkgs], os.path.join(top, root)))
    return checks


def lint_checks(top, files, base):
    """golangci-lint on changed packages, only issues new since base, when the module has a config and the binary."""
    if not shutil.which("golangci-lint"):
        return []
    modules = {}
    for f in files:
        if f.endswith(".go"):
            d = os.path.dirname(f)
            root = module_root(top, d)
            modules.setdefault(root, set()).add(os.path.relpath(d, root or "."))
    checks = []
    for root in sorted(modules):
        cwd = os.path.join(top, root)
        if not any(os.path.exists(os.path.join(cwd, c)) for c in commentlib.GOLANGCI):
            continue
        pkgs = ["./" + d if d != "." else "." for d in sorted(modules[root])]
        where = f" (in {root})" if root else ""
        checks.append((f"golangci-lint run --new-from-rev={base[:12]} {' '.join(pkgs)}{where}",
                       ["golangci-lint", "run", f"--new-from-rev={base}", *pkgs], cwd))
    return checks


def node_checks(top, files, with_tests=True):
    roots = set()
    for f in files:
        if not f.endswith((".ts", ".tsx")):
            continue
        d = os.path.dirname(f)
        while True:
            if os.path.exists(os.path.join(top, d, "package.json")):
                roots.add(d)
                break
            if not d:
                break
            d = os.path.dirname(d)
    checks = []
    for d in sorted(roots):
        root = os.path.join(top, d)
        try:
            with open(os.path.join(root, "package.json")) as fh:
                scripts = (json.load(fh).get("scripts") or {})
        except (OSError, ValueError):
            continue
        pm = "pnpm" if os.path.exists(os.path.join(root, "pnpm-lock.yaml")) else \
            "yarn" if os.path.exists(os.path.join(root, "yarn.lock")) else "npm"
        for name in ("type-check", "test") if with_tests else ("type-check",):
            if name in scripts:
                checks.append((f"{pm} run {name} (in {d or '.'})", [pm, "run", name], root))
    return checks


def main():
    data = json.load(sys.stdin)
    if os.environ.get("DEVKIT_VERIFY") == "0":
        return
    if os.environ.get("DEVKIT_ROLE") not in ROLES and data.get("agent_type") not in AGENTS:
        return
    count = blocks_so_far(data)
    if count >= MAX_BLOCKS:
        print(f"verify_before_stop: đã chặn {count} lần liên tiếp, cho dừng. Báo người dùng phần còn đỏ.",
              file=sys.stderr)
        return
    report = last_text(data)
    if stops_on_purpose(report):
        return
    top, base, files = changed_files(data.get("cwd") or os.getcwd())
    if not files:
        return
    comments = comment_findings(top, base, files, report)
    if comments:
        shown = "\n".join(comments[:20]) + (f"\n... và {len(comments) - 20} dòng nữa" if len(comments) > 20 else "")
        block(data, count, f"Diff từ {base[:12]} còn {len(comments)} dòng comment mới mà {commentlib.RULE} không cho "
                           f"(ghi bằng Edit, Bash hay python đều tính):\n{shown}\nXoá chúng; lý do đưa vào commit, PR "
                           f"hoặc TASK.md. Dòng nào thật sự qua phép thử của rule thì chép nguyên dòng vào báo cáo "
                           f"cuối kèm lý do, hook sẽ cho qua.")
        return
    conventions = convention_findings(top, base, files, report)
    if conventions:
        block(data, count, f"Diff từ {base[:12]} lệch quy ước skill go-service ở {len(conventions)} dòng:\n"
                           + "\n".join(conventions[:20]) + "\nSửa theo skill go-service. Dòng nào cố ý làm khác thì "
                           "chép nguyên dòng vào báo cáo cuối kèm lý do, hook sẽ cho qua.")
        return
    with_tests = data.get("agent_type") != "tester"
    checks = go_checks(top, files, with_tests) + lint_checks(top, files, base) + \
        node_checks(top, files, with_tests)
    if not checks:
        return
    limit = float(os.environ.get("DEVKIT_VERIFY_TIMEOUT") or 240)
    deadline = time.monotonic() + limit
    for label, cmd, cwd in checks:
        try:
            code, out = run_limited(cmd, cwd, deadline)
        except Timeout:
            print(f"verify_before_stop: quá {limit:g}s, bỏ qua kiểm tra (lệnh dở: {label})", file=sys.stderr)
            return
        if code != 0:
            tail = "\n".join(out.rstrip().split("\n")[-TAIL:])
            block(data, count, f"`{label}` fail (exit {code}). Sửa rồi mới báo xong. {TAIL} dòng cuối:\n{tail}")
            return


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"verify_before_stop: {e!r}", file=sys.stderr)
