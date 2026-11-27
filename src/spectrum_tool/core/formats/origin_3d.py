"""Сборка 3D-таблиц OriginLab из нумерованных спектральных срезов."""

from __future__ import annotations

from collections import Counter
from itertools import groupby
import math
from pathlib import Path
import re
from typing import Any

from spectrum_tool.core.formats.origin import FileProcessor

_SLICE_NAME = re.compile(r"#(?P<number>\d+)(?:_metadata)?\.txt$", re.IGNORECASE)


def _slice_number(path: str | Path) -> int | None:
    match = _SLICE_NAME.search(Path(path).name)
    return int(match.group("number")) if match else None


def _group_key(path: str | Path) -> tuple[str, str]:
    item = Path(path)
    return str(item.parent.resolve()), item.name.split("#", 1)[0]


def group_3d_slices(files: list[str | Path]) -> dict[str, list[str]]:
    """Группирует срезы по каталогу и имени до #; не использует связь с .sp3."""
    candidates = [str(Path(item)) for item in files if _slice_number(item) is not None]
    ordered = sorted(candidates, key=lambda item: (*_group_key(item), _slice_number(item) or 0))
    grouped: dict[str, list[str]] = {}
    for (parent, prefix), group in groupby(ordered, key=_group_key):
        key = prefix if sum(1 for existing in grouped if existing == prefix) == 0 else str(Path(parent) / prefix)
        grouped[key] = sorted(list(group), key=lambda item: _slice_number(item) or 0)
    return grouped


def _read_slice(path: str | Path) -> tuple[list[str], list[str]]:
    """Читает X/Z из legacy TXT, пропуская фиксированные 32 строки заголовка."""
    lines = FileProcessor.read_file(path)
    x_values: list[str] = []
    z_values: list[str] = []
    for line_number, line in enumerate(lines[32:], start=33):
        columns = line.strip().split()
        if not columns:
            continue
        if len(columns) < 2:
            raise ValueError(f"{Path(path).name}, строка {line_number}: ожидались столбцы X и Z")
        x_values.append(columns[0])
        z_values.append(columns[1])
    if not x_values:
        raise ValueError(f"{Path(path).name}: после первых 32 строк не найдено точек спектра")
    return x_values, z_values


def _prepare_group(
    files: list[str],
    start_y: float,
    step_y: float,
) -> tuple[list[tuple[str, float, str]], list[str], list[dict[str, Any]], int]:
    parsed = [(path, *_read_slice(path)) for path in files]
    lengths = [len(x_values) for _, x_values, _ in parsed]
    target_length = Counter(lengths).most_common(1)[0][0]
    selected = [item for item in parsed if len(item[1]) == target_length]
    rejected = [item for item in parsed if len(item[1]) != target_length]
    selected.sort(key=lambda item: _slice_number(item[0]) or 0)

    rows: list[tuple[str, float, str]] = []
    included: list[str] = []
    excluded: list[dict[str, Any]] = []
    for path, x_values, _z_values in rejected:
        excluded.append({
            "file": path,
            "status": "excluded",
            "point_count": len(x_values),
            "target_length": target_length,
            "reason_code": "POINT_COUNT_MISMATCH",
            "reason": f"Количество точек ({len(x_values)}) не совпадает с выбранной длиной группы ({target_length}).",
        })

    for index, (path, x_values, z_values) in enumerate(selected):
        y_value = start_y + index * step_y
        included.append(path)
        rows.extend((x_value, y_value, z_value) for x_value, z_value in zip(x_values, z_values))
    return rows, included, excluded, target_length


def _render(rows: list[tuple[str, float, str]]) -> str:
    lines = ["X\tY\tZ"]
    lines.extend(f"{x}\t{y}\t{z}" for x, y, z in rows)
    return "\n".join(lines) + "\n"


def _resolve_output(path: Path, on_exists: str) -> tuple[Path | None, str]:
    if not path.exists():
        return path, "create"
    if on_exists == "overwrite":
        return path, "overwrite"
    if on_exists == "skip":
        return None, "skip"
    if on_exists == "rename":
        index = 1
        while True:
            candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
            if not candidate.exists():
                return candidate, "rename"
            index += 1
    raise ValueError(f"Неизвестная политика конфликта файлов: {on_exists}")


def prepare_3d_tables(
    files: list[str | Path],
    *,
    output_dir: str | Path | None = None,
    start_y: float = 300.0,
    step_y: float = 10.0,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Создаёт таблицы X/Y/Z из групп нумерованных TXT-срезов.

    Наличие или содержимое .sp3 не проверяется: .sp3 — самостоятельный файл,
    а данный алгоритм работает с отдельными .sp-срезами/их TXT-представлениями.
    """
    if not math.isfinite(start_y) or not math.isfinite(step_y):
        raise ValueError("Координаты start_y и step_y должны быть конечными числами")

    groups = group_3d_slices(files)
    results: list[dict[str, Any]] = []
    output_root = Path(output_dir).expanduser() if output_dir is not None else None

    for index, (prefix, group_files) in enumerate(groups.items(), start=1):
        source_dir = Path(group_files[0]).parent
        target_dir = output_root or source_dir
        output_path = target_dir / f"3D_Group_{index}.txt"
        resolved, action = _resolve_output(output_path, on_exists)
        if resolved is None:
            results.append({
                "prefix": prefix, "status": "skipped", "output_file": None,
                "source_files": group_files, "included_files": [], "rows_count": 0,
                "message": f"Пропущен (файл уже существует): {output_path.name}",
            })
            continue

        rows, included, excluded, target_length = _prepare_group(group_files, start_y, step_y)
        if not dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)
            with resolved.open("w", encoding="utf-8", newline=newline) as stream:
                stream.write(_render(rows))
        results.append({
            "prefix": prefix, "status": "ok", "action": action,
            "output_file": str(resolved), "source_files": group_files,
            "included_files": included, "excluded_files": excluded,
            "target_length": target_length, "rows_count": len(rows),
            "message": f"Группа '{prefix}': срезов {len(included)}, исключено {len(excluded)}, точек {len(rows)}"
                + (" [dry-run]" if dry_run else ""),
        })
    return results
