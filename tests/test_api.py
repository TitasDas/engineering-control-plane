import pytest
from fastapi.testclient import TestClient

from ecp.api import create_app
from ecp.seed import seed


@pytest.fixture
def client(svc):
    seed(svc)
    return TestClient(create_app(svc))


def test_inbox_is_disputed_first_and_carries_its_approvals(client):
    inbox = client.get("/api/inbox").json()
    assert len(inbox) == 3
    assert inbox[0]["disputed"] is True, "the disputed report sorts to the top"
    assert inbox[0]["work_title"].startswith("Prep hours")
    slack = [a for a in inbox[0]["approvals"] if a["target"].startswith("slack")][0]
    assert slack["mode"] == "paste" and slack["state"] == "pending"


def test_today_counts_what_is_waiting(client):
    t = client.get("/api/today").json()
    assert len(t["reports_waiting"]) == 3 and t["disputed"] == 1
    assert len(t["approvals_waiting"]) == 5
    assert any(q["target_person"] for q in t["open_questions"])


def test_work_detail_and_context_package(client):
    ws = client.get("/api/work").json()
    wid = [w for w in ws if w["family"] == "review"][0]["id"]
    d = client.get(f"/api/work/{wid}").json()
    assert len(d["sources"]) == 3 and d["latest_report"]["verdict"] == "done"
    md = client.get(f"/api/work/{wid}/context").json()["markdown"]
    assert "org/repo#289" in md and "Never send anything yourself" in md
    assert client.get("/api/work/WORK-999").status_code == 404
    assert client.get(f"/api/work/{wid}/context?profile=nope").status_code == 400


def test_approving_a_paste_message_sends_nothing(client, svc):
    inbox = client.get("/api/inbox").json()
    a = [x for x in inbox[0]["approvals"] if x["mode"] == "paste"][0]
    r = client.post(f"/api/approvals/{a['id']}", json={"approve": True, "payload": "edited text"}).json()
    assert r["state"] == "approved" and r["payload"] == "edited text"
    assert r["result"] == "released to me, nothing sent"


def test_verifying_a_report_clears_it_from_the_inbox(client):
    rid = client.get("/api/inbox").json()[0]["id"]
    assert client.post(f"/api/reports/{rid}/review", json={"outcome": "verified"}).json()["sent"] == 0
    assert rid not in [r["id"] for r in client.get("/api/inbox").json()]


def test_send_back_puts_the_work_back_in_flight(client):
    rep = client.get("/api/inbox").json()[0]
    client.post(f"/api/reports/{rep['id']}/review", json={"outcome": "sent_back", "note": "re-run query A on prod"})
    w = client.get(f"/api/work/{rep['work_id']}").json()["work"]
    assert w["status"] == "implementing" and "prod" in w["next_action"]
