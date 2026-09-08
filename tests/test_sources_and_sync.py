"""Sync must never invent a task and never decide one is finished. These pin both."""
from datetime import date, timedelta

import pytest

from ecp.domain import TaskCandidate, TaskKind, TaskState
from ecp.sources import SourceStatus, TaskSource
from ecp.sources.registry import build_sources
from ecp.config import Config


class FakeSource:
    """Stands in for a real system: returns whatever the test hands it."""

    def __init__(self, name="fake", items=None, available=True, closes_its_own=False, blow_up=False):
        self.name = name
        self.items = items or []
        self._available = available
        self.closes_its_own = closes_its_own
        self.blow_up = blow_up

    def status(self):
        return SourceStatus(name=self.name, available=self._available, detail="test")

    def fetch(self):
        if self.blow_up:
            raise RuntimeError("the API is down")
        return self.items


def cand(ref, text="a thing", first=None, kind=TaskKind.next_action, correlate=None):
    return TaskCandidate(source="fake", ref=ref, text=text, kind=kind, first_seen=first,
                         correlate=correlate or [])


def patch(svc, *sources, monkeypatch=None):
    import ecp.service as mod
    monkeypatch.setattr(mod, "build_sources", lambda cfg: (list(sources), []))


def test_fake_source_satisfies_the_protocol():
    assert isinstance(FakeSource(), TaskSource)


def test_first_sync_creates_tasks_and_keeps_the_source_age(svc, monkeypatch):
    old = date.today() - timedelta(days=30)
    patch(svc, FakeSource(items=[cand("a", "one", first=old), cand("b", "two")]), monkeypatch=monkeypatch)
    r = svc.sync()
    assert r["summary"]["new"] == 2
    ages = {t.ref: t.age_days for t in svc.tasks()}
    assert ages["a"] == 30, "a source that knows when it started wins over today"
    assert ages["b"] == 0


def test_seeing_it_again_extends_rather_than_restarting(svc, monkeypatch):
    src = FakeSource(items=[cand("a", "one")])
    patch(svc, src, monkeypatch=monkeypatch)
    svc.sync()
    first = svc.tasks()[0]
    src.items = [cand("a", "one, reworded")]
    svc.sync()
    again = svc.tasks()[0]
    assert again.id == first.id and again.first_seen == first.first_seen
    assert again.text == "one, reworded", "the latest wording wins"
    assert svc.sync()["summary"]["new"] == 0


def test_a_task_that_stops_appearing_goes_quiet_not_done(svc, monkeypatch):
    src = FakeSource(items=[cand("a")])
    patch(svc, src, monkeypatch=monkeypatch)
    svc.sync()
    src.items = []
    svc.sync()
    t = svc.repo.list_tasks()[0]
    assert t.state == TaskState.quiet, "nothing here may conclude a commitment was met"
    assert t.closed_at is None


def test_a_source_that_closes_its_own_may_close(svc, monkeypatch):
    src = FakeSource(items=[cand("org/repo#1")], closes_its_own=True)
    patch(svc, src, monkeypatch=monkeypatch)
    svc.sync()
    src.items = []
    svc.sync()
    t = svc.repo.list_tasks()[0]
    assert t.state == TaskState.done and t.closed_by == "source"


def test_a_quiet_task_reopens_when_it_is_restated(svc, monkeypatch):
    src = FakeSource(items=[cand("a")])
    patch(svc, src, monkeypatch=monkeypatch)
    svc.sync(); src.items = []; svc.sync()
    assert svc.repo.list_tasks()[0].state == TaskState.quiet
    src.items = [cand("a")]
    svc.sync()
    assert svc.repo.list_tasks()[0].state == TaskState.open


def test_one_broken_source_does_not_stop_the_others(svc, monkeypatch):
    patch(svc, FakeSource("bad", blow_up=True), FakeSource("good", items=[cand("a")]), monkeypatch=monkeypatch)
    r = svc.sync()
    bad = [s for s in r["sources"] if s["name"] == "bad"][0]
    assert bad["available"] is False and "the API is down" in bad["detail"]
    assert len(svc.tasks()) == 1


def test_an_unavailable_source_leaves_its_tasks_alone(svc, monkeypatch):
    src = FakeSource(items=[cand("a")])
    patch(svc, src, monkeypatch=monkeypatch)
    svc.sync()
    src._available = False
    svc.sync()
    assert svc.repo.list_tasks()[0].state == TaskState.open, "cannot reach it is not the same as it went away"


def test_a_task_links_to_work_only_on_an_unambiguous_match(svc, monkeypatch):
    w = svc.new_work("Review 289", family="review")
    svc.attach(w.id, "github", "pr", "org/repo#289")
    patch(svc, FakeSource(items=[cand("org/repo#289", correlate=[("github", "org/repo#289")]),
                                 cand("org/repo#999", correlate=[("github", "org/repo#999")])]),
          monkeypatch=monkeypatch)
    svc.sync()
    linked = {t.ref: t.work_id for t in svc.tasks()}
    assert linked["org/repo#289"] == w.id
    assert linked["org/repo#999"] is None, "no match means no guess"


def test_only_i_close_a_task(svc, monkeypatch):
    patch(svc, FakeSource(items=[cand("a")]), monkeypatch=monkeypatch)
    svc.sync()
    t = svc.tasks()[0]
    closed = svc.close_task(t.id, note="done by hand")
    assert closed.state == TaskState.done and closed.closed_by == "me"
    assert svc.tasks() == []
    with pytest.raises(KeyError):
        svc.close_task("nope")


def test_registry_reports_an_unknown_source_rather_than_ignoring_it():
    sources, problems = build_sources(Config({"sources": {"nope": {"enabled": True}}}))
    assert sources == [] and "unknown source 'nope'" in problems[0]


def test_registry_default_is_the_two_that_need_no_token():
    sources, problems = build_sources(Config({}))
    assert {s.name for s in sources} == {"notes", "github"} and problems == []


def test_jira_names_the_variables_it_needs(monkeypatch):
    for v in ("ATLASSIAN_SITE", "ATLASSIAN_EMAIL", "ATLASSIAN_API_TOKEN"):
        monkeypatch.delenv(v, raising=False)
    from ecp.sources import JiraSource
    st = JiraSource().status()
    assert st.available is False
    assert "ATLASSIAN_SITE" in st.detail and "ATLASSIAN_API_TOKEN" in st.detail


def test_pushed_tasks_behave_like_fetched_ones(svc):
    """The path a Claude or Codex session uses for Slack and Jira, which this process cannot reach."""
    t = svc.push_task(TaskCandidate(source="slack", ref="C1/1788.1", text="Alex asked for the split",
                                    kind=TaskKind.next_action))
    assert t.state == TaskState.open and t.age_days == 0
    again = svc.push_task(TaskCandidate(source="slack", ref="C1/1788.1", text="Alex asked for the split"))
    assert again.id == t.id, "same identity, not a duplicate"
