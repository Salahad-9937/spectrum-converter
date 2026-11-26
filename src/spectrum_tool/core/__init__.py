"""Application-independent processing core."""

from spectrum_tool.core.discovery import discover_files, summarize_origin_groups
from spectrum_tool.core.models import (
    CONFLICT_POLICIES,
    ExecutionPlan,
    FileResult,
    PlannedAction,
    RunReport,
)
from spectrum_tool.core.runner import build_execution_plan, execute_plan, run_task

__all__ = [
    "CONFLICT_POLICIES", "ExecutionPlan", "FileResult", "PlannedAction",
    "RunReport", "build_execution_plan", "discover_files", "execute_plan",
    "run_task", "summarize_origin_groups",
]
