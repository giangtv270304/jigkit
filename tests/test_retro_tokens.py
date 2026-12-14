import json
import sys

from support import REPO, TempDirCase, run

SCRIPT = REPO / "skills" / "retro" / "tokens.py"


def reply(msg_id, model, **usage):
    return json.dumps({"type": "assistant", "message": {"id": msg_id, "model": model, "usage": usage}})


class RetroTokensTest(TempDirCase):
    def session(self, name, lines):
        folder = self.tmp / "projects" / "p"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return folder

    def tokens(self, *args):
        return run([sys.executable, str(SCRIPT), "--projects", str(self.tmp / "projects"), *args]).stdout

    def test_counts_each_message_once_and_weights_cache(self):
        self.session("s1", [
            reply("m1", "opus", input_tokens=100, cache_read_input_tokens=1000, cache_creation_input_tokens=0,
                  output_tokens=10),
            reply("m1", "opus", input_tokens=100, cache_read_input_tokens=1000, cache_creation_input_tokens=0,
                  output_tokens=10),
        ])
        out = self.tokens()
        row = next(line for line in out.splitlines() if line.strip().startswith("main") and "opus" in line)
        self.assertEqual(row.split()[2:], ["1", "100", "1k", "0", "10", "250"])

    def test_sums_iterations_and_one_hour_cache_write(self):
        it = {"input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 100,
              "output_tokens": 0, "cache_creation": {"ephemeral_1h_input_tokens": 100}}
        self.session("s1", [reply("m1", "opus", input_tokens=0, output_tokens=0, iterations=[it, it])])
        row = next(line for line in self.tokens().splitlines() if line.strip().startswith("main"))
        self.assertEqual(row.split()[-1], "400")

    def test_labels_subagents_by_meta_agent_type(self):
        folder = self.session("s1", [reply("m1", "opus", input_tokens=1, output_tokens=1)])
        sub = folder / "s1" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-a1.jsonl").write_text(reply("x1", "sonnet", input_tokens=5, output_tokens=1) + "\n")
        (sub / "agent-a1.meta.json").write_text(json.dumps({"agentType": "reviewer"}))
        out = self.tokens()
        self.assertIn("reviewer", out)
        self.assertIn("weighted share by agent:", out)

    def test_grep_filters_sessions(self):
        self.session("s1", [reply("m1", "opus", input_tokens=1, output_tokens=1)])
        self.assertIn("no sessions", self.tokens("--grep", "card-freeze"))
