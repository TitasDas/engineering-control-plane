"""MCP server over stdio. The same task records the CLI uses, as tools any agent session can call.
Tool names use underscores because MCP tool names cannot contain dots.
Built on the MCP Python SDK 2.x MCPServer (FastMCP in 1.x)."""
from __future__ import annotations

import json
from typing import Optional

from mcp.server.mcpserver import MCPServer

from ecp.domain import PROFILES, Report, TaskCandidate, TaskKind
from ecp.service import Service

mcp = MCPServer("engineering-control-plane")
_service: Optional[Service] = None


def service() -> Service:
    global _service
    if _service is None:
        _service = Service.open()
    return _service


def _j(obj) -> str:
    if hasattr(obj, "model_dump"):
        obj = obj.model_dump(mode="json")
    elif isinstance(obj, list):
        obj = [o.model_dump(mode="json") if hasattr(o, "model_dump") else o for o in obj]
    return json.dumps(obj, default=str)


@mcp.tool()
def work_search(text: str) -> str:
    """Search WORK items by id, title or content. Returns a JSON list."""
    return _j(service().search(text))


@mcp.tool()
def work_get(work_id: str) -> str:
    """One WORK item with its sources, requirements, decisions, assumptions, open questions and task links, as JSON."""
    s = service(); w = s.get(work_id)
    return json.dumps({
        "work": w.model_dump(mode="json"),
        "sources": [x.model_dump(mode="json") for x in s.repo.sources_for(work_id)],
        "requirements": [x.model_dump(mode="json") for x in s.repo.requirements_for(work_id)],
        "decisions": [x.model_dump(mode="json") for x in s.repo.decisions_for(work_id)],
        "assumptions": [x.model_dump(mode="json") for x in s.repo.assumptions_for(work_id)],
        "open_questions": [x.model_dump(mode="json") for x in s.repo.questions_for(work_id)],
        "task_links": [x.model_dump(mode="json") for x in s.repo.task_links_for(work_id)],
    }, default=str)


@mcp.tool()
def work_get_context(work_id: str, profile: Optional[str] = None) -> str:
    """The context package for a WORK item as markdown. Profile: review, build, investigate, operate, design,
    coordinate, communicate. Defaults to the item's family. Read this before starting work on the item."""
    if profile and profile not in PROFILES:
        return f"error: profile must be one of {', '.join(PROFILES)}"
    return service().context_markdown(work_id, profile)


@mcp.tool()
def work_create(title: str, goal: str = "", family: str = "build", priority: str = "normal") -> str:
    """Create a WORK item. family is one of the seven profiles."""
    return _j(service().new_work(title, goal, family, priority))


@mcp.tool()
def work_add_source(work_id: str, provider: str, kind: str, ref: str, url: str = "", title: str = "",
                    excerpt: str = "", author: str = "") -> str:
    """Attach a pointer to something in another system: provider slack|jira|confluence|github|email|teams|notes,
    kind thread|message|issue|page|pr|commit|file, ref the provider's id. Keep the excerpt short; the original stays put."""
    return _j(service().attach(work_id, provider, kind, ref, url, title, excerpt, author))


@mcp.tool()
def work_add_requirement(work_id: str, statement: str, acceptance: str = "", confirmed: bool = False) -> str:
    """Record a requirement. Mark confirmed only when a person confirmed it, otherwise it is proposed."""
    return _j(service().add_requirement(work_id, statement, acceptance, confirmed))


@mcp.tool()
def work_add_decision(work_id: str, statement: str, rationale: str = "", decided_by: str = "") -> str:
    """Record a decision that was made, by whom, and why."""
    return _j(service().add_decision(work_id, statement, rationale, decided_by))


@mcp.tool()
def work_add_question(work_id: str, question: str, why_it_matters: str = "", target_person: str = "",
                      draft_answer: str = "") -> str:
    """Record an open question for a person. Do not answer it yourself; propose a draft answer if you have one."""
    return _j(service().add_question(work_id, question, why_it_matters, target_person, draft_answer))


@mcp.tool()
def task_push(source: str, ref: str, text: str, kind: str = "next_action", project: str = "",
              url: str = "", assignee: str = "", assignee_is_me: bool = True,
              correlate_provider: str = "", correlate_ref: str = "") -> str:
    """Record something I owe, from a system this machine cannot reach on its own, chiefly Slack and
    Jira. source is slack|jira|ecp, ref is that system's stable id (a thread ts, an issue key), kind is
    review|ticket|next_action|waiting_for|todo|question. Pushing the same (source, ref) twice updates the
    task rather than duplicating it, and never resets its age. Do not push things that are already done.

    Set assignee to whoever the source says owns it, and assignee_is_me to false when that is someone
    else: the task then sits in the board's Not assigned to me column until it is claimed or dropped."""
    if kind not in {k.value for k in TaskKind}:
        return f"error: kind must be one of {', '.join(k.value for k in TaskKind)}"
    correlate = [(correlate_provider, correlate_ref)] if correlate_provider and correlate_ref else []
    t = service().push_task(TaskCandidate(source=source, ref=ref, text=text, kind=TaskKind(kind),
                                          project=project, url=url, assignee=assignee,
                                          assignee_is_me=assignee_is_me, correlate=correlate))
    return _j(t)


@mcp.tool()
def tasks_list(state: str = "open") -> str:
    """What I still owe, as JSON, oldest first. state is open|quiet|done|dropped|all."""
    return json.dumps([dict(t.model_dump(mode="json"), age_days=t.age_days)
                       for t in service().tasks(None if state == "all" else state)], default=str)


@mcp.tool()
def work_report(report_json: str) -> str:
    """File the seven-part report for a run. JSON with: work_id, run_id, understood, done_means, verdict
    (done|done_with_caveats|blocked|needs_decision), verdict_line, did[], evidence[{label,kind,ref,proves}],
    check_in_two_minutes[], not_done[], assumptions[], proposed_messages[{target,mode,text}],
    questions_for_user[{question,draft_answer}]. Nothing is sent; each proposed message becomes a pending approval."""
    rep = Report.model_validate_json(report_json)
    rep, approvals = service().file_report(rep)
    return json.dumps({"report_id": rep.id, "verdict": rep.verdict.value, "approvals_pending": len(approvals), "sent": 0})


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
