"""Сборщик сгруппированных таблиц Book*.txt для импорта в OriginLab."""

from __future__ import annotations

from collections import Counter
from itertools import groupby
import os
from pathlib import Path
import re
from typing import Any


def _resolve_book_path(path: Path, on_exists: str = "overwrite") -> tuple[Path | None, str]:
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


class FileProcessor:
    """Операции чтения, разбора и записи текстовых файлов спектров."""

    @staticmethod
    def read_file(file_path: str | Path) -> list[str]:
        """Читает содержимое файла и возвращает список строк."""
        with open(file_path, "r", encoding="utf-8") as file:
            return file.readlines()

    @staticmethod
    def process_content(lines: list[str]) -> tuple[list[str], list[str]]:
        """Обрабатывает содержимое файла, пропуская первые 32 строки и разделяя данные на X и Y."""
        data: list[tuple[str, str]] = []
        for line_number, line in enumerate(lines[32:], start=33):
            columns = line.strip().split()
            if not columns:
                continue
            if len(columns) < 2:
                raise ValueError(f"Строка {line_number}: ожидались как минимум два столбца X и Y")
            data.append((columns[0], columns[1]))
        return [row[0] for row in data], [row[1] for row in data]

    @staticmethod
    def write_file(
        file_path: str | Path,
        content: str,
        newline: str = "\r\n",
    ) -> None:
        """Записывает содержимое в файл с заданным стилем окончания строк."""
        target = Path(file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.tmp")
        try:
            with open(temporary, "w", encoding="utf-8", newline=newline) as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        if not target.is_file() or target.stat().st_size == 0:
            raise OSError(f"Не удалось подтвердить создание выходного файла: {target}")


class DataProcessor:
    """Группировка файлов спектров и отбор столбцов данных."""

    @staticmethod
    def _group_key(file_path: str) -> tuple[str, str]:
        path = Path(file_path)
        return str(path.parent.resolve()), path.name.split("#", 1)[0]

    @staticmethod
    def group_files(files: list[str]) -> dict[str, list[str]]:
        """Группирует файлы по префиксу имени внутри одного каталога."""
        sorted_files = sorted(
            files,
            key=lambda item: (*DataProcessor._group_key(item), os.path.basename(item)),
        )
        grouped_files: dict[str, list[str]] = {}
        for (parent, prefix), group in groupby(sorted_files, key=DataProcessor._group_key):
            key = prefix if prefix not in grouped_files else str(Path(parent) / prefix)
            grouped_files[key] = list(group)
        return grouped_files

    @staticmethod
    def get_longest_x_data(file_group: list[str]) -> tuple[list[str], list[str], str]:
        """Находит файл с самым длинным первым столбцом (X) и возвращает его данные."""
        longest_file = max(
            file_group,
            key=lambda f: len(FileProcessor.process_content(FileProcessor.read_file(f))[0]),
        )
        x_data, y_data = FileProcessor.process_content(FileProcessor.read_file(longest_file))
        return x_data, y_data, longest_file

    @staticmethod
    def get_most_common_length(file_group: list[str]) -> int:
        """Находит наиболее распространённую длину первого столбца (X) в группе файлов."""
        x_lengths = [
            len(FileProcessor.process_content(FileProcessor.read_file(f))[0])
            for f in file_group
        ]
        counter = Counter(x_lengths)
        return counter.most_common(1)[0][0]

    @staticmethod
    def get_y_data_with_length(
        file_group: list[str],
        target_length: int,
        longest_file: str,
    ) -> tuple[list[list[str]], list[str]]:
        """Возвращает данные Y из файлов, у которых длина первого столбца >= целевой."""
        _ = longest_file
        y_data_list: list[list[str]] = []
        included_files: list[str] = []
        for file_name in file_group:
            x_data, y_data = FileProcessor.process_content(FileProcessor.read_file(file_name))
            if len(x_data) >= target_length:
                y_data_list.append(y_data)
                included_files.append(file_name)
        return y_data_list, included_files


class HeaderProcessor:
    """Формирование заголовков и LabTalk-формул для OriginLab."""

    @staticmethod
    def _column_name(index: int) -> str:
        """Возвращает имя столбца Origin/Excel по нулевому индексу."""
        number = index + 1
        result = ""
        while number:
            number, remainder = divmod(number - 1, 26)
            result = chr(65 + remainder) + result
        return result

    @staticmethod
    def prepare_first_line(y_data_count: int) -> str:
        """Возвращает первую строку итогового файла с заголовками."""
        headers = ["Длина волны", "Средняя интенсивность", "Стандартное отклонение"]
        headers.extend(["Интенсивность"] * y_data_count)
        return "\t".join(headers) + "\n"

    @staticmethod
    def prepare_second_line(y_data_count: int) -> str:
        """Возвращает вторую строку итогового файла."""
        headers = ["нм", "относительные единицы", ""]
        headers.extend(["относительные единицы"] * y_data_count)
        return "\t".join(headers) + "\n"

    @staticmethod
    def generate_average_formula(num_columns: int) -> str:
        """Генерирует формулу LabTalk для среднего арифметического."""
        if num_columns > 1:
            formula_parts = [f"col({HeaderProcessor._column_name(3 + i)})" for i in range(num_columns)]
            return f"({' + '.join(formula_parts)}) / {len(formula_parts)}"
        return "0"

    @staticmethod
    def generate_deviation_formula(num_columns: int) -> str:
        """Генерирует формулу LabTalk для стандартного отклонения."""
        if num_columns > 1:
            deviation_parts = [f"(col({HeaderProcessor._column_name(3 + i)}) - col(B))^2" for i in range(num_columns)]
            return f"sqrt(({' + '.join(deviation_parts)}) / {len(deviation_parts)})"
        return "0"

    @staticmethod
    def prepare_third_line(included_files: list[str]) -> str:
        """Возвращает третью строку итогового файла."""
        headers = ["", "", ""]
        num_columns = len(included_files)
        headers[1] = HeaderProcessor.generate_average_formula(num_columns)
        headers[2] = HeaderProcessor.generate_deviation_formula(num_columns)

        for file_name in included_files:
            match = re.search(r"#(\d+)(?:_metadata)?\.txt$", os.path.basename(file_name), re.IGNORECASE)
            headers.append(f"#{match.group(1)}" if match else "")

        return "\t".join(headers) + "\n"

    @staticmethod
    def prepare_fourth_line() -> str:
        """Возвращает четвёртую строку итогового файла (пустую)."""
        return "\n"


class OutputProcessor:
    """Сборка финального содержимого файла Book*.txt."""

    @staticmethod
    def prepare_output(
        x_data: list[str],
        y_data_list: list[list[str]],
        included_files: list[str],
    ) -> str:
        """Подготавливает данные для записи в итоговый файл."""
        first_line = HeaderProcessor.prepare_first_line(len(y_data_list))
        second_line = HeaderProcessor.prepare_second_line(len(y_data_list))
        third_line = HeaderProcessor.prepare_third_line(included_files)
        fourth_line = HeaderProcessor.prepare_fourth_line()

        data_rows: list[str] = []
        for i in range(len(x_data)):
            row = [x_data[i], "", ""]
            for y_data in y_data_list:
                row.append(y_data[i] if i < len(y_data) else "")
            data_rows.append("\t".join(row))

        return first_line + second_line + third_line + fourth_line + "\n".join(data_rows) + "\n"


def process_file_group(
    file_group: list[str],
) -> tuple[list[str], list[list[str]], list[str]]:
    """Обрабатывает группу файлов и возвращает данные для итогового файла."""
    x_data, _y_data_longest, longest_file = DataProcessor.get_longest_x_data(file_group)
    most_common_length = DataProcessor.get_most_common_length(file_group)
    y_data_list, included_files = DataProcessor.get_y_data_with_length(
        file_group, most_common_length, longest_file
    )
    return x_data, y_data_list, included_files



def analyze_file_group(file_group: list[str]) -> dict[str, Any]:
    """Разбирает группу и возвращает точный состав включённых/исключённых файлов."""
    parsed: list[tuple[str, list[str], list[str]]] = []
    for file_name in file_group:
        lines = FileProcessor.read_file(file_name)
        x_data, y_data = FileProcessor.process_content(lines)
        parsed.append((file_name, x_data, y_data))

    longest = max(parsed, key=lambda item: len(item[1]))
    lengths = [len(item[1]) for item in parsed]
    target_length = Counter(lengths).most_common(1)[0][0]
    included = [item for item in parsed if len(item[1]) >= target_length]
    excluded = [item for item in parsed if len(item[1]) < target_length]

    diagnostics = []
    included_paths = {item[0] for item in included}
    for file_name, x_data, _y_data in parsed:
        point_count = len(x_data)
        is_included = file_name in included_paths
        diagnostics.append({
            "file": file_name,
            "status": "included" if is_included else "excluded",
            "point_count": point_count,
            "threshold": target_length,
            "reason_code": "INCLUDED_BY_POINT_COUNT" if is_included else "POINT_COUNT_BELOW_THRESHOLD",
            "reason": (
                f"Количество точек ({point_count}) не меньше порогового значения ({target_length})."
                if is_included else
                f"Количество точек ({point_count}) меньше порогового значения ({target_length})."
            ),
        })

    return {
        "x_data": longest[1],
        "longest_file": longest[0],
        "target_length": target_length,
        "included_files": [item[0] for item in included],
        "excluded_files": [item[0] for item in excluded],
        "file_diagnostics": diagnostics,
        "y_data_list": [item[2] for item in included],
    }

def collect_txt_files(input_dir: str | Path) -> list[str]:
    """Собирает .txt файлы с '#' в имени, исключая служебные файлы вывода."""
    dir_path = Path(input_dir)
    result: list[str] = []
    for entry in sorted(dir_path.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        name = entry.name
        if not name.endswith(".txt") or "#" not in name:
            continue
        if name.endswith("_metadata_details.txt") or re.match(r"^Book\d+(?:_\d+)?\.txt$", name):
            continue
        if re.match(r"^3D_Group_\d+(?:_\d+)?\.txt$", name):
            continue
        result.append(str(entry))
    return result


def prepare_origin_books(
    files: list[str | Path],
    output_dir: str | Path | None = None,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
) -> list[dict[str, Any]]:
    """Группирует переданные .txt файлы и создаёт Book{i}.txt в output_dir."""
    str_files = [str(f) for f in files]
    if not str_files:
        return []

    target_dir = Path(output_dir) if output_dir is not None else Path(str_files[0]).parent
    target_dir.mkdir(parents=True, exist_ok=True)

    grouped_files = DataProcessor.group_files(str_files)
    created: list[dict[str, Any]] = []

    for i, (prefix, file_group) in enumerate(grouped_files.items(), start=1):
        base_file = target_dir / f"Book{i}.txt"
        resolved_file, action = _resolve_book_path(base_file, on_exists=on_exists)
        if resolved_file is None:
            created.append(
                {
                    "prefix": prefix,
                    "status": "skipped",
                    "output_file": None,
                    "source_files": file_group,
                    "included_files": [],
                    "rows_count": 0,
                    "message": f"Пропущен (файл уже существует): {base_file.name}",
                }
            )
            continue

        analysis = analyze_file_group(file_group)
        x_data = analysis["x_data"]
        y_data_list = analysis["y_data_list"]
        included_files = analysis["included_files"]
        output_content = OutputProcessor.prepare_output(x_data, y_data_list, included_files)
        FileProcessor.write_file(resolved_file, output_content, newline=newline)
        if not resolved_file.is_file() or resolved_file.stat().st_size == 0:
            raise OSError(f"Выходной файл не создан или пуст: {resolved_file}")

        created.append(
            {
                "prefix": prefix,
                "status": "ok",
                "action": action,
                "output_file": str(resolved_file),
                "source_files": file_group,
                "included_files": included_files,
                "excluded_files": analysis["excluded_files"],
                "target_length": analysis["target_length"],
                "longest_file": analysis["longest_file"],
                "file_diagnostics": analysis["file_diagnostics"],
                "rows_count": len(x_data),
                "message": f"Группа '{prefix}' ({len(included_files)} включено, {len(analysis['excluded_files'])} исключено).",
            }
        )

    return created