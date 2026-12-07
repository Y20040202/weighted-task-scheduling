import csv
import random
import subprocess
import sys
import unittest
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from task_io import read_tasks


ROOT = Path(__file__).resolve().parents[1]


def exhaustive_value(tasks):
    ordered = sorted(tasks, key=lambda t: t[1])
    best = 0
    for size in range(1, len(ordered) + 1):
        for group in combinations(ordered, size):
            if all(a[2] <= b[1] for a, b in zip(group, group[1:])):
                best = max(best, sum(task[3] for task in group))
    return best


class ScheduleTests(unittest.TestCase):
    def assert_valid_solution(self, tasks, value, ids):
        by_id = {t[0]: t for t in tasks}
        self.assertEqual(len(ids), len(set(ids)), "存在重复 ID")
        self.assertTrue(all(task_id in by_id for task_id in ids), "存在未知 ID")
        selected = [by_id[task_id] for task_id in ids]
        self.assertTrue(all(a[2] <= b[1] for a, b in zip(selected, selected[1:])),
                        "任务相互冲突或执行顺序有误")
        self.assertEqual(sum(t[3] for t in selected), value)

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
            ([], 0, []),
            ([("alone", -2, 0, 5)], 5, ["alone"]),
            ([("A", 0, 2, 3), ("B", 2, 3, 4)], 7, ["A", "B"]),
            ([("A", 0, 3, 4), ("B", 1, 4, 9), ("C", 2, 5, 3)], 9, ["B"]),
            ([("A", 0, 2, 5), ("B", 0, 4, 6), ("C", 2, 5, 6)], 11, ["A", "C"]),
            ([("T4", 5, 6, 2), ("T2", 3, 5, 4), ("T1", 0, 3, 5), ("T3", 0, 5, 8)],
             11, ["T1", "T2", "T4"]),
        ]
        for tasks, value, ids in cases:
            with self.subTest(tasks=tasks):
                original = tasks.copy()
                self.assertEqual(solve(tasks), (value, ids))
                self.assertEqual(tasks, original)

    def test_multiple_optima(self):
        from scheduler import solve

        tasks = [("A", 0, 2, 5), ("B", 0, 2, 5)]
        value, ids = solve(tasks)
        self.assertEqual(value, 5)
        self.assert_valid_solution(tasks, value, ids)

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

        rng = random.Random(20261207)
        for case in range(200):
            tasks = []
            for i in range(rng.randrange(13)):
                start = rng.randint(-3, 12)
                tasks.append((str(i), start, start + rng.randint(1, 6), rng.randint(1, 15)))
            with self.subTest(case=case):
                value, ids = solve(tasks)
                self.assertEqual(value, exhaustive_value(tasks))
                self.assert_valid_solution(tasks, value, ids)
