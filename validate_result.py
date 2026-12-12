"""独立校验任务调度结果。

校验输入任务 TSV 与输出结果 TSV，确认任务存在且唯一、数量一致、
按输出顺序区间兼容，并且声明收益等于原始任务收益之和。
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from task_io import read_tasks

OUTPUT_COLUMNS = ["max_value", "selected_count", "selected_ids"]


def verify_solution(tasks, reported_value: int, selected_ids: list[str], reported_count: int | None = None) -> None:
    """校验一份结果，失败时抛出带中文原因的 ValueError。"""
    by_id = {task[0]: task for task in tasks}
    if len(selected_ids) != len(set(selected_ids)):
        raise ValueError("结果包含重复任务 ID")
    unknown = [task_id for task_id in selected_ids if task_id not in by_id]
    if unknown:
        raise ValueError(f"结果包含未知任务 ID: {unknown[0]}")
    if reported_count is not None and reported_count != len(selected_ids):
        raise ValueError(f"任务数量不一致：声明 {reported_count}，实际 {len(selected_ids)}")

    selected = [by_id[task_id] for task_id in selected_ids]
    for previous, current in zip(selected, selected[1:]):
        if previous[2] > current[1]:
            raise ValueError(
                f"任务区间冲突：{previous[0]} [{previous[1]},{previous[2]}) "
                f"与 {current[0]} [{current[1]},{current[2]})"
            )

    actual_value = sum(task[3] for task in selected)
    if reported_value != actual_value:
        raise ValueError(f"收益不一致：声明 {reported_value}，按任务重算为 {actual_value}")


def read_result(path: str | Path) -> tuple[int, int, list[str]]:
    """读取单行结果 TSV，并检查字段、整数和单行约束。"""
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        if reader.fieldnames != OUTPUT_COLUMNS:
            raise ValueError(f"{path}：表头应为 {'、'.join(OUTPUT_COLUMNS)}")
        rows = list(reader)
    if len(rows) != 1:
        raise ValueError(f"{path}：结果应恰好包含一行数据")
    row = rows[0]
    try:
        reported_value = int(row["max_value"])
        reported_count = int(row["selected_count"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{path}：max_value 和 selected_count 应为整数") from exc
    if reported_count < 0:
        raise ValueError(f"{path}：selected_count 不能为负数")
    raw_ids = row["selected_ids"] or ""
    selected_ids = [] if raw_ids == "" else raw_ids.split(",")
    return reported_value, reported_count, selected_ids


def validate_files(tasks_path: str | Path, result_path: str | Path) -> None:
    """读取并校验任务文件与结果文件。"""
    tasks = read_tasks(tasks_path)
    value, count, selected_ids = read_result(result_path)
    verify_solution(tasks, value, selected_ids, reported_count=count)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验任务调度结果 TSV")
    parser.add_argument("--tasks", type=Path, required=True, help="原始任务 TSV")
    parser.add_argument("--result", type=Path, required=True, help="待校验结果 TSV")
    args = parser.parse_args(argv)
    try:
        validate_files(args.tasks, args.result)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"校验失败：{exc}")
        return 1
    print("校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
