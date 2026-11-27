"""Стабильные модели плана и результата обработки."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Literal

ConflictPolicy = Literal["overwrite", "skip", "rename"]
CONFLICT_POLICIES: tuple[str, ...] = ("overwrite", "skip", "rename")


@dataclass(slots=True)
class PlannedAction:
    source: str
    file_type: str
    planned_outputs: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    group_prefix: str = ""
    source_files: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ExecutionPlan:
    mode: str
    output_dir: str | None
    discovered: dict[str, list[str]] = field(default_factory=dict)
    actions: list[PlannedAction] = field(default_factory=list)
    skipped_sp3: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def conflict_count(self) -> int:
        return sum(len(action.conflicts) for action in self.actions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "output_dir": self.output_dir,
            "conflict_count": self.conflict_count,
            "discovered": self.discovered,
            "actions": [asdict(action) for action in self.actions],
            "skipped_sp3": self.skipped_sp3,
            "warnings": self.warnings,
            "errors": self.errors,
        }


@dataclass(slots=True)
class FileResult:
    source: str
    file_type: str
    status: str
    outputs: list[str] = field(default_factory=list)
    message: str = ""
    points_count: int | None = None
    group_prefix: str = ""
    preview: dict[str, Any] | None = None
    details: dict[str, Any] | None = None


@dataclass(slots=True)
class RunReport:
    mode: str
    output_dir: str | None
    discovered: dict[str, list[str]] = field(default_factory=dict)
    results: list[FileResult] = field(default_factory=list)
    dry_run: bool = False
    protocol_version: int = 1

    @property
    def ok_count(self) -> int:
        return sum(result.status == "ok" for result in self.results)

    @property
    def skipped_count(self) -> int:
        return sum(result.status == "skipped" for result in self.results)

    @property
    def error_count(self) -> int:
        return sum(result.status == "error" for result in self.results)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "output_dir": self.output_dir,
            "summary": {
                "total": len(self.results),
                "ok": self.ok_count,
                "skipped": self.skipped_count,
                "error": self.error_count,
            },
            "discovered": self.discovered,
            "results": [asdict(result) for result in self.results],
        }

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)
