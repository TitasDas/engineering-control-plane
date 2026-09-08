"""The operations both front doors call. CLI and MCP server are thin over this."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from ecp.config import Config
from ecp.context import build_context, render_context
from ecp.domain import (
    Approval, ApprovalState, Assumption, BoardColumn, Decision, Family, MessageMode, OpenQuestion, Report,
    Requirement, RequirementStatus, Source, Task, TaskCandidate, TaskLink, TaskRelation, TaskState, WorkItem,
    WorkStatus,
)
from ecp.learning import Learning
from ecp.orgs import Orgs
from ecp.sources import SourceStatus, build_sources
from ecp.logging import bind, log
from ecp.policy import Policy
from ecp.store import Repository, SQLiteRepository


class Service:
    def __init__(self, repo: Repository, config: Config | None = None, policy: Policy | None = None):
        self.repo = repo
        self.config = config or Config({})
        self.policy = policy or Policy(self.config.policy_table)
        self.orgs = Orgs(self.config)
        self.learning = Learning(self.config)

    @classmethod
    def open(cls, config_path: str | None = None, db_path: str | None = None) -> "Service":
        cfg = Config.load(config_path)
        repo = SQLiteRepository(db_path or cfg.db_path, workspace_id=cfg.workspace_id, user=cfg.user)
        return cls(repo, cfg, Policy(cfg.policy_table))

    # ---- work ----
    def new_work(self, title: str, goal: str = "", family: str = "build", priority: str = "normal",
                 tags: list[str] | None = None, org: str | None = None) -> WorkItem:
        if org and self.orgs.get(org) is None:
            raise ValueError(f"unknown org '{org}'. Known: {', '.join(o.id for o in self.orgs)}")
        item = WorkItem(id=self.repo.next_work_id(), title=title, goal=goal, family=Family(family),
                        priority=priority, tags=tags or [], org=org or self.orgs.default_id,
                        workspace_id=self.config.workspace_id, created_by=self.config.user)
        self.repo.add_work(item)
        bind(work_id=item.id); log("work.created", title=title, family=family)
        return item

    def get(self, work_id: str) -> WorkItem:
        w = self.repo.get_work(work_id)
        if w is None:
            raise KeyError(f"{work_id} does not exist")
        return w

    def set_status(self, work_id: str, status: str) -> WorkItem:
        w = self.get(work_id); w.status = WorkStatus(status); return self.repo.update_work(w)

    def set_next_action(self, work_id: str, text: str) -> WorkItem:
        w = self.get(work_id); w.next_action = text; return self.repo.update_work(w)

    def search(self, text: str) -> list[WorkItem]:
        return self.repo.search_work(text)

    def list(self, status: str | None = None, org: str | None = None) -> list[WorkItem]:
        return self.repo.list_work(status, org)

    def set_org(self, work_id: str, org: str) -> WorkItem:
        if self.orgs.get(org) is None:
            raise ValueError(f"unknown org '{org}'. Known: {', '.join(o.id for o in self.orgs)}")
        w = self.get(work_id); w.org = org; return self.repo.update_work(w)

    # ---- attachments ----
    def attach(self, work_id: str, provider: str, kind: str, ref: str, url: str = "", title: str = "",
               excerpt: str = "", author: str = "", occurred_at: Optional[datetime] = None,
               confidence: float = 1.0) -> Source:
        self.get(work_id)
        s = Source(work_id=work_id, provider=provider, kind=kind, ref=ref, url=url, title=title,
                   excerpt=excerpt[:400], author=author, occurred_at=occurred_at, confidence=confidence,
                   workspace_id=self.config.workspace_id, created_by=self.config.user)
        return self.repo.add_source(s)

    def add_requirement(self, work_id: str, statement: str, acceptance: str = "", confirmed: bool = False,
                        source_id: str | None = None) -> Requirement:
        self.get(work_id)
        r = Requirement(work_id=work_id, statement=statement, acceptance=acceptance, source_id=source_id,
                        status=RequirementStatus.confirmed if confirmed else RequirementStatus.proposed)
        return self.repo.add_requirement(r)

    def add_decision(self, work_id: str, statement: str, rationale: str = "", decided_by: str = "",
                     source_id: str | None = None) -> Decision:
        self.get(work_id)
        return self.repo.add_decision(Decision(work_id=work_id, statement=statement, rationale=rationale,
                                               decided_by=decided_by, source_id=source_id))

    def add_assumption(self, work_id: str, statement: str, risk_if_wrong: str = "") -> Assumption:
        self.get(work_id)
        return self.repo.add_assumption(Assumption(work_id=work_id, statement=statement, risk_if_wrong=risk_if_wrong))

    def add_question(self, work_id: str, question: str, why: str = "", target_person: str = "",
                     draft_answer: str = "") -> OpenQuestion:
        self.get(work_id)
        return self.repo.add_question(OpenQuestion(work_id=work_id, question=question, why_it_matters=why,
                                                   target_person=target_person, draft_answer=draft_answer))

    def resolve_question(self, question_id: str, resolution: str) -> OpenQuestion:
        q = self.repo.resolve_question(question_id, resolution)
        if q is None:
            raise KeyError(f"question {question_id} does not exist")
        return q

    def link_task(self, work_id: str, task_source: str, task_ref: str, relation: str = "next_action",
                  text: str = "") -> TaskLink:
        self.get(work_id)
        return self.repo.add_task_link(TaskLink(work_id=work_id, task_source=task_source, task_ref=task_ref,
                                                relation=TaskRelation(relation), text=text))

    # ---- context and reports ----
    def context(self, work_id: str, profile: str | None = None):
        return build_context(self.repo, work_id, profile)

    def context_markdown(self, work_id: str, profile: str | None = None) -> str:
        return render_context(self.context(work_id, profile))

    def file_report(self, report: Report) -> tuple[Report, list[Approval]]:
        """Store a report and create one pending approval per proposed message. Nothing is sent."""
        self.get(report.work_id)
        self.repo.add_report(report)
        approvals: list[Approval] = []
        for m in report.proposed_messages:
            connector = m.target.split(":", 1)[0]
            mode = m.mode.value
            if connector == "slack":
                mode = "paste"                      # always, the connector stamps posts
            elif connector == "email" and mode == MessageMode.post.value:
                mode = "draft"
            approvals.append(self.repo.add_approval(Approval(
                work_id=report.work_id, run_id=report.run_id, action=f"{connector}.message", target=m.target,
                mode=mode, summary=m.text[:80], payload=m.text, risk="low",
                workspace_id=self.config.workspace_id, created_by=self.config.user)))
        w = self.get(report.work_id)
        w.status = WorkStatus.review if report.verdict.value != "blocked" else WorkStatus.blocked
        w.summary = f"{report.verdict.value}: {report.verdict_line}"
        self.repo.update_work(w)
        bind(work_id=report.work_id, run_id=report.run_id)
        log("report.filed", verdict=report.verdict.value, disputed=report.disputed, approvals=len(approvals))
        return report, approvals

    def inbox(self) -> list[Report]:
        return self.repo.inbox()

    # ---- review and approvals ----
    def verify_report(self, report_id: str, outcome: str, note: str = "") -> Report:
        """outcome: verified | sent_back | rejected. Verified is what unlocks the proposed messages."""
        rep = self.repo.get_report(report_id)
        if rep is None:
            raise KeyError(f"report {report_id} does not exist")
        if outcome not in {"verified", "sent_back", "rejected"}:
            raise ValueError("outcome must be verified, sent_back or rejected")
        self.repo.mark_reviewed(report_id, outcome)  # type: ignore[attr-defined]
        w = self.get(rep.work_id)
        if outcome == "verified":
            w.status = WorkStatus.ready_to_publish if rep.proposed_messages else WorkStatus.done
        elif outcome == "sent_back":
            w.status = WorkStatus.implementing
            w.next_action = note or "re-run with my note"
        else:
            w.status = WorkStatus.ready
        self.repo.update_work(w)
        log("report.reviewed", report_id=report_id, outcome=outcome)
        return rep

    def decide_approval(self, approval_id: str, approve: bool, edited_payload: str | None = None) -> Approval:
        """Approve or reject one proposed message. Approving a paste or draft does not send it: it releases
        the text to me. Approving a post marks it ready for the connector that owns that target."""
        for w in self.repo.list_work():
            for a in self.repo.approvals_for(w.id):
                if a.id == approval_id:
                    if edited_payload is not None:
                        a.payload = edited_payload
                    a.state = ApprovalState.approved if approve else ApprovalState.rejected
                    a.decided_by = self.config.user
                    a.decided_at = datetime.now()
                    if approve and a.mode in {"paste", "draft"}:
                        a.result = "released to me, nothing sent"
                        a.state = ApprovalState.approved
                    self.repo.update_approval(a)
                    log("approval.decided", approval_id=approval_id, approved=approve, mode=a.mode)
                    return a
        raise KeyError(f"approval {approval_id} does not exist")

    def pending_approvals(self) -> list[Approval]:
        out: list[Approval] = []
        for w in self.repo.list_work():
            out += [a for a in self.repo.approvals_for(w.id) if a.state == ApprovalState.pending]
        return out

    # ---- tasks and sync ----
    def sync(self) -> dict:
        """Pull every enabled source and reconcile. Read-only, and it never decides something is done
        on its own: only a source that closes its own items may close a task here."""
        sources, problems = build_sources(self.config)
        statuses: list[dict] = []
        summary = {"new": 0, "seen": 0, "quiet": 0, "closed": 0}
        before = {(t.source, t.ref) for t in self.repo.list_tasks()}
        for src in sources:
            st = src.status()
            entry = st.model_dump()
            if not st.available:
                entry["fetched"] = 0
                statuses.append(entry)
                log("sync.source_unavailable", source=src.name, detail=st.detail)
                continue
            try:
                candidates = src.fetch()
            except Exception as e:                      # a broken source must not stop the others
                entry.update(available=False, detail=f"{type(e).__name__}: {e}", fetched=0)
                statuses.append(entry)
                log("sync.source_failed", source=src.name, error=str(e))
                continue
            seen: set[str] = set()
            for c in candidates:
                org = self.orgs.classify(c.source, c.project, c.ref, c.origin)
                t = self.repo.upsert_task(c, org)
                seen.add(c.ref)
                summary["new" if (c.source, c.ref) not in before else "seen"] += 1
                if t.work_id is None:
                    for provider, ref in c.correlate:
                        matches = self.repo.find_work_by_source_ref(provider, ref)
                        if len(matches) == 1:           # deterministic only; anything ambiguous is left alone
                            self.repo.link_task_to_work(t.id, matches[0].id)
                            break
            rec = self.repo.reconcile_source(src.name, seen, getattr(src, "closes_its_own", False))
            summary["quiet"] += rec["quiet"]
            summary["closed"] += rec["closed"]
            entry["fetched"] = len(candidates)
            statuses.append(entry)
        self.repo.audit(self.config.user, "sync", "tasks", str(summary))
        log("sync.done", **summary)
        return {"summary": summary, "sources": statuses, "problems": problems,
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    def source_status(self) -> list[SourceStatus]:
        sources, _ = build_sources(self.config)
        return [s.status() for s in sources]

    def tasks(self, state: str | None = "open", org: str | None = None) -> list[Task]:
        items = self.repo.list_tasks(state, org=org)
        return sorted(items, key=lambda t: (t.sort_key, t.source, t.ref))

    # ---- the board ----
    def board(self, org: str | None = None, done_limit: int = 25) -> dict:
        """Four columns of real tasks. To do and In progress hold what is open and mine. Not assigned to
        me holds what a source says belongs to someone else, until I claim it or drop it. Done holds what
        I have closed, most recent first, capped because it only exists to show what just left the board."""
        open_tasks = self.repo.list_tasks("open", org=org)
        done_tasks = sorted(self.repo.list_tasks("done", org=org),
                            key=lambda t: t.closed_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        cols = {c.value: [] for c in BoardColumn}
        for t in open_tasks:
            cols[t.column.value if t.column != BoardColumn.done else BoardColumn.todo.value].append(t)
        for name in (BoardColumn.todo.value, BoardColumn.doing.value, BoardColumn.not_mine.value):
            cols[name].sort(key=lambda t: t.sort_key)
        cols[BoardColumn.done.value] = done_tasks[:done_limit]
        return {"columns": {k: [dict(t.model_dump(mode="json"), age_days=t.age_days) for t in v]
                            for k, v in cols.items()},
                "done_total": len(done_tasks), "org": org}

    def move_task(self, task_id: str, column: str, order: list[str] | None = None) -> Task:
        """Move one task, and record the order of the column it landed in.

        Dropping a task in Done is me closing it, which is one of the three ways a task may close.
        Dragging it back out reopens it, because I am the one who decided either way."""
        try:
            col = BoardColumn(column)
        except ValueError:
            raise ValueError(f"column must be one of {', '.join(c.value for c in BoardColumn)}")
        t = self.repo.get_task(task_id)
        if t is None:
            raise KeyError(f"task {task_id} does not exist")
        if col != BoardColumn.not_mine and t.column == BoardColumn.not_mine:
            self.repo.audit(self.config.user, "task.claimed", f"{t.source}:{t.ref}",
                            f"was assigned to {t.assignee or 'someone else'}")
        if col == BoardColumn.done:
            t = self.repo.close_task(task_id, by="me", state="done")  # type: ignore[assignment]
        else:
            if t.state in (TaskState.done, TaskState.dropped):
                t.state = TaskState.open
                t.closed_at = None
                t.closed_by = ""
                self.repo.audit(self.config.user, "task.reopen", f"{t.source}:{t.ref}", col.value)
            t.column = col
            self.repo._save_task(t)  # type: ignore[attr-defined]
        if order:
            for i, tid in enumerate(order):
                item = self.repo.get_task(tid)
                if item is not None and item.column == col:
                    item.position = float(i)
                    self.repo._save_task(item)  # type: ignore[attr-defined]
        log("task.moved", task_id=task_id, column=col.value, reordered=len(order or []))
        return self.repo.get_task(task_id)  # type: ignore[return-value]

    def org_summary(self) -> list[dict]:
        """Every org with what is open in it, so the switcher can be read before it is clicked."""
        open_tasks = self.repo.list_tasks("open")
        out = []
        for o in self.orgs:
            mine = [t for t in open_tasks if t.org == o.id]
            out.append({"id": o.id, "name": o.name, "kind": o.kind, "open": len(mine),
                        "stale": sum(1 for t in mine if t.age_days >= 21),
                        "oldest": max((t.age_days for t in mine), default=0)})
        stray = [t for t in open_tasks if self.orgs.get(t.org) is None]
        if stray:
            out.append({"id": "unassigned", "name": "Unassigned", "kind": "none", "open": len(stray),
                        "stale": sum(1 for t in stray if t.age_days >= 21),
                        "oldest": max((t.age_days for t in stray), default=0)})
        return out

    def close_task(self, task_id: str, note: str = "", drop: bool = False) -> Task:
        t = self.repo.close_task(task_id, by="me", note=note, state="dropped" if drop else "done")
        if t is None:
            raise KeyError(f"task {task_id} does not exist")
        return t

    def push_task(self, candidate: TaskCandidate) -> Task:
        """For sources this process cannot reach itself: an agent session that has the tools pushes
        what it found. Same identity rule, same ageing, same refusal to guess at completion."""
        org = self.orgs.classify(candidate.source, candidate.project, candidate.ref, candidate.origin)
        t = self.repo.upsert_task(candidate, org)
        for provider, ref in candidate.correlate:
            if t.work_id is None:
                matches = self.repo.find_work_by_source_ref(provider, ref)
                if len(matches) == 1:
                    self.repo.link_task_to_work(t.id, matches[0].id)
        return t

    def today(self, org: str | None = None) -> dict:
        """What matters now: reports waiting, approvals waiting, work in flight, questions owed to someone."""
        work_ids = {w.id for w in self.repo.list_work(org=org)} if org else None
        reps = [r for r in self.inbox() if work_ids is None or r.work_id in work_ids]
        questions = []
        for w in self.repo.list_work(org=org):
            for q in self.repo.questions_for(w.id, open_only=True):
                questions.append({"work_id": w.id, "work_title": w.title, "question": q.question,
                                  "target_person": q.target_person, "draft_answer": q.draft_answer, "id": q.id})
        in_flight = [w for w in self.repo.list_work(org=org) if w.status in
                     {WorkStatus.implementing, WorkStatus.ready, WorkStatus.triaging, WorkStatus.inbox}]
        tasks = self.tasks("open", org=org)
        quiet = self.repo.list_tasks("quiet", org=org)
        doing = [t for t in tasks if t.column == BoardColumn.doing]
        not_mine = [t for t in tasks if t.column == BoardColumn.not_mine]
        tasks = [t for t in tasks if t.column != BoardColumn.not_mine]
        return {
            "reports_waiting": [r.model_dump(mode="json") for r in reps],
            "disputed": sum(1 for r in reps if r.disputed),
            "approvals_waiting": [a.model_dump(mode="json") for a in self.pending_approvals()
                                  if work_ids is None or a.work_id in work_ids],
            "in_flight": [w.model_dump(mode="json") for w in in_flight],
            "open_questions": questions,
            "tasks": [dict(t.model_dump(mode="json"), age_days=t.age_days, quiet_days=t.quiet_days) for t in tasks],
            "quiet_tasks": [dict(t.model_dump(mode="json"), age_days=t.age_days) for t in quiet],
            "last_sync": self.repo.last_action_at("sync"),  # type: ignore[attr-defined]
            "org": org,
            "orgs": self.org_summary(),
            "doing": [dict(t.model_dump(mode="json"), age_days=t.age_days) for t in doing],
            "not_mine": [dict(t.model_dump(mode="json"), age_days=t.age_days) for t in not_mine],
            "task_counts": {"open": len(tasks), "quiet": len(quiet), "doing": len(doing),
                            "not_mine": len(not_mine),
                            "stale": sum(1 for t in tasks if t.age_days >= 21),
                            "by_source": {s: sum(1 for t in tasks if t.source == s) for s in sorted({t.source for t in tasks})}},
        }
