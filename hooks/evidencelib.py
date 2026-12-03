"""Shared by skills/work/verify_step.py (writes evidence) and hooks/evidence_gate.py (requires it).

A code step in the Kế hoạch section is a checklist line `- [ ] <id>. ...` whose own line or indented sub-lines
name files in backticks. Evidence is a line `- <date> [verify_step] bước <id> PASS|FAIL: ... diff:<hash>` in the
section "Quyết định và bằng chứng"; the hash covers the step folder's diff from its base, so a later edit makes it stale.
"""
import hashlib
import os
import re
import subprocess

PLAN = ("kế hoạch", "plan")
EVIDENCE = "quyết định và bằng chứng"
STEP = re.compile(r"^(\s*)- \[([ xX~])\] ([A-Za-z]?\d+[a-z]?)\.\s")
BACKTICKED = re.compile(r"`([^`\s]+)`")
RECORD = re.compile(r"\[verify_step\] bước (\S+) (PASS|FAIL)\b(.*)")
FOLDER = re.compile(r"\bfolder:(\S+)")
BASE = re.compile(r"\bbase:([0-9a-f]{7,40})")
DIFF = re.compile(r"\bdiff:([0-9a-f]{12})")
TAG = "[verify_step]"


def sections(text):
    out, name = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].strip().lower()
            out.setdefault(name, [])
        elif name is not None:
            out[name].append(line)
    return out


def header(text, key):
    m = re.search(rf"^{key}:\s*(.+)$", text, re.M)
    return m.group(1).strip() if m else ""


def clean(p):
    return re.sub(r":[\d,-]+$", "", p).strip("/")


def is_path(p):
    p = clean(p)
    return bool(p) and "=" not in p and not p.startswith(("http", "-", "$", "~")) and \
        ("/" in p or re.search(r"\.[A-Za-z]\w{0,9}$|^[A-Z]\w*file$", p) is not None)


def steps(text):
    """{id: {"done": bool, "files": set}} for checklist steps in the plan section."""
    lines = []
    for name, body in sections(text).items():
        if name in PLAN:
            lines = body
    out, cur, indent = {}, None, 0
    for line in lines:
        m = STEP.match(line)
        if m:
            cur, indent = m.group(3), len(m.group(1))
            out[cur] = {"done": m.group(2) in "xX", "files": set()}
        elif cur and line.strip() and (len(line) - len(line.lstrip())) <= indent:
            cur = None
        if cur:
            out[cur]["files"].update(clean(p) for p in BACKTICKED.findall(line) if is_path(p))
    return out


def code_steps(text):
    return {k: v for k, v in steps(text).items() if v["files"]}


def records(text):
    """{step id: last (status, folder, base, diff hash)} from the evidence section."""
    out = {}
    for line in sections(text).get(EVIDENCE, []):
        m = RECORD.search(line)
        if not m:
            continue
        rest = m.group(3)
        get = (lambda r: (r.search(rest) or [None, None])[1])
        out[m.group(1)] = (m.group(2), get(FOLDER), get(BASE), get(DIFF))
    return out


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, "-c", "core.quotepath=off", *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def diff_hash(top, base):
    h = hashlib.sha256(git(top, "diff", "--no-color", "--no-ext-diff", base).encode())
    for f in sorted(filter(None, git(top, "ls-files", "--others", "--exclude-standard").split("\n"))):
        h.update(f.encode())
        try:
            with open(os.path.join(top, f), "rb") as fh:
                h.update(fh.read())
        except OSError:
            pass
    return h.hexdigest()[:12]
