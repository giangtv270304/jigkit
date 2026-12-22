import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import REPO

STASH = REPO / "skills" / "work" / "stash_tests.py"
VERIFY = REPO / "skills" / "work" / "verify_step.py"
GATE = REPO / "hooks" / "evidence_gate.py"
CODE = "package order\n\nfunc Add(a, b int) int { return a + b }\n"
TEST = ('package order_test\n\nimport (\n\t"testing"\n\n\t"example.com/x/internal/order"\n)\n\n'
        'func TestAdd(t *testing.T) {\n\tif order.Add(1, 2) != %s {\n\t\tt.Fatal("bad")\n\t}\n}\n')


@unittest.skipUnless(shutil.which("go"), "go not installed")
class StashTestsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.repo = self.root / "svc"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("go.mod", "module example.com/x\n\ngo 1.21\n")
        self.write("internal/service/service.go", "package service\n")
        self.write("internal/service/old_test.go", 'package service\n\nimport "testing"\n\nfunc TestOld(t *testing.T) {}\n')
        self.commit()
        self.git("checkout", "-q", "-b", "feat/x")
        self.task = self.root / "work" / "t" / "TASK.md"
        self.task.parent.mkdir(parents=True)
        self.task.write_text("# t\n\nPhase: review\nLoại: feature\n\n## Kế hoạch\n- [x] 1. add `internal/order/add.go`\n"
                             "\n## Quyết định và bằng chứng\n")
        self.stashed = self.task.parent / "tests" / "svc" / "internal/order/add_test.go.txt"

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def write(self, path, text):
        p = self.repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def feature(self, want="3"):
        self.write("internal/order/add.go", CODE)
        return self.write("internal/order/add_test.go", TEST % want)

    def run_py(self, script, *args, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith("DEVKIT_")}
        return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True, env=env, **kw)

    def verify(self):
        r = self.run_py(VERIFY, self.task, "1", self.repo, "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def stash(self, *extra):
        return self.run_py(STASH, "stash", self.task, self.repo, *extra)

    def gate(self):
        transcript = self.root / "t.jsonl"
        transcript.write_text(json.dumps({"message": {"content": [
            {"type": "tool_use", "name": "Edit", "input": {"file_path": str(self.task)}}]}}) + "\n")
        return self.run_py(GATE, cwd=self.task.parent, input=json.dumps(
            {"session_id": self.root.name, "cwd": str(self.task.parent), "transcript_path": str(transcript)})).stdout

    def test_moves_only_new_tests_and_gate_still_catches_code_edits(self):
        test = self.feature()
        self.verify()
        r = self.stash()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(test.exists())
        self.assertTrue(self.stashed.is_file())
        self.assertTrue((self.repo / "internal/service/old_test.go").exists())
        self.assertIn("| `TestAdd` | qua |", (self.task.parent / "tests/svc/report.md").read_text())
        self.assertNotIn('"block"', self.gate())
        self.write("internal/order/add.go", CODE + "\nvar X = 1\n")
        self.assertIn('"block"', self.gate())

    def test_committed_tests_come_back_unchanged(self):
        before = self.feature().read_text()
        self.commit()
        self.verify()
        r = self.stash()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("commit phần xoá", r.stdout)
        r = self.run_py(STASH, "restore", self.task, self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.repo / "internal/order/add_test.go").read_text(), before)

    def test_refuses_failing_skipped_or_unverified(self):
        test = self.feature()
        self.assertIn("chưa có dòng PASS", self.stash().stdout)
        out = ["stash", "--out", self.root / "out", self.repo]
        test.write_text(TEST % "4")
        self.assertIn("go test fail", self.run_py(STASH, *out).stdout)
        test.write_text((TEST % "3").replace("\tif order", '\tt.Skip("no db")\n\tif order'))
        r = self.run_py(STASH, *out)
        self.assertEqual(r.returncode, 1)
        self.assertIn("TestAdd", r.stdout)
        self.assertTrue(test.exists())

    def test_puts_files_back_when_a_kept_test_needs_them(self):
        helper = self.write("internal/testutil/h.go", "package testutil\n\nfunc One() int { return 1 }\n")
        self.write("internal/service/old_test.go", 'package service\n\nimport (\n\t"testing"\n\n\t"example.com/x/internal/testutil"\n)'
                   "\n\nfunc TestOld(t *testing.T) { _ = testutil.One() }\n")
        test = self.feature()
        self.task.write_text(self.task.read_text().replace("add.go`", "add.go` `internal/testutil/h.go`"))
        self.verify()
        r = self.stash()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("không build được", r.stdout)
        self.assertTrue(helper.exists() and test.exists())

    def test_library_keeps_its_tests(self):
        self.git("mv", "internal/service", "client")
        self.commit()
        test = self.write("client/add_test.go", 'package service\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {}\n')
        r = self.run_py(STASH, "stash", "--out", self.root / "out", self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(test.exists())


if __name__ == "__main__":
    unittest.main()
