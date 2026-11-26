"""Парсер 2D-спектров PerkinElmer LS55 (.sp) и экспортер в формат BL ASCII."""

from __future__ import annotations

import glob
import os
from pathlib import Path
import re
import struct
from typing import Any


def resolve_target_path(path: Path, on_exists: str = "overwrite") -> tuple[Path | None, str]:
    """Разрешает конфликт существующего файла согласно выбранной политике."""
    if not path.exists():
        return path, "create"
    if on_exists == "overwrite":
        return path, "overwrite"
    if on_exists == "skip":
        return None, "skip"
    if on_exists == "rename":
        idx = 1
        while True:
            candidate = path.with_name(f"{path.stem}_{idx}{path.suffix}")
            if not candidate.exists():
                return candidate, "rename"
            idx += 1
    raise ValueError(f"Неизвестная политика конфликта файлов: {on_exists}")


def find_metadata_positions(data: bytes) -> dict[str, int]:
    """Ищет известные сигнатуры полей метаданных в бинарном буфере .sp."""
    positions: dict[str, int] = {}
    known_strings = {
        "InstType": b"LS55",
        "InstID": b"79406",
        "Version": b"F1",
        "Method": b"Scan",
        "Lamp": b"ON",
        "Technique": b"FL",
    }

    for key, signature in known_strings.items():
        pos = data.find(signature)
        if pos != -1:
            positions[key] = pos

    date_pattern = (
        r"[A-Za-z]{3} [A-Za-z]{3} \d{1,2} \d{2}:\d{2}:\d{2} \d{4}"
        r"|\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}:\d{2} [AP]M"
    )
    i = 0
    while i < len(data):
        chunk = data[i : min(i + 50, len(data))].decode("ascii", errors="ignore")
        match = re.search(date_pattern, chunk)
        if match:
            positions["CreationDate"] = i + match.start()
            break
        i += 1

    name_pattern = b"\x23\x30\x31\x2E\x73\x70"
    pos = data.find(name_pattern)
    if pos != -1:
        i = pos - 1
        while i > 0 and data[i] != 0x22:
            i -= 1
        if data[i] == 0x22:
            positions["FileName"] = i + 1

    return positions


def find_spectral_data_start(data: bytes, metadata: dict[str, Any]) -> int:
    """Вычисляет смещение начала массива точек интенсивности от конца файла."""
    if not (
        metadata["Abscissa Start"]
        and metadata["Abscissa End"]
        and metadata["Abscissa Interval"]
    ):
        return len(data)

    num_points = int(
        (metadata["Abscissa End"] - metadata["Abscissa Start"])
        / metadata["Abscissa Interval"]
        + 1
    )
    data_size = num_points * 8
    return max(0, len(data) - data_size)


def _decode_creation_date(raw_date: str) -> str | None:
    """Преобразует извлечённую строку даты в формат DD.MM.YYYY HH:MM:SS."""
    match = re.search(
        r"[A-Za-z]{3} [A-Za-z]{3} \d{1,2} \d{2}:\d{2}:\d{2} \d{4}"
        r"|\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}:\d{2} [AP]M",
        raw_date,
    )
    if not match:
        return None
    date_str = match.group(0)
    if "/" in date_str:
        parts = date_str.split()
        month, day, year = parts[0].split("/")
        time, period = parts[1].split(" ")
        return f"{day}.{month}.{year} {time} {period}"
    parts = date_str.split()
    month_map = {
        "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
        "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
        "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
    }
    day, month, time, year = parts[2], parts[1], parts[3], parts[4]
    return f"{day}.{month_map.get(month, '01')}.{year} {time}"


def parse_metadata(
    file_path: str | Path,
    warnings: list[str] | None = None,
) -> tuple[dict[str, Any], list[tuple[float, float]], dict[str, int]]:
    """Читает бинарный файл .sp и извлекает метаданные, спектр и адреса полей."""
    metadata: dict[str, Any] = {
        "CreatedBy": "",
        "CreationDate": "",
        "SampleID": "",
        "SampleInfo": "",
        "Technique": "",
        "InstType": "",
        "InstID": "",
        "Version": "",
        "Fixed Wavelength [nm]": "",
        "Emission Slit Width [nm]": "",
        "Excitation Slit Width [nm]": "",
        "Method": "",
        "Flash Rate": "",
        "Cycle Time [ms]": "",
        "Gate Time [ms]": "",
        "Delay Time [ms]": "",
        "Scan Speed [nm/min]": "",
        "Instrument Mode": "Fluorescence",
        "Monochromator": "Emission",
        "Monochromator Qualifier": "CW",
        "Filter Position": "",
        "Filter Wheel": "Fitted",
        "Lamp": "",
        "TD Emission Wavelength": "",
        "TD Excitation Wavelength": "",
        "Polarizers": "Fitted",
        "Emission Polarizer": "clear",
        "Excitation Polarizer": "clear(auto cutoff on)",
        "Abscissa Start": 0.0,
        "Abscissa End": 0.0,
        "Abscissa Interval": 0.0,
        "Ordinate Min": 0.0,
        "Ordinate Max": 0.0,
    }
    spectral_data: list[tuple[float, float]] = []

    with open(file_path, "rb") as f:
        data = f.read()

    positions = find_metadata_positions(data)
    fixed_ascii_lengths = {
        "InstType": 4, "InstID": 5, "Version": 2,
        "Method": 4, "Lamp": 2, "Technique": 2,
    }

    for key, pos in positions.items():
        if key in fixed_ascii_lengths:
            size = fixed_ascii_lengths[key]
            if pos + size <= len(data):
                metadata[key] = data[pos : pos + size].decode("ascii")
        elif key == "CreationDate" and pos + 50 <= len(data):
            formatted = _decode_creation_date(
                data[pos : pos + 50].decode("ascii", errors="ignore")
            )
            if formatted is not None:
                metadata["CreationDate"] = formatted
        elif key == "FileName" and pos + 50 <= len(data):
            end_pos = data.find(b"\x22", pos)
            if end_pos != -1:
                file_name = data[pos:end_pos].decode("cp1251", errors="ignore")
                metadata["SampleID"] = file_name.split("#")[0]

    if "InstType" in positions:
        base_pos = positions["InstType"]
        number_positions = [
            ("Fixed Wavelength [nm]", base_pos + 49, "<d", lambda x: f"{x:.1f}", 8),
            ("Emission Slit Width [nm]", base_pos + 69, "<d", lambda x: f"{x:.1f}".replace(".", ","), 8),
            ("Excitation Slit Width [nm]", base_pos + 89, "<d", lambda x: f"{x:.1f}".replace(".", ","), 8),
            ("Flash Rate", base_pos + 123, "<H", lambda x: f"{x:.0f}", 2),
            ("Cycle Time [ms]", base_pos + 137, "<I", lambda x: f"{x:.0f}", 4),
            ("Gate Time [ms]", base_pos + 127, "<H", lambda x: f"{x/1:.2f}".replace(".", ","), 2),
            ("Delay Time [ms]", base_pos + 131, "<H", lambda x: f"{x/1:.2f}".replace(".", ","), 2),
            ("Scan Speed [nm/min]", base_pos + 199, "<H", lambda x: f"{x:.0f}", 2),
            ("TD Emission Wavelength", base_pos + 295, "<H", lambda x: f"{x:.0f}", 2),
            ("TD Excitation Wavelength", base_pos + 311, "<H", lambda x: f"{x:.0f}", 2),
            ("Filter Position", base_pos + 269, "<H", lambda x: f"{x:.0f}", 2),
            ("Abscissa Start", base_pos + 467, "<d", lambda x: x, 8),
            ("Abscissa End", base_pos + 475, "<d", lambda x: x, 8),
            ("Ordinate Min", base_pos + 491, "<d", lambda x: x, 8),
            ("Ordinate Max", base_pos + 499, "<d", lambda x: x, 8),
            ("Abscissa Interval", base_pos + 515, "<d", lambda x: x, 8),
        ]
        for key, pos, fmt, format_func, size in number_positions:
            if len(data) < pos + size:
                continue
            try:
                value = struct.unpack(fmt, data[pos : pos + size])[0]
                metadata[key] = format_func(value)
            except struct.error as exc:
                if warnings is not None:
                    warnings.append(f"Поле '{key}' по смещению {pos}: {exc}")

    start_pos = find_spectral_data_start(data, metadata)
    if metadata["Abscissa Start"] and metadata["Abscissa End"] and metadata["Abscissa Interval"]:
        num_points = int(
            (metadata["Abscissa End"] - metadata["Abscissa Start"])
            / metadata["Abscissa Interval"]
            + 1
        )
        wavelength = metadata["Abscissa Start"]
        step = 8
        for i in range(start_pos, start_pos + num_points * step, step):
            try:
                intensity = struct.unpack("<d", data[i : i + step])[0]
                if 0 <= intensity < 1e6:
                    spectral_data.append((wavelength, intensity))
                wavelength += metadata["Abscissa Interval"]
            except struct.error as exc:
                if warnings is not None:
                    warnings.append(f"Обрыв чтения спектра на смещении {i}: {exc}")
                break

    return metadata, spectral_data, positions


def save_metadata(
    metadata: dict[str, Any],
    spectral_data: list[tuple[float, float]],
    output_file: str | Path,
    newline: str = "\r\n",
) -> None:
    """Записывает метаданные и спектр в текстовый файл формата BL ASCII."""
    lines = ["BL ASCII", "#Hdr"]
    excluded = {
        "Abscissa Start", "Abscissa End", "Abscissa Interval",
        "Ordinate Min", "Ordinate Max",
    }
    for key, value in metadata.items():
        if key not in excluded:
            lines.append(f"{key}:\t{value}")
    lines.append("#Data")
    lines.append("WL[nm]\t_[#]\t")
    for wavelength, intensity in spectral_data:
        wl_str = f"{wavelength:.1f}".replace(".", ",")
        int_str = f"{intensity:.4f}".replace(".", ",")
        lines.append(f"{wl_str}\t{int_str}\t")

    with open(output_file, "w", encoding="utf-8", newline=newline) as f:
        f.write("\n".join(lines) + "\n")


def save_metadata_details(
    metadata: dict[str, Any],
    positions: dict[str, int],
    output_file: str | Path,
    newline: str = "\r\n",
) -> None:
    """Записывает таблицу метаданных с адресами полей в файле."""
    lines = ["Metadata Details with Addresses", "Key\tValue\tAddress"]
    for key, value in metadata.items():
        addr = positions.get(key, "N/A")
        lines.append(f"{key}\t{value}\t{addr}")

    with open(output_file, "w", encoding="utf-8", newline=newline) as f:
        f.write("\n".join(lines) + "\n")


def convert_sp_file(
    sp_file: str | Path,
    output_dir: str | Path | None = None,
    write_details: bool = False,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
) -> dict[str, Any]:
    """Конвертирует один файл .sp и возвращает описание созданных артефактов."""
    sp_path = Path(sp_file)
    target_dir = Path(output_dir) if output_dir is not None else sp_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    base_out = target_dir / f"{sp_path.stem}_metadata.txt"
    resolved_out, out_action = resolve_target_path(base_out, on_exists=on_exists)
    if resolved_out is None:
        return {
            "source": str(sp_path),
            "status": "skipped",
            "outputs": [],
            "output_file": None,
            "detail_file": None,
            "metadata": {},
            "spectral_data": [],
            "warnings": [],
            "message": f"Пропущен (файл уже существует): {base_out.name}",
        }

    warnings: list[str] = []
    metadata, spectral_data, positions = parse_metadata(sp_path, warnings=warnings)
    save_metadata(metadata, spectral_data, resolved_out, newline=newline)
    outputs = [str(resolved_out)]

    resolved_detail: Path | None = None
    if write_details:
        base_detail = target_dir / f"{sp_path.stem}_metadata_details.txt"
        resolved_detail, _ = resolve_target_path(base_detail, on_exists=on_exists)
        if resolved_detail is not None:
            save_metadata_details(metadata, positions, resolved_detail, newline=newline)
            outputs.append(str(resolved_detail))

    return {
        "source": str(sp_path),
        "status": "ok",
        "action": out_action,
        "outputs": outputs,
        "output_file": str(resolved_out),
        "detail_file": str(resolved_detail) if resolved_detail else None,
        "metadata": metadata,
        "spectral_data": spectral_data,
        "warnings": warnings,
        "message": "Конвертирован в ASCII",
    }


def extract_sp_metadata(
    input_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    write_details: bool = False,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
) -> list[dict[str, Any]]:
    """Пакетно конвертирует все .sp файлы в указанной директории."""
    search_dir = Path(input_dir) if input_dir is not None else Path.cwd()
    return [
        convert_sp_file(
            sp_file,
            output_dir=output_dir,
            write_details=write_details,
            newline=newline,
            on_exists=on_exists,
        )
        for sp_file in sorted(glob.glob(os.path.join(str(search_dir), "*.sp")))
    ]