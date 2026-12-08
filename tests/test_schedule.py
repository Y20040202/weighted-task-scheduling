import csv
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from baselines import (
    DEFAULT_RANDOM_CASES,
    DEFAULT_SEED,
    exhaustive_solve,
    exhaustive_value,
    generate_random_cases,
    greedy_earliest_end,
    verify_solution,
)
from task_io import read_tasks


ROOT = Path(__file__).resolve().parents[1]


class ScheduleTests(unittest.TestCase):
    def assert_valid_solution(self, tasks, value, ids):
        verify_solution(tasks, value, ids, reported_count=len(ids))

    def test_cli_on_course_inputs(self):
        cases = [
            ("examples/tasks.tsv", "examples/expected.tsv", 11),
            ("student_data/02_scheduling/greedy_counterexample.tsv",
             "examples/counterexample_expected.tsv", 11),
            ("student_data/02_scheduling/medium_1k/tasks.tsv", None, 12607),
        ]
        for source, expected, optimum in cases:
            with self.subTest(source=source), TemporaryDirectory() as directory:
                out = Path(directory) / "result.tsv"
                run = subprocess.run(
                    [sys.executable, str(ROOT / "main.py"), "schedule",
                     "--tasks", str(ROOT / source), "--out", str(out)],
                    cwd=directory, capture_output=True,
                )
                self.assertEqual(run.returncode, 0, run.stderr)
                if expected is not None:
                    self.assertEqual(out.read_text(encoding="utf-8"),
                                     (ROOT / expected).read_text(encoding="utf-8"))
                with out.open(encoding="utf-8", newline="") as stream:
                    reader = csv.DictReader(stream, delimiter="\t")
                    self.assertEqual(reader.fieldnames, ["max_value", "selected_count", "selected_ids"])
                    row, = reader
                ids = row["selected_ids"].split(",")
                self.assertEqual(int(row["max_value"]), optimum)
                self.assertEqual(int(row["selected_count"]), len(ids))
                self.assert_valid_solution(read_tasks(ROOT / source), optimum, ids)

    def test_boundaries_and_reconstruction(self):
        from scheduler import solve

        cases = [
            ("empty", [], 0, []),
            ("single_task", [("alone", -2, 0, 5)], 5, ["alone"]),
            ("adjacent_intervals", [("A", 0, 2, 3), ("B", 2, 3, 4)], 7, ["A", "B"]),
            ("all_compatible_unsorted", [
                ("C", 10, 12, 6), ("A", 0, 2, 3), ("B", 2, 5, 4), ("D", 15, 18, 2),
            ], 15, ["A", "B", "C", "D"]),
            ("all_conflicting", [("A", 0, 3, 4), ("B", 1, 4, 9), ("C", 2, 5, 3)], 9, ["B"]),
            ("predecessor_skips_conflict", [("A", 0, 2, 5), ("B", 0, 4, 6), ("C", 2, 5, 6)], 11, ["A", "C"]),
            ("unsorted_with_tied_end_times", [
                ("T4", 5, 6, 2), ("T2", 3, 5, 4), ("T1", 0, 3, 5), ("T3", 0, 5, 8),
            ], 11, ["T1", "T2", "T4"]),
            ("tied_end_times_distinct_values", [
                ("X", 0, 4, 3), ("Y", 1, 4, 10), ("Z", 2, 4, 6),
            ], 10, ["Y"]),
        ]
        for name, tasks, value, ids in cases:
            with self.subTest(case=name):
                original = tasks.copy()
                self.assertEqual(solve(tasks), (value, ids))
                self.assertEqual(exhaustive_solve(tasks), (value, ids))
                self.assertEqual(tasks, original)

    def test_multiple_optima(self):
        from scheduler import solve

        tasks = [("A", 0, 2, 5), ("B", 0, 2, 5)]
        value, ids = solve(tasks)
        self.assertEqual(value, 5)
        self.assertEqual(len(ids), 1)
        self.assert_valid_solution(tasks, value, ids)

        ex_value, ex_ids = exhaustive_solve(tasks)
        self.assertEqual(ex_value, 5)
        self.assertEqual(len(ex_ids), 1)
        self.assert_valid_solution(tasks, ex_value, ex_ids)

    def test_greedy_counterexample_and_baselines(self):
        from scheduler import solve

        counterexample = read_tasks(ROOT / "student_data/02_scheduling/greedy_counterexample.tsv")
        original = counterexample.copy()

        greedy_val, greedy_ids = greedy_earliest_end(counterexample)
        dp_val, dp_ids = solve(counterexample)
        ex_val, ex_ids = exhaustive_solve(counterexample)

        self.assertEqual(counterexample, original)
        self.assertEqual((greedy_val, greedy_ids), (3, ["A", "B", "D"]))
        self.assertEqual((dp_val, dp_ids), (11, ["C", "D"]))
        self.assertEqual((ex_val, ex_ids), (11, ["C", "D"]))

        self.assert_valid_solution(counterexample, greedy_val, greedy_ids)
        self.assert_valid_solution(counterexample, dp_val, dp_ids)
        self.assert_valid_solution(counterexample, ex_val, ex_ids)

    def test_greedy_and_exhaustive_edge_cases(self):
        self.assertEqual(greedy_earliest_end([]), (0, []))
        self.assertEqual(exhaustive_solve([]), (0, []))

        negative = [("N1", -10, -5, 4), ("N2", -5, -1, 6), ("N3", -8, -1, 9)]
        self.assertEqual(greedy_earliest_end(negative), (10, ["N1", "N2"]))
        self.assertEqual(exhaustive_solve(negative), (10, ["N1", "N2"]))

        too_many = [(str(i), i, i + 1, 1) for i in range(5)]
        with self.assertRaisesRegex(ValueError, "小规模"):
            exhaustive_solve(too_many, max_tasks=4)

    def test_greedy_on_sample_and_medium_1k(self):
        from scheduler import solve

        sample = read_tasks(ROOT / "examples/tasks.tsv")
        self.assertEqual(greedy_earliest_end(sample), (11, ["T1", "T2", "T4"]))

        medium = read_tasks(ROOT / "student_data/02_scheduling/medium_1k/tasks.tsv")
        greedy_val, greedy_ids = greedy_earliest_end(medium)
        dp_val, dp_ids = solve(medium)
        self.assertEqual(greedy_val, 9703)
        self.assertEqual(dp_val, 12607)
        self.assert_valid_solution(medium, greedy_val, greedy_ids)
        self.assert_valid_solution(medium, dp_val, dp_ids)

    def test_verify_solution_rejects_invalid_outputs(self):
        sample = read_tasks(ROOT / "examples/tasks.tsv")

        # 合法方案应通过
        verify_solution(sample, 11, ["T1", "T2", "T4"], reported_count=3)

        # 三类必须检出的错误：重复 ID、存在冲突、声明收益与实际收益不符，另含未知 ID 与数量不符
        with self.assertRaisesRegex(ValueError, "重复"):
            verify_solution(sample, 10, ["T1", "T1"])
        with self.assertRaisesRegex(ValueError, "冲突"):
            verify_solution(sample, 13, ["T1", "T3"])
        with self.assertRaisesRegex(ValueError, "冲突"):
            verify_solution(sample, 9, ["T2", "T1"])
        with self.assertRaisesRegex(ValueError, "收益"):
            verify_solution(sample, 99, ["T1", "T2", "T4"])
        with self.assertRaisesRegex(ValueError, "未知"):
            verify_solution(sample, 5, ["UNKNOWN"])
        with self.assertRaisesRegex(ValueError, "数量"):
            verify_solution(sample, 11, ["T1", "T2", "T4"], reported_count=2)

    def test_solver_predecessors_match_linear_scan(self):
        from benchmark_predecessors import build_predecessors, datasets, linear_predecessor
        from scheduler import predecessor_prefixes

        sample = sorted(read_tasks(ROOT / "examples/tasks.tsv"), key=lambda t: (t[2], t[1], t[0]))
        self.assertEqual(predecessor_prefixes(sample), [0, 0, 1, 3])
        for case, starts, ends in datasets():
            with self.subTest(case=case, n=len(starts)):
                ordered = [(str(i), start, ends[i], 1) for i, start in enumerate(starts)]
                self.assertEqual(predecessor_prefixes(ordered),
                                 build_predecessors(starts, ends, linear_predecessor))

    def test_against_exhaustive_search(self):
        from scheduler import solve

        cases = generate_random_cases(DEFAULT_RANDOM_CASES, seed=DEFAULT_SEED)
        self.assertEqual(len(cases), 200)
        greedy_suboptimal_count = 0

        for case_index, tasks in enumerate(cases):
            with self.subTest(case=case_index):
                original = tasks.copy()
                value, ids = solve(tasks)
                ex_value, ex_ids = exhaustive_solve(tasks)
                gr_value, gr_ids = greedy_earliest_end(tasks)

                self.assertEqual(tasks, original)
                self.assertEqual(value, ex_value)
                self.assertEqual(value, exhaustive_value(tasks))
                self.assertLessEqual(gr_value, value)

                self.assert_valid_solution(tasks, value, ids)
                self.assert_valid_solution(tasks, ex_value, ex_ids)
                self.assert_valid_solution(tasks, gr_value, gr_ids)

                if gr_value < value:
                    greedy_suboptimal_count += 1

        self.assertGreater(greedy_suboptimal_count, 0, "随机对拍中应存在贪心严格次优的样例")
