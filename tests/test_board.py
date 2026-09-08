"""Moving tasks around the board.

Two rules are load-bearing. Dropping a task in Done is me closing it, which is allowed because I am
the one doing it. Dragging it back out reopens it, for the same reason. Sync must respect both.
"""
import pytest

from ecp.domain import BoardColumn, TaskCandidate, TaskState


@pytest.fixture
def three(svc, use_sources):
    src = FakeSource(items=[TaskCandidate(source="fake", ref=r, text=f"task {r}") for r in ("a", "b", "c")])
    use_sources(src)
    svc.sync()
    return src


from conftest import FakeSource  # noqa: E402


def ids(svc, column):
    return [t["ref"] for t in svc.board()["columns"][column]]


def test_everything_starts_in_to_do(svc, three):
    assert sorted(ids(svc, "todo")) == ["a", "b", "c"]
    assert ids(svc, "doing") == [] and ids(svc, "done") == []


def test_moving_to_in_progress_keeps_it_open(svc, three):
    t = svc.tasks()[0]
    moved = svc.move_task(t.id, "doing")
    assert moved.column == BoardColumn.doing and moved.state == TaskState.open
    assert moved.ref in ids(svc, "doing")
    assert svc.today()["task_counts"]["doing"] == 1


def test_dropping_it_in_done_closes_it(svc, three):
    t = svc.tasks()[0]
    moved = svc.move_task(t.id, "done")
    assert moved.state == TaskState.done and moved.closed_by == "me" and moved.closed_at is not None
    assert moved.ref not in ids(svc, "todo")
    assert moved.ref in ids(svc, "done")
    assert len(svc.tasks("open")) == 2


def test_dragging_it_back_out_of_done_reopens_it(svc, three):
    t = svc.tasks()[0]
    svc.move_task(t.id, "done")
    back = svc.move_task(t.id, "doing")
    assert back.state == TaskState.open and back.closed_at is None and back.closed_by == ""
    assert back.ref in ids(svc, "doing")


def test_a_closed_task_is_not_resurrected_by_the_next_sync(svc, three):
    """The source still lists it. I closed it. My decision stands."""
    t = svc.tasks()[0]
    svc.move_task(t.id, "done")
    svc.sync()
    assert svc.repo.get_task(t.id).state == TaskState.done
    assert len(svc.tasks("open")) == 2


def test_the_order_i_put_a_column_in_is_the_order_it_keeps(svc, three):
    todo = svc.board()["columns"]["todo"]
    reversed_ids = [t["id"] for t in reversed(todo)]
    svc.move_task(reversed_ids[0], "todo", order=reversed_ids)
    assert [t["id"] for t in svc.board()["columns"]["todo"]] == reversed_ids
    svc.sync()
    assert [t["id"] for t in svc.board()["columns"]["todo"]] == reversed_ids, "a sync must not reshuffle it"


def test_ordering_one_column_leaves_the_other_alone(svc, three):
    a, b, c = svc.board()["columns"]["todo"]
    svc.move_task(a["id"], "doing", order=[a["id"]])
    todo_ids = [t["id"] for t in svc.board()["columns"]["todo"]]
    assert set(todo_ids) == {b["id"], c["id"]}


def test_an_unknown_column_or_task_is_refused(svc, three):
    t = svc.tasks()[0]
    with pytest.raises(ValueError, match="column must be"):
        svc.move_task(t.id, "somewhere")
    with pytest.raises(KeyError):
        svc.move_task("nope", "doing")


def test_the_board_endpoint_matches_the_service(loaded, three=None):
    from fastapi.testclient import TestClient
    from ecp.api import create_app
    c = TestClient(create_app(loaded))
    b = c.get("/api/board").json()
    assert set(b["columns"]) == {"todo", "doing", "done", "not_mine"}
    assert c.post("/api/board/move", json={"task_id": "nope", "column": "doing", "order": []}).status_code == 404


def test_a_dropped_task_can_be_brought_back(svc, three):
    t = svc.tasks()[0]
    svc.close_task(t.id, drop=True)
    assert svc.repo.get_task(t.id).state == TaskState.dropped
    back = svc.move_task(t.id, "todo")
    assert back.state == TaskState.open and back.column == BoardColumn.todo
    assert back.ref in ids(svc, "todo")


def test_something_assigned_to_someone_else_lands_aside(svc, use_sources):
    """A source that names an owner is believed. Nothing of mine is hidden by a source that stays quiet."""
    use_sources(FakeSource(items=[
        TaskCandidate(source="jira", ref="PROJ-1", text="mine", assignee="Titas Das", assignee_is_me=True),
        TaskCandidate(source="jira", ref="PROJ-2", text="theirs", assignee="Sam", assignee_is_me=False),
        TaskCandidate(source="jira", ref="PROJ-3", text="unsaid")]))
    svc.sync()
    b = svc.board()
    assert [t["ref"] for t in b["columns"]["todo"]] == ["PROJ-1", "PROJ-3"]
    assert [t["ref"] for t in b["columns"]["not_mine"]] == ["PROJ-2"]
    assert b["columns"]["not_mine"][0]["assignee"] == "Sam"
    assert svc.today()["task_counts"]["not_mine"] == 1
    assert svc.today()["task_counts"]["open"] == 2, "the ones aside do not pad my own count"


def test_claiming_one_moves_it_onto_my_board_and_a_sync_leaves_it(svc, use_sources):
    src = FakeSource(items=[TaskCandidate(source="jira", ref="PROJ-2", text="theirs",
                                          assignee="Sam", assignee_is_me=False)])
    use_sources(src)
    svc.sync()
    t = svc.repo.list_tasks()[0]
    claimed = svc.move_task(t.id, "todo")
    assert claimed.column == BoardColumn.todo
    svc.sync()
    assert svc.repo.get_task(t.id).column == BoardColumn.todo, "my placement outlives the source's opinion"
    assert "task.claimed" in [r["action"] for r in svc.repo.audit_tail(20)]


def test_one_i_do_not_want_can_be_dropped(svc, use_sources):
    use_sources(FakeSource(items=[TaskCandidate(source="jira", ref="PROJ-2", text="theirs",
                                                assignee="Sam", assignee_is_me=False)]))
    svc.sync()
    t = svc.repo.list_tasks()[0]
    svc.close_task(t.id, drop=True)
    assert svc.board()["columns"]["not_mine"] == []
