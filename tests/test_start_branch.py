import json
import subprocess
import sys

from support import REPO, TempDirCase, run

SCRIPT = REPO / "skills" / "work" / "start_branch.py"
ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


class StartBranchTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.repo = self.tmp / "repo"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.repo)], check=True, capture_output=True)
        self.git("switch", "-q", "-c", "main")
        self.commit("tracked.txt", "v1")
        self.git("push", "-q", "-u", "origin", "main")
        self.git("remote", "set-head", "origin", "main")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, name, content, repo=None):
        repo = repo or self.repo
        (repo / name).write_text(content)
        subprocess.run(["git", "-C", str(repo), "add", name], check=True)
        subprocess.run(["git", "-C", str(repo), *ID, "commit", "-q", "-m", name], check=True)

    def push_from_other_clone(self, name):
        other = self.tmp / f"other-{name}"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(other)], check=True, capture_output=True)
        self.commit(name, "x", repo=other)
        subprocess.run(["git", "-C", str(other), "push", "-q", "origin", "HEAD:main"], check=True)

    def call(self, *args):
        return run([sys.executable, str(SCRIPT), *args])

    def test_start_pulls_main_then_creates_branch(self):
        self.git("switch", "-q", "-c", "old/task")
        self.push_from_other_clone("new.txt")
        r = self.call("start", str(self.repo), "feat/next")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["state"], "created")
        self.assertEqual(self.git("branch", "--show-current"), "feat/next")
        self.assertTrue((self.repo / "new.txt").exists())
        self.assertEqual(out["base"], self.git("rev-parse", "origin/main"))

    def test_start_keeps_untracked_and_ignored_files(self):
        (self.repo / ".env").write_text("A=1")
        r = self.call("start", str(self.repo), "feat/next")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(".env", json.loads(r.stdout)["untracked_carried_over"])
        self.assertTrue((self.repo / ".env").exists())

    def test_start_refuses_with_tracked_changes(self):
        (self.repo / "tracked.txt").write_text("edited")
        r = self.call("start", str(self.repo), "feat/next")
        self.assertEqual(r.returncode, 2)
        self.assertIn("tracked.txt", r.stderr)
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual((self.repo / "tracked.txt").read_text(), "edited")

    def test_start_on_current_branch_is_a_noop(self):
        self.git("switch", "-q", "-c", "feat/next")
        (self.repo / "tracked.txt").write_text("work in progress")
        r = self.call("start", str(self.repo), "feat/next")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["state"], "already_on_branch")

    def test_finish_deletes_merged_branch_and_pulls(self):
        self.git("switch", "-q", "-c", "feat/done")
        self.commit("feature.txt", "f")
        self.git("push", "-q", "origin", "feat/done:main")
        r = self.call("finish", str(self.repo))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["deleted"], "feat/done")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("branch", "--list", "feat/done"), "")

    def test_finish_keeps_unmerged_branch(self):
        self.git("switch", "-q", "-c", "feat/open")
        self.commit("wip.txt", "w")
        r = run([sys.executable, str(SCRIPT), "finish", str(self.repo)], env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.git("branch", "--show-current"), "feat/open")
