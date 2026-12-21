"""Local HTTP API and the web UI it serves. Binds to localhost only: this is a personal control plane,
not a service on a network."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ecp.domain import PROFILES
from ecp.learning import UnknownCourse
from ecp.logging import log
from ecp.service import Service

WEB = Path(__file__).resolve().parent / "web"


class ReviewBody(BaseModel):
    outcome: str          # verified | sent_back | rejected
    note: str = ""


class ApprovalBody(BaseModel):
    approve: bool
    payload: Optional[str] = None


class TaskCloseBody(BaseModel):
    note: str = ""
    drop: bool = False


class LearningBody(BaseModel):
    item: str                        # slides | reading | recap | assignment | writeup | notes
    done: bool


class PushBody(BaseModel):
    """What an agent session sends for a system this process cannot reach itself."""
    source: str
    ref: str
    text: str
    kind: str = "next_action"
    project: str = ""
    url: str = ""
    assignee: str = ""
    assignee_is_me: bool = True
    origin: str = ""
    correlate: list[list[str]] = []


class MoveBody(BaseModel):
    task_id: str
    column: str                      # todo | doing | done
    order: list[str] = []            # the ids of that column, in the order they should sit


def create_app(service: Optional[Service] = None, sync_seconds: int = 0) -> FastAPI:
    app = FastAPI(title="Engineering Control Plane", docs_url="/api/docs")
    svc = service or Service.open()
    stop = threading.Event()

    def poll() -> None:
        """Keep the task list current without me pressing anything. Read-only, and a failing source
        is reported in the UI rather than retried into the ground."""
        while not stop.wait(sync_seconds):
            try:
                svc.sync()
            except Exception as e:                       # never let the loop die on one bad pull
                log("sync.loop_error", error=str(e))

    if sync_seconds > 0:
        @app.on_event("startup")
        def _start_poll() -> None:
            threading.Thread(target=poll, name="ecp-sync", daemon=True).start()

        @app.on_event("shutdown")
        def _stop_poll() -> None:
            stop.set()

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/app.js")
    def js():
        return FileResponse(WEB / "app.js", media_type="application/javascript")

    # The stylesheet, the fonts and the logo. They ship in the package, so the app works offline.
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/api/today")
    def today(org: Optional[str] = None):
        d = svc.today(org or None)
        v = svc.config.data.get("verification", {})
        d["verification"] = {"default": v.get("default", "off"), "by_family": v.get("by_family", {})}
        return d

    @app.get("/api/work")
    def work_list(status: Optional[str] = None, org: Optional[str] = None):
        return [w.model_dump(mode="json") for w in svc.list(status, org or None)]

    @app.get("/api/work/{work_id}")
    def work_detail(work_id: str):
        try:
            w = svc.get(work_id)
        except KeyError:
            raise HTTPException(404, f"{work_id} does not exist")
        r = svc.repo
        return {
            "work": w.model_dump(mode="json"),
            "sources": [x.model_dump(mode="json") for x in r.sources_for(work_id)],
            "requirements": [x.model_dump(mode="json") for x in r.requirements_for(work_id)],
            "decisions": [x.model_dump(mode="json") for x in r.decisions_for(work_id)],
            "assumptions": [x.model_dump(mode="json") for x in r.assumptions_for(work_id)],
            "open_questions": [x.model_dump(mode="json") for x in r.questions_for(work_id)],
            "task_links": [x.model_dump(mode="json") for x in r.task_links_for(work_id)],
            "runs": [x.model_dump(mode="json") for x in r.runs_for(work_id, limit=10)],
            "approvals": [x.model_dump(mode="json") for x in r.approvals_for(work_id)],
            "latest_report": (lambda rep: rep.model_dump(mode="json") if rep else None)(r.latest_report(work_id)),
        }

    @app.get("/api/work/{work_id}/context")
    def work_context(work_id: str, profile: Optional[str] = None):
        if profile and profile not in PROFILES:
            raise HTTPException(400, f"profile must be one of {', '.join(PROFILES)}")
        try:
            return {"markdown": svc.context_markdown(work_id, profile)}
        except KeyError:
            raise HTTPException(404, f"{work_id} does not exist")

    @app.get("/api/inbox")
    def inbox():
        out = []
        for rep in svc.inbox():
            d = rep.model_dump(mode="json")
            d["disputed"] = rep.disputed
            try:
                d["work_title"] = svc.get(rep.work_id).title
            except KeyError:
                d["work_title"] = rep.work_id
            d["approvals"] = [a.model_dump(mode="json") for a in svc.repo.approvals_for(rep.work_id)
                              if a.run_id == rep.run_id]
            out.append(d)
        return out

    @app.post("/api/reports/{report_id}/review")
    def review(report_id: str, body: ReviewBody):
        try:
            rep = svc.verify_report(report_id, body.outcome, body.note)
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e))
        return {"report_id": rep.id, "outcome": body.outcome, "sent": 0}

    @app.post("/api/approvals/{approval_id}")
    def approval(approval_id: str, body: ApprovalBody):
        try:
            a = svc.decide_approval(approval_id, body.approve, body.payload)
        except KeyError as e:
            raise HTTPException(404, str(e))
        return a.model_dump(mode="json")

    @app.get("/api/tasks")
    def tasks(state: Optional[str] = "open", org: Optional[str] = None):
        return [dict(t.model_dump(mode="json"), age_days=t.age_days, quiet_days=t.quiet_days)
                for t in svc.tasks(None if state == "all" else state, org=org or None)]

    @app.get("/api/board")
    def board(org: Optional[str] = None):
        return svc.board(org or None)

    @app.post("/api/board/move")
    def move(body: MoveBody):
        try:
            t = svc.move_task(body.task_id, body.column, body.order)
        except KeyError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return dict(t.model_dump(mode="json"), age_days=t.age_days)

    @app.post("/api/tasks/push")
    def push(body: list[PushBody]):
        """Same contract as the task_push MCP tool, in bulk. Read-only systems push what they found;
        the store decides what is new, what is still open and what has gone quiet."""
        from ecp.domain import TaskCandidate, TaskKind
        kinds = {k.value for k in TaskKind}
        out = []
        for b in body:
            if b.kind not in kinds:
                raise HTTPException(400, f"kind must be one of {', '.join(sorted(kinds))}")
            t = svc.push_task(TaskCandidate(
                source=b.source, ref=b.ref, text=b.text, kind=TaskKind(b.kind), project=b.project,
                url=b.url, assignee=b.assignee, assignee_is_me=b.assignee_is_me, origin=b.origin,
                correlate=[(c[0], c[1]) for c in b.correlate if len(c) == 2]))
            out.append({"id": t.id, "ref": t.ref, "column": t.column.value, "org": t.org})
        return {"pushed": len(out), "tasks": out}

    @app.get("/api/orgs")
    def orgs():
        return svc.org_summary()

    @app.get("/api/sources")
    def sources():
        return [s.model_dump() for s in svc.source_status()]

    @app.post("/api/sync")
    def sync():
        return svc.sync()

    @app.post("/api/tasks/{task_id}/close")
    def close_task(task_id: str, body: TaskCloseBody):
        try:
            t = svc.close_task(task_id, body.note, body.drop)
        except KeyError as e:
            raise HTTPException(404, str(e))
        return t.model_dump(mode="json")

    @app.get("/api/learning")
    def learning():
        return [c.as_dict() for c in svc.learning.courses()]

    @app.post("/api/learning/{course_id}/weeks/{week_n}")
    def learning_tick(course_id: str, week_n: int, body: LearningBody):
        try:
            return svc.learning.set_item(course_id, week_n, body.item, body.done).as_dict()
        except UnknownCourse as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/profiles")
    def profiles():
        return [p.model_dump(mode="json") for p in PROFILES.values()]

    @app.get("/api/audit")
    def audit(n: int = 40):
        return svc.repo.audit_tail(n)  # type: ignore[attr-defined]

    @app.exception_handler(KeyError)
    def key_error(_request, exc):  # pragma: no cover
        return JSONResponse({"detail": str(exc)}, status_code=404)

    return app
