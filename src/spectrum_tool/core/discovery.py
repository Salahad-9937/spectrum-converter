"""Обнаружение и классификация входных файлов."""

from __future__ import annotations

from itertools import groupby
from pathlib import Path
import re



def is_ignored_origin_txt(path: Path) -> bool:
    name = path.name
    return (
        "#" not in name
        or name.endswith("_metadata_details.txt")
        or re.match(r"^Book\d+(?:_\d+)?\.txt$", name) is not None
        or re.match(r"^3D_Group_\d+(?:_\d+)?\.txt$", name) is not None
    )


def discover_files(
    inputs: list[str | Path],
    recursive: bool = False,
    exclude_dir: str | Path | None = None,
) -> dict[str, list[Path]]:
    """Классифицирует входы как sp2d, sp3d, txt или other."""
    found: dict[str, list[Path]] = {"sp2d": [], "sp3d": [], "txt": [], "other": []}
    seen: set[Path] = set()
    excluded = Path(exclude_dir).resolve() if exclude_dir is not None else None

    def add_file(path: Path) -> None:
        resolved = path.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        suffix = path.suffix.lower()
        if suffix == ".sp":
            found["sp2d"].append(path)
        elif suffix == ".sp3":
            found["sp3d"].append(path)
        elif suffix == ".txt" and not is_ignored_origin_txt(path):
            found["txt"].append(path)
        else:
            found["other"].append(path)

    for raw in inputs:
        path = Path(raw).expanduser()
        if not path.exists():
            continue
        if path.is_file():
            add_file(path)
            continue
        iterator = path.rglob("*") if recursive else path.iterdir()
        for entry in sorted(iterator, key=lambda item: str(item)):
            if not entry.is_file():
                continue
            if excluded is not None:
                try:
                    entry.resolve().relative_to(excluded)
                    continue
                except ValueError:
                    pass
            add_file(entry)

    return found


def summarize_origin_groups(txt_files: list[str | Path]) -> dict[str, list[str]]:
    """Группирует текстовые спектры по имени до символа '#'."""
    paths = [str(path) for path in txt_files]
    def group_key(item: str) -> tuple[str, str]:
        path = Path(item)
        return str(path.parent.resolve()), path.name.split("#", 1)[0]

    ordered = sorted(paths, key=lambda item: (*group_key(item), Path(item).name))
    grouped: dict[str, list[str]] = {}
    for (parent, prefix), group in groupby(ordered, key=group_key):
        key = prefix if prefix not in grouped else str(Path(parent) / prefix)
        grouped[key] = list(group)
    return grouped
