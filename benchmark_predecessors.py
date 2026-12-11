"""在同一份有序任务上比较两种前驱查找方法。"""

import csv
import platform
import sys
from bisect import bisect_right
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from task_io import read_tasks


ROOT = Path(__file__).resolve().parent
REPEATS = 5


def linear_predecessor(ends, start, stop):
    """在 [0, stop) 内从右向左查找，返回可直接索引 dp 的前缀长度。"""
    for j in range(stop - 1, -1, -1):
        if ends[j] <= start:
            return j + 1
    return 0


def binary_predecessor(ends, start, stop):
    return bisect_right(ends, start, 0, stop)


def build_predecessors(starts, ends, find):
    return [find(ends, start, k) for k, start in enumerate(starts)]


class ProbeCounter:
    """本实验中每一次 ends[j] 的读取对应一次端点比较。"""

    def __init__(self, ends):
        self.ends = ends
        self.probes = 0

    def __len__(self):
        return len(self.ends)

    def __getitem__(self, index):
        self.probes += 1
        return self.ends[index]


def datasets():
    for n in (100, 500, 1000):
        ends = list(range(1, n + 1))
        yield "chain", list(range(n)), ends
        yield "overlap", [0] * n, ends
    tasks = read_tasks(ROOT / "student_data/02_scheduling/medium_1k/tasks.tsv")
    tasks.sort(key=lambda task: (task[2], task[1], task[0]))
    yield "medium_1k", [task[1] for task in tasks], [task[2] for task in tasks]


def measure(case, starts, ends):
    methods = [("linear", linear_predecessor), ("bisect_right", binary_predecessor)]
    counts = {}
    timings = {name: [] for name, _ in methods}
    expected = build_predecessors(starts, ends, linear_predecessor)

    for name, find in methods:
        counted = ProbeCounter(ends)
        if build_predecessors(starts, counted, find) != expected:
            raise ValueError(f"{case} n={len(starts)}：{name} 前驱数组不一致")
        counts[name] = counted.probes
        build_predecessors(starts, ends, find)  # 用普通列表预热一次

    for run in range(REPEATS):
        order = methods if run % 2 == 0 else reversed(methods)
        for name, find in order:
            begin = perf_counter_ns()
            result = build_predecessors(starts, ends, find)
            elapsed = perf_counter_ns() - begin
            if result != expected:
                raise ValueError(f"{case} n={len(starts)}：{name} 计时运行结果有误")
            timings[name].append(elapsed)

    for name, _ in methods:
        times = timings[name]
        yield [case, len(starts), name, counts[name], int(median(times)), *times]


def main():
    rows = [row for case, starts, ends in datasets() for row in measure(case, starts, ends)]
    output = ROOT / "results/predecessors.tsv"
    output.parent.mkdir(exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["case", "n", "method", "comparisons", "median_ns",
                         *(f"run_{i}_ns" for i in range(1, REPEATS + 1)),
                         "python", "platform"])
        for row in rows:
            writer.writerow([*row, sys.version.split()[0], platform.platform()])
    print(f"前驱数组逐项一致，已写入 {len(rows)} 行实验记录：{output}")


if __name__ == "__main__":
    main()
