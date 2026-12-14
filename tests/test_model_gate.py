import json
import sys

from support import REPO, TempDirCase, run

HOOK = REPO / "hooks" / "model_gate.py"

LEAF = """# t
Loại: feature
## Kế hoạch
- [ ] 1. api: thêm handler đọc — tester -> developer
  - thân: không
  - lá: `internal/service/get_x.go`
"""
TRUNK = LEAF.replace("thân: không", "thân: `internal/middleware/auth.go` (xác thực)")


class ModelGateTest(TempDirCase):
    def gate(self, kind, model=None, task=None, prompt=None):
        if task is not None:
            (self.tmp / "w").mkdir(exist_ok=True)
            (self.tmp / "w" / "TASK.md").write_text(task, encoding="utf-8")
        inp = {"subagent_type": kind, "prompt": prompt if prompt is not None else "Làm bước 1 trong w/TASK.md"}
        if model:
            inp["model"] = model
        data = {"tool_name": "Agent", "cwd": str(self.tmp), "tool_input": inp}
        return run([sys.executable, str(HOOK)], input=json.dumps(data)).stdout

    def test_no_model_or_strong_model_passes(self):
        self.assertEqual(self.gate("security-reviewer"), "")
        self.assertEqual(self.gate("architect", "opus"), "")
        self.assertEqual(self.gate("reviewer", "fable", TRUNK), "")

    def test_pinned_agents_never_downgrade(self):
        for kind in ("architect", "reviewer", "security-reviewer", "data-reviewer", "ops-reviewer", "improver"):
            self.assertIn('"deny"', self.gate(kind, "sonnet", LEAF), kind)

    def test_leaf_only_task_may_use_sonnet(self):
        self.assertEqual(self.gate("developer", "sonnet", LEAF), "")

    def test_trunk_file_blocks_sonnet(self):
        out = self.gate("developer", "sonnet", TRUNK)
        self.assertIn('"deny"', out)
        self.assertIn("thân", out)

    def test_risky_kind_blocks_sonnet(self):
        for kind in ("high-risk", "cross-repo", "feature data", "bug ops", "feature (thêm: data)",
                     "bug (thêm: data), high-risk", "feature (thêm: ops) — high-risk vì phí"):
            self.assertIn('"deny"', self.gate("developer", "sonnet", LEAF.replace("Loại: feature", "Loại: " + kind)), kind)

    def test_trunk_without_backticks_blocks_sonnet(self):
        self.assertIn('"deny"', self.gate("developer", "sonnet", LEAF.replace("thân: không", "thân: internal/x.go")))

    def test_unclassified_plan_blocks_sonnet(self):
        task = "# t\nLoại: feature\n## Kế hoạch\n- [ ] 1. api: thêm handler\n"
        self.assertIn("lá", self.gate("developer", "sonnet", task))
        placeholder = task + "  - lá: `path/to/other.go`\n"
        self.assertIn('"deny"', self.gate("developer", "sonnet", placeholder))

    def test_missing_kind_blocks_sonnet(self):
        self.assertIn('"deny"', self.gate("developer", "sonnet", LEAF.replace("Loại: feature\n", "")))

    def test_renamed_plan_heading_still_checked(self):
        self.assertIn('"deny"', self.gate("developer", "sonnet", TRUNK.replace("## Kế hoạch", "## Kế hoạch (v2)")))

    def test_unfilled_template_kind_blocks_sonnet(self):
        task = LEAF.replace("Loại: feature", "Loại: small | bug | feature | cross-repo | spike | high-risk (thêm: data | ops | ui)")
        self.assertIn('"deny"', self.gate("developer", "sonnet", task))

    def test_missing_task_blocks_sonnet(self):
        self.assertIn('"deny"', self.gate("developer", "sonnet", prompt="code đi"))

    def test_haiku_denied_for_code_and_review(self):
        for kind in ("developer", "reviewer", "tester"):
            self.assertIn('"deny"', self.gate(kind, "haiku", LEAF), kind)

    def test_tester_sonnet_and_other_agents_pass(self):
        self.assertEqual(self.gate("tester", "sonnet", TRUNK), "")
        self.assertEqual(self.gate("Explore", "haiku"), "")
