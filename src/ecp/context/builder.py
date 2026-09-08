"""Builds the package an agent receives. Profile decides what goes in; the token budget decides how much."""
from __future__ import annotations

from ecp.domain import PROFILES, RequirementStatus, WorkContext, WorkItem
from ecp.store import Repository


def build_context(repo: Repository, work_id: str, profile: str | None = None, max_sources: int = 12) -> WorkContext:
    work = repo.get_work(work_id)
    if work is None:
        raise KeyError(f"{work_id} does not exist")
    prof = PROFILES[profile or work.family.value]
    reqs = repo.requirements_for(work_id)
    # confirmed requirements first, superseded ones left out
    reqs = [r for r in reqs if r.status == RequirementStatus.confirmed] + \
           [r for r in reqs if r.status == RequirementStatus.proposed]
    sources = repo.sources_for(work_id)
    wanted = {f.split(":")[0] for f in prof.fetch}
    ranked = sorted(sources, key=lambda s: (s.provider not in wanted, -s.confidence, s.created_at))
    latest = repo.latest_report(work_id)
    done_means = work.goal or prof.done_means
    return WorkContext(
        profile=prof.name,
        work=work,
        done_means=done_means,
        requirements=reqs,
        decisions=repo.decisions_for(work_id),
        assumptions=repo.assumptions_for(work_id),
        open_questions=repo.questions_for(work_id, open_only=True),
        sources=ranked[:max_sources],
        task_links=[t for t in repo.task_links_for(work_id) if not t.closed],
        recent_runs=repo.runs_for(work_id, limit=3),
        latest_report=latest.model_dump(mode="json") if latest else None,
        evidence_expected=prof.evidence,
        publish_targets=prof.publish_targets,
        recommended_action=work.next_action,
    )


def render_context(ctx: WorkContext) -> str:
    """Markdown the agent reads. Short on purpose; links point back to the originals."""
    prof = PROFILES[ctx.profile]
    w: WorkItem = ctx.work
    out = [f"# {w.id}: {w.title}", "",
           f"Family: {w.family.value} · profile: {ctx.profile} · status: {w.status.value} · priority: {w.priority}", "",
           "## Done means", ctx.done_means, "",
           "## Your first line", "State the family and the done condition in your own words before doing anything. "
           "If you read the task differently from the line above, stop and report that.", ""]
    if prof.instructions:
        out += ["## Rules for this profile"] + [f"- {i}" for i in prof.instructions] + [""]
    if ctx.requirements:
        out += ["## Requirements"] + [f"- [{r.status.value}] {r.statement}" + (f"  (accept: {r.acceptance})" if r.acceptance else "")
                                      for r in ctx.requirements] + [""]
    if ctx.decisions:
        out += ["## Decisions already made"] + [f"- {d.statement}" + (f" ({d.decided_by})" if d.decided_by else "")
                                                + (f": {d.rationale}" if d.rationale else "") for d in ctx.decisions] + [""]
    if ctx.assumptions:
        out += ["## Assumptions in play"] + [f"- {a.statement}" + (f" (risk if wrong: {a.risk_if_wrong})" if a.risk_if_wrong else "")
                                             for a in ctx.assumptions] + [""]
    if ctx.open_questions:
        out += ["## Open questions, do not answer them yourself"] + [
            f"- {q.question}" + (f" (for {q.target_person})" if q.target_person else "") for q in ctx.open_questions] + [""]
    if ctx.sources:
        out += ["## Sources"] + [f"- {s.provider}:{s.kind} {s.ref}" + (f" {s.url}" if s.url else "")
                                 + (f" · {s.title}" if s.title else "") + (f"\n  > {s.excerpt}" if s.excerpt else "")
                                 for s in ctx.sources] + [""]
    if ctx.task_links:
        out += ["## Linked tasks"] + [f"- [{t.relation.value}] {t.task_source}:{t.task_ref} {t.text}" for t in ctx.task_links] + [""]
    if ctx.recent_runs:
        out += ["## Recent runs"] + [f"- {r.created_at:%Y-%m-%d %H:%M} {r.runner} ({r.role}) {r.status.value}" for r in ctx.recent_runs] + [""]
    if ctx.latest_report:
        lr = ctx.latest_report
        out += ["## Latest report", f"verdict: {lr['verdict']}: {lr['verdict_line']}"] + \
               [f"- not done: {x}" for x in lr.get("not_done", [])] + [""]
    out += ["## Report back with", "The seven parts, in order: understood and done means, verdict, what you did, evidence "
            f"({', '.join(ctx.evidence_expected)}), how to check in two minutes, not done and assumed, independent check if asked. "
            f"Then proposed messages for: {', '.join(ctx.publish_targets)}. Never send anything yourself.", ""]
    if ctx.recommended_action:
        out += ["## Recommended next action", ctx.recommended_action, ""]
    return "\n".join(out)
