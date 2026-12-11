"""成员 3 对照算法、结果校验与小规模随机对拍工具。

提供：
1. 最早结束优先贪心算法（按 (end, start, task_id) 升序）
2. 独立的小规模子集穷举最优求解器
3. 方案合法性与收益核验函数
4. 固定随机种子的小输入生成器与命令行对照演示
"""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path
import random

from task_io import Task, read_tasks


ROOT = Path(__file__).resolve().parent
DEFAULT_SEED = 20261207
DEFAULT_RANDOM_CASES = 200
DEFAULT_MAX_TASKS = 12


def greedy_earliest_end(tasks: list[Task]) -> tuple[int, list[str]]:
    """最早结束时间优先贪心。

    统一按 (end, start, task_id) 升序扫描，允许前一项结束时立即开始下一项。
    返回 (总收益, 按执行顺序排列的原始任务 ID 列表)。
    """
    ordered = sorted(tasks, key=lambda task: (task[2], task[1], task[0]))
    total_value = 0
    selected_ids: list[str] = []
    last_end: int | None = None

    for task_id, start, end, value in ordered:
        if last_end is None or start >= last_end:
            total_value += value
            selected_ids.append(task_id)
            last_end = end

    return total_value, selected_ids


def exhaustive_solve(tasks: list[Task], *, max_tasks: int = 20) -> tuple[int, list[str]]:
    """独立子集穷举最优解，用于小规模输入对拍。

    按 (start, end, task_id) 排序后枚举全部子集，逐一独立检查区间兼容性，
    不依赖动态规划或二分前驱。
    """
    if len(tasks) > max_tasks:
        raise ValueError(f"子集穷举仅用于小规模输入（n <= {max_tasks}），当前 n={len(tasks)}")

    ordered = sorted(tasks, key=lambda task: (task[1], task[2], task[0]))
    best_value = 0
    best_ids: list[str] = []

    for size in range(1, len(ordered) + 1):
        for group in combinations(ordered, size):
            if all(a[2] <= b[1] for a, b in zip(group, group[1:])):
                value = sum(task[3] for task in group)
                if value > best_value:
                    best_value = value
                    best_ids = [task[0] for task in group]

    return best_value, best_ids


def exhaustive_value(tasks: list[Task], *, max_tasks: int = 20) -> int:
    """返回子集穷举所得的最大收益。"""
    return exhaustive_solve(tasks, max_tasks=max_tasks)[0]


def verify_solution(
    tasks: list[Task],
    reported_value: int,
    selected_ids: list[str],
    *,
    reported_count: int | None = None,
) -> None:
    """按原始任务表独立校验方案：数量、ID 存在性与唯一性、区间兼容性和收益总和。"""
    if reported_count is not None and reported_count != len(selected_ids):
        raise ValueError(f"声明数量 {reported_count} 与实际 ID 数量 {len(selected_ids)} 不符")

    by_id = {task[0]: task for task in tasks}
    seen: set[str] = set()
    selected: list[Task] = []

    for task_id in selected_ids:
        if task_id in seen:
            raise ValueError(f"方案中存在重复 ID：{task_id!r}")
        if task_id not in by_id:
            raise ValueError(f"方案中存在未知 ID：{task_id!r}")
        seen.add(task_id)
        selected.append(by_id[task_id])

    for prev, curr in zip(selected, selected[1:]):
        if prev[2] > curr[1]:
            raise ValueError(
                f"任务存在冲突或顺序有误：{prev[0]} [{prev[1]}, {prev[2]}) 与 "
                f"{curr[0]} [{curr[1]}, {curr[2]})"
            )

    actual_value = sum(task[3] for task in selected)
    if actual_value != reported_value:
        raise ValueError(f"声明收益 {reported_value} 与重算收益 {actual_value} 不符")


def generate_random_cases(
    count: int = DEFAULT_RANDOM_CASES,
    *,
    seed: int = DEFAULT_SEED,
    max_tasks: int = DEFAULT_MAX_TASKS,
) -> list[list[Task]]:
    """生成固定种子的随机小规模任务列表，每组含 0..max_tasks 项任务。"""
    rng = random.Random(seed)
    cases: list[list[Task]] = []
    for _ in range(count):
        tasks: list[Task] = []
        for i in range(rng.randrange(max_tasks + 1)):
            start = rng.randint(-3, 12)
            duration = rng.randint(1, 6)
            value = rng.randint(1, 15)
            tasks.append((str(i), start, start + duration, value))
        cases.append(tasks)
    return cases


def _format_ids(ids: list[str], limit: int = 8) -> str:
    if not ids:
        return "(空)"
    if len(ids) <= limit:
        return ",".join(ids)
    return ",".join(ids[:limit]) + f",... (共 {len(ids)} 项)"


def run_demo(*, include_formal: bool = False) -> None:
    """运行反例对照、200 组固定种子对拍，以及可选的五组正式数据贪心对照。"""
    from scheduler import solve

    print("=== 1. 小样例与贪心反例对照 ===")
    small_inputs = [
        ("四任务样例", ROOT / "examples/tasks.tsv"),
        ("贪心反例", ROOT / "student_data/02_scheduling/greedy_counterexample.tsv"),
    ]
    for label, path in small_inputs:
        tasks = read_tasks(path)
        dp_val, dp_ids = solve(tasks)
        ex_val, ex_ids = exhaustive_solve(tasks)
        gr_val, gr_ids = greedy_earliest_end(tasks)
        verify_solution(tasks, dp_val, dp_ids)
        verify_solution(tasks, ex_val, ex_ids)
        verify_solution(tasks, gr_val, gr_ids)
        loss_pct = (dp_val - gr_val) / dp_val * 100 if dp_val else 0.0
        print(
            f"{label} ({path.relative_to(ROOT)}): "
            f"DP={dp_val} [{_format_ids(dp_ids)}] | "
            f"穷举={ex_val} [{_format_ids(ex_ids)}] | "
            f"贪心={gr_val} [{_format_ids(gr_ids)}] | "
            f"贪心相对损失={loss_pct:.2f}%"
        )

    print(
        f"\n=== 2. 固定种子随机对拍（seed={DEFAULT_SEED}, "
        f"{DEFAULT_RANDOM_CASES} 组, n=0..{DEFAULT_MAX_TASKS}）==="
    )
    cases = generate_random_cases()
    greedy_strictly_worse = 0
    max_loss_pct = 0.0
    for idx, tasks in enumerate(cases):
        dp_val, dp_ids = solve(tasks)
        ex_val, ex_ids = exhaustive_solve(tasks)
        gr_val, gr_ids = greedy_earliest_end(tasks)
        verify_solution(tasks, dp_val, dp_ids)
        verify_solution(tasks, ex_val, ex_ids)
        verify_solution(tasks, gr_val, gr_ids)
        if dp_val != ex_val:
            raise AssertionError(f"第 {idx} 组对拍不一致：DP={dp_val}, 穷举={ex_val}")
        if gr_val > dp_val:
            raise AssertionError(f"第 {idx} 组异常：贪心 {gr_val} > 最优 {dp_val}")
        if gr_val < dp_val:
            greedy_strictly_worse += 1
            max_loss_pct = max(max_loss_pct, (dp_val - gr_val) / dp_val * 100)

    print(
        f"全部 {len(cases)} 组随机小输入通过：DP 与穷举最优收益 100% 一致，方案全部合法。"
    )
    print(
        f"其中最早结束贪心在 {greedy_strictly_worse}/{len(cases)} 组中严格低于最优解，"
        f"单组最大相对损失 {max_loss_pct:.2f}%。"
    )

    if include_formal:
        print("\n=== 3. 五组正式数据贪心与 DP 收益核对 ===")
        formal_inputs = [
            "medium_1k",
            "large_10k",
            "stress_100k",
            "dense_10k",
            "sparse_10k",
        ]
        for name in formal_inputs:
            path = ROOT / "student_data/02_scheduling" / name / "tasks.tsv"
            tasks = read_tasks(path)
            dp_val, dp_ids = solve(tasks)
            gr_val, gr_ids = greedy_earliest_end(tasks)
            verify_solution(tasks, dp_val, dp_ids)
            verify_solution(tasks, gr_val, gr_ids)
            loss_pct = (dp_val - gr_val) / dp_val * 100 if dp_val else 0.0
            print(
                f"{name:11s} (n={len(tasks):6d}): "
                f"DP={dp_val:9d} (选 {len(dp_ids):5d} 项) | "
                f"贪心={gr_val:9d} (选 {len(gr_ids):5d} 项) | "
                f"贪心相对损失={loss_pct:.2f}%"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="成员 3：贪心对照、子集穷举与随机对拍")
    parser.add_argument(
        "--formal",
        action="store_true",
        help="同时在五组正式数据上对比贪心与 DP 收益并校验方案合法性",
    )
    args = parser.parse_args(argv)
    run_demo(include_formal=args.formal)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
