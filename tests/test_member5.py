import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task_io import read_tasks
from validate_result import read_result, validate_files, verify_solution


class ResultValidationTests(unittest.TestCase):
    def setUp(self):
        self.tasks = read_tasks(ROOT / "examples" / "tasks.tsv")

    def test_valid_sample(self):
        validate_files(ROOT / "examples" / "tasks.tsv", ROOT / "examples" / "expected.tsv")

    def test_rejects_duplicate_id(self):
        with self.assertRaisesRegex(ValueError, "重复"):
            verify_solution(self.tasks, 10, ["T1", "T1"], reported_count=2)

    def test_rejects_conflict(self):
        with self.assertRaisesRegex(ValueError, "冲突"):
            verify_solution(self.tasks, 13, ["T1", "T3"], reported_count=2)

    def test_rejects_wrong_value(self):
        with self.assertRaisesRegex(ValueError, "收益"):
            verify_solution(self.tasks, 99, ["T1", "T2", "T4"], reported_count=3)

    def test_rejects_unknown_and_wrong_count(self):
        with self.assertRaisesRegex(ValueError, "未知"):
            verify_solution(self.tasks, 5, ["UNKNOWN"], reported_count=1)
        with self.assertRaisesRegex(ValueError, "数量"):
            verify_solution(self.tasks, 11, ["T1", "T2", "T4"], reported_count=2)

    def test_reads_expected_result(self):
        self.assertEqual(read_result(ROOT / "examples" / "expected.tsv"), (11, 3, ["T1", "T2", "T4"]))


if __name__ == "__main__":
    unittest.main()
