import json

from typer.testing import CliRunner

from ecp.cli import app
from ecp import mcp_server

runner = CliRunner()


def run(db, *args):
    r = runner.invoke(app, ["--db", str(db), *args])
    assert r.exit_code == 0, r.output
    return r.output


def test_cli_round_trip(tmp_path):
    db = tmp_path / "cli.sqlite"
    out = run(db, "new", "Review PR 289", "--family", "review", "--goal", "a proven review")
    assert out.startswith("WORK-1")
    run(db, "attach", "WORK-1", "github", "pr", "org/repo#289", "--url", "https://github.com/org/repo/pull/289")
    run(db, "add-question", "WORK-1", "Configurable budget?", "--for", "alex")
    ctx = run(db, "context", "WORK-1")
    assert "org/repo#289" in ctx and "Configurable budget?" in ctx
    shown = json.loads(run(db, "show", "WORK-1", "--json"))
    assert shown["work"]["goal"] == "a proven review" and len(shown["sources"]) == 1
    rep = {"work_id": "WORK-1", "run_id": "r1", "understood": "review 289", "done_means": "proven review",
           "verdict": "done", "verdict_line": "two findings", "did": [], "evidence": [], "check_in_two_minutes": [],
           "not_done": [], "assumptions": [],
           "proposed_messages": [{"target": "github:org/repo#289", "mode": "post", "text": "LGTM with two notes"}],
           "questions_for_user": []}
    out = run(db, "report", "WORK-1", str(_write(tmp_path, rep)))
    assert "1 approval(s) pending, nothing sent" in out
    inbox = run(db, "inbox")
    assert "WORK-1" in inbox
    assert "work.create" in run(db, "audit")


def _write(tmp_path, obj):
    p = tmp_path / "rep.json"; p.write_text(json.dumps(obj)); return p


def test_mcp_tools_share_the_store(tmp_path, monkeypatch):
    monkeypatch.setenv("ECP_DB", str(tmp_path / "mcp.sqlite"))
    monkeypatch.setattr(mcp_server, "_service", None)
    created = json.loads(mcp_server.work_create("Split PR 37", goal="nine branches", family="build"))
    wid = created["id"]
    mcp_server.work_add_source(wid, "github", "pr", "org/repo#37", url="https://x/37")
    mcp_server.work_add_decision(wid, "FK not transaction", "long lock", "alex")
    md = mcp_server.work_get_context(wid, "build")
    assert "nine branches" in md and "FK not transaction" in md and "org/repo#37" in md
    assert mcp_server.work_get_context(wid, "nope").startswith("error")
    got = json.loads(mcp_server.work_get(wid))
    assert got["work"]["id"] == wid and len(got["decisions"]) == 1
    import asyncio
    names = [t.name for t in asyncio.run(mcp_server.mcp.list_tools())]
    assert {"work_search", "work_get", "work_get_context", "work_add_source", "work_add_requirement",
            "work_add_decision", "work_add_question", "work_report", "work_create",
            "task_push", "tasks_list"} <= set(names)


def test_task_push_is_idempotent_and_validates_kind(tmp_path, monkeypatch):
    monkeypatch.setenv("ECP_DB", str(tmp_path / "push.sqlite"))
    monkeypatch.setattr(mcp_server, "_service", None)
    first = json.loads(mcp_server.task_push("slack", "C1/1.0", "Alex asked for the split", kind="next_action"))
    again = json.loads(mcp_server.task_push("slack", "C1/1.0", "Alex asked for the split"))
    assert first["id"] == again["id"]
    assert mcp_server.task_push("slack", "C1/2.0", "x", kind="nonsense").startswith("error")
    assert len(json.loads(mcp_server.tasks_list())) == 1
