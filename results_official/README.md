# 实验记录（自动生成）

- 生成时间：2026-12-09T16:18:51
- 求解器：`python main.py schedule`（official）
- Python 3.13.14 / Windows-10-10.0.19045-SP0 / AMD64
- CPU：Intel64 Family 6 Model 140 Stepping 2, GenuineIntel（8 逻辑核）／内存：15.8 GiB
- 计时口径：预热 1 次不计入，正式计时 5 次取中位数，端到端含进程启动与文件读写；
  「进程内合计」为读取+求解+写出的中位数合计，不含解释器启动（见 `segments.csv`）
- 内存口径：`tracemalloc` 测「读取到写出」期间 Python 分配峰值，单独进程运行，被测模块 `weighted-task-scheduling-main\scheduler.py`

| 数据集 | 任务数 | 最大收益 | 参照值 | 选中数 | 端到端中位数 | 进程内合计 | 内存峰值 | 校验 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| medium_1k | 1,000 | 12607 | 12607 | 121 | 0.663 s | 0.669 s | 0.31 MiB | PASS |
| large_10k | 10,000 | 124839 | 124839 | 1251 | 0.622 s | 0.534 s | 2.63 MiB | PASS |
| stress_100k | 100,000 | 1253115 | 1253115 | 12460 | 1.293 s | 0.996 s | 26.07 MiB | PASS |
| dense_10k | 10,000 | 21867 | 21867 | 188 | 0.684 s | 0.532 s | 2.70 MiB | PASS |
| sparse_10k | 10,000 | 503480 | 503480 | 5850 | 0.841 s | 0.460 s | 2.69 MiB | PASS |

## 分段耗时中位数（秒）

由 `tools/segment_probe.py` 直接调用 `task_io` / `scheduler` 测得，每段 5 次取中位数。

> `raw_timings.csv` 中的 `parse_s`/`sort_s` 等分段列为空，是因为官方 `main.py` 未提供 `--timing-out` 上报接口；分段数据以下表为准，端到端耗时以 `summary.csv` 为准。

| 数据集 | 读取 | 求解 | 写出 | 合计 | 写出占合计 |
|---|---:|---:|---:|---:|---:|
| medium_1k | 0.0055 | 0.0017 | 0.6618 | 0.6690 | 98.9% |
| large_10k | 0.0461 | 0.0138 | 0.4738 | 0.5338 | 88.8% |
| stress_100k | 0.3538 | 0.1906 | 0.4515 | 0.9958 | 45.3% |
| dense_10k | 0.0424 | 0.0164 | 0.4732 | 0.5320 | 88.9% |
| sparse_10k | 0.0354 | 0.0107 | 0.4139 | 0.4601 | 90.0% |

## 图

- `fig_scale.png`
- `fig_distribution.png`

## 复现命令

```powershell
python benchmark.py --solver official
```