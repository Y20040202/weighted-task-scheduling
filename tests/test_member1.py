import sys
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import main
from task_io import read_tasks, write_result


ROOT = Path(__file__).resolve().parents[1]
HEADER = "task_id\tstart\tend\tvalue\n"


class MemberOneTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tasks = Path(temp.name) / "tasks.tsv"
        self.result = Path(temp.name) / "result.tsv"

    def test_read_sample_and_preserve_input_order(self):
        tasks = read_tasks(ROOT / "examples/tasks.tsv")
        self.assertEqual(tasks, [
            ("T1", 0, 3, 5), ("T2", 3, 5, 4),
            ("T3", 0, 5, 8), ("T4", 5, 6, 2),
        ])

    def test_read_utf8_bom_and_keep_leading_zeros(self):
        self.tasks.write_text(HEADER + "0007\t-1\t2\t3\n", encoding="utf-8-sig")
        self.assertEqual(read_tasks(self.tasks), [("0007", -1, 2, 3)])

    def test_empty_schedule(self):
        self.tasks.write_text(HEADER, encoding="utf-8")
        self.assertEqual(read_tasks(self.tasks), [])
        write_result(self.result, 0, [])
        self.assertEqual(self.result.read_text(encoding="utf-8"),
                         "max_value\tselected_count\tselected_ids\n0\t0\t\n")

    def test_reject_invalid_header(self):
        self.tasks.write_text("id\tstart\tend\tvalue\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "表头"):
            read_tasks(self.tasks)

    def test_report_invalid_row(self):
        for row, field in [
            ("B\t1\t2", "4 列"), ("B\t1\t2\t3\t4", "4 列"),
            ("B\tx\t2\t3", "start"), ("B\t2\t2\t3", "end"),
            ("B\t1\t2\t0", "value"), ("A\t1\t2\t3", "重复"),
            ("\t1\t2\t3", "task_id"), ("B,C\t1\t2\t3", "task_id"),
        ]:
            with self.subTest(row=row):
                self.tasks.write_text(HEADER + "A\t0\t1\t1\n" + row + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "第 3 行.*" + field):
                    read_tasks(self.tasks)

    def test_cli_passes_tasks_to_solver_and_writes_its_answer(self):
        for source, expected, ids in [
            ("examples/tasks.tsv", "examples/expected.tsv", ["T1", "T2", "T4"]),
            ("student_data/02_scheduling/greedy_counterexample.tsv",
             "examples/counterexample_expected.tsv", ["C", "D"]),
        ]:
            with self.subTest(source=source):
                solve = Mock(return_value=(11, ids))
                with patch.dict(sys.modules, scheduler=SimpleNamespace(solve=solve)):
                    status = main(["schedule", "--tasks", str(ROOT / source), "--out", str(self.result)])
                self.assertEqual(status, 0)
                solve.assert_called_once_with(read_tasks(ROOT / source))
                self.assertEqual(self.result.read_text(encoding="utf-8"),
                                 (ROOT / expected).read_text(encoding="utf-8"))

    def test_invalid_input_preserves_existing_output(self):
        self.tasks.write_text(HEADER + "A\t0\t0\t1\n", encoding="utf-8")
        self.result.write_text("previous result", encoding="utf-8")
        errors = StringIO()
        with redirect_stderr(errors):
            status = main(["schedule", "--tasks", str(self.tasks), "--out", str(self.result)])
        self.assertNotEqual(status, 0)
        self.assertIn("第 2 行", errors.getvalue())
        self.assertEqual(self.result.read_text(encoding="utf-8"), "previous result")

    def test_missing_solver_explains_next_step(self):
        self.tasks.write_text(HEADER, encoding="utf-8")
        errors = StringIO()
        with patch.dict(sys.modules, scheduler=None), redirect_stderr(errors):
            status = main(["schedule", "--tasks", str(self.tasks), "--out", str(self.result)])
        self.assertNotEqual(status, 0)
        self.assertIn("scheduler.py", errors.getvalue())
        self.assertFalse(self.result.exists())

    def test_cli_protects_input_file(self):
        self.tasks.write_text(HEADER, encoding="utf-8")
        with patch.dict(sys.modules, scheduler=SimpleNamespace(solve=lambda tasks: (0, []))):
            with redirect_stderr(StringIO()):
                status = main(["schedule", "--tasks", str(self.tasks), "--out", str(self.tasks)])
        self.assertNotEqual(status, 0)
        self.assertEqual(self.tasks.read_text(encoding="utf-8"), HEADER)
