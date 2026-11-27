"""Планирование и выполнение операций; интерфейсный слой здесь отсутствует."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from spectrum_tool.core.discovery import discover_files, summarize_origin_groups
from spectrum_tool.core.formats.origin import prepare_origin_books
from spectrum_tool.core.formats.sp2d import convert_sp_file
from spectrum_tool.core.models import ExecutionPlan, FileResult, PlannedAction, RunReport

_WIN_INVALID_CHARS = set('<>:"/\\|?*')
_WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def validate_windows_segment(segment: str) -> str | None:
    if not segment or segment in (".", ".."):
        return None
    if any(char in _WIN_INVALID_CHARS for char in segment):
        return f"Имя '{segment}' содержит недопустимые для Windows символы."
    if segment.endswith((" ", ".")):
        return f"Имя '{segment}' заканчивается пробелом или точкой."
    if segment.split(".")[0].upper() in _WIN_RESERVED_NAMES:
        return f"Имя '{segment}' зарезервировано в Windows."
    return None


def validate_output_dir(output_dir: str | Path) -> str | None:
    path = Path(output_dir)
    for part in path.parts:
        if part == path.anchor:
            continue
        error = validate_windows_segment(part)
        if error:
            return error
    return None


def build_execution_plan(
    inputs: list[str | Path],
    output_dir: str | Path | None = None,
    mode: str = "auto",
    write_details: bool = False,
    recursive: bool = False,
) -> ExecutionPlan:
    if mode not in {"auto", "sp2d", "origin"}:
        raise ValueError(f"Неизвестный режим обработки: {mode}")
    exclude = output_dir if recursive and output_dir is not None else None
    discovered = discover_files(inputs, recursive=recursive, exclude_dir=exclude)
    plan = ExecutionPlan(
        mode=mode,
        output_dir=str(Path(output_dir).expanduser().resolve()) if output_dir else None,
        discovered={key: [str(path) for path in paths] for key, paths in discovered.items()},
    )

    if output_dir is not None:
        error = validate_output_dir(output_dir)
        if error:
            plan.errors.append(error)
            return plan

    if mode in ("auto", "sp2d"):
        for source in discovered["sp2d"]:
            target = Path(output_dir).expanduser() if output_dir else source.parent
            outputs = [target / f"{source.stem}_metadata.txt"]
            if write_details:
                outputs.append(target / f"{source.stem}_metadata_details.txt")
            invalid = next((validate_windows_segment(item.name) for item in outputs if validate_windows_segment(item.name)), None)
            if invalid:
                plan.errors.append(f"{source.name}: {invalid}")
                continue
            plan.actions.append(PlannedAction(
                source=str(source), file_type="sp2d",
                planned_outputs=[str(item) for item in outputs],
                conflicts=[str(item) for item in outputs if item.exists()],
            ))
        plan.skipped_sp3 = [str(path) for path in discovered["sp3d"]]

    if mode == "origin" and discovered["txt"]:
        groups = summarize_origin_groups(discovered["txt"])
        for index, (prefix, files) in enumerate(groups.items(), start=1):
            target = Path(output_dir).expanduser() if output_dir else Path(files[0]).parent
            output = target / f"Book{index}.txt"
            plan.actions.append(PlannedAction(
                source=", ".join(Path(item).name for item in files),
                file_type="origin_group", planned_outputs=[str(output)],
                conflicts=[str(output)] if output.exists() else [],
                group_prefix=prefix, source_files=files,
            ))
    return plan


def execute_plan(
    plan: ExecutionPlan,
    *,
    write_details: bool = False,
    include_preview: bool = False,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
    dry_run: bool = False,
    progress_callback: Callable[[dict], None] | None = None,
) -> RunReport:
    report = RunReport(mode=plan.mode, output_dir=plan.output_dir, discovered=plan.discovered, dry_run=dry_run)

    def emit(event: str, **payload: object) -> None:
        if progress_callback:
            progress_callback({"event": event, **payload})

    for error in plan.errors:
        report.results.append(FileResult(source=plan.output_dir or "", file_type="unknown", status="error", message=error))
    if plan.errors:
        emit("finished", summary={"total": 1, "ok": 0, "skipped": 0, "error": len(plan.errors)})
        return report

    total = len(plan.actions) + len(plan.skipped_sp3)
    emit("started", total=total, mode=plan.mode)
    completed = 0

    if dry_run:
        for action in plan.actions:
            status = "skipped" if action.conflicts and on_exists == "skip" else "ok"
            report.results.append(FileResult(
                source=action.source, file_type=action.file_type, status=status,
                outputs=action.planned_outputs, group_prefix=action.group_prefix,
                message=f"[dry-run] Запланировано; конфликтов: {len(action.conflicts)}",
            ))
            completed += 1
            emit("progress", completed=completed, total=total, source=action.source, status=status)
        for source in plan.skipped_sp3:
            report.results.append(FileResult(source=source, file_type="sp3d", status="skipped", message="Формат .sp3 пока только исследуется; конвертация не реализована."))
            completed += 1
            emit("progress", completed=completed, total=total, source=source, status="skipped")
        emit("finished", summary=report.to_dict()["summary"])
        return report

    origin_actions = [action for action in plan.actions if action.file_type == "origin_group"]
    origin_files = [source for action in origin_actions for source in action.source_files]

    for action in plan.actions:
        if action.file_type != "sp2d":
            continue
        source = Path(action.source)
        try:
            result = convert_sp_file(
                source, output_dir=plan.output_dir, write_details=write_details,
                newline=newline, on_exists=on_exists,
            )
            preview = None
            if include_preview and result["status"] == "ok":
                preview = {
                    "metadata": result["metadata"],
                    "x": [point[0] for point in result["spectral_data"]],
                    "y": [point[1] for point in result["spectral_data"]],
                }
            warnings = result.get("warnings", [])
            file_result = FileResult(
                source=str(source), file_type="sp2d", status=result["status"],
                outputs=result["outputs"],
                message=result["message"] + (f"; предупреждений: {len(warnings)}" if warnings else ""),
                points_count=len(result["spectral_data"]) if result["status"] == "ok" else None,
                preview=preview,
            )
        except Exception as exc:  # isolate failures: one damaged file must not abort the batch
            file_result = FileResult(source=str(source), file_type="sp2d", status="error", message=str(exc))
        report.results.append(file_result)
        completed += 1
        emit("progress", completed=completed, total=total, source=str(source), status=file_result.status, message=file_result.message)

    for source in plan.skipped_sp3:
        file_result = FileResult(
            source=source, file_type="sp3d", status="skipped",
            message="Формат .sp3 пока только исследуется; конвертация не реализована.",
        )
        report.results.append(file_result)
        completed += 1
        emit("progress", completed=completed, total=total, source=source, status="skipped", message=file_result.message)

    if origin_files:
        try:
            books = prepare_origin_books(origin_files, output_dir=plan.output_dir, newline=newline, on_exists=on_exists)
            for book in books:
                output_files = [book["output_file"]] if book["output_file"] else []
                file_result = FileResult(
                    source=", ".join(Path(item).name for item in book["source_files"]),
                    file_type="origin_group", status=book["status"], outputs=output_files,
                    group_prefix=book["prefix"], message=book["message"],
                    points_count=book["rows_count"] if book["status"] == "ok" else None,
                    details={
                        "source_files": book.get("source_files", []),
                        "included_files": book.get("included_files", []),
                        "excluded_files": book.get("excluded_files", []),
                        "target_length": book.get("target_length"),
                        "longest_file": book.get("longest_file"),
                        "file_diagnostics": book.get("file_diagnostics", []),
                    },
                )
                report.results.append(file_result)
                completed += 1
                emit("progress", completed=completed, total=total, source=book["prefix"], status=file_result.status, message=file_result.message)
        except Exception as exc:
            file_result = FileResult(source="txt_files", file_type="origin_group", status="error", message=str(exc))
            report.results.append(file_result)
            completed += 1
            emit("progress", completed=completed, total=total, source="Origin TXT", status="error", message=str(exc))

    emit("finished", summary=report.to_dict()["summary"])
    return report


def run_task(
    inputs: list[str | Path],
    output_dir: str | Path | None = None,
    mode: str = "auto",
    write_details: bool = False,
    recursive: bool = False,
    include_preview: bool = False,
    newline: str = "\r\n",
    on_exists: str = "overwrite",
    dry_run: bool = False,
    progress_callback: Callable[[dict], None] | None = None,
) -> RunReport:
    plan = build_execution_plan(inputs, output_dir, mode, write_details, recursive)
    return execute_plan(
        plan, write_details=write_details, include_preview=include_preview,
        newline=newline, on_exists=on_exists, dry_run=dry_run,
        progress_callback=progress_callback,
    )
