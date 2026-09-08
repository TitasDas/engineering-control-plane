"""Core records. Nothing in here imports a connector, a runner or a store."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Family(str, Enum):
    """The nine task families from the Slack survey, collapsed to the seven profiles they use."""
    review = "review"
    build = "build"
    investigate = "investigate"
    operate = "operate"
    design = "design"
    coordinate = "coordinate"
    communicate = "communicate"


class WorkStatus(str, Enum):
    inbox = "inbox"
    triaging = "triaging"
    needs_clarification = "needs_clarification"
    ready = "ready"
    implementing = "implementing"
    blocked = "blocked"
    review = "review"
    ready_to_publish = "ready_to_publish"
    done = "done"
    cancelled = "cancelled"


class Stamped(BaseModel):
    """Every stored row carries who and when. Workspace is one row today; the column exists so it never has to be added later."""
    workspace_id: str = "default"
    created_by: str = "me"
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class WorkItem(Stamped):
    id: str                      # WORK-12
    title: str
    goal: str = ""
    family: Family = Family.build
    status: WorkStatus = WorkStatus.inbox
    org: str = "unassigned"      # which organisation this work belongs to
    priority: str = "normal"     # low | normal | high
    owner: str = "me"
    summary: str = ""
    next_action: str = ""
    tags: list[str] = Field(default_factory=list)


class Source(Stamped):
    """A pointer to something that lives in another system. The original stays there."""
    id: str = Field(default_factory=new_id)
    work_id: str
    provider: str                # slack | jira | confluence | github | email | teams | notes | user
    kind: str                    # thread | message | issue | page | pr | commit | file | statement
    ref: str                     # provider object id, e.g. C0123456789/1700000000.000100 or PROJ-616 or org/repo#289
    url: str = ""
    title: str = ""
    excerpt: str = ""            # a short normalised excerpt, never the whole thing
    author: str = ""
    occurred_at: Optional[datetime] = None
    content_hash: str = ""
    confidence: float = 1.0      # how sure we are this source belongs to this WORK


class RequirementStatus(str, Enum):
    proposed = "proposed"
    confirmed = "confirmed"
    superseded = "superseded"


class Requirement(Stamped):
    id: str = Field(default_factory=new_id)
    work_id: str
    statement: str
    acceptance: str = ""
    status: RequirementStatus = RequirementStatus.proposed
    source_id: Optional[str] = None


class Decision(Stamped):
    id: str = Field(default_factory=new_id)
    work_id: str
    statement: str
    rationale: str = ""
    decided_by: str = ""
    source_id: Optional[str] = None
    supersedes_id: Optional[str] = None


class Assumption(Stamped):
    id: str = Field(default_factory=new_id)
    work_id: str
    statement: str
    risk_if_wrong: str = ""
    validated: bool = False
    source_id: Optional[str] = None


class OpenQuestion(Stamped):
    id: str = Field(default_factory=new_id)
    work_id: str
    question: str
    why_it_matters: str = ""
    target_person: str = ""
    draft_answer: str = ""
    resolved: bool = False
    resolution: str = ""
    source_id: Optional[str] = None


class TaskRelation(str, Enum):
    next_action = "next_action"
    waiting_for = "waiting_for"
    review = "review"
    decision = "decision"
    follow_up = "follow_up"
    reminder = "reminder"


class TaskLink(Stamped):
    """A link from a WORK item to a task that lives in the Tasks layer (or, today, in loops or Jira)."""
    id: str = Field(default_factory=new_id)
    work_id: str
    task_source: str             # notes | jira | github | ecp
    task_ref: str                # loop id, PROJ key, PR ref
    relation: TaskRelation = TaskRelation.next_action
    text: str = ""
    closed: bool = False


class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    reported = "reported"
    failed = "failed"
    cancelled = "cancelled"


class AgentRun(Stamped):
    id: str = Field(default_factory=new_id)
    work_id: str
    runner: str                  # claude | codex | fake
    vendor: str                  # anthropic | openai | none
    role: str = "worker"         # worker | verifier
    profile: str = "build"
    objective: str = ""
    worktree: str = ""
    status: RunStatus = RunStatus.queued
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    log_path: str = ""
    error: str = ""
    parent_run_id: Optional[str] = None


class ApprovalState(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    executed = "executed"
    failed = "failed"


class Approval(Stamped):
    """Permission for one specific mutation. Carries the exact payload that will be sent."""
    id: str = Field(default_factory=new_id)
    work_id: str
    run_id: Optional[str] = None
    action: str                  # jira.comment | github.review | slack.paste | email.draft ...
    target: str                  # PROJ-616 | org/repo#289 | #channel
    mode: str = "post"           # post | paste | draft
    summary: str = ""
    payload: str = ""
    risk: str = "low"
    state: ApprovalState = ApprovalState.pending
    decided_by: str = ""
    decided_at: Optional[datetime] = None
    result: str = ""


class WorkContext(BaseModel):
    """What an agent receives. Built for a profile, so it carries what that kind of task needs and no more."""
    profile: str
    work: WorkItem
    done_means: str
    requirements: list[Requirement]
    decisions: list[Decision]
    assumptions: list[Assumption]
    open_questions: list[OpenQuestion]
    sources: list[Source]
    task_links: list[TaskLink]
    recent_runs: list[AgentRun]
    latest_report: Optional[dict] = None
    evidence_expected: list[str]
    publish_targets: list[str]
    recommended_action: str = ""
