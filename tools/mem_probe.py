# -*- coding: utf-8 -*-
"""内存峰值探针：用 tracemalloc 测读取到写出期间的 Python 分配峰值。

tracemalloc 会明显拖慢执行，所以单独起一个进程跑，不和计时混在一起。

    python tools/mem_probe.py --tasks <tasks.tsv> --module-file scheduler.py --out mem.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location(f"probe_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"无法导入模块：{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--module-file", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    module_path = Path(args.module_file).resolve()
    # 必须在导入前把模块所在目录放进 sys.path：官方 scheduler.py 顶层就 import task_io
    sys.path.insert(0, str(module_path.parent))
    module = load_module(module_path)

    if not hasattr(module, "solve"):
        raise SystemExit(f"{module_path} 未提供 solve(tasks) 接口")

    # 解析器要和求解器配套：scheduler.solve 收元组，参考实现收 Task 数据类
    if hasattr(module, "parse_tasks"):
        parse_tasks = module.parse_tasks
        parser_source = str(module_path)
    else:
        try:
            import task_io  # noqa: PLC0415
            parse_tasks = task_io.read_tasks
            parser_source = str(module_path.parent / "task_io.py")
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from ref_solver import parse_tasks
            parser_source = "tools/ref_solver.py (fallback)"

    tracemalloc.start()
    t0 = time.perf_counter()
    tasks = parse_tasks(args.tasks)
    max_value, ids = module.solve(tasks)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.tsv"
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("max_value\tselected_count\tselected_ids\n")
            fh.write(f"{max_value}\t{len(ids)}\t{','.join(ids)}\n")
    elapsed = time.perf_counter() - t0
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    payload = {
        "module": str(module_path.relative_to(module_path.parents[1])) if len(module_path.parents) > 1 else str(module_path),
        "parser": parser_source,
        "tasks": len(tasks),
        "max_value": max_value,
        "selected_count": len(ids),
        "peak_mib": round(peak / (1024 * 1024), 3),
        "seconds_under_tracer": round(elapsed, 4),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
