"""在干净输出目录中复现成员 5 的五组正式数据校验。"""
from __future__ import annotations

import csv
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT / "student_data" / "02_scheduling"
RUN_ROOT = ROOT / "work" / "member5_repro"
LOG_PATH = ROOT / "logs" / "member5_runs.tsv"
GROUPS = ("medium_1k", "dense_10k", "large_10k", "sparse_10k", "stress_100k")


def run(command: list[str]) -> tuple[float, str]:
    started = time.perf_counter()
    child_env = os.environ.copy()
    # Keep subprocess diagnostics readable even when Windows uses a legacy code page.
    child_env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
        env=child_env,
    )
    elapsed = time.perf_counter() - started
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if completed.returncode:
        raise RuntimeError(f"命令失败（{completed.returncode}）：{' '.join(command)}\n{output}")
    return elapsed, output


def main() -> int:
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str | int]] = []
    for group in GROUPS:
        tasks = DATA_ROOT / group / "tasks.tsv"
        if not tasks.is_file():
            raise FileNotFoundError(f"缺少正式数据：{tasks}")
        result = RUN_ROOT / f"{group}.tsv"
        solve_seconds, _ = run([sys.executable, "main.py", "schedule", "--tasks", str(tasks), "--out", str(result)])
        verify_seconds, message = run([sys.executable, "validate_result.py", "--tasks", str(tasks), "--result", str(result)])
        with result.open(encoding="utf-8-sig", newline="") as source:
            record = next(csv.DictReader(source, delimiter="\t"))
        with tasks.open(encoding="utf-8-sig") as source:
            task_count = max(0, sum(1 for _ in source) - 1)
        rows.append({
            "dataset": group,
            "task_count": task_count,
            "max_value": record["max_value"],
            "selected_count": record["selected_count"],
            "solve_seconds": f"{solve_seconds:.6f}",
            "verify_seconds": f"{verify_seconds:.6f}",
            "status": message,
        })

    with LOG_PATH.open("w", encoding="utf-8", newline="") as output:
        fields = ["dataset", "task_count", "max_value", "selected_count", "solve_seconds", "verify_seconds", "status"]
        writer = csv.DictWriter(output, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"All five datasets passed validation. Log: {LOG_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
