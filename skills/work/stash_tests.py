#!/usr/bin/env python3
"""Move the tests a task added out of an API service repo, so the user's diff holds only code, or bring them back.

Usage: stash_tests.py stash <TASK.md> <repo or worktree folder> [--base SHA] [--allow-skipped]
       stash_tests.py stash --out DIR <repo or worktree folder> [--base SHA]     (a small task without TASK.md)
       stash_tests.py restore <TASK.md | --out DIR> <repo or worktree folder>

Only Go modules with internal/service are touched: an SDK or library keeps its tests. Only files new since the base move
(_test.go, testdata/, internal/testutil/); a test file that was already there stays, edited or not.
stash refuses when the last verify_step PASS is stale, a test fails, or a test it would move was skipped. It writes
tests/<repo>/report.md from the real `go test` output, checks the rest still compiles, and records the new diff hash so
hooks/evidence_gate.py still blocks any later code edit. Files get a .txt suffix so no Go module picks them up.
Exit 0 done or nothing to do, 1 refused, 2 usage error.
"""
import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))
import evidencelib  # noqa: E402
import verify_before_stop as vbs  # noqa: E402
from verify_step import append_record  # noqa: E402

TEST_FILE = re.compile(r"(_test\.go$|(^|/)testdata/|(^|/)internal/testutil/)")
TEST_FUNC = re.compile(r"^func (Test\w+)\(", re.M)
SUFFIX = ".txt"
TIMEOUT = 900


class Refused(Exception):
    pass


def git(top, *args):
    return evidencelib.git(str(top), *args)


def lines(text):
    return [ln for ln in text.split("\n") if ln]


def repo_name(top):
    common = Path(git(top, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    return common.parent.name if common.name == ".git" else common.name


def new_tests(top, base):
    added = set(lines(git(top, "diff", "-M", "--name-only", "--diff-filter=A", base)))
    added |= set(lines(git(top, "ls-files", "--others", "--exclude-standard")))
    gone = [f for f in lines(git(top, "diff", "-M", "--name-only", "--diff-filter=D", base)) if f.endswith("_test.go")]
    if gone:
        print(f"CẢNH BÁO: test có từ trước đã bị xoá: {', '.join(gone)}")
    moved = {Path(f).name for f in gone}
    out = {}
    for f in sorted(added):
        if not TEST_FILE.search(f) or Path(f).name in moved or not (top / f).is_file():
            continue
        module = vbs.module_root(str(top), str(Path(f).parent))
        if (top / module / "go.mod").is_file() and (top / module / "internal" / "service").is_dir():
            out.setdefault(module, []).append(f)
    return out


def go(cwd, *args):
    try:
        r = subprocess.run(["go", *args], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Refused(f"`go {' '.join(args)}` quá {TIMEOUT}s")
    return r.returncode, r.stdout, r.stderr


def run_tests(top, module, files):
    """[(test, file, pass|fail|skip|none)] for the tests declared in files, from go test itself."""
    cwd = top / module
    owner, pkgs = {}, set()
    for f in files:
        if f.endswith("_test.go"):
            pkg = str((top / f).parent.relative_to(cwd))
            pkgs.add("." if pkg == "." else f"./{pkg}")
            for name in TEST_FUNC.findall((top / f).read_text(encoding="utf-8", errors="replace")):
                if name != "TestMain":
                    owner[(pkg, name)] = f
    if not pkgs:
        return []
    _, listed, _ = go(cwd, "list", "-f", "{{.ImportPath}} {{.Dir}}", *sorted(pkgs))
    dirs = {}
    for ln in lines(listed):
        path, folder = ln.split(" ", 1)
        dirs[path] = str(Path(folder).resolve().relative_to(cwd.resolve()))
    code, out, err = go(cwd, "test", "-p", "1", "-count=1", "-json", *sorted(pkgs))
    result, tail = {}, []
    for ln in lines(out):
        try:
            e = json.loads(ln)
        except ValueError:
            tail.append(ln)
            continue
        if e.get("Action") == "output":
            tail.append(e.get("Output", "").rstrip())
        elif e.get("Test") and e.get("Action") in ("pass", "fail", "skip"):
            result[(dirs.get(e.get("Package")), e["Test"])] = e["Action"]
    if code != 0:
        shown = [ln for ln in tail + lines(err) if not re.match(r"\s*(=== |--- (PASS|SKIP))", ln)]
        raise Refused("go test fail, không cất test:\n" + "\n".join(shown[-25:]))
    return [(name, f, result.get((pkg, name), "none")) for (pkg, name), f in owner.items()]


def fresh_records(text, top):
    """[(step, base)] whose last PASS still matches the diff of this folder."""
    out = []
    for step, (status, folder, base, digest) in evidencelib.records(text).items():
        if status == "PASS" and folder and base and Path(folder).resolve() == top and \
                evidencelib.diff_hash(str(top), base) == digest:
            out.append((step, base))
    return out


def report(rows, base, head):
    labels = {"pass": "qua", "skip": "BỊ BỎ QUA", "none": "KHÔNG CHẠY"}
    body = "\n".join(f"| `{n}` | {labels.get(r, r)} | `{f}` |" for n, f, r in rows)
    return (f"# Test của task\n\n{datetime.date.today().isoformat()}, `go test`, diff `{base[:12]}`...`{head}` và thay đổi "
            f"chưa commit. {len(rows)} test.\n\n| Test | Kết quả | File |\n|---|---|---|\n{body}\n")


def stashed(dest):
    return sorted(p for p in dest.rglob("*" + SUFFIX) if p.is_file()) if dest.is_dir() else []


def move(pairs):
    for src, dst in pairs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))


def stash(task, out, top, base, allow_skipped):
    text = task.read_text(encoding="utf-8") if task else ""
    fresh = fresh_records(text, top) if task else []
    if task and not fresh:
        raise Refused("chưa có dòng PASS của verify_step khớp với diff hiện tại; chạy verify_step.py trước")
    if not base:
        def age(b):
            return int(git(top, "rev-list", "--count", f"{b}..HEAD").strip() or 0)

        base = max((b for _, b in fresh), key=age) if fresh else vbs.base_commit(str(top))
    dest = out / repo_name(top)
    found = new_tests(top, base)
    if not found:
        print("không có file test mới trong service có API; SDK và thư viện giữ test tại chỗ")
        return
    if stashed(dest):
        raise Refused(f"{dest} đang giữ test của lần cất trước; restore, chạy lại verify_step.py rồi cất lại")
    rows, compiled = [], {}
    for module, files in found.items():
        rows += run_tests(top, module, files)
        compiled[module] = go(top / module, "vet", "./...")[0] == 0
    unrun = [n for n, _, r in rows if r != "pass"]
    if unrun and not allow_skipped:
        raise Refused(f"{len(unrun)} test chưa chạy thật: {', '.join(unrun[:10])}. Bật database và biến môi trường như CI, "
                      "hoặc thêm --allow-skipped nếu test cố ý bỏ qua")
    head = git(top, "rev-parse", "--short", "HEAD").strip()
    files = [f for fs in found.values() for f in fs]
    pairs = [(top / f, dest / (f + SUFFIX)) for f in files]
    move(pairs)
    for module, ok in compiled.items():
        code, _, err = go(top / module, "vet", "./...")
        if ok and code != 0:
            move([(b, a) for a, b in pairs])
            raise Refused("code còn lại không build được khi thiếu các file này, đã trả lại chỗ cũ:\n" + err[-1500:])
    in_head = set(lines(git(top, "ls-tree", "-r", "--name-only", "HEAD", "--", *files)))
    staged = [f for f in files if f not in in_head]
    if staged:
        git(top, "rm", "--cached", "--quiet", "--ignore-unmatch", "--", *staged)
    (dest / "report.md").write_text(report(rows, base, head), encoding="utf-8")
    for step, step_base in fresh:
        append_record(task, f"- {datetime.date.today().isoformat()} {evidencelib.TAG} bước {step} PASS: đã cất "
                            f"{len(files)} file test vào {out.name}/, code không đổi từ lần kiểm trước; folder:{top} "
                            f"head:{head} base:{step_base} diff:{evidencelib.diff_hash(str(top), step_base)}")
    print("\n".join(f"  {f}" for f in files))
    print(f"đã cất {len(files)} file, {len(rows)} test, vào {dest}\nbáo cáo: {dest / 'report.md'}")
    if in_head:
        print(f"{len(in_head)} file đã có trong commit của branch: commit phần xoá để PR không còn chúng")


def restore(out, top):
    dest = out / repo_name(top)
    files = stashed(dest)
    if not files:
        raise Refused(f"không có test đã cất ở {dest}")
    pairs = [(p, top / str(p.relative_to(dest))[:-len(SUFFIX)]) for p in files]
    clash = [str(b) for _, b in pairs if b.exists()]
    if clash:
        raise Refused(f"file đã tồn tại, không ghi đè: {', '.join(clash)}")
    move(pairs)
    print(f"đã trả {len(pairs)} file test về {top}; chạy lại verify_step.py trước khi cất lần nữa")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("stash", "restore"))
    ap.add_argument("paths", nargs="+", metavar="TASK.md folder")
    ap.add_argument("--out")
    ap.add_argument("--base")
    ap.add_argument("--allow-skipped", action="store_true")
    a = ap.parse_args()
    if len(a.paths) != (1 if a.out else 2):
        ap.error("cần <TASK.md> <folder>, hoặc --out DIR <folder>")
    task = None if a.out else Path(a.paths[0]).expanduser().resolve()
    if task and not task.is_file():
        ap.error(f"không có {task}")
    root = git(Path(a.paths[-1]).expanduser(), "rev-parse", "--show-toplevel").strip()
    if not root:
        ap.error(f"{a.paths[-1]} không phải git repo")
    top = Path(root).resolve()
    out = Path(a.out).expanduser().resolve() if a.out else task.parent / "tests"
    try:
        if a.action == "stash":
            stash(task, out, top, a.base, a.allow_skipped)
        else:
            restore(out, top)
    except Refused as e:
        print(f"TỪ CHỐI: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
