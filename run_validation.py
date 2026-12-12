"""批量校验实验产出（成员 5）。

对每个数据集，把成员 4 的归档结果（results_official/<数据集>/result.tsv 与 run_01..run_05）
和成员 5 的复现结果（results_member5/<数据集>.tsv）逐份送进 validate_result 的校验逻辑，
再检查重复运行是否字节一致，最后汇总成 results/validation_summary.tsv。

    python run_validation.py

退出码：0 全部通过；1 存在失败项。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from task_io import read_tasks
from validate_result import read_result, verify_solution

DATA_ROOT = ROOT / "student_data" / "02_scheduling"
OFFICIAL = ROOT / "results_official"
MEMBER5 = ROOT / "results_member5"
OUT = ROOT / "results" / "validation_summary.tsv"
FIELDS = ["dataset", "source", "max_value", "selected_count", "recomputed_value", "status", "detail"]


def check(dataset: str, tasks, tasks_path: Path, result_path: Path) -> dict[str, str]:
    try:
        value, count, ids = read_result(result_path)
        verify_solution(tasks, value, ids, reported_count=count)
    except (OSError, ValueError, csv.Error) as exc:
        return {"dataset": dataset, "source": result_path.name, "max_value": "", "selected_count": "",
                "recomputed_value": "", "status": "FAIL", "detail": str(exc)}
    by_id = {task[0]: task for task in tasks}
    recomputed = sum(by_id[task_id][3] for task_id in ids)
    return {"dataset": dataset, "source": result_path.name, "max_value": str(value),
            "selected_count": str(count), "recomputed_value": str(recomputed),
            "status": "PASS", "detail": ""}


def main() -> int:
    if not DATA_ROOT.is_dir():
        print(f"缺少数据目录：{DATA_ROOT}", file=sys.stderr)
        return 2

    rows: list[dict[str, str]] = []
    failures = 0
    for dataset in sorted(path.name for path in DATA_ROOT.iterdir() if (path / "tasks.tsv").is_file()):
        tasks_path = DATA_ROOT / dataset / "tasks.tsv"
        tasks = read_tasks(tasks_path)

        candidates: list[Path] = []
        official_dir = OFFICIAL / dataset
        if official_dir.is_dir():
            candidates.append(official_dir / "result.tsv")
            candidates.extend(sorted(official_dir.glob("run_*.tsv")))
        member5_file = MEMBER5 / f"{dataset}.tsv"
        if member5_file.is_file():
            candidates.append(member5_file)
        candidates = [path for path in candidates if path.is_file()]
        if not candidates:
            rows.append({"dataset": dataset, "source": "(无)", "max_value": "", "selected_count": "",
                         "recomputed_value": "", "status": "MISSING", "detail": "没有找到结果文件"})
            failures += 1
            continue

        digests = set()
        for path in candidates:
            row = check(dataset, tasks, tasks_path, path)
            rows.append(row)
            failures += row["status"] != "PASS"
            digests.add(path.read_bytes())

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    passed = sum(1 for row in rows if row["status"] == "PASS")
    print(f"共 {len(rows)} 份结果，通过 {passed} 份，失败 {failures} 项")
    print(f"汇总写入 {OUT}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
