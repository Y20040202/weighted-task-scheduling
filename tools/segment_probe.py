# -*- coding: utf-8 -*-
"""分段耗时测量：分别给读取、求解、写出计时。

main.py 没有分段上报接口，这里直接 import task_io / scheduler 来测。

    python tools/segment_probe.py --repeat 5
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "student_data" / "02_scheduling"
DATASETS = ["medium_1k", "large_10k", "stress_100k", "dense_10k", "sparse_10k"]
EXPECTED = {
    "medium_1k": 12_607, "large_10k": 124_839, "stress_100k": 1_253_115,
    "dense_10k": 21_867, "sparse_10k": 503_480,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="all")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--out", default="results_official")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(ROOT))
    import scheduler  # noqa: PLC0415
    import task_io  # noqa: PLC0415

    datasets = DATASETS if args.datasets == "all" else [d.strip() for d in args.datasets.split(",")]
    outdir = (ROOT / args.out).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    rows = []
    for name in datasets:
        tasks_path = DATA_ROOT / name / "tasks.tsv"
        out_path = outdir / name / "_segment_out.tsv"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        # 预热一次，排除首次运行的文件缓存影响
        tasks = task_io.read_tasks(tasks_path)
        value, ids = scheduler.solve(tasks)
        task_io.write_result(out_path, value, ids)

        reads, solves, writes = [], [], []
        scratch = [out_path]
        for k in range(args.repeat):
            # 每轮换文件名，避免同名目标被杀毒扫描占用导致 replace 失败
            target = outdir / name / f"_seg_{k}.tsv"
            scratch.append(target)
            t0 = time.perf_counter()
            tasks = task_io.read_tasks(tasks_path)
            t1 = time.perf_counter()
            value, ids = scheduler.solve(tasks)
            t2 = time.perf_counter()
            try:
                task_io.write_result(target, value, ids)
            except OSError as exc:
                print(f"  [write 失败] {name} 第 {k + 1} 轮：{exc}", flush=True)
                continue
            t3 = time.perf_counter()
            reads.append(t1 - t0)
            solves.append(t2 - t1)
            writes.append(t3 - t2)

        for path in scratch:
            if path.exists():
                path.unlink()

        expected = EXPECTED.get(name)
        row = {
            "dataset": name,
            "tasks": len(tasks),
            "max_value": value,
            "expected": expected,
            "read_s": statistics.median(reads),
            "solve_s": statistics.median(solves),
            "write_s": statistics.median(writes),
            "total_s": statistics.median(reads) + statistics.median(solves) + statistics.median(writes),
        }
        rows.append(row)
        flag = "" if expected in (None, value) else "  <-- 与参照值不一致"
        print(f"{name:<13} n={row['tasks']:>7,}  read={row['read_s']:.4f}s  "
              f"solve={row['solve_s']:.4f}s  write={row['write_s']:.4f}s  "
              f"total={row['total_s']:.4f}s  value={value}{flag}", flush=True)

    csv_path = outdir / "segments.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.6f}" if isinstance(v, float) else v) for k, v in row.items()})
    print(f"\n写入 {csv_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
