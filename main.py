import argparse
import csv
import sys
from pathlib import Path

from task_io import read_tasks, write_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="带收益的单设备任务调度")
    commands = parser.add_subparsers(dest="command", required=True)
    schedule = commands.add_parser("schedule", help="选择总收益最大的兼容任务")
    schedule.add_argument("--tasks", type=Path, required=True, help="输入任务 TSV")
    schedule.add_argument("--out", type=Path, required=True, help="输出结果 TSV")
    args = parser.parse_args(argv)

    try:
        tasks = read_tasks(args.tasks)
        if args.out.exists() and args.out.samefile(args.tasks):
            raise ValueError("输入和输出指向同一文件，请另选 --out 路径")

        # 延迟导入，方便在两个分支合并之前单独调试命令行和输入格式。
        try:
            from scheduler import solve
        except ModuleNotFoundError as exc:
            if exc.name != "scheduler":
                raise
            print("缺少 scheduler.py，请先接入成员 2 的 solve(tasks)。", file=sys.stderr)
            return 1

        max_value, selected_ids = solve(tasks)
        write_result(args.out, max_value, selected_ids)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"调度失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
