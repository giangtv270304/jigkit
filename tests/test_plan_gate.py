import json
import sys

from support import REPO, TempDirCase, run

HOOK = REPO / "hooks" / "plan_gate.py"


class PlanGateTest(TempDirCase):
    def setUp(self):
        super().setUp()
        task_dir = self.tmp / "work" / "demo"
        task_dir.mkdir(parents=True)
        self.task = task_dir / "TASK.md"
        self.task.write_text("# demo\n\n## Kế hoạch\n- [ ] svc: `internal/service/create_x.go`\n\n## Review\n", encoding="utf-8")
        self.transcript = self.tmp / "t.jsonl"
        self.transcript.write_text(json.dumps({"text": f"Việc của bạn: {self.task}"}) + "\n", encoding="utf-8")

    def gate(self, target, agent_type=None, role=None, command=None, home=None):
        tool_input = {"command": command} if command is not None else {"file_path": str(self.tmp / target)}
        data = {"cwd": str(self.tmp), "transcript_path": str(self.transcript), "tool_input": tool_input}
        if command is not None:
            data["tool_name"] = "Bash"
        if agent_type:
            data["agent_type"] = agent_type
        env = {"DEVKIT_ROLE": role or "", "HOME": str(home or self.tmp / "nohome")}
        return run([sys.executable, str(HOOK)], env=env, input=json.dumps(data)).stdout

    def test_worker_pane_is_denied_file_outside_plan(self):
        out = self.gate("internal/service/other.go", role="worker")
        self.assertIn('"deny"', out)
        self.assertIn("NEEDS_REPLAN", out)

    def test_worker_session_may_edit_planned_file(self):
        self.assertEqual(self.gate("internal/service/create_x.go", role="worker"), "")

    def test_developer_subagent_is_asked(self):
        self.assertIn('"ask"', self.gate("internal/repo/x.go", agent_type="developer"))

    def test_plain_session_is_not_gated(self):
        self.assertEqual(self.gate("internal/repo/x.go"), "")

    def test_reviewer_role_is_not_gated(self):
        self.assertEqual(self.gate("internal/repo/x.go", role="reviewer"), "")

    def test_generated_swagger_is_not_gated(self):
        self.assertEqual(self.gate("api/docs/swagger.json", role="worker"), "")
        self.assertEqual(self.gate("internal/mocks/repo.go", role="worker"), "")

    def test_bash_write_outside_plan_is_denied_in_pane(self):
        for cmd in ("echo x > internal/repo/x.go", "sed -i '' s/a/b/ internal/repo/x.go", "printf y | tee -a cfg/app.yaml"):
            with self.subTest(cmd=cmd):
                self.assertIn('"deny"', self.gate(None, role="worker", command=cmd))

    def test_bash_read_or_planned_write_is_not_gated(self):
        for cmd in ("go test ./... 2>&1 | tail", "cat a.go > /dev/null", "echo x > internal/service/create_x.go",
                    "go build -o /tmp/bin ./... > /tmp/out.log", "ls >&2"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.gate(None, role="worker", command=cmd), "")

    def test_gated_role_is_denied_on_main(self):
        import subprocess
        subprocess.run(["git", "-C", str(self.tmp), "init", "-q", "-b", "main"], check=True)
        out = self.gate("internal/service/create_x.go", role="worker")
        self.assertIn('"deny"', out)
        subprocess.run(["git", "-C", str(self.tmp), "checkout", "-q", "-b", "feat/x"], check=True)
        self.assertEqual(self.gate("internal/service/create_x.go", role="worker"), "")
        self.assertEqual(self.gate("internal/service/create_x.go"), "")

    def test_bash_heredoc_body_and_quotes_are_not_targets(self):
        body = "cat > internal/service/create_x.go <<'EOF'\nif d > time.Second {\n\tt.Fatalf(\"got %q\", s)\n}\nEOF\ngo vet ./..."
        for cmd in (body, 'echo "a > b.go"', "grep -n 'x > y.go' a.go"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.gate(None, role="worker", command=cmd), "")

    def test_bash_heredoc_target_outside_plan_is_denied(self):
        cmd = "cat > internal/repo/x.go <<EOF\npackage repo\nEOF"
        self.assertIn('"deny"', self.gate(None, role="worker", command=cmd))

    def test_worker_uses_briefed_task_not_latest_mention(self):
        other = self.tmp / "work" / "other" / "TASK.md"
        other.parent.mkdir(parents=True)
        other.write_text("# other\n\n## Kế hoạch\n- [ ] `internal/repo/x.go`\n", encoding="utf-8")
        with self.transcript.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"text": f"ls output: {other}"}) + "\n")
        self.assertEqual(self.gate("internal/service/create_x.go", role="worker"), "")
        self.assertIn('"deny"', self.gate("internal/repo/x.go", role="worker"))

    def with_go_skill(self):
        home = self.tmp / "home"
        (home / ".claude" / "skills" / "go-service").mkdir(parents=True)
        (home / ".claude" / "skills" / "go-service" / "SKILL.md").write_text("x")
        return home

    def tool_use(self, name, inp):
        entry = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}
        with self.transcript.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def test_go_write_denied_until_go_skill_loaded(self):
        home = self.with_go_skill()
        out = self.gate("internal/service/create_x.go", role="worker", home=home)
        self.assertIn('"deny"', out)
        self.assertIn("go-service", out)
        self.assertIn('"deny"', self.gate("x", role="worker", home=home, command="sed -i '' s/a/b/ internal/service/create_x.go"))
        self.tool_use("Skill", {"skill": "go-service"})
        self.assertEqual(self.gate("internal/service/create_x.go", role="worker", home=home), "")

    def test_go_skill_read_or_sdk_wrapper_counts_and_brief_text_does_not(self):
        home = self.with_go_skill()
        with self.transcript.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "read ~/.claude/skills/go-service/SKILL.md"}}) + "\n")
        self.assertIn('"deny"', self.gate("internal/service/create_x.go", role="worker", home=home))
        self.tool_use("Read", {"file_path": str(home / ".claude/skills/sdk-wrapper/SKILL.md")})
        self.assertEqual(self.gate("internal/service/create_x.go", role="worker", home=home), "")

    def test_go_skill_gate_skips_non_go_generated_and_ungated(self):
        home = self.with_go_skill()
        self.task.write_text("# demo\n\n## Kế hoạch\n- [ ] `web/a.ts` `internal/x.pb.go`\n", encoding="utf-8")
        self.assertEqual(self.gate("web/a.ts", role="worker", home=home), "")
        self.assertEqual(self.gate("internal/x.pb.go", role="worker", home=home), "")
        self.assertEqual(self.gate("internal/service/create_x.go", home=home), "")

