"""Tasks: what I still owe, with an age. Derived from sources wherever possible.

The rule is inherited from `loops`, and it is the reason this list can be trusted: a task that
stops appearing in its source is reported as having gone quiet, never as done. Only three things
close a task: I close it, the source closes it (a merged PR, a resolved ticket, a deleted line),
or the report it belongs to is verified.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .models import Stamped, new_id


class TaskState(str, Enum):
    open = "open"          # still present in its source
    quiet = "quiet"        # stopped appearing, which is not the same as done
    done = "done"          # closed by me, or by the source
    dropped = "dropped"    # not an action after all


class TaskKind(str, Enum):
    review = "review"          # someone is waiting on my review
    ticket = "ticket"          # assigned to me in the tracker
    next_action = "next_action"
    waiting_for = "waiting_for"
    todo = "todo"
    question = "question"


class Task(Stamped):
    id: str = Field(default_factory=new_id)
    source: str                    # notes | github | jira | slack | ecp
    ref: str                       # stable id inside that source; (source, ref) is the identity
    text: str
    kind: TaskKind = TaskKind.next_action
    org: str = "unassigned"        # which organisation this belongs to, decided by the org rules
    project: str = ""              # repo, channel, board, journal heading
    url: str = ""
    state: TaskState = TaskState.open
    first_seen: date
    last_seen: date
    times_seen: int = 1
    work_id: Optional[str] = None
    closed_at: Optional[datetime] = None
    closed_by: str = ""            # me | source | report
    note: str = ""

    @property
    def age_days(self) -> int:
        return (date.today() - self.first_seen).days

    @property
    def quiet_days(self) -> int:
        return (date.today() - self.last_seen).days


class TaskCandidate(BaseModel):
    """What a source returns. The store decides whether it is new, still open, or newly quiet."""
    source: str
    ref: str
    text: str
    kind: TaskKind = TaskKind.next_action
    project: str = ""
    url: str = ""
    origin: str = ""                       # the source's own sub-bucket, e.g. loops' advance/hobby/todo
    first_seen: Optional[date] = None      # when the source knows better than we do
    correlate: list[tuple[str, str]] = Field(default_factory=list)  # (provider, ref) pairs to match a WORK item on


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
