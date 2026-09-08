"""The ecp command. Every read has --json so other tools, Command Center included, can consume it."""
from __future__ import annotations

import json
import sys
from typing import Optional

import typer

from ecp import __version__
from ecp.config import Config
from ecp.domain import PROFILES, Report
from ecp.service import Service

app = typer.Typer(help="Engineering Control Plane", no_args_is_help=True, add_completion=False)
state: dict = {"config": None, "db": None}


def svc() -> Service:
    return Service.open(state["config"], state["db"])


def out(obj, as_json: bool, text: str | None = None) -> None:
    if as_json:
        if hasattr(obj, "model_dump"):
            obj = obj.model_dump(mode="json")
        elif isinstance(obj, list):
            obj = [o.model_dump(mode="json") if hasattr(o, "model_dump") else o for o in obj]
        typer.echo(json.dumps(obj, indent=2, default=str))
    else:
        typer.echo(text if text is not None else str(obj))


@app.callback()
def main(config: Optional[str] = typer.Option(None, "--config", help="Path to config.toml"),
         db: Optional[str] = typer.Option(None, "--db", help="Path to the SQLite store")):
    state["config"] = config
    state["db"] = db


@app.command()
def version():
    typer.echo(__version__)


@app.command()
def init():
    """Create the config file and the store."""
    cfg = Config.load(state["config"])
    p = cfg.write_default()
    s = Service.open(str(p), state["db"])
    typer.echo(f"config: {p}\nstore:  {s.repo.path}")


@app.command()
def new(title: str, goal: str = typer.Option("", "--goal"), family: str = typer.Option("build", "--family"),
        priority: str = typer.Option("normal", "--priority"), tag: list[str] = typer.Option([], "--tag"),
        org: Optional[str] = typer.Option(None, "--org", help="which organisation this belongs to"),
        as_json: bool = typer.Option(False, "--json")):
    """Create a WORK item."""
    if family not in PROFILES:
        raise typer.BadParameter(f"family must be one of {', '.join(PROFILES)}")
    try:
        w = svc().new_work(title, goal, family, priority, tag, org)
    except ValueError as e:
        raise typer.BadParameter(str(e))
    out(w, as_json, f"{w.id}  {w.title}  [{w.org}]")


@app.command("list")
def list_(status: Optional[str] = typer.Option(None, "--status"), org: Optional[str] = typer.Option(None, "--org"),
          as_json: bool = typer.Option(False, "--json")):
    items = svc().list(status, org)
    out(items, as_json, "\n".join(f"{w.id:9} {w.org:22} {w.status.value:18} {w.title}" for w in items) or "no work items")


@app.command()
def orgs(as_json: bool = typer.Option(False, "--json")):
    """The organisations work is split into, and what is open in each."""
    rows = svc().org_summary()
    out(rows, as_json, "\n".join(
        f"{r['id']:22} {r['name']:24} {r['open']:>4} open  {r['stale']:>3} over 3 weeks  oldest {r['oldest']}d"
        for r in rows))


@app.command()
def search(text: str, as_json: bool = typer.Option(False, "--json")):
    items = svc().search(text)
    out(items, as_json, "\n".join(f"{w.id:9} {w.status.value:18} {w.title}" for w in items) or "no matches")


@app.command()
def show(work_id: str, as_json: bool = typer.Option(False, "--json")):
    """Everything on one WORK item."""
    s = svc(); w = s.get(work_id)
    data = {"work": w, "sources": s.repo.sources_for(work_id), "requirements": s.repo.requirements_for(work_id),
            "decisions": s.repo.decisions_for(work_id), "assumptions": s.repo.assumptions_for(work_id),
            "open_questions": s.repo.questions_for(work_id), "task_links": s.repo.task_links_for(work_id),
            "runs": s.repo.runs_for(work_id), "approvals": s.repo.approvals_for(work_id)}
    if as_json:
        typer.echo(json.dumps({k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else
                                   [x.model_dump(mode="json") for x in v]) for k, v in data.items()}, indent=2, default=str))
        return
    lines = [f"{w.id}  {w.title}", f"  family {w.family.value} · status {w.status.value} · priority {w.priority}"]
    if w.goal: lines.append(f"  goal: {w.goal}")
    if w.summary: lines.append(f"  summary: {w.summary}")
    if w.next_action: lines.append(f"  next: {w.next_action}")
    for name in ("sources", "requirements", "decisions", "assumptions", "open_questions", "task_links", "runs", "approvals"):
        rows = data[name]
        if rows:
            lines.append(f"  {name} ({len(rows)}):")
            for r in rows:
                d = r.model_dump()
                label = d.get("statement") or d.get("question") or d.get("text") or d.get("summary") or d.get("ref") or d.get("runner")
                extra = f" [{d['status']}]" if name == "requirements" else (" [resolved]" if d.get("resolved") else "")
                prefix = f"{d['provider']}:{d['kind']} " if name == "sources" else ""
                lines.append(f"    - {prefix}{label}{extra}" + (f"  {d['url']}" if d.get("url") else ""))
    typer.echo("\n".join(lines))


@app.command()
def status(work_id: str, value: str):
    """Set the status: inbox, triaging, needs_clarification, ready, implementing, blocked, review, ready_to_publish, done, cancelled."""
    w = svc().set_status(work_id, value); typer.echo(f"{w.id} {w.status.value}")


@app.command("next")
def next_(work_id: str, text: str):
    """Record the next recommended action."""
    svc().set_next_action(work_id, text); typer.echo("ok")


@app.command()
def attach(work_id: str, provider: str, kind: str, ref: str, url: str = typer.Option("", "--url"),
           title: str = typer.Option("", "--title"), excerpt: str = typer.Option("", "--excerpt"),
           author: str = typer.Option("", "--author"), as_json: bool = typer.Option(False, "--json")):
    """Attach a source: ecp attach WORK-1 jira issue PROJ-616 --url https://..."""
    s = svc().attach(work_id, provider, kind, ref, url, title, excerpt, author)
    out(s, as_json, f"attached {s.provider}:{s.kind} {s.ref} to {work_id}")


@app.command("add-requirement")
def add_requirement(work_id: str, statement: str, acceptance: str = typer.Option("", "--accept"),
                    confirmed: bool = typer.Option(False, "--confirmed")):
    r = svc().add_requirement(work_id, statement, acceptance, confirmed); typer.echo(f"requirement {r.id} [{r.status.value}]")


@app.command("add-decision")
def add_decision(work_id: str, statement: str, rationale: str = typer.Option("", "--why"),
                 by: str = typer.Option("", "--by")):
    d = svc().add_decision(work_id, statement, rationale, by); typer.echo(f"decision {d.id}")


@app.command("add-assumption")
def add_assumption(work_id: str, statement: str, risk: str = typer.Option("", "--risk")):
    a = svc().add_assumption(work_id, statement, risk); typer.echo(f"assumption {a.id}")


@app.command("add-question")
def add_question(work_id: str, question: str, why: str = typer.Option("", "--why"),
                 for_: str = typer.Option("", "--for"), draft: str = typer.Option("", "--draft")):
    q = svc().add_question(work_id, question, why, for_, draft); typer.echo(f"question {q.id}")


@app.command("resolve-question")
def resolve_question(question_id: str, resolution: str):
    q = svc().resolve_question(question_id, resolution); typer.echo(f"resolved {q.id}")


@app.command("link-task")
def link_task(work_id: str, source: str, ref: str, relation: str = typer.Option("next_action", "--relation"),
              text: str = typer.Option("", "--text")):
    t = svc().link_task(work_id, source, ref, relation, text); typer.echo(f"linked {t.task_source}:{t.task_ref}")


@app.command()
def context(work_id: str, profile: Optional[str] = typer.Option(None, "--profile"),
            as_json: bool = typer.Option(False, "--json")):
    """The package an agent receives for this WORK item."""
    if profile and profile not in PROFILES:
        raise typer.BadParameter(f"profile must be one of {', '.join(PROFILES)}")
    s = svc()
    out(s.context(work_id, profile), as_json, s.context_markdown(work_id, profile))


@app.command()
def report(work_id: str, file: str = typer.Argument("-", help="JSON report, or - for stdin")):
    """File a report for a WORK item. Creates one pending approval per proposed message; sends nothing."""
    raw = sys.stdin.read() if file == "-" else open(file, encoding="utf-8").read()
    rep = Report.model_validate_json(raw)
    if rep.work_id != work_id:
        raise typer.BadParameter(f"report is for {rep.work_id}, not {work_id}")
    rep, approvals = svc().file_report(rep)
    typer.echo(f"report {rep.id} filed: {rep.verdict.value}. {len(approvals)} approval(s) pending, nothing sent.")


@app.command()
def inbox(as_json: bool = typer.Option(False, "--json")):
    """Reports waiting for me, disputed first."""
    reps = svc().inbox()
    lines = []
    for r in reps:
        flags = "disputed" if r.disputed else ("checked" if r.independent_check else "")
        lines.append(f"{r.work_id:9} {r.verdict.value:18} {flags:9} {r.understood[:60]}")
    out(reps, as_json, "\n".join(lines) or "inbox empty")


@app.command()
def profiles(as_json: bool = typer.Option(False, "--json")):
    """The seven context profiles."""
    ps = list(PROFILES.values())
    out(ps, as_json, "\n".join(f"{p.name:12} {p.can:24} {p.done_means}" for p in ps))


@app.command()
def ui(host: str = typer.Option("127.0.0.1", "--host"), port: int = typer.Option(8765, "--port"),
       open_browser: bool = typer.Option(True, "--open/--no-open"),
       sync_seconds: int = typer.Option(180, "--sync-seconds", help="0 to never pull on its own")):
    """Start the local web app: Today, Inbox, Work, Board. Binds to localhost only."""
    import threading
    import webbrowser

    import uvicorn

    from ecp.api import create_app

    url = f"http://{host}:{port}/"
    every = f"every {sync_seconds}s" if sync_seconds else "off"
    typer.echo(f"Engineering Control Plane on {url}\nStore: {svc().repo.path}\nSource sync: {every}\nCtrl-C to stop.")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(svc(), sync_seconds=sync_seconds), host=host, port=port, log_level="warning")


@app.command()
def sync(as_json: bool = typer.Option(False, "--json")):
    """Pull every enabled source and reconcile what I owe. Read-only. Never decides something is done."""
    r = svc().sync()
    if as_json:
        typer.echo(json.dumps(r, indent=2)); return
    for st in r["sources"]:
        mark = "ok  " if st["available"] else "off "
        typer.echo(f"{mark}{st['name']:8} {st.get('fetched', 0):>4} fetched  {st['detail']}")
    for p in r["problems"]:
        typer.echo(f"note: {p}")
    s = r["summary"]
    typer.echo(f"{s['new']} new, {s['seen']} still open, {s['quiet']} gone quiet, {s['closed']} closed by their source")


@app.command()
def sources(as_json: bool = typer.Option(False, "--json")):
    """Which sources are configured, and whether this machine can reach them."""
    sts = svc().source_status()
    out(sts, as_json, "\n".join(f"{'ok ' if s.available else 'off'} {s.name:8} {s.detail}" for s in sts))


@app.command()
def tasks(state: str = typer.Option("open", "--state", help="open | quiet | done | dropped | all"),
          org: Optional[str] = typer.Option(None, "--org", help="filter to one organisation"),
          as_json: bool = typer.Option(False, "--json")):
    """What I still owe, oldest first, with an age."""
    items = svc().tasks(None if state == "all" else state, org=org)
    lines = [f"{t.age_days:>4}d  {t.org[:12]:12} {t.source:7} {t.kind.value:12} {t.text[:60]}" for t in items]
    out([dict(t.model_dump(mode="json"), age_days=t.age_days) for t in items], as_json,
        "\n".join(lines) + (f"\n{len(items)} open" if lines else "nothing open"))


@app.command()
def board(org: Optional[str] = typer.Option(None, "--org"), as_json: bool = typer.Option(False, "--json")):
    """The board: to do, in progress, done."""
    b = svc().board(org)
    if as_json:
        typer.echo(json.dumps(b, indent=2, default=str)); return
    for name, label in (("todo", "To do"), ("doing", "In progress"), ("done", "Done")):
        items = b["columns"][name]
        typer.echo(f"\n{label} ({len(items)})")
        for t in items:
            typer.echo(f"  {t['age_days']:>4}d  {t['source']:7} {t['text'][:70]}")


@app.command("move-task")
def move_task(task_id: str, column: str = typer.Argument(..., help="todo | doing | done")):
    """Move a task between columns. Moving it to done closes it; moving it back reopens it."""
    try:
        t = svc().move_task(task_id, column)
    except (KeyError, ValueError) as e:
        raise typer.BadParameter(str(e))
    typer.echo(f"{t.column.value}: {t.text[:70]}")


@app.command("reopen-task")
def reopen_task(task_id: str):
    """Put a closed or dropped task back on the board, in To do."""
    t = svc().move_task(task_id, "todo"); typer.echo(f"open again: {t.text[:70]}")


@app.command("close-task")
def close_task(task_id: str, note: str = typer.Option("", "--note"),
               drop: bool = typer.Option(False, "--drop", help="not an action after all")):
    """Close a task, or drop it. Only I close a task; nothing here guesses."""
    t = svc().close_task(task_id, note, drop); typer.echo(f"{t.state.value}: {t.text[:70]}")


@app.command()
def learning(as_json: bool = typer.Option(False, "--json")):
    """Courses I am working through, read from their own folders."""
    cs = [c.as_dict() for c in svc().learning.courses()]
    lines = []
    for c in cs:
        if c["error"]:
            lines.append(f"{c['title']}: {c['error']}"); continue
        nx = c["next"]
        lines.append(f"{c['title']}  {c['weeks_closed']}/{c['weeks_total']} weeks closed, "
                     f"{c['items_done']}/{c['items_total']} items")
        lines.append(f"  next: {nx['label']}, week {nx['n']} {nx['name']}" if nx else "  next: nothing left")
        for w in c["weeks"]:
            ticks = " ".join(("x" if i["done"] else "-") + i["label"][:4].lower() for i in w["items"])
            lines.append(f"  {w['n']:>2}  {w['name'][:44]:<44} {w['done']}/{w['total']}  {ticks}")
    out(cs, as_json, "\n".join(lines) or "no courses configured under [learning]")


@app.command("learning-tick")
def learning_tick(course: str, week: int, item: str,
                  undo: bool = typer.Option(False, "--undo", help="untick it instead")):
    """Tick one item off a course week: slides, reading, recap, assignment, writeup or notes."""
    try:
        c = svc().learning.set_item(course, week, item, not undo)
    except (KeyError, ValueError) as e:
        raise typer.BadParameter(str(e))
    w = next(w for w in c.weeks if w.n == week)
    typer.echo(f"week {week}: " + "  ".join(f"[{'x' if v else ' '}] {k}" for k, v in w.items.items()))


@app.command()
def audit(n: int = typer.Option(20, "--n")):
    """The last n audit entries."""
    for row in svc().repo.audit_tail(n):  # type: ignore[attr-defined]
        typer.echo(f"{row['at'][:19]} {row['actor']:6} {row['action']:18} {row['target']:10} {row['detail']}")


if __name__ == "__main__":
    app()
