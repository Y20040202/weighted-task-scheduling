import csv
from pathlib import Path
from tempfile import TemporaryDirectory


Task = tuple[str, int, int, int]
INPUT_COLUMNS = ["task_id", "start", "end", "value"]
OUTPUT_COLUMNS = ["max_value", "selected_count", "selected_ids"]


def _integer(raw: str, field: str, location: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{location}：{field} 应为整数，读到 {raw!r}") from exc


def read_tasks(path: str | Path) -> list[Task]:
    """按原顺序返回 (task_id, start, end, value)，同时检查输入。"""
    tasks = []
    seen_ids = set()
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        if reader.fieldnames != INPUT_COLUMNS:
            raise ValueError(f"{path} 第 1 行：表头应依次为 {', '.join(INPUT_COLUMNS)}，用制表符分隔")
        for row in reader:
            location = f"{path} 第 {reader.line_num} 行"
            if None in row or None in row.values():
                raise ValueError(f"{location}：每个任务应有 4 列")
            task_id = row["task_id"]
            if not task_id.strip() or "," in task_id:
                raise ValueError(f"{location}：task_id 不能为空或含有英文逗号")
            if task_id in seen_ids:
                raise ValueError(f"{location}：重复的 task_id {task_id!r}")
            start = _integer(row["start"], "start", location)
            end = _integer(row["end"], "end", location)
            value = _integer(row["value"], "value", location)
            if start >= end:
                raise ValueError(f"{location}：需要 start < end，读到 {start} 和 {end}")
            if value <= 0:
                raise ValueError(f"{location}：value 应大于 0，读到 {value}")
            tasks.append((task_id, start, end, value))
            seen_ids.add(task_id)
    return tasks


def write_result(path: str | Path, max_value: int, selected_ids: list[str]) -> None:
    """写出一份 TSV；全部写入成功后才替换目标文件。"""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        temporary = Path(directory) / "result.tsv"
        with temporary.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output, delimiter="\t", lineterminator="\n")
            writer.writerow(OUTPUT_COLUMNS)
            writer.writerow([max_value, len(selected_ids), ",".join(selected_ids)])
        temporary.replace(destination)
