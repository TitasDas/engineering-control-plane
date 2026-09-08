"""A task source turns some system into a list of things I still owe.

Sources are read-only and must be honest about being unavailable. A source that cannot reach its
system returns `available=False` with a reason, and sync leaves that source's existing tasks alone
rather than marking them quiet, because absence of evidence here is not evidence of absence.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from ecp.domain import TaskCandidate


class SourceStatus(BaseModel):
    name: str
    available: bool
    detail: str = ""          # why it is unavailable, or a one-line note when it is


@runtime_checkable
class TaskSource(Protocol):
    name: str

    def status(self) -> SourceStatus: ...
    def fetch(self) -> list[TaskCandidate]: ...
