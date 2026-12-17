import importlib.util

from support import REPO
from test_evidence import EvidenceCase

spec = importlib.util.spec_from_file_location("verify_step", REPO / "skills" / "work" / "verify_step.py")
verify_step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_step)


class SkippedTestsTest(EvidenceCase):
    def test_go_skips_are_counted_in_the_record(self):
        self.write("internal/service/create_user.go")
        self.fake("go", '[ "$1" = test ] && printf -- "=== RUN TestA\\n--- SKIP: TestA (0.00s)\\n--- PASS: TestB (0.00s)\\n"; exit 0')
        r = self.verify("1", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 test bị bỏ qua, không tính là qua: TestA", r.stdout)
        self.assertIn("1 test BỊ BỎ QUA", self.task.read_text())

    def test_no_skip_leaves_the_record_unchanged(self):
        self.write("internal/service/create_user.go")
        r = self.verify("1", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("BỎ QUA", self.task.read_text())

    def test_failure_output_drops_passing_noise(self):
        self.write("internal/service/create_user.go")
        self.fake("go", '[ "$1" = test ] && { printf -- "--- FAIL: TestA\\n    want 1\\n"; '
                        'for i in $(seq 40); do echo "--- PASS: TestB$i"; done; exit 1; }; exit 0')
        r = self.verify()
        self.assertEqual(r.returncode, 1)
        self.assertIn("want 1", r.stdout)

    def test_node_runner_summary(self):
        count = verify_step.skipped_tests
        self.assertEqual(count(["pnpm", "run", "test"], "Tests:  3 skipped, 5 passed, 8 total")[0], 3)
        self.assertEqual(count(["pnpm", "run", "test"], "Tests  5 passed (5)")[0], 0)
