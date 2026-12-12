# 带收益的区间调度：实现、实验与结果核验

《高级算法设计与分析》课程参考题 02「任务调度与资源分配」。给定一台设备和一组起止时间固定的任务，每个任务带正收益，要求选出互不冲突的任务使总收益最大，并输出所选任务的原始 ID。

- **课程**：高级算法设计与分析
- **题目**：参考题 02 任务调度与资源分配（动态规划：带收益的任务选择）
- **小组**：五人协作，本仓库按「成员 1～5」编号记录分工与交付（见报告第 7 节、`docs/贡献与数据来源.md`）
- **技术栈**：Python 3.10+，核心功能仅用标准库；出图可选 Matplotlib

本仓库由五个开发分支合并而成，并补充了第五位成员（结果核验）的交付：独立校验器、批量核验、干净目录复现脚本、运行日志与课程报告。

## 快速开始

在仓库根目录执行（Python 3.10+，核心功能只用标准库）：

```powershell
python -m unittest discover -s tests -v
python main.py schedule --tasks examples/tasks.tsv --out work\sample.tsv
python validate_result.py --tasks examples/tasks.tsv --result work\sample.tsv
python reproduce_member5.py
python run_validation.py
python tools/check_report_numbers.py
```

Windows 也可双击 `run_member5.bat`。`reproduce_member5.py` 从五份正式输入重新求解并逐份独立校验，结果写入 `work/member5_repro/`，新记录写入 `work/member5_repro/member5_runs.tsv`，报告引用的归档日志位于 `logs/member5_runs.tsv`；`run_validation.py` 把归档结果与复现结果一起核验，汇总写入 `results/validation_summary.tsv`。

## 目录结构

| 路径 | 内容 | 来源 |
|---|---|---|
| `main.py`、`task_io.py` | 命令行入口、TSV 读写与输入约束检查 | `feature/schedule-cli`（成员 1） |
| `scheduler.py` | 排序 + 二分前驱 + 动态规划 + 回溯 | `feature/schedule-dp`（成员 2） |
| `baselines.py`、`tests/test_schedule.py` | 最早结束贪心、子集穷举、随机对拍、边界用例 | `feature/schedule-baselines`（成员 3） |
| `benchmark.py`、`tools/`、`results_official/` | 五组性能实验、分段计时、内存测量、图表与原始记录 | `feature/schedule-benchmark`（成员 4） |
| `benchmark_predecessors.py`、`results/predecessors.tsv` | 线性回扫与二分查找的对照微基准 | 成员 1 |
| `validate_result.py`、`tests/test_member5.py` | 独立结果校验器与正反例测试 | 成员 5 |
| `reproduce_member5.py`、`run_validation.py`、`logs/`、`results_member5/` | 干净复现、批量核验与运行记录 | 成员 5 |
| `student_data/02_scheduling/` | 五组正式输入（1k / 10k / 100k，三种时间分布）与贪心反例 | 课程提供 |
| `docs/` | 成员 2 交接、成员 3 测试记录、PR 记录、贡献与数据来源 | 各成员 |
| `报告_任务调度与结果核验.docx` / `.md` | 课程报告（Word 版与 Markdown 源） | 小组 |

## 输入输出格式

输入为带表头的 UTF-8 TSV，列依次为 `task_id`、`start`、`end`、`value`；ID 保留原字符串（含前导零），后三列为整数，满足 `start < end`、`value > 0`，且 ID 唯一。任务占用半开区间 `[start, end)`，因此前一项的结束时刻等于后一项的开始时刻时可以连选。

输出为 `max_value`、`selected_count`、`selected_ids` 三列，ID 按执行顺序以英文逗号连接。同一输入可能存在多个最优解，验收以收益与可行性为准。

## 算法与复杂度

任务按 `(end, start, task_id)` 升序排序；对第 `i` 项二分查找此前最后一个满足 `end <= start` 的兼容前缀长度 `p[i]`；然后

```text
dp[0] = 0
dp[i] = max(dp[i-1], value[i] + dp[p[i]])
```

回溯时若 `dp[i] == dp[i-1]` 则跳过该项，否则选入并跳到 `p[i]`，最后反转得到执行顺序。排序与 n 次二分前驱查询共 `O(n log n)`，填表与回溯为 `O(n)`；辅助数组空间 `O(n)`。

## 实验口径

性能记录位于 `results_official/`，环境为 Windows 10、Python 3.13.14、8 逻辑核、约 15.8 GiB 内存。每组预热 1 次、正式计时 5 次取中位数；端到端计时包含进程启动与文件读写，分段计时由 `tools/segment_probe.py` 单独采集读取、求解、写出；内存使用独立进程中的 `tracemalloc` 记录「读取到写出」期间的 Python 分配峰值，**这不是操作系统 RSS**。原始五次输出、内存 JSON、环境 JSON、汇总 CSV 与两张图均在 `results_official/` 中保留。

成员 5 的本机复现（干净目录）只用于正确性核验，其耗时是单次观察值，不与成员 4 的归档基准混用或做跨机器比较。

## 测试与核验

- 单元测试 26 项：命令行与读写（成员 1）、求解器与边界（成员 2）、贪心/穷举对拍与三类错误输出（成员 3）、独立校验器正反例（成员 5）。
- 成员 3 的固定种子 200 组小输入：DP 与子集穷举最优收益 200/200 一致。
- 成员 5 的批量核验：5 组 × 7 份（归档 `result.tsv`、`run_01..05`、本机复现结果）共 35 份，全部通过；同一输入的多次运行输出字节一致。
- 报告数字交叉核对：`tools/check_report_numbers.py` 把报告表格中的每个数字与 `summary.csv`、`validation_summary.tsv`、`logs/member5_runs.tsv` 逐项比对，共 59 项，全部一致。

## 复现命令

```powershell
python -m unittest discover -s tests -v
python reproduce_member5.py
python run_validation.py
python benchmark.py --solver official --repeat 5 --out work/benchmark   # 重新跑性能实验（需 matplotlib 才出图）
```

## 说明

五组正式输入来自课程数据包；`results_official/` 与 `benchmark.py` 由成员 4 产出，本仓库为整合提交，署名与分工见报告第 7 节与 `docs/贡献与数据来源.md`。本仓库以「成员 1～5」编号记录分工；提交前请按课程要求确认数据公开范围。
