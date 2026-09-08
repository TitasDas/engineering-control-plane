import json

import pytest
from fastapi.testclient import TestClient

from ecp.api import create_app
from ecp.config import Config
from ecp.learning import Learning, UnknownCourse
from ecp.service import Service
from ecp.store import SQLiteRepository

SYLLABUS = {
    "course": {"code": "CS146S", "title": "The Modern Software Developer",
               "archive_2025": "https://themodernsoftware.dev/fall2025"},
    "weeks": [
        {"n": 1, "name": "Coding LLMs", "topics": ["prompting"],
         "sessions": [{"date": "Mon 9/22:", "lead": "intro",
                       "links": [{"label": "Slides", "href": "https://slides/1"}]}],
         "reading": [{"label": "a paper", "href": "https://r/1"}],
         "assignment": {"label": "Prompting", "href": "https://gh/week1"},
         "recap": {"url": "https://yt/1", "minutes": 14, "channel": "someone", "official": False}},
        # No slides, no reading, no assignment: this week can only have notes.
        {"n": 2, "name": "The future", "topics": [], "sessions": [{"date": "Mon 12/1:", "lead": "wrap up"}],
         "reading": [], "assignment": None, "recap": None},
    ],
}
PLAN = {"weeks": [{"n": 1, "goal": "get prompting into your hands", "hours": 5}]}


def course_dir(tmp_path, progress=None, plan=PLAN):
    root = tmp_path / "a-course"
    (root / "data").mkdir(parents=True)
    (root / "data" / "syllabus.json").write_text(json.dumps(SYLLABUS))
    (root / "data" / "progress.json").write_text(json.dumps(progress or {"weeks": {}}))
    if plan is not None:
        (root / "data" / "plan.json").write_text(json.dumps(plan))
    return root


def learning_for(root, **entry):
    return Learning(Config({"learning": {"courses": [{"path": str(root), **entry}]}}))


def test_a_week_only_carries_the_items_it_could_have(tmp_path):
    c = learning_for(course_dir(tmp_path)).get("a-course")
    w1, w2 = c.weeks
    assert list(w1.items) == ["slides", "reading", "recap", "assignment", "writeup", "notes"]
    assert list(w2.items) == ["notes"], "week 2 has no slides, reading, recap or assignment"
    assert c.as_dict()["items_total"] == 7, "the denominator counts only what exists"
    assert c.title == "CS146S: The Modern Software Developer"
    assert w1.goal == "get prompting into your hands" and w1.hours == 5


def test_progress_and_next_come_from_the_courses_own_file(tmp_path):
    root = course_dir(tmp_path, {"weeks": {"1": {"slides": True, "reading": True, "done_on": None}}})
    c = learning_for(root).get("a-course").as_dict()
    assert c["items_done"] == 2 and c["weeks_closed"] == 0
    assert c["next"] == {"n": 1, "name": "Coding LLMs", "item": "recap", "label": "Recap"}, \
        "next up is the first unticked item in week order"


def test_ticking_the_last_item_closes_the_week_and_unticking_reopens_it(tmp_path):
    root = course_dir(tmp_path)
    lg = learning_for(root)
    lg.set_item("a-course", 2, "notes", True)
    saved = json.loads((root / "data" / "progress.json").read_text())
    assert saved["weeks"]["2"]["notes"] is True
    assert saved["weeks"]["2"]["done_on"], "week 2 had one item, so ticking it closes the week"
    lg.set_item("a-course", 2, "notes", False)
    assert json.loads((root / "data" / "progress.json").read_text())["weeks"]["2"]["done_on"] is None


def test_a_half_finished_week_is_not_closed(tmp_path):
    root = course_dir(tmp_path)
    c = learning_for(root).set_item("a-course", 1, "slides", True)
    w1 = next(w for w in c.weeks if w.n == 1)
    assert w1.done == 1 and w1.done_on is None


def test_it_refuses_an_item_a_week_does_not_have(tmp_path):
    lg = learning_for(course_dir(tmp_path))
    with pytest.raises(ValueError, match="has no 'assignment'"):
        lg.set_item("a-course", 2, "assignment", True)
    with pytest.raises(ValueError, match="no week 9"):
        lg.set_item("a-course", 9, "notes", True)
    with pytest.raises(UnknownCourse):
        lg.get("not-a-course")


def test_a_missing_data_file_is_reported_not_raised(tmp_path):
    root = tmp_path / "empty"
    (root / "data").mkdir(parents=True)
    c = learning_for(root).get("empty")
    assert c.weeks == [] and "syllabus.json is missing" in c.error
    with pytest.raises(ValueError, match="is missing"):
        learning_for(root).set_item("empty", 1, "notes", True)


def test_the_plan_file_is_optional(tmp_path):
    c = learning_for(course_dir(tmp_path, plan=None)).get("a-course")
    assert c.weeks[0].goal == "" and c.weeks[0].hours is None, "no plan, but the weeks still read"


def test_a_tick_runs_the_courses_render_command(tmp_path):
    root = course_dir(tmp_path)
    learning_for(root, render="touch rendered.flag").set_item("a-course", 2, "notes", True)
    assert (root / "rendered.flag").exists(), "the repo's own checklist and notes get regenerated"


def test_a_broken_render_command_does_not_lose_the_tick(tmp_path):
    root = course_dir(tmp_path)
    c = learning_for(root, render="definitely-not-a-command").set_item("a-course", 2, "notes", True)
    assert next(w for w in c.weeks if w.n == 2).items["notes"] is True


# ---- through the API ----

@pytest.fixture
def client(tmp_path):
    root = course_dir(tmp_path)
    cfg = Config({"learning": {"courses": [{"path": str(root), "org": "personal"}]}})
    svc = Service(SQLiteRepository(tmp_path / "t.sqlite"), cfg)
    return TestClient(create_app(svc)), root


def test_api_lists_courses_and_ticks_items(client):
    c, root = client
    courses = c.get("/api/learning").json()
    assert len(courses) == 1 and courses[0]["org"] == "personal"
    r = c.post("/api/learning/a-course/weeks/1", json={"item": "slides", "done": True})
    assert r.status_code == 200 and r.json()["items_done"] == 1
    assert json.loads((root / "data" / "progress.json").read_text())["weeks"]["1"]["slides"] is True


def test_api_says_what_is_wrong(client):
    c, _ = client
    assert c.post("/api/learning/nope/weeks/1", json={"item": "notes", "done": True}).status_code == 404
    bad = c.post("/api/learning/a-course/weeks/2", json={"item": "assignment", "done": True})
    assert bad.status_code == 400 and "has no 'assignment'" in bad.json()["detail"]


def test_learning_is_empty_and_quiet_with_nothing_configured(tmp_path):
    svc = Service(SQLiteRepository(tmp_path / "t.sqlite"), Config({}))
    assert TestClient(create_app(svc)).get("/api/learning").json() == []
