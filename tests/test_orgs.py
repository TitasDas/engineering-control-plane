"""How a task lands in one organisation rather than another.

The rule follows `worksplit`, which decides client versus own by the git remote's org, not by a
hand-kept list that goes stale. Nothing here reads the wording of a task to guess where it belongs.
"""
import pytest

from ecp.config import Config
from ecp.domain import TaskCandidate, TaskKind
from conftest import FakeSource
from ecp.orgs import Orgs


@pytest.fixture
def orgs():
    return Orgs(Config({}))


def test_the_shipped_split_is_client_own_personal(orgs):
    assert [o.id for o in orgs] == ["example-client", "implant-intelligence", "personal"]
    assert {o.id: o.kind for o in orgs} == {"example-client": "client",
                                            "implant-intelligence": "own", "personal": "personal"}


def test_a_repo_in_the_client_org_is_client_work(orgs):
    assert orgs.classify("github", "Example-Client/client-portal") == "example-client"
    assert orgs.classify("github", "", "Example-Client/client-portal#289") == "example-client"


def test_any_other_repo_is_my_own(orgs):
    assert orgs.classify("github", "TitasDas/forced-move") == "implant-intelligence"
    assert orgs.classify("github", "julia-fulton/titas-das") == "implant-intelligence"


def test_the_notes_keep_their_own_three_way_split(orgs):
    """loops already separates the advance notes from the hobby journal from the to-do list."""
    assert orgs.classify("notes", "PROJ-595 alias test", origin="advance") == "example-client"
    assert orgs.classify("notes", "Readstand", origin="hobby") == "implant-intelligence"
    assert orgs.classify("notes", "todo", origin="todo") == "personal"


def test_a_jira_key_is_matched_on_its_project(orgs):
    assert orgs.classify("jira", "", "PROJ-616") == "example-client"
    assert orgs.classify("jira", "", "BUG-28") == "example-client"
    assert orgs.classify("jira", "", "OTHER-1") == "implant-intelligence", "no rule means the default org"


def test_anything_unmatched_falls_to_the_default_and_is_not_guessed(orgs):
    assert orgs.classify("slack", "#some-channel") == "implant-intelligence"
    assert orgs.classify("nowhere") == orgs.default_id


def test_orgs_come_from_config_when_given():
    o = Orgs(Config({"orgs": {"acme": {"name": "Acme", "kind": "client", "github_owners": ["acme-inc"],
                                       "default": True}}}))
    assert o.classify("github", "acme-inc/thing") == "acme"
    assert o.default_id == "acme"
    assert o.name("acme") == "Acme"


def test_sync_files_each_task_under_its_org(svc, use_sources):
    class Mixed(FakeSource):
        def fetch(self):
            return [
                TaskCandidate(source="github", ref="Example-Client/client-portal#1", text="review",
                              kind=TaskKind.review, project="Example-Client/client-portal"),
                TaskCandidate(source="github", ref="TitasDas/readstand#2", text="mine",
                              project="TitasDas/readstand"),
                TaskCandidate(source="notes", ref="n1", text="a chore", origin="todo", project="todo"),
            ]

    use_sources(Mixed(name="github"))
    svc.sync()
    by_org = {t.ref: t.org for t in svc.tasks()}
    assert by_org["Example-Client/client-portal#1"] == "example-client"
    assert by_org["TitasDas/readstand#2"] == "implant-intelligence"
    assert by_org["n1"] == "personal"
    assert {r["id"]: r["open"] for r in svc.org_summary()} == {
        "example-client": 1, "implant-intelligence": 1, "personal": 1}
    assert [t.ref for t in svc.tasks(org="personal")] == ["n1"]


def test_work_items_carry_an_org_and_reject_an_unknown_one(svc):
    w = svc.new_work("A client thing", org="example-client")
    assert w.org == "example-client"
    assert svc.new_work("Mine").org == "implant-intelligence", "the default org, not a guess"
    assert [x.id for x in svc.list(org="example-client")] == [w.id]
    with pytest.raises(ValueError, match="unknown org"):
        svc.new_work("x", org="nope")


def test_today_narrows_to_one_org(svc, use_sources):
    use_sources(FakeSource(items=[
        TaskCandidate(source="github", ref="Example-Client/a#1", text="client",
                      project="Example-Client/a"),
        TaskCandidate(source="github", ref="TitasDas/b#2", text="mine", project="TitasDas/b")]))
    svc.sync()
    assert svc.today("example-client")["task_counts"]["open"] == 1
    assert svc.today()["task_counts"]["open"] == 2


def test_board_columns_hold_real_tasks(svc, use_sources):
    use_sources(FakeSource(items=[
        TaskCandidate(source="github", ref="Example-Client/a#1", text="review a",
                      project="Example-Client/a"),
        TaskCandidate(source="github", ref="TitasDas/b#2", text="mine", project="TitasDas/b")]))
    svc.sync()
    b = svc.board()
    assert len(b["columns"]["todo"]) == 2, "everything starts in to do"
    assert b["columns"]["doing"] == [] and b["columns"]["done"] == []
    assert len(svc.board(org="example-client")["columns"]["todo"]) == 1
