"""Read-only forensic inspection helpers for the still-undocumented .sp3 format.

This module deliberately does not import or reuse the .sp parser. Until the .sp3
layout is established from samples, it must not guess offsets or decode fields
using assumptions from the 2D format.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import math
from pathlib import Path
from typing import Any


def _entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    size = len(data)
    return -sum((count / size) * math.log2(count / size) for count in counts.values())


def _ascii_strings(data: bytes, minimum: int, limit: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    start: int | None = None
    for index, value in enumerate(data):
        printable = 0x20 <= value <= 0x7E or value in (0x09,)
        if printable:
            if start is None:
                start = index
        elif start is not None:
            if index - start >= minimum:
                found.append({"offset": start, "text": data[start:index].decode("ascii", errors="replace")})
                if len(found) >= limit:
                    return found
            start = None
    if start is not None and len(data) - start >= minimum and len(found) < limit:
        found.append({"offset": start, "text": data[start:].decode("ascii", errors="replace")})
    return found


def inspect_sp3_file(
    file_path: str | Path,
    *,
    string_min_length: int = 4,
    max_strings: int = 200,
    preview_bytes: int = 128,
) -> dict[str, Any]:
    """Return neutral binary facts useful for reverse engineering a .sp3 sample."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")
    if string_min_length < 1 or max_strings < 1 or preview_bytes < 0:
        raise ValueError("Параметры анализа должны быть положительными (preview_bytes может быть 0).")

    data = path.read_bytes()
    return {
        "file": str(path.resolve()),
        "format": ".sp3",
        "format_status": "undocumented",
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "entropy_bits_per_byte": round(_entropy(data), 6),
        "header_hex": data[:preview_bytes].hex(" "),
        "tail_hex": data[-preview_bytes:].hex(" ") if preview_bytes else "",
        "ascii_strings": _ascii_strings(data, string_min_length, max_strings),
        "analysis_note": (
            "Это описательные характеристики бинарного файла, а не декодированная структура. "
            "Смещения и типы полей .sp3 пока не предполагаются."
        ),
    }
