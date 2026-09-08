"""The operations both front doors call. CLI and MCP server are thin over this."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from ecp.config import Config
from ecp.context import build_context, render_context
from ecp.domain import (
    Approval, ApprovalState, Assumption, Decision, Family, MessageMode, OpenQuestion, Report, Requirement,
    RequirementStatus,
    Source, TaskLink, TaskRelation, WorkItem, WorkStatus,
)
from ecp.logging import bind, log
from ecp.policy import Policy
from ecp.store import Repository, SQLiteRepository


class Service:
    def __init__(self, repo: Repository, config: Config | None = None, policy: Policy | None = None):
        self.repo = repo
        self.config = config or Config({})
        self.policy = policy or Policy(self.config.policy_table)

    @classmethod
    def open(cls, config_path: str | None = None, db_path: str | None = None) -> "Service":
        cfg = Config.load(config_path)
        repo = SQLiteRepository(db_path or cfg.db_path, workspace_id=cfg.workspace_id, user=cfg.user)
        return cls(repo, cfg, Policy(cfg.policy_table))

    # ---- work ----
    def new_work(self, title: str, goal: str = "", family: str = "build", priority: str = "normal",
                 tags: list[str] | None = None) -> WorkItem:
        item = WorkItem(id=self.repo.next_work_id(), title=title, goal=goal, family=Family(family),
                        priority=priority, tags=tags or [], workspace_id=self.config.workspace_id,
                        created_by=self.config.user)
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

    def list(self, status: str | None = None) -> list[WorkItem]:
        return self.repo.list_work(status)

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

    def today(self) -> dict:
        """What matters now: reports waiting, approvals waiting, work in flight, questions owed to someone."""
        reps = self.inbox()
        questions = []
        for w in self.repo.list_work():
            for q in self.repo.questions_for(w.id, open_only=True):
                questions.append({"work_id": w.id, "work_title": w.title, "question": q.question,
                                  "target_person": q.target_person, "draft_answer": q.draft_answer, "id": q.id})
        in_flight = [w for w in self.repo.list_work() if w.status in
                     {WorkStatus.implementing, WorkStatus.ready, WorkStatus.triaging, WorkStatus.inbox}]
        return {
            "reports_waiting": [r.model_dump(mode="json") for r in reps],
            "disputed": sum(1 for r in reps if r.disputed),
            "approvals_waiting": [a.model_dump(mode="json") for a in self.pending_approvals()],
            "in_flight": [w.model_dump(mode="json") for w in in_flight],
            "open_questions": questions,
        }
