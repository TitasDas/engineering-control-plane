"""A runner executes one agent run in a worktree and returns a report. It knows its vendor so the
verification lever can pick a different one."""
from __future__ import annotations

from typing import Optional, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from ecp.domain import Report


class RunRequest(BaseModel):
    work_id: str
    run_id: str
    role: str = "worker"                 # worker | verifier
    profile: str
    context_markdown: str
    worktree: str = ""
    allowed_tools: list[str] = Field(default_factory=list)
    denied_tools: list[str] = Field(default_factory=list)
    timeout_seconds: int = 1800
    report_under_check: Optional[dict] = None   # for a verifier: the report to check


class RunResult(BaseModel):
    ok: bool
    report: Optional[Report] = None
    log_path: str = ""
    error: str = ""


@runtime_checkable
class Runner(Protocol):
    name: str
    vendor: str                          # anthropic | openai | other

    def available(self) -> bool: ...
    def run(self, request: RunRequest) -> RunResult: ...
