# 任务调度与资源分配

《高级算法设计与分析》课程大作业，参考题 02任务调度与资源分配（动态规划：带收益的任务选择）。给定一台设备和一组起止时间固定的任务，目标是选出互不冲突且总收益最大的任务，并输出所选任务的原始 ID。一个任务可以在另一个任务结束的时刻开始。

## 当前可以使用的材料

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

[实验报告表格、30 秒口播稿及成员 2 的前驱接口核对](./results/前驱查找_报告与答辩.md)

## 运行与提交进度

在包含 `main.py` 的仓库根目录打开终端。命令行与 TSV 模块使用 Python 标准库，已在 Windows、Python 3.13.5 下测试，无需安装第三方包。可以先查看参数、读取样例并运行成员 1 的测试。

```powershell
python main.py schedule --help
python -c "from task_io import read_tasks; tasks=read_tasks('examples/tasks.tsv'); print(len(tasks), tasks[0])"
python -m unittest discover -s tests -p test_member1.py -v
```

样例应读出 `4 ('T1', 0, 3, 5)`。读入时保留 ID 原文，包括前导零。ID 应唯一且非空；输出以英文逗号连接 ID，因此输入 ID 内不能含英文逗号。格式错误时，程序给出错误位置并以非零状态退出。

成员 2 提供仓库根目录的 `scheduler.py` 后即可运行下面的求解命令。`solve(tasks)` 接收 `(task_id, start, end, value)` 元组列表，返回 `(max_value, selected_ids)`，其中 ID 按执行顺序排列。读写和 CLI 的独立测试使用约定的求解返回值，实际算法结果在两部分合并后验收。

```powershell
python main.py schedule --tasks examples/tasks.tsv --out result.tsv
python main.py schedule --tasks student_data/02_scheduling/medium_1k/tasks.tsv --out result.tsv
```

- [x] 题目定义、正式测试数据、样例输入与预期输出、五人分工。
- [ ] 核心源码、可执行入口、准确的环境及依赖说明、通过验证的运行命令。
- [ ] 正确性测试、五组实验的原始记录与对比结果。
- [ ] 4–6 页报告，覆盖算法与伪代码、正确性与复杂度、实验、改进与局限、实际成员贡献。
- [ ] 演示视频及可访问链接；提交前用教师可访问的账号核验仓库与视频。
