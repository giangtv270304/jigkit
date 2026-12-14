import json
import sys

from support import REPO, TempDirCase, run

HOOK = REPO / "hooks" / "context_budget.py"


def turn(read):
    return json.dumps({"type": "assistant", "message": {"usage": {
        "input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        "iterations": [{"input_tokens": 10, "cache_read_input_tokens": read, "cache_creation_input_tokens": 0}]}}})


class ContextBudgetTest(TempDirCase):
    def hook(self, reads, session="s1"):
        t = self.tmp / f"{session}.jsonl"
        t.write_text("\n".join(turn(r) for r in reads) + "\n", encoding="utf-8")
        data = {"transcript_path": str(t), "session_id": f"{session}-{self.tmp.name}"}
        return run([sys.executable, str(HOOK)], input=json.dumps(data), env={"TMPDIR": str(self.tmp)}).stdout

    def test_quiet_below_limit(self):
        self.assertEqual(self.hook([100_000]), "")

    def test_warns_once_per_step(self):
        out = self.hook([90_000, 160_000])
        self.assertIn("160k", out)
        self.assertIn("additionalContext", out)
        self.assertEqual(self.hook([170_000]), "")
        self.assertIn("210k", self.hook([210_000]))

    def test_warns_again_after_compact(self):
        self.assertIn("160k", self.hook([160_000]))
        self.assertEqual(self.hook([40_000]), "")
        self.assertIn("155k", self.hook([155_000]))

    def test_unreadable_transcript_is_ignored(self):
        data = {"transcript_path": str(self.tmp / "missing.jsonl"), "session_id": "x"}
        self.assertEqual(run([sys.executable, str(HOOK)], input=json.dumps(data)).stdout, "")
