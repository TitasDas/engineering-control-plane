"""Example data so a fresh install opens in a working state instead of an empty shell.
Every item is marked as an example. Real dispatch replaces all of it."""
from __future__ import annotations

from ecp.domain import Evidence, IndependentCheck, MessageMode, ProposedMessage, QuestionForUser, Report, Stance, Verdict
from ecp.service import Service


def seed(svc: Service) -> list[str]:
    ids: list[str] = []

    # 1 review, worked by Claude, checked by an OpenAI model, agrees
    w = svc.new_work("Review PR 289, Entra retry on new guest invites", family="review",
                     goal="A GitHub review with each finding proven, and a one-line status for the channel")
    ids.append(w.id)
    svc.attach(w.id, "github", "pr", "org/repo#289", url="https://github.com/org/repo/pull/289",
               title="Retry Entra eventual-consistency failures on new guest invites", excerpt="9 files, +1623 −109")
    svc.attach(w.id, "jira", "issue", "PROJ-616", url="https://example.atlassian.net/browse/PROJ-616",
               title="Inviting a new user as Company Viewer fails with an Entra invitation error")
    svc.attach(w.id, "slack", "message", "C0/1788.1", title="Review request in the standup channel",
               excerpt="can you review the portal PRs, 288 and 289 as well. Thanks.")
    svc.add_decision(w.id, "Retry only on the one error signature, with a time budget",
                     rationale="A broad retry would mask unrelated failures", decided_by="the PR author")
    svc.file_report(Report(
        work_id=w.id, run_id="seed-1",
        understood="Review PR 289, which adds a narrow retry around Entra's eventual consistency on first-time guest invites.",
        done_means="A GitHub review with every finding proven against a concrete input, plus a status line for the channel.",
        verdict=Verdict.done, verdict_line="Four findings, one of them blocking",
        did=["Read the diff and the linked ticket", "Walked one failing invite through the retry path",
             "Ran the unit suite in the worktree"],
        evidence=[
            Evidence(label="Diff", kind="diff", ref="worktree work/1-entra-retry", proves="the retry wraps only the role-assignment call"),
            Evidence(label="Tests", kind="test_output", proves="29 passed, covering backoff, exhaustion and the budget clamp", ref="29 passed in 4.2s"),
            Evidence(label="Trace", kind="link", ref="api-dev run 2026-09-04", proves="the happy path did not regress, no retry was logged"),
        ],
        check_in_two_minutes=["Open the diff and confirm the retry sits around the role write only",
                              "Run the suite in the worktree and expect 29 passed"],
        not_done=["Did not exercise the retry against a live tenant, only the recorded failure sequence"],
        assumptions=["The captured failure sequence still matches what Entra returns today"],
        independent_check=IndependentCheck(vendor="openai", model="codex", stance=Stance.agrees,
                                           notes=["Re-read the diff and reproduced all four findings",
                                                  "Agrees the blocking one is the unbounded budget on the outer call"]),
        proposed_messages=[
            ProposedMessage(target="github:org/repo#289", mode=MessageMode.post,
                            text="Four notes, one blocking. The retry is scoped correctly to the role write, and the tests cover backoff and exhaustion. Blocking: the outer call has no overall time budget, so a slow replica can hold the request open past the gateway timeout. Suggest a single deadline around the whole invite sequence."),
            ProposedMessage(target="slack:#product_tech_daily", mode=MessageMode.paste,
                            text="Reviewed 289. Scoped retry looks right and the tests cover the failure sequence. One blocking note on the missing overall deadline, left it on the PR."),
        ]))

    # 2 investigate, disputed by the other vendor
    w2 = svc.new_work("Prep hours missing on the dashboard for 26 sites", family="investigate",
                      goal="The failing step named at the SQL level, a count of affected sites, and a fix prepared in Keboola")
    ids.append(w2.id)
    svc.attach(w2.id, "slack", "thread", "C1/1788.2", title="Coach asks why prep hours are missing",
               excerpt="a few sites are showing no prep hours since early July, can someone look")
    svc.attach(w2.id, "jira", "issue", "PROJ-470", url="https://example.atlassian.net/browse/PROJ-470")
    svc.add_question(w2.id, "Backfill from each site's effective date, or leave history and fix forward?",
                     why="Changes what the historical figures say", target_person="the product owner",
                     draft_answer="Backfill from the effective date, as in July's fix, so the two runs agree.")
    svc.file_report(Report(
        work_id=w2.id, run_id="seed-2",
        understood="Prep hours are missing on the dashboard for about 26 sites since early July.",
        done_means="The failing step named at the SQL level, a count of affected sites, and a fix ready in Keboola.",
        verdict=Verdict.needs_decision, verdict_line="Cause found and fix prepared. The backfill range is yours to choose",
        did=["Traced the prep flag from the view down to the fact table",
             "Ran the join with and without ClientID", "Prepared the transformation change, did not apply it"],
        evidence=[
            Evidence(label="Query A", kind="query", ref="select count(*) ... where IsPrepHour = 0",
                     proves="26 sites have no prep row where the source has hours"),
            Evidence(label="Query B", kind="query", ref="same join with ClientID added",
                     proves="all 26 return rows once the join key is corrected"),
            Evidence(label="Change", kind="diff", ref="keboola transformation, one join condition", proves="what the fix would alter"),
        ],
        check_in_two_minutes=["Run query A against prod and expect 26 rows",
                              "Open the transformation diff, one join condition changed"],
        not_done=["No backfill has been run", "Like-for-like prep is still not fixed"],
        assumptions=["Each site's effective date is the right start for a backfill, as in July's fix"],
        independent_check=IndependentCheck(vendor="openai", model="codex", stance=Stance.disputes,
                                           notes=["Agrees on the cause and the transformation diff",
                                                  "Disputes the count: query A was run against dev, not prod, so 26 is unconfirmed on the data that matters",
                                                  "Re-run on prod before quoting the number to anyone"]),
        questions_for_user=[QuestionForUser(question="Backfill from each site's effective date (a), or leave history and fix forward (b)?",
                                            draft_answer="(a), matching July's fix, so the two corrections agree.")],
        proposed_messages=[
            ProposedMessage(target="slack:#zca_data_channel", mode=MessageMode.paste,
                            text="Found it. The prep row is dropped downstream when the ClientID join fails. Fix is ready in Keboola. I need a call on the backfill range, (a) from each site's effective date or (b) fix forward only, then I run it."),
            ProposedMessage(target="jira:PROJ-470", mode=MessageMode.post,
                            text="Root cause: the prep row is dropped when the ClientID join fails in the fact table. Fix prepared in the Keboola transformation, not applied. Awaiting a decision on the backfill range."),
        ]))

    # 3 build, worked by Codex, checked by Claude, caveats
    w3 = svc.new_work("Split PR 37 into nine module PRs", family="build",
                      goal="Nine branches with draft descriptions, each buildable on its own")
    ids.append(w3.id)
    svc.attach(w3.id, "github", "pr", "org/repo#37", url="https://github.com/org/repo/pull/37",
               title="Client reporting tool v2", excerpt="55 files, +6346 −6. Behind a feature flag, off by default")
    svc.add_decision(w3.id, "Foreign key rather than one long transaction",
                     rationale="80 children at ~18 queries each would hold a transaction open for minutes", decided_by="the PR author")
    svc.file_report(Report(
        work_id=w3.id, run_id="seed-3",
        understood="Split the 55-file reporting PR into nine module PRs that can be reviewed and merged one at a time.",
        done_means="Nine branches with draft descriptions, each building on its own.",
        verdict=Verdict.done_with_caveats, verdict_line="Eight of nine build. Module 7 fails on a missing migration",
        did=["Grouped the diff by module and dependency order", "Created nine branches in the worktree",
             "Ran the build on each", "Wrote a draft description per branch"],
        evidence=[Evidence(label="Branches", kind="link", ref="work/3-split-1 through work/3-split-9", proves="the nine branches exist"),
                  Evidence(label="Builds", kind="test_output", ref="8 pass, 1 fail (module 7)", proves="which modules stand alone")],
        check_in_two_minutes=["git branch --list 'work/3-split-*' and expect nine",
                              "Check out work/3-split-7 and run the build to see the failure"],
        not_done=["Nothing pushed", "No PRs opened"],
        assumptions=["The dependency order in the module map still holds after the rebase"],
        independent_check=IndependentCheck(vendor="anthropic", model="claude", stance=Stance.agrees,
                                           notes=["Reproduced the module 7 failure the same way",
                                                  "The split boundaries match the module map on the issue"]),
        proposed_messages=[ProposedMessage(target="slack:#product_tech_daily", mode=MessageMode.paste,
                                           text="Split 37 into nine module branches. Eight build clean, module 7 needs its migration moved earlier in the order. Nothing pushed yet, say the word and I open them in dependency order.")]))
    return ids
