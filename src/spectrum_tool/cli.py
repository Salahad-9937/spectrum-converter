"""Командный интерфейс для разработчика и автоматизации."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from spectrum_tool import __version__
from spectrum_tool.core.discovery import discover_files, summarize_origin_groups
from spectrum_tool.core.models import CONFLICT_POLICIES
from spectrum_tool.core.runner import run_task
from spectrum_tool.core.formats.sp3d import inspect_sp3_file
from spectrum_tool.core.formats.origin_3d import prepare_3d_tables


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spectrum-tool",
        description="Обработка 2D-спектров PerkinElmer и исследование бинарных файлов .sp3.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")

    scan = commands.add_parser("scan", help="Найти и классифицировать файлы")
    scan.add_argument("inputs", nargs="+", help="Файлы или директории")
    scan.add_argument("-r", "--recursive", action="store_true", help="Рекурсивный поиск")
    scan.add_argument("--json", action="store_true", help="Машиночитаемый JSON")

    convert = commands.add_parser("convert", help="Выполнить доступные операции обработки")
    convert.add_argument("inputs", nargs="+", help="Файлы или директории")
    convert.add_argument("-o", "--output", help="Директория результатов; по умолчанию рядом с источниками")
    convert.add_argument("-m", "--mode", choices=("auto", "sp2d", "origin"), default="auto")
    convert.add_argument("-r", "--recursive", action="store_true", help="Рекурсивный поиск")
    convert.add_argument("--on-exists", choices=CONFLICT_POLICIES, default="overwrite")
    convert.add_argument("--newline", choices=("crlf", "lf"), default="crlf")
    convert.add_argument("--write-details", action="store_true", help="Создать исследовательский *_metadata_details.txt")
    convert.add_argument("--dry-run", action="store_true", help="Только построить план, не записывать файлы")
    convert.add_argument("--json", action="store_true", help="Вывести итоговый отчёт в JSON")
    convert.add_argument("--events", action="store_true", help="Поток событий NDJSON для внешнего GUI")
    convert.add_argument("--preview", action="store_true", help="Добавить X/Y и метаданные в JSON-отчёт")

    inspect = commands.add_parser("inspect-sp3", help="Снять бинарные характеристики .sp3 без декодирования")
    inspect.add_argument("file", help="Путь к файлу .sp3")
    inspect.add_argument("--min-string-length", type=int, default=4)
    inspect.add_argument("--max-strings", type=int, default=200)
    inspect.add_argument("--preview-bytes", type=int, default=128)
    inspect.add_argument("--json", action="store_true", help="Машиночитаемый JSON")

    assemble_3d = commands.add_parser(
        "assemble-3d",
        help="Собрать нумерованные спектральные срезы в таблицы X/Y/Z для OriginLab",
    )
    assemble_3d.add_argument("inputs", nargs="+", help="TXT-файлы срезов или директории")
    assemble_3d.add_argument("-o", "--output", help="Директория результатов")
    assemble_3d.add_argument("-r", "--recursive", action="store_true", help="Рекурсивный поиск")
    assemble_3d.add_argument("--start-y", type=float, default=300.0, help="Y первого среза (по умолчанию: 300)")
    assemble_3d.add_argument("--step-y", type=float, default=10.0, help="Шаг Y между срезами (по умолчанию: 10)")
    assemble_3d.add_argument("--on-exists", choices=CONFLICT_POLICIES, default="overwrite")
    assemble_3d.add_argument("--newline", choices=("crlf", "lf"), default="crlf")
    assemble_3d.add_argument("--dry-run", action="store_true", help="Показать план без записи")
    assemble_3d.add_argument("--json", action="store_true", help="Машиночитаемый JSON")

    return parser


def _print_scan(inputs: list[str], recursive: bool, as_json: bool) -> int:
    found = discover_files(inputs, recursive=recursive)
    groups = summarize_origin_groups(found["txt"])
    payload: dict[str, Any] = {
        "protocol_version": 1,
        "files": {key: [str(path) for path in paths] for key, paths in found.items()},
        "counts": {key: len(paths) for key, paths in found.items()},
        "origin_groups": groups,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for key, paths in payload["files"].items():
            print(f"{key}: {len(paths)}")
            for path in paths:
                print(f"  {path}")
        if groups:
            print("Группы Origin TXT:")
            for prefix, paths in groups.items():
                print(f"  {prefix}: {len(paths)} файл(ов)")
    return 0


def _print_inspection(args: argparse.Namespace) -> int:
    result = inspect_sp3_file(
        args.file,
        string_min_length=args.min_string_length,
        max_strings=args.max_strings,
        preview_bytes=args.preview_bytes,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Файл: {result['file']}")
        print(f"Размер: {result['size_bytes']} байт")
        print(f"SHA-256: {result['sha256']}")
        print(f"Энтропия: {result['entropy_bits_per_byte']} бит/байт")
        print(f"Начало: {result['header_hex']}")
        print(f"Конец: {result['tail_hex']}")
        print("ASCII-строки:")
        for item in result["ascii_strings"]:
            print(f"  0x{item['offset']:08X}: {item['text']}")
        print(result["analysis_note"])
    return 0


def _run_assemble_3d(args: argparse.Namespace) -> int:
    found = discover_files(args.inputs, recursive=args.recursive)
    newline = "\r\n" if args.newline == "crlf" else "\n"
    results = prepare_3d_tables(
        found["txt"], output_dir=args.output, start_y=args.start_y,
        step_y=args.step_y, newline=newline, on_exists=args.on_exists,
        dry_run=args.dry_run,
    )
    payload = {
        "protocol_version": 1,
        "operation": "assemble-3d",
        "dry_run": args.dry_run,
        "results": results,
        "summary": {
            "total": len(results),
            "ok": sum(item["status"] == "ok" for item in results),
            "skipped": sum(item["status"] == "skipped" for item in results),
        },
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if not results:
            print("Не найдены нумерованные TXT-срезы вида имя#<номер>.txt.")
        for item in results:
            print(f"[{item['status'].upper()}] {item['message']}")
            if item["output_file"]:
                print(f"  {item['output_file']}")
    return 0


def _emit_event(event: dict[str, Any]) -> None:
    print(json.dumps(event, ensure_ascii=False, separators=(",", ":")), flush=True)


def _run_convert(args: argparse.Namespace) -> int:
    newline = "\r\n" if args.newline == "crlf" else "\n"
    if args.events and args.json:
        raise ValueError("--events и --json взаимоисключающие режимы вывода")

    def progress(event: dict[str, Any]) -> None:
        if args.events:
            _emit_event(event)
        elif not args.json:
            kind = event.get("event")
            if kind == "started":
                print(f"Обработка: {event.get('total', 0)} операций")
            elif kind == "progress":
                print(f"[{event.get('status', '').upper()}] {event.get('source', '')}: {event.get('message', '')}")

    report = run_task(
        inputs=args.inputs,
        output_dir=args.output,
        mode=args.mode,
        write_details=args.write_details,
        recursive=args.recursive,
        include_preview=args.preview and (args.json or args.events),
        newline=newline,
        on_exists=args.on_exists,
        dry_run=args.dry_run,
        progress_callback=progress,
    )

    if args.events:
        _emit_event({"event": "report", "report": report.to_dict()})
    elif args.json:
        print(report.to_json())
    else:
        print(
            "Итого: "
            f"успешно={report.ok_count}, пропущено={report.skipped_count}, "
            f"ошибок={report.error_count}"
        )
        if report.output_dir:
            print(f"Результаты: {report.output_dir}")
        for item in report.results:
            if item.status == "error":
                print(f"ОШИБКА: {item.source}: {item.message}", file=sys.stderr)
            elif item.status == "skipped":
                print(f"ПРОПУСК: {item.source}: {item.message}")
    return 1 if report.error_count else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        if args.command == "scan":
            return _print_scan(args.inputs, args.recursive, args.json)
        if args.command == "convert":
            return _run_convert(args)
        if args.command == "inspect-sp3":
            return _print_inspection(args)
        if args.command == "assemble-3d":
            return _run_assemble_3d(args)
    except (OSError, ValueError) as exc:
        if getattr(args, "json", False) or getattr(args, "events", False):
            print(json.dumps({"protocol_version": 1, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    return 0
