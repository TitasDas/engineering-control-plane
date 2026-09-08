import pytest

from ecp.config import Config
from ecp.domain import (
    Evidence, IndependentCheck, MessageMode, ProposedMessage, QuestionForUser, Report, Stance,
    TaskCandidate, TaskKind, Verdict,
)
from ecp.service import Service
from ecp.sources import SourceStatus
from ecp.store import SQLiteRepository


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


@pytest.fixture
def fake_source():
    return FakeSource


@pytest.fixture
def use_sources(monkeypatch):
    """Point the service at fake sources instead of the real machine."""
    def _use(*sources):
        import ecp.service as mod
        monkeypatch.setattr(mod, "build_sources", lambda cfg: (list(sources), []))
    return _use


@pytest.fixture
def repo(tmp_path):
    return SQLiteRepository(tmp_path / "t.sqlite")


@pytest.fixture
def svc(repo):
    return Service(repo, Config({}))


@pytest.fixture
def loaded(svc):
    """Three work items with reports on them: one clean, one disputed, one with caveats.
    Built here rather than shipped as sample data, so the product never carries invented work."""
    a = svc.new_work("Review PR 289", family="review", goal="a proven review")
    svc.attach(a.id, "github", "pr", "org/repo#289", url="https://github.com/org/repo/pull/289")
    svc.attach(a.id, "jira", "issue", "PROJ-616")
    svc.file_report(Report(
        work_id=a.id, run_id="r-a", understood="Review PR 289", done_means="a proven review",
        verdict=Verdict.done, verdict_line="two findings",
        evidence=[Evidence(label="Diff", kind="diff", ref="wt", proves="the retry is scoped")],
        independent_check=IndependentCheck(vendor="openai", stance=Stance.agrees, notes=["reproduced"]),
        proposed_messages=[ProposedMessage(target="github:org/repo#289", mode=MessageMode.post, text="LGTM"),
                           ProposedMessage(target="slack:#chan", mode=MessageMode.post, text="reviewed 289"),
                           ProposedMessage(target="email:support@x", mode=MessageMode.post, text="hi")]))

    b = svc.new_work("Prep hours missing", family="investigate", goal="cause and count")
    svc.add_question(b.id, "Backfill (a) or fix forward (b)?", target_person="the product owner",
                     draft_answer="(a)")
    svc.file_report(Report(
        work_id=b.id, run_id="r-b", understood="26 sites missing prep hours", done_means="cause and count",
        verdict=Verdict.needs_decision, verdict_line="range is yours",
        evidence=[Evidence(label="Query A", kind="query", ref="select ...", proves="26 rows")],
        independent_check=IndependentCheck(vendor="openai", stance=Stance.disputes, notes=["ran on dev"]),
        questions_for_user=[QuestionForUser(question="(a) or (b)?", draft_answer="(a)")],
        proposed_messages=[ProposedMessage(target="jira:PROJ-470", mode=MessageMode.post, text="root cause")]))

    c = svc.new_work("Split PR 37", family="build", goal="nine branches")
    svc.file_report(Report(work_id=c.id, run_id="r-c", understood="split 37", done_means="nine branches",
                           verdict=Verdict.done_with_caveats, verdict_line="module 7 fails"))
    return svc
