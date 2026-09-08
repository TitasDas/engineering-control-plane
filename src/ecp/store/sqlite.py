"""SQLite repository. One file, WAL mode, schema created on first open, migrated by version."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Type, TypeVar

from pydantic import BaseModel

from ecp.domain import (
    AgentRun, Approval, Assumption, Decision, BoardColumn, OpenQuestion, Report, Requirement, Source, Task,
    TaskCandidate, TaskLink, TaskState, WorkItem,
)

SCHEMA_VERSION = 1


class _Locked:
    """Serialises every statement onto one connection. Keeps `with self.con:` working as a transaction."""

    def __init__(self, con: sqlite3.Connection, lock: "threading.RLock"):
        self._con = con
        self._lock = lock

    def execute(self, sql: str, params: tuple = ()):
        with self._lock:
            return self._con.execute(sql, params)

    def executescript(self, sql: str):
        with self._lock:
            return self._con.executescript(sql)

    def __enter__(self):
        self._lock.acquire()
        return self._con.__enter__()

    def __exit__(self, *exc):
        try:
            return self._con.__exit__(*exc)
        finally:
            self._lock.release()

T = TypeVar("T", bound=BaseModel)

# One JSON document per row, plus the columns we filter on. Cheap to evolve while the model is moving;
# the Postgres implementation can normalise later behind the same protocol.
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS work_items (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, status TEXT NOT NULL, family TEXT NOT NULL,
  title TEXT NOT NULL, org TEXT NOT NULL DEFAULT 'unassigned', updated_at TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY, work_id TEXT NOT NULL, provider TEXT NOT NULL, ref TEXT NOT NULL, doc TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_sources_ref ON sources(provider, ref);
CREATE TABLE IF NOT EXISTS requirements (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assumptions (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS open_questions (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, resolved INTEGER NOT NULL DEFAULT 0, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_links (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_runs (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, created_at TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, run_id TEXT NOT NULL,
  created_at TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0, disputed INTEGER NOT NULL DEFAULT 0, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, work_id TEXT NOT NULL, state TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, source TEXT NOT NULL, ref TEXT NOT NULL, state TEXT NOT NULL,
  work_id TEXT, org TEXT NOT NULL DEFAULT 'unassigned', col TEXT NOT NULL DEFAULT 'todo',
  last_seen TEXT NOT NULL, doc TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ux_tasks_identity ON tasks(source, ref);
CREATE TABLE IF NOT EXISTS audit_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
"""


def _dump(m: BaseModel) -> str:
    return m.model_dump_json()


def _load(cls: Type[T], doc: str) -> T:
    return cls.model_validate_json(doc)


class SQLiteRepository:
    def __init__(self, path: str | os.PathLike[str] | None = None, workspace_id: str = "default", user: str = "me"):
        p = Path(os.path.expanduser(str(path or os.environ.get("ECP_DB", "~/.local/share/ecp/ecp.sqlite"))))
        if str(p) != ":memory:":
            p.parent.mkdir(parents=True, exist_ok=True)
        self.path = p
        self.workspace_id = workspace_id
        self.user = user
        # check_same_thread=False plus one lock: the web server answers on worker threads, and this is a
        # single-user local store, so one serialised connection is simpler and safer than a pool.
        self._raw = sqlite3.connect(str(p), isolation_level=None, check_same_thread=False)
        self._raw.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self.con = _Locked(self._raw, self._lock)
        if str(p) != ":memory:":
            self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        # a store written before orgs existed has the rows but not the column
        for table in ("tasks", "work_items"):
            cols = {r["name"] for r in self.con.execute(f"PRAGMA table_info({table})")}
            if "org" not in cols:
                self.con.execute(f"ALTER TABLE {table} ADD COLUMN org TEXT NOT NULL DEFAULT 'unassigned'")
        cols = {r["name"] for r in self.con.execute("PRAGMA table_info(tasks)")}
        if "col" not in cols:
            self.con.execute("ALTER TABLE tasks ADD COLUMN col TEXT NOT NULL DEFAULT 'todo'")
        row = self.con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        if row is None:
            self.con.execute("INSERT INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
        # future: step migrations from int(row['value']) to SCHEMA_VERSION

    # ---- work ----
    def next_work_id(self) -> str:
        with self.con:
            row = self.con.execute("SELECT value FROM meta WHERE key='work_seq'").fetchone()
            n = int(row["value"]) + 1 if row else 1
            self.con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('work_seq',?)", (str(n),))
        return f"WORK-{n}"

    def add_work(self, item: WorkItem) -> WorkItem:
        self.con.execute(
            "INSERT INTO work_items(id,workspace_id,status,family,title,org,updated_at,doc) VALUES(?,?,?,?,?,?,?,?)",
            (item.id, item.workspace_id, item.status.value, item.family.value, item.title, item.org,
             item.updated_at.isoformat(), _dump(item)))
        self.audit(self.user, "work.create", item.id, item.title)
        return item

    def get_work(self, work_id: str) -> Optional[WorkItem]:
        row = self.con.execute("SELECT doc FROM work_items WHERE id=?", (work_id,)).fetchone()
        return _load(WorkItem, row["doc"]) if row else None

    def update_work(self, item: WorkItem) -> WorkItem:
        item.updated_at = datetime.now(item.updated_at.tzinfo)
        self.con.execute(
            "UPDATE work_items SET status=?,family=?,title=?,org=?,updated_at=?,doc=? WHERE id=?",
            (item.status.value, item.family.value, item.title, item.org, item.updated_at.isoformat(),
             _dump(item), item.id))
        self.audit(self.user, "work.update", item.id, item.status.value)
        return item

    def list_work(self, status: Optional[str] = None, org: Optional[str] = None) -> list[WorkItem]:
        sql, params, where = "SELECT doc FROM work_items", [], []
        if status:
            where.append("status=?"); params.append(status)
        if org:
            where.append("org=?"); params.append(org)
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = self.con.execute(sql + " ORDER BY updated_at DESC", tuple(params))
        return [_load(WorkItem, r["doc"]) for r in rows]

    def search_work(self, text: str) -> list[WorkItem]:
        like = f"%{text}%"
        rows = self.con.execute(
            "SELECT doc FROM work_items WHERE id LIKE ? OR title LIKE ? OR doc LIKE ? ORDER BY updated_at DESC",
            (like, like, like))
        return [_load(WorkItem, r["doc"]) for r in rows]

    # ---- attachments ----
    def _add(self, table: str, m: BaseModel, extra: dict | None = None) -> BaseModel:
        cols = {"id": m.id, "work_id": m.work_id, "doc": _dump(m)}  # type: ignore[attr-defined]
        cols.update(extra or {})
        keys = ",".join(cols); qs = ",".join("?" * len(cols))
        self.con.execute(f"INSERT INTO {table}({keys}) VALUES({qs})", tuple(cols.values()))
        return m

    def _for(self, table: str, cls: Type[T], work_id: str, where: str = "", params: tuple = ()) -> list[T]:
        rows = self.con.execute(f"SELECT doc FROM {table} WHERE work_id=? {where} ORDER BY rowid", (work_id, *params))
        return [_load(cls, r["doc"]) for r in rows]

    def add_source(self, s: Source) -> Source:
        self._add("sources", s, {"provider": s.provider, "ref": s.ref})
        self.audit(self.user, "source.add", s.work_id, f"{s.provider}:{s.ref}")
        return s

    def sources_for(self, work_id: str) -> list[Source]:
        return self._for("sources", Source, work_id)

    def find_work_by_source_ref(self, provider: str, ref: str) -> list[WorkItem]:
        rows = self.con.execute(
            "SELECT DISTINCT w.doc FROM sources s JOIN work_items w ON w.id=s.work_id WHERE s.provider=? AND s.ref=?",
            (provider, ref))
        return [_load(WorkItem, r["doc"]) for r in rows]

    def add_requirement(self, r: Requirement) -> Requirement:
        return self._add("requirements", r)  # type: ignore[return-value]

    def requirements_for(self, work_id: str) -> list[Requirement]:
        return self._for("requirements", Requirement, work_id)

    def add_decision(self, d: Decision) -> Decision:
        self._add("decisions", d); self.audit(self.user, "decision.add", d.work_id, d.statement[:80]); return d

    def decisions_for(self, work_id: str) -> list[Decision]:
        return self._for("decisions", Decision, work_id)

    def add_assumption(self, a: Assumption) -> Assumption:
        return self._add("assumptions", a)  # type: ignore[return-value]

    def assumptions_for(self, work_id: str) -> list[Assumption]:
        return self._for("assumptions", Assumption, work_id)

    def add_question(self, q: OpenQuestion) -> OpenQuestion:
        return self._add("open_questions", q, {"resolved": int(q.resolved)})  # type: ignore[return-value]

    def questions_for(self, work_id: str, open_only: bool = False) -> list[OpenQuestion]:
        return self._for("open_questions", OpenQuestion, work_id, "AND resolved=0" if open_only else "")

    def resolve_question(self, question_id: str, resolution: str) -> Optional[OpenQuestion]:
        row = self.con.execute("SELECT doc FROM open_questions WHERE id=?", (question_id,)).fetchone()
        if not row:
            return None
        q = _load(OpenQuestion, row["doc"]); q.resolved = True; q.resolution = resolution
        self.con.execute("UPDATE open_questions SET resolved=1, doc=? WHERE id=?", (_dump(q), q.id))
        self.audit(self.user, "question.resolve", q.work_id, resolution[:80])
        return q

    def add_task_link(self, t: TaskLink) -> TaskLink:
        return self._add("task_links", t)  # type: ignore[return-value]

    def task_links_for(self, work_id: str) -> list[TaskLink]:
        return self._for("task_links", TaskLink, work_id)

    # ---- runs, reports, approvals ----
    def add_run(self, r: AgentRun) -> AgentRun:
        self._add("agent_runs", r, {"created_at": r.created_at.isoformat()})
        self.audit(self.user, "run.create", r.work_id, f"{r.runner}/{r.role}")
        return r

    def update_run(self, r: AgentRun) -> AgentRun:
        self.con.execute("UPDATE agent_runs SET doc=? WHERE id=?", (_dump(r), r.id)); return r

    def get_run(self, run_id: str) -> Optional[AgentRun]:
        row = self.con.execute("SELECT doc FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        return _load(AgentRun, row["doc"]) if row else None

    def runs_for(self, work_id: str, limit: int = 5) -> list[AgentRun]:
        rows = self.con.execute(
            "SELECT doc FROM agent_runs WHERE work_id=? ORDER BY created_at DESC LIMIT ?", (work_id, limit))
        return [_load(AgentRun, r["doc"]) for r in rows]

    def add_report(self, r: Report) -> Report:
        if not r.id:
            from ecp.domain import new_id
            r.id = new_id()
        self.con.execute(
            "INSERT INTO reports(id,work_id,run_id,created_at,reviewed,disputed,doc) VALUES(?,?,?,?,0,?,?)",
            (r.id, r.work_id, r.run_id, r.created_at.isoformat(), int(r.disputed), _dump(r)))
        self.audit(self.user, "report.add", r.work_id, r.verdict.value)
        return r

    def get_report(self, report_id: str) -> Optional[Report]:
        row = self.con.execute("SELECT doc FROM reports WHERE id=?", (report_id,)).fetchone()
        return _load(Report, row["doc"]) if row else None

    def latest_report(self, work_id: str) -> Optional[Report]:
        row = self.con.execute(
            "SELECT doc FROM reports WHERE work_id=? ORDER BY created_at DESC LIMIT 1", (work_id,)).fetchone()
        return _load(Report, row["doc"]) if row else None

    def inbox(self) -> list[Report]:
        rows = self.con.execute(
            "SELECT doc FROM reports WHERE reviewed=0 ORDER BY disputed DESC, created_at ASC")
        return [_load(Report, r["doc"]) for r in rows]

    def mark_reviewed(self, report_id: str, outcome: str) -> None:
        self.con.execute("UPDATE reports SET reviewed=1 WHERE id=?", (report_id,))
        self.audit(self.user, f"report.{outcome}", report_id)

    def add_approval(self, a: Approval) -> Approval:
        self._add("approvals", a, {"state": a.state.value})
        self.audit(self.user, "approval.create", a.work_id, f"{a.action} {a.target}")
        return a

    def update_approval(self, a: Approval) -> Approval:
        self.con.execute("UPDATE approvals SET state=?, doc=? WHERE id=?", (a.state.value, _dump(a), a.id))
        self.audit(self.user, f"approval.{a.state.value}", a.work_id, f"{a.action} {a.target}")
        return a

    def approvals_for(self, work_id: str) -> list[Approval]:
        return self._for("approvals", Approval, work_id)

    # ---- tasks ----
    def upsert_task(self, c: TaskCandidate, org: str = "unassigned") -> Task:
        """One row per (source, ref). Seeing it again extends it; it never resets the age."""
        from datetime import date as _date
        today = _date.today()
        row = self.con.execute("SELECT doc FROM tasks WHERE source=? AND ref=?", (c.source, c.ref)).fetchone()
        if row:
            t = _load(Task, row["doc"])
            if t.last_seen != today:
                t.times_seen += 1
            t.last_seen = today
            t.text = c.text or t.text          # sources reword; keep the latest wording
            t.url = c.url or t.url
            t.project = c.project or t.project
            t.org = org or t.org
            if c.assignee or not c.assignee_is_me:      # the source knows; believe it
                t.assignee = c.assignee
                t.assignee_is_me = c.assignee_is_me
            if t.state == TaskState.quiet:      # restated after going quiet means it is open again
                t.state = TaskState.open
                t.column = BoardColumn.todo
            self._save_task(t)
            return t
        t = Task(source=c.source, ref=c.ref, text=c.text, kind=c.kind, project=c.project, url=c.url,
                 org=org, assignee=c.assignee, assignee_is_me=c.assignee_is_me,
                 column=BoardColumn.todo if c.assignee_is_me else BoardColumn.not_mine,
                 first_seen=c.first_seen or today, last_seen=today,
                 workspace_id=self.workspace_id, created_by=self.user)
        self.con.execute(
            "INSERT INTO tasks(id,source,ref,state,work_id,org,col,last_seen,doc) VALUES(?,?,?,?,?,?,?,?,?)",
            (t.id, t.source, t.ref, t.state.value, t.work_id, t.org, t.column.value,
             t.last_seen.isoformat(), _dump(t)))
        self.audit(self.user, "task.new", f"{t.source}:{t.ref}", t.text[:80])
        return t

    def _save_task(self, t: Task) -> Task:
        self.con.execute("UPDATE tasks SET state=?, work_id=?, org=?, col=?, last_seen=?, doc=? WHERE id=?",
                         (t.state.value, t.work_id, t.org, t.column.value, t.last_seen.isoformat(),
                          _dump(t), t.id))
        return t

    def get_task(self, task_id: str) -> Optional[Task]:
        row = self.con.execute("SELECT doc FROM tasks WHERE id=?", (task_id,)).fetchone()
        return _load(Task, row["doc"]) if row else None

    def list_tasks(self, state: Optional[str] = None, source: Optional[str] = None,
                   org: Optional[str] = None) -> list[Task]:
        sql, params = "SELECT doc FROM tasks", []
        where = []
        if state:
            where.append("state=?"); params.append(state)
        if source:
            where.append("source=?"); params.append(source)
        if org:
            where.append("org=?"); params.append(org)
        if where:
            sql += " WHERE " + " AND ".join(where)
        return [_load(Task, r["doc"]) for r in self.con.execute(sql, tuple(params))]

    def link_task_to_work(self, task_id: str, work_id: Optional[str]) -> Optional[Task]:
        t = self.get_task(task_id)
        if t is None:
            return None
        t.work_id = work_id
        return self._save_task(t)

    def close_task(self, task_id: str, by: str = "me", note: str = "", state: str = "done") -> Optional[Task]:
        from datetime import datetime as _dt, timezone as _tz
        t = self.get_task(task_id)
        if t is None:
            return None
        t.state = TaskState(state)
        t.column = BoardColumn.done
        t.closed_at = _dt.now(_tz.utc)
        t.closed_by = by
        t.note = note or t.note
        self.audit(self.user, f"task.{state}", f"{t.source}:{t.ref}", by)
        return self._save_task(t)

    def reconcile_source(self, source: str, seen_refs: set[str], closes_its_own: bool) -> dict:
        """What a source stopped returning. Gone quiet, or closed when the source's silence is a real close."""
        quiet, closed = 0, 0
        for t in self.list_tasks(source=source):
            if t.ref in seen_refs or t.state in (TaskState.done, TaskState.dropped):
                continue
            if closes_its_own:
                self.close_task(t.id, by="source", state="done"); closed += 1
            elif t.state != TaskState.quiet:
                t.state = TaskState.quiet; self._save_task(t); quiet += 1
        return {"quiet": quiet, "closed": closed}

    def audit(self, actor: str, action: str, target: str, detail: str = "") -> None:
        self.con.execute("INSERT INTO audit_log(at,actor,action,target,detail) VALUES(?,?,?,?,?)",
                         (datetime.utcnow().isoformat(), actor, action, target, detail))

    def last_action_at(self, action: str) -> Optional[str]:
        row = self.con.execute("SELECT at FROM audit_log WHERE action=? ORDER BY seq DESC LIMIT 1",
                               (action,)).fetchone()
        return row["at"] if row else None

    def audit_tail(self, n: int = 20) -> list[dict]:
        rows = self.con.execute("SELECT at,actor,action,target,detail FROM audit_log ORDER BY seq DESC LIMIT ?", (n,))
        return [dict(r) for r in rows]
