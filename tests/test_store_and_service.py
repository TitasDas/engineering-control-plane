from ecp.domain import Evidence, MessageMode, ProposedMessage, Report, Verdict, WorkStatus


def test_work_ids_are_sequential_and_searchable(svc):
    a = svc.new_work("Review PR 289", family="review")
    b = svc.new_work("Prep hours missing", family="investigate")
    assert (a.id, b.id) == ("WORK-1", "WORK-2")
    assert [w.id for w in svc.search("prep")] == ["WORK-2"]


def test_attach_and_find_by_source_ref(svc):
    w = svc.new_work("Entra retry", family="review")
    svc.attach(w.id, "jira", "issue", "PROJ-616", url="https://x/PROJ-616", excerpt="x" * 1000)
    srcs = svc.repo.sources_for(w.id)
    assert len(srcs[0].excerpt) == 400, "excerpts are capped; the original stays in Jira"
    assert [x.id for x in svc.repo.find_work_by_source_ref("jira", "PROJ-616")] == [w.id]


def test_context_puts_confirmed_requirements_first_and_uses_goal(svc):
    w = svc.new_work("Split PR 37", goal="nine branches and draft descriptions", family="build")
    svc.add_requirement(w.id, "proposed one")
    svc.add_requirement(w.id, "confirmed one", confirmed=True)
    svc.add_decision(w.id, "FK not transaction", rationale="long lock", decided_by="alex")
    svc.add_question(w.id, "4 or 5 peers?", target_person="titas")
    ctx = svc.context(w.id)
    assert ctx.done_means == "nine branches and draft descriptions"
    assert ctx.requirements[0].statement == "confirmed one"
    md = svc.context_markdown(w.id, "review")
    assert "## Your first line" in md and "4 or 5 peers?" in md and "FK not transaction" in md
    assert "Never send anything yourself" in md


def test_filing_a_report_creates_approvals_and_never_sends(svc):
    w = svc.new_work("Prep hours", family="investigate")
    rep = Report(work_id=w.id, run_id="run1", understood="26 sites missing prep hours", done_means="cause and count",
                 verdict=Verdict.needs_decision, verdict_line="backfill range is yours",
                 evidence=[Evidence(label="Query A", kind="query", ref="select ...", proves="26 rows")],
                 proposed_messages=[ProposedMessage(target="slack:#zca_data_channel", mode=MessageMode.post, text="Found it."),
                                    ProposedMessage(target="jira:PROJ-470", mode=MessageMode.post, text="Root cause..."),
                                    ProposedMessage(target="email:support@", mode=MessageMode.post, text="Hi")])
    rep, approvals = svc.file_report(rep)
    modes = {a.target: a.mode for a in approvals}
    assert modes["slack:#zca_data_channel"] == "paste", "Slack is always paste-ready"
    assert modes["jira:PROJ-470"] == "post"
    assert modes["email:support@"] == "draft"
    assert all(a.state.value == "pending" for a in approvals)
    assert svc.get(w.id).status == WorkStatus.review
    assert svc.inbox()[0].id == rep.id


def test_inbox_sorts_disputed_first(svc):
    from ecp.domain import IndependentCheck, Stance
    w1 = svc.new_work("a"); w2 = svc.new_work("b")
    ok = Report(work_id=w1.id, run_id="r", understood="a", done_means="a", verdict=Verdict.done, verdict_line="ok")
    bad = Report(work_id=w2.id, run_id="r", understood="b", done_means="b", verdict=Verdict.done, verdict_line="ok",
                 independent_check=IndependentCheck(vendor="openai", stance=Stance.disputes, notes=["no"]))
    svc.file_report(ok); svc.file_report(bad)
    assert [r.work_id for r in svc.inbox()] == [w2.id, w1.id]


def test_audit_log_records_every_write(svc):
    w = svc.new_work("x"); svc.add_decision(w.id, "d")
    actions = [r["action"] for r in svc.repo.audit_tail(10)]
    assert "work.create" in actions and "decision.add" in actions
