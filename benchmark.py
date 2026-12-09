#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成员 4：性能与分布实验批跑脚本。

用法：
    python benchmark.py --solver official
    python benchmark.py --datasets dense_10k,large_10k,sparse_10k
产出写入 --out 指定的目录，默认 results/。
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import platform
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT / "student_data" / "02_scheduling"

# 参照值：(任务数, 最大收益, 贪心收益, 同时进行峰值)
REFERENCE: Dict[str, Tuple[int, int, int, int]] = {
    "medium_1k": (1_000, 12_607, 9_703, 38),
    "large_10k": (10_000, 124_839, 100_552, 32),
    "stress_100k": (100_000, 1_253_115, 1_008_134, 37),
    "dense_10k": (10_000, 21_867, 16_339, 357),
    "sparse_10k": (10_000, 503_480, 445_047, 7),
}
ALL_DATASETS = ["medium_1k", "large_10k", "stress_100k", "dense_10k", "sparse_10k"]
SCALE_ORDER = ["medium_1k", "large_10k", "stress_100k"]        # mixed 的 1k / 10k / 100k
DIST_ORDER = ["dense_10k", "large_10k", "sparse_10k"]          # 同为 10k 的三种分布
DIST_LABEL = {"dense_10k": "dense", "large_10k": "mixed", "sparse_10k": "sparse"}


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def log(msg: str) -> None:
    """进度与结果统一走 stdout，并立即 flush。

    不用 stderr：PyCharm/VSCode 等 IDE 会把 stderr 整段标红，正常进度会被误看成报错。
    统一到单一流后也不会出现 stdout/stderr 缓冲不同步导致的输出乱序；
    真正的异常栈仍由 Python 打到 stderr，如实显示为红色。
    """
    print(msg, flush=True)


def read_tsv(path: Path) -> List[List[str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return [line.split("\t") for line in fh.read().splitlines() if line != ""]


def task_index(path: Path) -> Dict[str, Tuple[int, int, int]]:
    """把输入表读成 {task_id: (start, end, value)}，用于独立复核输出。"""
    rows = read_tsv(path)
    index: Dict[str, Tuple[int, int, int]] = {}
    for row in rows[1:]:
        if len(row) != 4:
            continue
        index[row[0]] = (int(row[1]), int(row[2]), int(row[3]))
    return index


def fmt(value: Optional[float], digits: int = 3) -> str:
    return "" if value is None else f"{value:.{digits}f}"


# --------------------------------------------------------------------------- #
# 输出校验
# --------------------------------------------------------------------------- #
def verify_result(result_path: Path, index: Dict[str, Tuple[int, int, int]],
                  expected_value: Optional[int] = None) -> Dict[str, object]:
    """按原始任务表核对输出：格式、ID 存在且唯一、区间兼容、收益可重算。"""
    errors: List[str] = []
    rows = read_tsv(result_path)

    if not rows:
        return {"ok": False, "errors": ["输出文件为空"], "max_value": None,
                "selected_count": None, "ids": []}

    if rows[0] != ["max_value", "selected_count", "selected_ids"]:
        errors.append(f"表头不符：{rows[0]}")
    if len(rows) != 2:
        errors.append(f"应有 1 行表头 + 1 行结果，实际 {len(rows)} 行")

    body = rows[1] if len(rows) > 1 else []
    if len(body) != 3:
        errors.append(f"结果行应有 3 列，实际 {len(body)} 列")
        return {"ok": False, "errors": errors, "max_value": None,
                "selected_count": None, "ids": []}

    try:
        declared = int(body[0])
        count = int(body[1])
    except ValueError:
        return {"ok": False, "errors": errors + [f"前两列不是整数：{body[:2]}"],
                "max_value": None, "selected_count": None, "ids": []}

    ids = [x for x in body[2].split(",") if x] if body[2] else []

    if count != len(ids):
        errors.append(f"selected_count={count} 与 ID 个数 {len(ids)} 不一致")

    unknown = [i for i in ids if i not in index]
    if unknown:
        errors.append(f"输出包含输入中不存在的 ID：{unknown[:5]}")

    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"输出 ID 重复：{dupes[:5]}")

    total = 0
    spans: List[Tuple[int, int]] = []
    for task_id in ids:
        if task_id not in index:
            continue
        start, end, value = index[task_id]
        spans.append((start, end))
        total += value

    spans.sort()
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        if s2 < e1:
            errors.append(f"区间冲突：[{s1},{e1}) 与 [{s2},{e2})")
            break

    if total != declared:
        errors.append(f"声明的 max_value={declared}，按原始表重算为 {total}")

    if expected_value is not None and declared != expected_value:
        errors.append(f"max_value={declared} 与参照值 {expected_value} 不一致")

    return {
        "ok": not errors,
        "errors": errors,
        "max_value": declared,
        "selected_count": len(ids),
        "ids": ids,
        "recomputed": total,
    }


# --------------------------------------------------------------------------- #
# 求解器调用
# --------------------------------------------------------------------------- #
@dataclass
class Solver:
    name: str
    cmd: List[str]
    supports_timing: bool


def resolve_solver(mode: str, override: Optional[str]) -> Solver:
    if override:
        cmd = shlex.split(override)
        main_py = ROOT / "main.py"
        supports = main_py.exists() and "--timing-out" in main_py.read_text(
            encoding="utf-8", errors="replace")
        return Solver("custom", cmd, supports)

    if mode == "official":
        main_py = ROOT / "main.py"
        if not main_py.exists():
            raise SystemExit(
                "main.py 不存在，请先接入正式求解器。\n"
                "也可以用 --solver reference 先跑参考实现。"
            )
        supports = "--timing-out" in main_py.read_text(encoding="utf-8", errors="replace")
        return Solver("official", [sys.executable, "main.py", "schedule"], supports)

    if mode == "reference":
        ref = ROOT / "tools" / "ref_main.py"
        if not ref.exists():
            raise SystemExit("找不到 tools/ref_main.py，无法使用参考实现。")
        return Solver("reference", [sys.executable, "tools/ref_main.py", "schedule"], True)

    # auto：有 main.py 就用正式入口，否则退回参考实现
    return resolve_solver("official" if (ROOT / "main.py").exists() else "reference", None)


@dataclass
class RunRecord:
    dataset: str
    run: int
    wall_s: float
    segments: Dict[str, float] = field(default_factory=dict)


def run_solver(solver: Solver, tasks_path: Path, out_path: Path,
               timing_path: Optional[Path]) -> RunRecord:
    argv = list(solver.cmd) + ["--tasks", str(tasks_path), "--out", str(out_path)]
    if timing_path is not None and solver.supports_timing:
        argv += ["--timing-out", str(timing_path)]

    if out_path.exists():
        out_path.unlink()

    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    wall = time.perf_counter() - t0

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(
            f"求解器返回非零退出码 {proc.returncode}\n命令：{' '.join(argv)}\n"
            f"输出：{detail[:2000]}"
        )

    segments: Dict[str, float] = {}
    if timing_path is not None and timing_path.exists():
        try:
            payload = json.loads(timing_path.read_text(encoding="utf-8"))
            segments = {k: float(v) for k, v in payload.items()
                        if isinstance(v, (int, float)) and k != "tasks"}
        except (json.JSONDecodeError, OSError):
            segments = {}

    return RunRecord(Path(out_path).parent.name, 0, wall, segments)


def inproc_seconds(rec: RunRecord) -> Optional[float]:
    """进程内总耗时；求解器没有上报分段时返回 None。"""
    if not rec.segments:
        return None
    if "total" in rec.segments:
        return rec.segments["total"]
    return sum(rec.segments.values())


def probe_memory(module_file: Path, tasks_path: Path, out_path: Path) -> Optional[dict]:
    probe = ROOT / "tools" / "mem_probe.py"
    if not probe.exists() or not module_file.exists():
        return None
    argv = [sys.executable, str(probe), "--tasks", str(tasks_path),
            "--module-file", str(module_file), "--out", str(out_path)]
    proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        log(f"  [内存探针失败] {(proc.stderr or '').strip()[:300]}")
        return None
    try:
        return json.loads(out_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def greedy_value(tasks_path: Path) -> Tuple[Optional[int], str]:
    """算贪心收益用于对照，优先用 baselines.py，缺失时退回 tools/ 里的实现。"""
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tools"))

    # 官方实现：任务是 (id, start, end, value) 元组
    try:
        import task_io  # noqa: PLC0415
        import baselines  # noqa: PLC0415

        greedy = (getattr(baselines, "greedy_earliest_end", None)
                  or getattr(baselines, "greedy_earliest_finish", None))
        if greedy is not None:
            value, _ = greedy(task_io.read_tasks(tasks_path))
            return int(value), "baselines.py"
    except Exception:
        pass

    # 参考实现：任务是 Task 数据类
    try:
        from ref_baselines import greedy_earliest_finish  # noqa: PLC0415
        from ref_solver import parse_tasks  # noqa: PLC0415

        value, _ = greedy_earliest_finish(parse_tasks(tasks_path))
        return int(value), "tools/ref_baselines.py"
    except Exception as exc:
        log(f"  [贪心对照不可用] {exc}")
        return None, "unavailable"


# --------------------------------------------------------------------------- #
# 出图
# --------------------------------------------------------------------------- #
_CJK_FONT: Optional[str] = None


def setup_font() -> bool:
    global _CJK_FONT
    try:
        from matplotlib import font_manager, rcParams
    except ImportError:
        return False
    names = {f.name for f in font_manager.fontManager.ttflist}
    for candidate in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC"):
        if candidate in names:
            rcParams["font.sans-serif"] = [candidate]
            rcParams["axes.unicode_minus"] = False
            _CJK_FONT = candidate
            return True
    return False


def L(cn: str, en: str) -> str:
    return cn if _CJK_FONT else en


def make_figures(rows: Sequence[dict], outdir: Path) -> List[Path]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        log("  [跳过绘图] 未安装 matplotlib，先执行：")
        log(f"      {sys.executable} -m pip install matplotlib")
        return []

    setup_font()
    by_name = {r["dataset"]: r for r in rows}
    made: List[Path] = []

    # 图 1：耗时与内存随 n 的变化
    scale = [n for n in SCALE_ORDER if n in by_name and by_name[n]["median_s"] is not None]
    if scale:
        ns = [by_name[n]["tasks"] for n in scale]
        walls = [by_name[n]["median_s"] for n in scale]
        inprocs = [by_name[n]["median_inproc_s"] for n in scale]
        have_inproc = all(v is not None for v in inprocs)
        mems = [by_name[n]["peak_mem_mib"] for n in scale]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.4))
        has_seg = all(by_name[n].get("seg_write_s") is not None for n in scale)
        if has_seg:
            core = [by_name[n]["seg_read_s"] + by_name[n]["seg_solve_s"] for n in scale]
            writes = [by_name[n]["seg_write_s"] for n in scale]
            ax1.plot(ns, core, marker="o", color="#c0392b", linewidth=2.0,
                     label=L("读取 + 求解（算法部分）", "read + solve (algorithmic)"))
            for x, y in zip(ns, core):
                ax1.annotate(f"{y:.3f}s", (x, y), textcoords="offset points",
                             xytext=(4, 9), ha="center", fontsize=8, color="#c0392b")
            ax1.plot(ns, writes, marker="^", linestyle="-.", color="#e67e22", linewidth=1.6,
                     label=L("写出结果（与 n 无关）", "write result (independent of n)"))
            for x, y in zip(ns, writes):
                ax1.annotate(f"{y:.2f}s", (x, y), textcoords="offset points",
                             xytext=(0, -15), ha="center", fontsize=7.5, color="#e67e22")
        elif have_inproc:
            ax1.plot(ns, inprocs, marker="o", color="#c0392b", linewidth=1.9,
                     label=L("进程内求解", "in-process solve"))
            for x, y in zip(ns, inprocs):
                ax1.annotate(f"{y:.3f}s", (x, y), textcoords="offset points",
                             xytext=(0, 8), ha="center", fontsize=8, color="#c0392b")
        ax1.plot(ns, walls, marker="s", linestyle="--", color="#7f8c8d", linewidth=1.4,
                 label=L("端到端（含进程启动）", "end-to-end incl. startup"))
        for x, y in zip(ns, walls):
            ax1.annotate(f"{y:.2f}s", (x, y), textcoords="offset points",
                         xytext=(0, 11), ha="center", fontsize=7.5, color="#7f8c8d")
        ax1.set_xscale("log")
        ax1.set_yscale("log")
        ax1.set_xlabel(L("任务数 n", "number of tasks n"))
        ax1.set_ylabel(L("耗时（秒，中位数）", "time (s, median)"))
        ax1.set_title(L("混合分布：耗时随规模变化", "mixed: runtime vs size"))
        ax1.grid(True, which="both", linestyle=":", alpha=0.4)
        ax1.set_xticks(ns)
        ax1.set_xticklabels([f"{n:,}" for n in ns])
        ax1.legend(fontsize=8, loc="upper left")

        labels = [f"{n:,}" for n in ns]
        if all(m is not None for m in mems):
            bars = ax2.bar(labels, mems, color="#2c6fbb", width=0.55)
            for bar, value in zip(bars, mems):
                ax2.annotate(f"{value:.1f}", (bar.get_x() + bar.get_width() / 2, value),
                             textcoords="offset points", xytext=(0, 4),
                             ha="center", fontsize=8)
            ax2.set_ylabel(L("Python 分配峰值（MiB）", "peak Python allocations (MiB)"))
            ax2.set_title(L("混合分布：内存峰值", "mixed: peak memory"))
            ax2.grid(True, axis="y", linestyle=":", alpha=0.4)
        else:
            # --skip-mem 时没有内存数据，留空占位而不是画一堆 0
            ax2.set_axis_off()
            ax2.text(0.5, 0.5, L("本次未测量内存（--skip-mem）", "memory not measured"),
                     ha="center", va="center", fontsize=10, color="#7f8c8d",
                     transform=ax2.transAxes)
        ax2.set_xlabel(L("任务数 n", "number of tasks n"))
        fig.tight_layout()
        path = outdir / "fig_scale.png"
        fig.savefig(path, dpi=200)
        plt.close(fig)
        made.append(path)

    # 图 2：同规模三种分布下最优与贪心的对比
    dist = [n for n in DIST_ORDER if n in by_name and by_name[n]["max_value"] is not None]
    if dist:
        labels = [DIST_LABEL[n] for n in dist]
        optimal = [by_name[n]["max_value"] for n in dist]
        greedy = [by_name[n]["greedy_value"] for n in dist]
        gaps = [None if g in (None, 0) else (o - g) / o * 100
                for o, g in zip(optimal, greedy)]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.2),
                                       gridspec_kw={"width_ratios": [1.55, 1.0]})
        x = range(len(labels))
        width = 0.36
        ax1.bar([i - width / 2 for i in x], optimal, width, label=L("动态规划（最优）", "DP (optimal)"),
                color="#c0392b")
        if all(g is not None for g in greedy):
            ax1.bar([i + width / 2 for i in x], greedy, width,
                    label=L("最早结束贪心", "earliest-finish greedy"), color="#7f8c8d")
        ax1.set_yscale("log")
        ax1.set_xticks(list(x))
        ax1.set_xticklabels(labels)
        ax1.set_xlabel(L("10,000 项任务的分布", "distribution at 10,000 tasks"))
        ax1.set_ylabel(L("总收益（对数刻度）", "total value (log scale)"))
        ax1.set_title(L("同规模不同分布：最优与贪心收益", "same size, different distribution"))
        ax1.legend(fontsize=8)
        ax1.grid(True, axis="y", linestyle=":", alpha=0.4)

        if all(g is not None for g in gaps):
            bars = ax2.bar(labels, gaps, color="#e67e22", width=0.55)
            for bar, value in zip(bars, gaps):
                ax2.annotate(f"{value:.1f}%", (bar.get_x() + bar.get_width() / 2, value),
                             textcoords="offset points", xytext=(0, 4),
                             ha="center", fontsize=8)
        ax2.set_xlabel(L("分布", "distribution"))
        ax2.set_ylabel(L("贪心相对损失（%）", "greedy relative loss (%)"))
        ax2.set_title(L("贪心偏离最优的程度", "how far greedy drifts"))
        ax2.grid(True, axis="y", linestyle=":", alpha=0.4)
        fig.tight_layout()
        path = outdir / "fig_distribution.png"
        fig.savefig(path, dpi=200)
        plt.close(fig)
        made.append(path)

    return made


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def total_memory_gib() -> Optional[float]:
    """物理内存总量（GiB）。报告要求记录机器配置，缺这一项环境就不完整。"""
    try:
        if sys.platform == "win32":
            import ctypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatusEx()
            status.dwLength = ctypes.sizeof(MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.ullTotalPhys / (1024 ** 3), 2)
        else:
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        return round(int(line.split()[1]) / (1024 ** 2), 2)
    except Exception:
        pass
    return None


def collect_env(args: argparse.Namespace, solver: Solver) -> dict:
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": __import__("os").cpu_count(),
        "total_memory_gib": total_memory_gib(),
        "cwd": str(ROOT),
        "command": " ".join([Path(sys.executable).name, *sys.argv]),
        "solver": solver.name,
        "solver_cmd": " ".join(solver.cmd).replace(sys.executable, "python"),
        "warmup": args.warmup,
        "repeat": args.repeat,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="加权区间调度：性能与分布实验")
    parser.add_argument("--solver", choices=["auto", "official", "reference"], default="auto")
    parser.add_argument("--solver-cmd", default=None,
                        help='自定义命令，例如 "python main.py schedule"')
    parser.add_argument("--datasets", default="all",
                        help="all 或逗号分隔的数据集名（如 dense_10k,sparse_10k）")
    parser.add_argument("--repeat", type=int, default=5, help="正式计时次数（默认 5）")
    parser.add_argument("--warmup", type=int, default=1, help="预热次数（默认 1）")
    parser.add_argument("--out", default="results", help="产出目录（默认 results）")
    parser.add_argument("--skip-mem", action="store_true", help="跳过内存峰值测量")
    parser.add_argument("--no-fig", action="store_true", help="跳过出图")
    args = parser.parse_args(argv)

    if args.repeat < 1:
        raise SystemExit("--repeat 至少为 1")

    solver = resolve_solver(args.solver, args.solver_cmd)
    outdir = (ROOT / args.out).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    if args.datasets.strip() == "all":
        datasets = list(ALL_DATASETS)
    else:
        datasets = [d.strip() for d in args.datasets.split(",") if d.strip()]
        unknown = [d for d in datasets if d not in REFERENCE]
        if unknown:
            raise SystemExit(f"未知数据集：{unknown}，可选 {ALL_DATASETS}")

    log(f"求解器：{solver.name} → {' '.join(solver.cmd)}")
    log(f"数据集：{', '.join(datasets)}  预热 {args.warmup} 次 + 计时 {args.repeat} 次")
    if not args.no_fig and importlib.util.find_spec("matplotlib") is None:
        log("绘图：未安装 matplotlib，本次跑完不会出图"
            f"（{Path(sys.executable).name} -m pip install matplotlib 后再跑一次）")

    env = collect_env(args, solver)
    (outdir / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=2),
                                     encoding="utf-8")

    runs: List[RunRecord] = []
    rows: List[dict] = []
    mem_source = ""

    for dataset in datasets:
        tasks_path = DATA_ROOT / dataset / "tasks.tsv"
        if not tasks_path.exists():
            raise SystemExit(f"缺少输入文件：{tasks_path}")

        n_expected, ref_value, ref_greedy, peak_conc = REFERENCE[dataset]
        ds_dir = outdir / dataset
        ds_dir.mkdir(parents=True, exist_ok=True)

        log(f"\n[{dataset}] {n_expected:,} 项")
        index = task_index(tasks_path)

        for w in range(args.warmup):
            log(f"  预热 {w + 1}/{args.warmup}")
            run_solver(solver, tasks_path, ds_dir / "_warmup.tsv",
                       ds_dir / "_warmup_timing.json")
        for leftover in (ds_dir / "_warmup.tsv", ds_dir / "_warmup_timing.json"):
            if leftover.exists():
                leftover.unlink()

        records: List[RunRecord] = []
        for r in range(1, args.repeat + 1):
            out_path = ds_dir / f"run_{r:02d}.tsv"
            timing_path = ds_dir / f"run_{r:02d}_timing.json"
            record = run_solver(solver, tasks_path, out_path, timing_path)
            record.run = r
            records.append(record)
            runs.append(record)
            log(f"  第 {r} 次：{record.wall_s:.3f}s")

        final = ds_dir / "result.tsv"
        shutil.copyfile(ds_dir / f"run_{len(records):02d}.tsv", final)

        verdict = verify_result(final, index, ref_value)
        if not verdict["ok"]:
            for err in verdict["errors"]:
                log(f"  [校验未通过] {err}")

        greedy_val, greedy_src = greedy_value(tasks_path)
        if greedy_val is not None and greedy_val != ref_greedy:
            log(f"  [注意] 贪心复算 {greedy_val} 与参照值 {ref_greedy} 不一致")

        mem = None
        if not args.skip_mem:
            module_file = (ROOT / "tools" / "ref_solver.py") if solver.name == "reference" \
                else (ROOT / "scheduler.py")
            mem = probe_memory(module_file, tasks_path, ds_dir / "mem.json")
            if mem:
                mem_source = str(mem.get("module", module_file.name))
            log(f"  内存峰值：{mem['peak_mib']:.2f} MiB" if mem else "  内存峰值：未测")

        walls = [r.wall_s for r in records]
        inprocs = [x for x in (inproc_seconds(r) for r in records) if x is not None]
        row = {
            "dataset": dataset,
            "tasks": n_expected,
            "peak_concurrency": peak_conc,
            "max_value": verdict["max_value"],
            "expected_max_value": ref_value,
            "selected_count": verdict["selected_count"],
            "greedy_value": greedy_val,
            "greedy_ref": ref_greedy,
            "greedy_gap_pct": (None if not greedy_val
                               else round((verdict["max_value"] - greedy_val) / verdict["max_value"] * 100, 2)),
            "median_s": statistics.median(walls),
            "median_inproc_s": statistics.median(inprocs) if inprocs else None,
            "min_s": min(walls),
            "max_s": max(walls),
            "peak_mem_mib": (mem or {}).get("peak_mib"),
            "verify": "PASS" if verdict["ok"] else "FAIL: " + "; ".join(verdict["errors"]),
            "greedy_source": greedy_src,
        }
        rows.append(row)
        log(f"  → max_value={row['max_value']} 选中 {row['selected_count']} 项，"
            f"端到端中位数 {row['median_s']:.3f}s，"
            f"进程内 {fmt(row['median_inproc_s'])}s，"
            f"校验 {'通过' if verdict['ok'] else '未通过'}")

    # 有 segment_probe.py 的分段结果就并入汇总
    seg_csv = outdir / "segments.csv"
    if seg_csv.exists():
        try:
            with open(seg_csv, encoding="utf-8-sig", newline="") as fh:
                seg = {r["dataset"]: r for r in csv.DictReader(fh)}
            filled = 0
            for row in rows:
                info = seg.get(row["dataset"])
                if info is None or row["median_inproc_s"] is not None:
                    continue
                row["median_inproc_s"] = float(info["total_s"])
                row["seg_read_s"] = float(info["read_s"])
                row["seg_solve_s"] = float(info["solve_s"])
                row["seg_write_s"] = float(info["write_s"])
                filled += 1
            if filled:
                log(f"\n已并入分段测量：{seg_csv.name}（{filled} 组）")
        except (OSError, ValueError, KeyError) as exc:
            log(f"  [segments.csv 读取失败] {exc}")

    # raw_timings.csv
    seg_keys = ["parse", "sort", "pred", "dp", "backtrack", "write"]
    with open(outdir / "raw_timings.csv", "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["dataset", "run", "wall_s", "inproc_s", "startup_s",
                         *[f"{k}_s" for k in seg_keys]])
        for rec in runs:
            inproc = inproc_seconds(rec)
            startup = None if inproc is None else max(rec.wall_s - inproc, 0.0)
            writer.writerow([rec.dataset, rec.run, f"{rec.wall_s:.6f}",
                             fmt(inproc, 6), fmt(startup, 6),
                             *[fmt(rec.segments.get(k), 6) for k in seg_keys]])

    # summary.csv
    columns = ["dataset", "tasks", "peak_concurrency", "max_value", "expected_max_value",
               "selected_count", "greedy_value", "greedy_gap_pct", "median_s",
               "median_inproc_s", "min_s", "max_s", "peak_mem_mib", "verify"]
    with open(outdir / "summary.csv", "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (fmt(row[k]) if isinstance(row[k], float) else row[k])
                             for k in columns})

    figures = [] if args.no_fig else make_figures(rows, outdir)

    write_readme(outdir, rows, runs, env, solver, mem_source, figures, args)
    print_table(rows)
    return 0


def write_readme(outdir: Path, rows: List[dict], runs: List[RunRecord], env: dict,
                 solver: Solver, mem_source: str, figures: List[Path],
                 args: argparse.Namespace) -> None:
    lines: List[str] = []
    lines.append("# 实验记录（自动生成）\n")
    if solver.name == "reference":
        lines.append("> ⚠️ **本目录数据由 tools/ref_main.py 产生，仅用于自检，不要写进报告。**")
        lines.append("> 换成正式实现后重跑：`python benchmark.py --solver official --out results_official`\n")
    lines.append(f"- 生成时间：{env['timestamp']}")
    lines.append(f"- 求解器：`{env['solver_cmd']}`（{solver.name}）")
    lines.append(f"- Python {env['python_version']} / {env['platform']} / {env['machine']}")
    lines.append(f"- CPU：{env.get('processor') or '未识别'}（{env.get('cpu_count')} 逻辑核）"
                 f"／内存：{fmt(env.get('total_memory_gib'), 1)} GiB")
    lines.append(f"- 计时口径：预热 {args.warmup} 次不计入，正式计时 {args.repeat} 次取中位数，"
                 "端到端含进程启动与文件读写")
    lines.append(f"- 内存口径：`tracemalloc` 测「读取到写出」期间 Python 分配峰值，单独进程运行"
                 + (f"，被测模块 `{mem_source}`" if mem_source else ""))
    lines.append("")
    lines.append("| 数据集 | 任务数 | 最大收益 | 参照值 | 选中数 | 端到端中位数 | 进程内合计 | 内存峰值 | 校验 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for row in rows:
        lines.append(
            f"| {row['dataset']} | {row['tasks']:,} | {row['max_value']} | "
            f"{row['expected_max_value']} | {row['selected_count']} | "
            f"{fmt(row['median_s'])} s | {fmt(row['median_inproc_s'])} s | "
            f"{fmt(row['peak_mem_mib'], 2)} MiB | {row['verify']} |"
        )
    lines.append("")
    if any(r.segments for r in runs):
        seg_keys = ["parse", "sort", "pred", "dp", "backtrack", "write"]
        lines.append("## 分段耗时中位数（秒）\n")
        lines.append("| 数据集 | 读取 | 排序 | 求前驱 | 填表 | 回溯 | 写出 | 合计 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for row in rows:
            recs = [r for r in runs if r.dataset == row["dataset"] and r.segments]
            if not recs:
                continue
            cells = []
            for key in seg_keys:
                values = [r.segments[key] for r in recs if key in r.segments]
                cells.append(fmt(statistics.median(values), 4) if values else "—")
            lines.append(f"| {row['dataset']} | " + " | ".join(cells)
                         + f" | {fmt(row['median_inproc_s'], 4)} |")
        lines.append("")
    # 官方 main.py 未提供 --timing-out 时，用 tools/segment_probe.py 的分段结果
    seg_csv = outdir / "segments.csv"
    if seg_csv.exists() and not any(r.segments for r in runs):
        try:
            with open(seg_csv, encoding="utf-8-sig", newline="") as fh:
                seg_rows = list(csv.DictReader(fh))
        except OSError:
            seg_rows = []
        if seg_rows:
            lines.append("## 分段耗时中位数（秒）\n")
            lines.append("由 `tools/segment_probe.py` 直接调用 `task_io` / `scheduler` 测得，"
                         "每段 5 次取中位数。\n")
            lines.append("> `raw_timings.csv` 中的 `parse_s`/`sort_s` 等分段列为空，"
                         "是因为官方 `main.py` 未提供 `--timing-out` 上报接口；"
                         "分段数据以下表为准，端到端耗时以 `summary.csv` 为准。\n")
            lines.append("| 数据集 | 读取 | 求解 | 写出 | 合计 | 写出占合计 |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            for item in seg_rows:
                read_s, solve_s = float(item["read_s"]), float(item["solve_s"])
                write_s, total_s = float(item["write_s"]), float(item["total_s"])
                share = write_s / total_s * 100 if total_s else 0.0
                lines.append(f"| {item['dataset']} | {read_s:.4f} | {solve_s:.4f} | "
                             f"{write_s:.4f} | {total_s:.4f} | {share:.1f}% |")
            lines.append("")
    if figures:
        lines.append("## 图\n")
        for path in figures:
            lines.append(f"- `{path.name}`")
        lines.append("")
    if solver.name == "reference":
        lines.append("> 上面的数据来自参考实现，正式数据请用 --solver official 重跑。\n")
    lines.append("## 复现命令\n")
    lines.append("```powershell")
    lines.append("python benchmark.py --solver official")
    lines.append("```")
    (outdir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def print_table(rows: List[dict]) -> None:
    """打印汇总表。"""
    header = (f"{'dataset':<13}{'n':>8}{'max_value':>12}{'sel':>6}"
              f"{'wall_s':>10}{'inproc_s':>10}{'mem_MiB':>10}  verify")
    lines = [header, "-" * len(header)]
    for row in rows:
        lines.append(
            f"{row['dataset']:<13}{row['tasks']:>8,}{row['max_value']:>12,}"
            f"{row['selected_count']:>6}{row['median_s']:>10.3f}"
            f"{fmt(row['median_inproc_s']):>10}"
            f"{fmt(row['peak_mem_mib'], 2):>10}  "
            f"{'PASS' if row['verify'] == 'PASS' else 'FAIL'}"
        )
    log("\n".join(lines))


if __name__ == "__main__":
    raise SystemExit(main())
