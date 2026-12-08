# 任务调度与资源分配

《高级算法设计与分析》课程大作业，参考题 02任务调度与资源分配（动态规划：带收益的任务选择）。给定一台设备和一组起止时间固定的任务，目标是选出互不冲突且总收益最大的任务，并输出所选任务的原始 ID。一个任务可以在另一个任务结束的时刻开始。

## 当前可以使用的材料

- [成员 2 交接说明：开发分支、函数接口和三组验收输入](./docs/成员2交接.md)。本联调分支的 `scheduler.py` 由 Codex 补写以验证 CLI，正式实现由成员 2 接手审阅或编写。
- [成员 3 对照与测试记录：最早结束贪心、子集穷举与 200 组随机对拍](./docs/成员3对照与测试记录.md)
- [五人分工、算法设计与验收计划](./题目02_任务调度与资源分配_实现计划.md)
- [四任务输入](./examples/tasks.tsv) 和 [预期输出](./examples/expected.tsv)
- [贪心反例](./student_data/02_scheduling/greedy_counterexample.tsv) 和 [最优方案](./examples/counterexample_expected.tsv)
- [五组正式测试数据](./student_data/02_scheduling)，涵盖 1,000、10,000、100,000 项任务和三种时间分布。

## 输入与样例

输入为带表头的 UTF-8 TSV，列依次为 `task_id`、`start`、`end`、`value`。ID 按原字符串保留，后三列为整数，其中 `start < end` 且 `value > 0`。输出为一行表头和一行结果，包含 `max_value`、`selected_count`、`selected_ids`，多个 ID 以英文逗号连接。

在四任务样例中，T1 占用 [0,3)，T2 占用 [3,5)，T4 占用 [5,6)，三项可以连续执行，总收益为 5 + 4 + 2 = 11。在贪心反例中，最早结束策略选 A、B、D 得 3，选择 C、D 可得 11。

## 协作方式

| 成员 | 负责的改动 | 交付检查 |
|---|---|---|
| 1 | CLI、TSV 读写、运行说明，线性与二分前驱查找对照 | 端到端输出与样例一致，能用比较次数解释不同分布下查找的成本 |
| 2 | 二分前驱、动态规划、回溯和证明 | 返回最大收益和可执行的任务序列 |
| 3 | 贪心、穷举、随机对拍和边界测试 | 能复现贪心反例，并用穷举核对小输入 |
| 4 | 性能与分布实验、原始记录和图表 | 五组正式输入都能复现，记录环境、用时和内存 |
| 5 | 独立输出校验、复现、报告整合和视频 | 能发现错误方案，在干净目录复现提交版本 |

从 `main` 创建功能分支，各成员通过 Pull Request 合并改动。PR 中写明改了什么、运行了什么命令、得到什么结果。负责下一步验收的成员可以直接据此复查。

成员 1 的前驱查找实验可单独运行。在仓库根目录执行 `python benchmark_predecessors.py`，按 100、500、1,000 项比较相接和全重叠输入，并核对一组课程数据。脚本对七组输入逐项验证前驱数组，将比较次数和每组五次查找耗时写入 [实验结果](./results/predecessors.tsv)。二分对照使用标准库 `bisect_right`。读取和排序均在计时前完成。

## 运行与提交进度

在包含 `main.py` 的项目根目录打开 PowerShell。第一阶段的本地联调版使用 Python 标准库，已在 Windows、Python 3.13.5 下测试，无需安装第三方包。

```powershell
python main.py schedule --help
python main.py schedule --tasks examples/tasks.tsv --out result.tsv
Get-Content -Encoding UTF8 result.tsv
python -m unittest discover -s tests -v
python baselines.py
```

样例结果为 `11 / 3 / T1,T2,T4`。读入时保留 ID 原文，包括前导零。ID 应唯一且非空；输出以英文逗号连接 ID，因此输入 ID 内不能含英文逗号。格式错误时，程序给出错误位置并以非零状态退出。

在 [scheduler.py](./scheduler.py) 中，`solve(tasks)` 接收 `(task_id, start, end, value)` 元组列表，返回最大收益和按执行顺序排列的原始 ID。算法按结束时间排序，对每个任务二分查找兼容前缀。前 i 项的最优方案要么跳过第 i 项，要么取其收益并接上兼容前缀的最优方案。两者取较大值，沿最优分支回溯即可恢复所选 ID。总时间为 O(n log n)，空间为 O(n)。

```powershell
python main.py schedule --tasks student_data/02_scheduling/greedy_counterexample.tsv --out result.tsv
python main.py schedule --tasks student_data/02_scheduling/medium_1k/tasks.tsv --out result.tsv
```

- [x] 题目定义、正式测试数据、样例输入与预期输出、五人分工。
- [x] 本地联调版的核心源码、可执行入口、环境依赖和运行命令。两个小例与预期输出一致；1,000 项正式输入选出 121 项，总收益 12,607。[三组实际输出](./results/phase1)
- [x] 第一阶段正确性测试与成员 3 对照实验。[baselines.py](./baselines.py) 提供最早结束贪心、独立子集穷举、结果合法性校验与命令行对照演示；200 组固定种子（`seed=20261207`）小输入与子集穷举逐一核对最优值，反例与五组正式数据贪心收益与计划参照值一致。
- [ ] 后续五组正式数据的完整求解耗时、内存、原始记录与分布对比。
- [ ] 4–6 页报告，覆盖算法与伪代码、正确性与复杂度、实验、改进与局限、实际成员贡献。
- [ ] 演示视频及可访问链接；提交前用教师可访问的账号核验仓库与视频。
