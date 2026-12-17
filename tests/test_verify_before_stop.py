import json
import os
import stat
import subprocess
import sys
import time

from support import REPO, TempDirCase, run

HOOK = REPO / "hooks" / "verify_before_stop.py"


class VerifyBeforeStopTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        self.bin = self.tmp / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        self.git("init", "-q")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
        self.fake("golangci-lint", "exit 0")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def fake(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)

    def write(self, rel, text="x"):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def hook(self, role="worker", agent_type=None, active=False, last=None, **env):
        data = {"cwd": str(self.repo), "stop_hook_active": active, "session_id": "s1"}
        if last is not None:
            data["last_assistant_message"] = last
        if agent_type:
            data["agent_type"] = agent_type
        full = {"DEVKIT_ROLE": role, "PATH": f"{self.bin}:/usr/bin:/bin", "DEVKIT_VERIFY": "",
                "DEVKIT_BASE": "", "TMPDIR": str(self.tmp), "HOME": str(self.tmp), "GOPATH": ""}
        full.update(env)
        return run([sys.executable, str(HOOK)], env=full, input=json.dumps(data))

    def failing_go(self):
        self.fake("go", 'for i in $(seq 1 30); do echo "line $i"; done; echo "boom $1"; exit 1')
        self.write("svc/a.go", "package svc")

    # 1
    def test_go_failure_blocks_with_last_20_lines(self):
        self.failing_go()
        r = self.hook()
        out = json.loads(r.stdout)
        self.assertEqual(out["decision"], "block")
        self.assertIn("go build ./svc", out["reason"])
        self.assertIn("boom build", out["reason"])
        self.assertNotIn("line 1\n", out["reason"])
        self.assertEqual(out["reason"].split("\n", 1)[1].count("\n") + 1, 20)

    def test_go_only_changed_packages_and_all_three_commands(self):
        self.fake("go", 'echo "$@" >> "$GOLOG"; exit 0')
        self.write("svc/a.go")
        self.write("other/b.go")
        self.git("add", "other/b.go")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
        self.write("svc/c.go")
        log = self.tmp / "go.log"
        r = self.hook(GOLOG=str(log))
        self.assertEqual(r.stdout, "")
        self.assertEqual(log.read_text().split("\n")[:3], ["build ./svc", "vet ./svc", "test ./svc"])

    def test_developer_subagent_and_tester_are_checked(self):
        self.failing_go()
        for kind in ("developer", "tester"):
            self.assertIn("block", self.hook(role="", agent_type=kind).stdout)

    def test_tester_skips_go_test_so_new_failing_tests_can_stop(self):
        self.fake("go", 'echo "$@" >> "$GOLOG"; [ "$1" = test ] && exit 1; exit 0')
        self.write("svc/a_test.go", "package svc")
        log = self.tmp / "go.log"
        r = self.hook(role="", agent_type="tester", GOLOG=str(log))
        self.assertEqual(r.stdout, "")
        self.assertEqual(log.read_text().split("\n")[:2], ["build ./svc", "vet ./svc"])
        self.assertNotIn("test ./svc", log.read_text())

    def test_needs_replan_or_blocked_report_is_let_through(self):
        self.failing_go()
        for last in ("NEEDS_REPLAN: plan misses config.go", "`BLOCKED`: no DB url"):
            self.assertEqual(self.hook(last=last).stdout, "")
        self.assertIn("block", self.hook(last="DONE: all green").stdout)

    def test_report_status_read_from_transcript(self):
        self.failing_go()
        tr = self.tmp / "t.jsonl"
        tr.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "BLOCKED: x"}]}}) + "\n")
        data = {"cwd": str(self.repo), "transcript_path": str(tr)}
        env = {"DEVKIT_ROLE": "worker", "PATH": f"{self.bin}:/usr/bin:/bin", "DEVKIT_VERIFY": ""}
        r = run([sys.executable, str(HOOK)], env=env, input=json.dumps(data))
        self.assertEqual(r.stdout, "")

    def test_developer_role_is_checked(self):
        self.failing_go()
        self.assertIn("block", self.hook(role="developer").stdout)

    # 2
    def test_blocks_again_while_active_then_gives_up_after_three(self):
        self.failing_go()
        self.assertIn("block", self.hook().stdout)
        self.assertIn("block", self.hook(active=True).stdout)
        self.assertIn("block", self.hook(active=True).stdout)
        r = self.hook(active=True)
        self.assertEqual(r.stdout, "")
        self.assertIn("3 lần", r.stderr)
        self.assertIn("block", self.hook().stdout)

    def test_allows_when_nothing_changed(self):
        self.fake("go", "exit 1")
        self.assertEqual(self.hook().stdout, "")

    def test_allows_when_only_non_code_changed(self):
        self.fake("go", "exit 1")
        self.write("README.md")
        self.assertEqual(self.hook().stdout, "")

    def test_allows_when_disabled(self):
        self.failing_go()
        self.assertEqual(self.hook(DEVKIT_VERIFY="0").stdout, "")

    def test_allows_for_other_roles(self):
        self.failing_go()
        self.assertEqual(self.hook(role="reviewer").stdout, "")
        self.assertEqual(self.hook(role="").stdout, "")
        self.assertEqual(self.hook(role="", agent_type="reviewer").stdout, "")

    # 3
    def node_repo(self, scripts):
        self.write("package.json", json.dumps({"scripts": scripts}))
        self.write("src/a.ts")

    def test_node_runs_type_check_and_test(self):
        self.node_repo({"type-check": "tsc", "test": "jest"})
        self.fake("npm", 'echo "$@" >> "$NPMLOG"; [ "$2" = test ] && { echo "jest red"; exit 1; }; exit 0')
        log = self.tmp / "npm.log"
        out = json.loads(self.hook(NPMLOG=str(log)).stdout)
        self.assertEqual(log.read_text().split("\n")[:2], ["run type-check", "run test"])
        self.assertIn("npm run test", out["reason"])
        self.assertIn("jest red", out["reason"])

    def test_node_without_scripts_passes(self):
        self.node_repo({"build": "x"})
        self.fake("npm", "exit 1")
        self.assertEqual(self.hook().stdout, "")

    def test_node_uses_pnpm_when_lockfile(self):
        self.node_repo({"test": "jest"})
        self.write("pnpm-lock.yaml")
        self.fake("pnpm", "echo pnpm red; exit 1")
        self.assertIn("pnpm run test", json.loads(self.hook().stdout)["reason"])

    def test_node_ignores_when_no_ts_changed(self):
        self.write("package.json", json.dumps({"scripts": {"test": "x"}}))
        self.write("a.md")
        self.fake("npm", "exit 1")
        self.assertEqual(self.hook().stdout, "")

    # 4
    def test_timeout_blocks_once_with_command_then_skips_slow_checks(self):
        self.fake("go", "sleep 30")
        self.write("svc/a.go")
        start = time.monotonic()
        out = json.loads(self.hook(DEVKIT_VERIFY_TIMEOUT="1").stdout)
        self.assertLess(time.monotonic() - start, 10)
        self.assertIn("hc run --bg --name verify go build ./svc", out["reason"])
        start = time.monotonic()
        r = self.hook(active=True, DEVKIT_VERIFY_TIMEOUT="1")
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("verify_step", r.stderr)
        self.assertIn("hc run", self.hook(DEVKIT_VERIFY_TIMEOUT="1").stdout)

    def test_go_runs_per_module_in_nearest_go_mod_dir(self):
        self.fake("go", 'echo "$(basename $PWD): $@" >> "$GOLOG"; exit 0')
        self.write("a/go.mod")
        self.write("a/x/one.go")
        self.write("b/go.mod")
        self.write("b/two.go")
        log = self.tmp / "go.log"
        self.assertEqual(self.hook(GOLOG=str(log)).stdout, "")
        lines = log.read_text().split("\n")
        self.assertEqual(lines[:3], ["a: build ./x", "a: vet ./x", "a: test ./x"])
        self.assertEqual(lines[3:6], ["b: build .", "b: vet .", "b: test ."])

    def test_go_file_at_repo_root_is_checked(self):
        self.fake("go", 'echo "$@" >> "$GOLOG"; exit 1')
        self.write("go.mod", "module x\n")
        self.write("main.go", "package main\n")
        log = self.tmp / "go.log"
        self.assertIn("go build .", json.loads(self.hook(GOLOG=str(log)).stdout)["reason"])

    def test_non_ascii_file_name_is_not_dropped(self):
        self.failing_go()
        (self.repo / "svc" / "a.go").unlink()
        self.write("svc/tên.go")
        self.git("add", "svc/tên.go")
        self.assertIn("go build ./svc", json.loads(self.hook().stdout)["reason"])


    # 5 comments in the diff from the base commit
    def feature_branch(self):
        self.git("branch", "-M", "main")
        self.git("checkout", "-q", "-b", "feat")
        self.fake("go", "exit 0")

    def commit_all(self):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")

    def test_comment_written_outside_edit_and_committed_blocks(self):
        self.feature_branch()
        self.write("svc/a.go", "package svc\n\n// GetUser loads a user\nfunc GetUser() {}\n\nfunc b() {\n\t// loop\n}\n")
        self.commit_all()
        out = json.loads(self.hook().stdout)
        self.assertEqual(out["decision"], "block")
        self.assertIn("svc/a.go:3: // GetUser loads a user", out["reason"])
        self.assertIn("svc/a.go:7: // loop", out["reason"])

    def test_only_lines_added_since_base_count(self):
        self.write("svc/a.go", "package svc\n\n// old note\nfunc a() {}\n")
        self.commit_all()
        self.feature_branch()
        self.write("svc/a.go", "package svc\n\n// old note\nfunc a() {}\n\nfunc b() {}\n")
        self.assertEqual(self.hook().stdout, "")
        self.write("svc/a.go", "package svc\n\n// old note\nfunc a() {}\n\n// new note\nfunc b() {}\n")
        reason = json.loads(self.hook().stdout)["reason"]
        self.assertIn("svc/a.go:6: // new note", reason)
        self.assertNotIn("old note", reason)

    def test_devkit_base_narrows_to_this_step(self):
        self.feature_branch()
        self.write("svc/a.go", "package svc\n\n// earlier step\nfunc a() {}\n")
        self.commit_all()
        step_base = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True,
                                   text=True).stdout.strip()
        self.write("svc/b.go", "package svc\n\nfunc b() {}\n")
        self.assertIn("earlier step", self.hook().stdout)
        self.assertEqual(self.hook(DEVKIT_BASE=step_base).stdout, "")

    def test_directives_generated_and_linter_docs_pass(self):
        self.feature_branch()
        self.write(".golangci.yml", "linters:\n  enable:\n    - godot\n")
        self.write("svc/a.go", "package svc\n\n//go:generate x\n// GetUser loads a user.\nfunc GetUser() {}\n")
        self.write("svc/a.pb.go", "package svc\n// generated\n")
        self.write("q/a.sql", "-- name: GetUser :one\nSELECT 1;\n")
        self.assertEqual(self.hook().stdout, "")

    def test_comment_copied_into_report_is_kept(self):
        self.feature_branch()
        self.write("svc/a.go", "package svc\n\nfunc a() {\n\t// The provider signs the raw body.\n}\n")
        self.assertIn("block", self.hook(last="DONE: step 1").stdout)
        last = "DONE: step 1\nComment giữ lại: `// The provider signs the raw body.` vì quirk của provider"
        self.assertEqual(self.hook(last=last).stdout, "")

    def test_comment_check_runs_before_build(self):
        self.feature_branch()
        self.fake("go", "exit 1")
        self.write("svc/a.go", "package svc\n// x\n")
        self.assertIn("comment", json.loads(self.hook().stdout)["reason"])

    def test_committed_go_change_still_builds(self):
        self.feature_branch()
        self.fake("go", "echo red; exit 1")
        self.write("svc/a.go", "package svc\n")
        self.commit_all()
        self.assertIn("go build ./svc", json.loads(self.hook().stdout)["reason"])


    # 6 go-service conventions and lint
    def test_go_service_conventions_block(self):
        self.feature_branch()
        self.write("go.mod", "module x\n")
        self.write("internal/repo/repo.go", "package repo\n")
        self.write("cmd/backfill/main.go", 'package main\n\nfunc a() error {\n\tu := os.Getenv("POSTGRES_URL")\n'
                   '\tpool, _ := pgxpool.New(ctx, u)\n\tq := "SELECT id FROM users"\n\treturn errors.New("boom")\n}\n')
        reason = json.loads(self.hook().stdout)["reason"]
        for n in (4, 5, 6, 7):
            self.assertIn(f"cmd/backfill/main.go:{n}:", reason)

    def test_conventions_allow_right_places_and_other_repos(self):
        self.feature_branch()
        self.write("go.mod", "module x\n")
        self.write("internal/repo/get_user.go", 'package repo\n\nconst q = "SELECT id FROM users"\n')
        self.write("internal/config/config.go", 'package config\n\nvar u = os.Getenv("X")\n')
        self.write("internal/repo/repo.go", 'package repo\n\nvar ErrNotFound = errors.New("not found")\n')
        self.write("internal/repo/get_user_test.go", 'package repo\n\nfunc f() error { return errors.New("x") }\n')
        self.assertEqual(self.hook().stdout, "")
        sdk = self.tmp / "sdk"
        self.repo = sdk
        sdk.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
        self.write("go.mod", "module sdk\n")
        self.write("client.go", 'package sdk\n\nfunc a() error { return errors.New("x") }\n')
        self.assertEqual(self.hook().stdout, "")

    def test_new_service_file_needs_a_handler(self):
        self.feature_branch()
        self.write("go.mod", "module x\n")
        self.write("internal/service/service.go", "package service\n")
        self.write("internal/service/errors.go", "package service\n")
        self.write("internal/service/get_user.go", "package service\n\nfunc a(ctx *echo.Context) {}\n")
        self.write("internal/service/get_user_test.go", "package service\n")
        self.write("internal/billing/refund.go", "package billing\n")
        self.assertEqual(self.hook().stdout, "")
        self.write("internal/service/refund.go", "package service\n\nfunc refund() {}\n")
        self.commit_all()
        reason = json.loads(self.hook().stdout)["reason"]
        self.assertIn("internal/service/refund.go: file mới", reason)
        self.assertNotIn("service.go: file mới", reason)
        self.assertIn("block", self.hook(last="DONE, sửa `internal/service/refund.go`").stdout)
        finding = next(ln for ln in reason.split("\n") if ln.startswith("internal/service/refund.go: "))
        self.assertEqual(self.hook(last=f"DONE\n{finding} (giữ vì ...)").stdout, "")

    def test_existing_service_file_without_handler_is_left_alone(self):
        self.write("go.mod", "module x\n")
        self.write("internal/service/fee.go", "package service\n")
        self.commit_all()
        self.feature_branch()
        self.write("internal/service/fee.go", "package service\n\nfunc fee() {}\n")
        self.assertEqual(self.hook().stdout, "")

    def test_golangci_lint_runs_new_from_base_when_configured(self):
        self.feature_branch()
        base = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        self.write("go.mod", "module x\n")
        self.write("svc/a.go", "package svc\n")
        self.fake("golangci-lint", '[ "$1" = --version ] && { echo "golangci-lint has version 2.12.2 built"; exit 0; }; '
                                   'echo "$@" >> "$LINTLOG"; echo "svc/a.go:1: errcheck"; exit 1')
        log = self.tmp / "lint.log"
        self.assertEqual(self.hook(LINTLOG=str(log)).stdout, "")
        self.write(".golangci.yml", "linters:\n  enable: [errcheck]\n")
        r = self.hook(LINTLOG=str(log))
        self.assertEqual(r.stdout, "")
        self.assertIn("không có golangci-lint v1", r.stderr)
        self.write(".golangci.yml", "version: \"2\"\n")
        reason = json.loads(self.hook(LINTLOG=str(log)).stdout)["reason"]
        self.assertIn("golangci-lint v2 run", reason)
        self.assertIn("errcheck", reason)
        self.assertIn(f"run --new-from-rev={base} ./svc", log.read_text())


if __name__ == "__main__":
    import unittest
    unittest.main()
