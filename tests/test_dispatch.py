import json
import os
import stat
import subprocess
import sys

from support import REPO, TempDirCase, run

SCRIPT = REPO / "skills" / "herdr-dispatch" / "dispatch.py"
LS = {"spaces": [{"id": "s1", "tabs": [{"terminals": [{"terminal": "t1", "pane": "p1"}]}]}]}


class DispatchBaseTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "herdr.log"
        self.fake("herdr-app", f'''if [ "$1" = ls ]; then echo '{json.dumps(LS)}'; exit 0; fi
printf '%s\\n' "$3" >> "{self.log}"; echo '{{"terminal": "t9", "pane": "p9"}}' ''')
        self.fake("hc", "exit 1")
        tpl = self.tmp / "home" / ".config" / "herdr-core" / "templates"
        tpl.mkdir(parents=True)
        (tpl / "worker.md").write_text("---\ndescription: x\n---\nRules.\n")
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def fake(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)

    def dispatch(self, *extra):
        env = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.tmp / "home"), "HC_TERMINAL_ID": "t1"}
        r = run([sys.executable, str(SCRIPT), str(self.repo), "step-1", "do step 1", *extra], env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout), json.loads(self.log.read_text().splitlines()[-1])

    def test_pane_gets_devkit_base_of_repo_head(self):
        out, req = self.dispatch("--place", "right")
        self.assertEqual(out["base"], self.head)
        self.assertIn("DEVKIT_BASE", req["argv"][2])
        self.assertEqual(req["argv"][6], self.head)

    def test_new_worktree_base_is_the_base_ref(self):
        out, req = self.dispatch("--place", "tab", "--worktree", "feat/step-1")
        self.assertEqual(out["base"], self.head)
        self.assertIn(f"DEVKIT_BASE={self.head}", req["argv"])
