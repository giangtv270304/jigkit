import json
import os
import stat
import subprocess
import sys

from support import REPO, TempDirCase, run

VERIFY = REPO / "skills" / "work" / "verify_step.py"
GATE = REPO / "hooks" / "evidence_gate.py"
TASK = """# demo

Phase: {phase}
Loại: {kind}

## Kế hoạch
- [{s1}] 1. svc: tạo user (tiêu chí 1) — worker
  - thân: `internal/service/create_user.go`
  - lá: `internal/repo/create_user.go`
- [ ] 2. svc: xoá user
  - thân: `internal/service/delete_user.go`
- [ ] 3. verify: lint, test

## Quyết định và bằng chứng
- 2026-12-01: commit gốc abc.

## Review
"""


class EvidenceCase(TempDirCase):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        self.bin = self.tmp / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("go.mod", "module x\n")
        self.commit()
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "feat")
        for name in ("go", "golangci-lint"):
            self.fake(name, "exit 0")
        self.task = self.tmp / "work" / "demo" / "TASK.md"
        self.task.parent.mkdir(parents=True)
        self.set_task()

    def set_task(self, phase="build", kind="feature", s1=" "):
        self.task.write_text(TASK.format(phase=phase, kind=kind, s1=s1), encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")

    def fake(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)

    def write(self, rel, text="package x\n\nfunc a(ctx *echo.Context) {}\n"):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def env(self, **extra):
        e = {"PATH": f"{self.bin}:/usr/bin:/bin", "DEVKIT_BASE": "", "TMPDIR": str(self.tmp), "HOME": str(self.tmp), "GOPATH": "",
             "DEVKIT_ROLE": "", "DEVKIT_EVIDENCE": ""}
        e.update(extra)
        return e

    def verify(self, step="1", *extra):
        return run([sys.executable, str(VERIFY), str(self.task), step, str(self.repo), "--base", self.base, *extra],
                   env=self.env())


class VerifyStepTest(EvidenceCase):
    def test_pass_writes_record_into_evidence_section(self):
        self.write("internal/service/create_user.go")
        self.write("internal/service/create_user_test.go")
        self.commit()
        r = self.verify("1", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("go test ./internal/service", r.stdout)
        text = self.task.read_text()
        evidence = text.split("## Quyết định và bằng chứng")[1].split("## Review")[0]
        self.assertIn("[verify_step] bước 1 PASS", evidence)
        self.assertIn(f"base:{self.base[:12]}", evidence)

    def test_file_outside_plan_or_no_change_fails(self):
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("không có thay đổi", r.stdout)
        self.write("internal/service/create_user.go")
        self.write("internal/other/x.go")
        self.write("internal/service/delete_user.go")
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("NGOÀI Kế hoạch", r.stdout)
        self.assertIn("bước khác (2)", r.stdout)

    def test_comment_and_failing_test_fail(self):
        self.write("internal/service/create_user.go", "package x\n\nfunc a() {\n\t// narrate\n}\n")
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("// narrate", r.stdout)
        self.write("internal/service/create_user.go")
        self.fake("go", '[ "$1" = test ] && { echo red; exit 1; }; exit 0')
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("go test ./internal/service` exit 1", r.stdout)

    def test_unknown_step_is_usage_error(self):
        self.assertEqual(self.verify("9").returncode, 2)


class EvidenceGateTest(EvidenceCase):
    def gate(self, edited=True, active=False, **env):
        tr = self.tmp / "t.jsonl"
        lines = [{"type": "user", "message": {"content": f"/work {self.task}"}}]
        if edited:
            lines.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": str(self.task)}}]}})
        tr.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        data = {"transcript_path": str(tr), "cwd": str(self.tmp), "session_id": "s1", "stop_hook_active": active}
        return run([sys.executable, str(GATE)], env=self.env(**env), input=json.dumps(data))

    def test_review_without_record_blocks(self):
        self.set_task(phase="review", s1="x")
        out = json.loads(self.gate().stdout)
        self.assertEqual(out["decision"], "block")
        self.assertIn("bước 1", out["reason"])
        self.assertNotIn("bước 2", out["reason"])
        self.assertIn("verify_step.py", out["reason"])

    def test_pass_record_lets_through_until_diff_changes(self):
        self.write("internal/service/create_user.go")
        self.assertEqual(self.verify("1", "--write").returncode, 0)
        text = self.task.read_text().replace("Phase: build", "Phase: review").replace("- [ ] 1.", "- [x] 1.")
        self.task.write_text(text)
        self.assertEqual(self.gate().stdout, "")
        self.write("internal/service/create_user.go", "package x\n\nvar A = 1\n")
        self.assertIn("đã đổi sau lần kiểm", self.gate().stdout)

    def test_not_gated_cases(self):
        self.set_task(phase="build", s1="x")
        self.assertEqual(self.gate().stdout, "")
        self.set_task(phase="review", s1="x", kind="spike")
        self.assertEqual(self.gate().stdout, "")
        self.set_task(phase="review", s1="x")
        self.assertEqual(self.gate(edited=False).stdout, "")
        self.assertEqual(self.gate(DEVKIT_ROLE="worker").stdout, "")
        self.assertEqual(self.gate(DEVKIT_EVIDENCE="0").stdout, "")

    def test_gives_up_after_three_blocks(self):
        self.set_task(phase="review", s1="x")
        self.assertIn("block", self.gate().stdout)
        self.assertIn("block", self.gate(active=True).stdout)
        self.assertIn("block", self.gate(active=True).stdout)
        r = self.gate(active=True)
        self.assertEqual(r.stdout, "")
        self.assertIn("đã chặn 3 lần", r.stderr)
