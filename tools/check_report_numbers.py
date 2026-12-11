"""交叉核对：报告中的数字与仓库里的原始记录是否一致。

用法（仓库根目录）：
    python tools/check_report_numbers.py

核对内容：
  1. 报告表 4-2 的每行数字 ← summary.csv
  2. 报告表 5-4 的收益与选中数 ← summary.csv
  3. 报告复现表的耗时 ← logs/member5_runs.tsv
  4. 35 份批量核验结果 ← results/validation_summary.tsv
  5. 关键结论性表述是否出现在正文

退出码：0 全部一致；1 存在不一致。
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "报告_任务调度与结果核验.md"
SUMMARY = ROOT / "results_official" / "summary.csv"
VALIDATION = ROOT / "results" / "validation_summary.tsv"
LOGS = ROOT / "logs" / "member5_runs.tsv"


def num(text: str):
    cleaned = re.sub(r"[^\d.\-]", "", text.replace(" ", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


def close(shown: str, raw: str, tol: float = 0.02, floor: float = 0.005) -> bool:
    value = num(shown)
    target = float(raw)
    return value is not None and abs(value - target) <= max(tol * abs(target), floor)


def main() -> int:
    for path in (MD, SUMMARY, VALIDATION, LOGS):
        if not path.is_file():
            print(f"缺少文件：{path}", file=sys.stderr)
            return 2

    with SUMMARY.open(encoding="utf-8-sig", newline="") as handle:
        summary = {row["dataset"]: row for row in csv.DictReader(handle)}
    with LOGS.open(encoding="utf-8-sig", newline="") as handle:
        logs = {row["dataset"]: row for row in csv.DictReader(handle, delimiter="\t")}
    with VALIDATION.open(encoding="utf-8-sig", newline="") as handle:
        validations = list(csv.DictReader(handle, delimiter="\t"))

    text = MD.read_text(encoding="utf-8")
    fails: list[str] = []
    checked = 0

    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        name = cells[0]
        source = summary.get(name)
        if not source:
            continue

        if len(cells) == 9:  # 4.2 规模实验表
            pairs = [("任务数", cells[1], source["tasks"]),
                     ("重叠峰值", cells[2], source["peak_concurrency"]),
                     ("DP收益", cells[3], source["max_value"]),
                     ("贪心收益", cells[4], source["greedy_value"]),
                     ("贪心损失", cells[5], source["greedy_gap_pct"]),
                     ("端到端", cells[6], source["median_s"]),
                     ("进程内", cells[7], source["median_inproc_s"]),
                     ("分配峰值", cells[8], source["peak_mem_mib"])]
            for label, shown, raw in pairs:
                checked += 1
                if not close(shown, raw):
                    fails.append(f"{name} {label}: 报告 {shown!r} vs 原始 {raw}")

        elif len(cells) in (6, 7):  # 5.4 核验结果表（合并后为 7 列）
            checked += 2
            if not close(cells[4], source["max_value"]):
                fails.append(f"{name} DP收益: {cells[4]} vs {source['max_value']}")
            if num(cells[5]) != float(source["selected_count"]):
                fails.append(f"{name} 选中数: {cells[5]} vs {source['selected_count']}")

        elif len(cells) == 4:  # 5.4 复现日志表
            checked += 2
            log = logs.get(name)
            if not log:
                fails.append(f"{name}: 日志缺少该数据集")
            else:
                if not close(cells[1], log["solve_seconds"]):
                    fails.append(f"{name} 求解耗时: {cells[1]} vs 日志 {log['solve_seconds']}")
                if not close(cells[2], log["verify_seconds"]):
                    fails.append(f"{name} 校验耗时: {cells[2]} vs 日志 {log['verify_seconds']}")

    checked += 1
    if len(validations) != 35 or any(row["status"] != "PASS" for row in validations):
        fails.append(f"validation_summary: {len(validations)} 行，"
                     f"非 PASS {sum(row['status'] != 'PASS' for row in validations)}")

    for keyword in ("O(n log n)", "O(n)", "200/200", "26 项", "35 份", "72.73%", "23.03%", "伪代码"):
        checked += 1
        if keyword not in text:
            fails.append(f"正文缺少关键内容：{keyword}")

    print(f"核对 {checked} 项，失败 {len(fails)} 项")
    for item in fails:
        print("  ✗", item)
    print("全部一致" if not fails else "存在不一致")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
