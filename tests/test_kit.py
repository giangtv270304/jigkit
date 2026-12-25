import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BLOCKED = [
    "git push --force origin main", "git push -f", "git -C /x push origin +main", "git status\ngit push --force",
    "cd a && rm -rf src", "rm -rf $X/y", "rm -fr /tmp/../etc", "rm -r -f ~/a", "rm -rf /tmp/", "cat .env",
    "grep KEY svc/.env.production", "sudo cat /a/.env", "FOO=1 head -1 .env.local", "git reset --hard HEAD~1",
    "git clean -fd", "git checkout .", "git checkout -- .", "git restore .", "git branch -D x",
    "echo a | cat - .env", "cat < .env", "(git reset --hard)", "echo $(cat .env)",
]
ALLOWED = [
    "git status", "git push origin feat/x", "git push --force-with-lease", "rm -rf /tmp/abc", "rm -rf node_modules",
    "rm -rf /private/tmp/a/b web/dist", "rm a.txt", "cat .env.example", "ls -la .env",
    "git commit -m 'docs: explain git push --force and .env'", "git reset HEAD a.go", "git checkout main",
    "git branch -d x", "go test ./... -run 'A|B'", "grep -rn env . | head", "git clean -nd", "echo 'cat .env'",
    "git log --format='%h' -- .", "cat <<'EOF' > n.md\nit's fine\nEOF",
]


def run_hook(name, data):
    return subprocess.run(
        [sys.executable, str(ROOT / "hooks" / name)], input=json.dumps(data), capture_output=True, text=True
    )


class GuardTest(unittest.TestCase):
    def test_blocks(self):
        for command in BLOCKED:
            with self.subTest(command):
                result = run_hook("guard.py", {"tool_input": {"command": command}})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("guard:", result.stderr)

    def test_allows(self):
        for command in ALLOWED:
            with self.subTest(command):
                result = run_hook("guard.py", {"tool_input": {"command": command}})
                self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("go"), "go is not installed")
class VerifyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "go.mod").write_text("module x\n\ngo 1.21\n")
        self.source = self.dir / "p" / "a.go"
        self.source.parent.mkdir()
        (self.dir / "p" / "a_test.go").write_text(
            'package p\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {\n'
            '\tif Add(1, 2) != 3 {\n\t\tt.Fatal("bad")\n\t}\n}\n'
        )
        edit = {"type": "tool_use", "name": "Edit", "input": {"file_path": str(self.source)}}
        transcript = self.dir / "transcript.jsonl"
        transcript.write_text(json.dumps({"message": {"content": [edit]}}) + "\nnot json\n")
        self.data = {
            "agent_type": "developer", "agent_transcript_path": str(transcript), "last_assistant_message": "DONE",
        }

    def stop(self, operator, **changes):
        self.source.write_text(f"package p\n\nfunc Add(a, b int) int {{ return a {operator} b }}\n")
        return run_hook("verify.py", {**self.data, **changes})

    def test_failing_tests_send_developer_back(self):
        result = self.stop("-")
        self.assertEqual(result.returncode, 2)
        self.assertIn("FAIL: TestAdd", result.stderr)

    def test_passing_tests_allow_stop(self):
        self.assertEqual(self.stop("+").returncode, 0)

    def test_second_stop_is_allowed(self):
        self.assertEqual(self.stop("-", stop_hook_active=True).returncode, 0)

    def test_other_agents_are_ignored(self):
        self.assertEqual(self.stop("-", agent_type="tester").returncode, 0)

    def test_blocked_report_is_allowed(self):
        self.assertEqual(self.stop("-", last_assistant_message="**BLOCKED**: no spec").returncode, 0)


class LayoutTest(unittest.TestCase):
    def test_frontmatter(self):
        files = {path.parent.name: path for path in ROOT.glob("skills/*/SKILL.md")}
        files.update({path.stem: path for path in ROOT.glob("agents/*.md")})
        self.assertTrue(files)
        for name, path in files.items():
            with self.subTest(name):
                head = path.read_text().split("---")[1]
                self.assertIn(f"\nname: {name}\n", head)
                self.assertRegex(head, r"\ndescription: .*\bUse (when|once|before)\b")

    def test_reference_paths_in_skills_exist(self):
        for skill in ROOT.glob("skills/*/SKILL.md"):
            text = skill.read_text()
            for path in re.findall(r"`(reference/[\w./-]+)`", text):
                with self.subTest(f"{skill.parent.name}: {path}"):
                    self.assertTrue((skill.parent / path).exists())
            if "Read when needed" in text:
                for name in re.findall(r"`([\w-]+\.md)`", text.split("Read when needed")[1]):
                    with self.subTest(f"{skill.parent.name}: {name}"):
                        self.assertTrue((skill.parent / "reference" / name).exists())


class InstallTest(unittest.TestCase):
    def test_install_links_wires_hooks_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "rules").mkdir()
            (target / "rules" / "git.md").write_text("mine\n")
            env = {**os.environ, "CLAUDE_CONFIG_DIR": tmp}
            for _ in range(2):
                subprocess.run(["bash", str(ROOT / "install.sh")], env=env, check=True, capture_output=True)
            self.assertEqual((target / "rules" / "git.md").read_text(), "mine\n")
            for item in ("rules/safety.md", "skills/work/SKILL.md", "agents/developer.md", "hooks/verify.py"):
                self.assertTrue((target / item).exists(), item)

            hooks = json.loads((target / "settings.json").read_text())["hooks"]
            for event, data, code in (
                ("PreToolUse", {"tool_input": {"command": "git push --force"}}, 2),
                ("PreToolUse", {"tool_input": {"command": "git status"}}, 0),
                ("SubagentStop", {"agent_type": "reviewer"}, 0),
            ):
                command = hooks[event][0]["hooks"][0]["command"]
                result = subprocess.run(
                    ["sh", "-c", command], input=json.dumps(data), env=env, capture_output=True, text=True
                )
                self.assertEqual(result.returncode, code, result.stderr)


if __name__ == "__main__":
    unittest.main()
