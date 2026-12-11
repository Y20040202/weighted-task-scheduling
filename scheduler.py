"""带收益的单设备任务调度。允许前一项结束时立即开始下一项。"""

from bisect import bisect_right

from task_io import Task


def predecessor_prefixes(ordered: list[Task]) -> list[int]:
    """对按结束时间升序的任务，求每项之前满足 end <= start 的前缀长度。"""
    ends = [task[2] for task in ordered]
    return [bisect_right(ends, task[1], 0, k) for k, task in enumerate(ordered)]


def solve(tasks: list[Task]) -> tuple[int, list[str]]:
    """返回最大收益和按执行先后排列的原始任务 ID。"""
    ordered = sorted(tasks, key=lambda task: (task[2], task[1], task[0]))
    predecessors = predecessor_prefixes(ordered)

    # best[i] 是前 i 项的最大收益；前驱长度可直接用作 best 的下标。
    best = [0]
    for k, task in enumerate(ordered):
        take = task[3] + best[predecessors[k]]
        best.append(max(best[k], take))

    selected_ids = []
    i = len(ordered)
    while i > 0:
        if best[i] == best[i - 1]:  # 跳过也能达到最优值，包括平局。
            i -= 1
        else:
            k = i - 1
            selected_ids.append(ordered[k][0])
            i = predecessors[k]

    selected_ids.reverse()
    return best[-1], selected_ids
