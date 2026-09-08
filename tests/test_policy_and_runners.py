import pytest

from ecp.config import MissingSecret, require_env
from ecp.connectors import Capability, Connector, FakeConnector
from ecp.domain import Report, Stance, Verdict
from ecp.policy import Authority, Policy
from ecp.runners import FakeRunner, RunRequest, Runner, RunnerRegistry


def test_default_policy_is_safe_for_unknown_actions():
    p = Policy()
    assert p.authority("slack", "search") == Authority.read
    assert p.authority("github", "draft_pr") == Authority.prepare
    assert p.authority("github", "merge") == Authority.publish
    assert p.authority("newthing", "whatever") == Authority.publish, "unknown actions wait for a human"
    assert p.mode("slack") == "paste"


def test_policy_file_can_relax_but_defaults_fill_gaps():
    p = Policy({"github": {"draft_pr": "read"}})
    assert p.authority("github", "draft_pr") == Authority.read
    assert p.authority("github", "merge") == Authority.publish


def test_missing_secret_names_the_variable(monkeypatch):
    monkeypatch.delenv("ECP_TEST_TOKEN", raising=False)
    with pytest.raises(MissingSecret) as e:
        require_env("ECP_TEST_TOKEN", "the test")
    assert "ECP_TEST_TOKEN" in str(e.value)


def test_fake_connector_satisfies_protocol_and_records_posts():
    c = FakeConnector("slack", {"C1/1.0": {"kind": "thread", "title": "prio", "text": "Prioritise for next week"}})
    assert isinstance(c, Connector)
    assert Capability.post in c.capabilities
    assert c.search("prioritise")[0].ref == "C1/1.0"
    s = c.fetch("thread", "C1/1.0", "WORK-1")
    assert s.content_hash and s.provider == "slack"
    c.post("slack.message", "#x", "hi")
    assert c.posted == [("slack.message", "#x", "hi")]


def _report():
    return Report(work_id="WORK-1", run_id="r1", understood="u", done_means="d", verdict=Verdict.done, verdict_line="ok")


def test_registry_picks_other_vendor_for_cross_vendor():
    claude = FakeRunner("claude", "anthropic"); codex = FakeRunner("codex", "openai")
    reg = RunnerRegistry([claude, codex])
    v, same = reg.pick_verifier(claude, "cross-vendor")
    assert v is codex and same is False
    v, same = reg.pick_verifier(codex, "cross-vendor")
    assert v is claude


def test_registry_cross_vendor_with_one_vendor_returns_none_but_always_falls_back():
    claude = FakeRunner("claude", "anthropic")
    reg = RunnerRegistry([claude])
    assert reg.pick_verifier(claude, "cross-vendor") == (None, False)
    v, same = reg.pick_verifier(claude, "always")
    assert v is claude and same is True
    assert reg.pick_verifier(claude, "off") == (None, False)


def test_fake_verifier_adds_part_seven_without_touching_the_rest():
    verifier = FakeRunner("codex", "openai", stance=Stance.disputes)
    assert isinstance(verifier, Runner)
    req = RunRequest(work_id="WORK-1", run_id="r2", role="verifier", profile="review", context_markdown="",
                     report_under_check=_report().model_dump(mode="json"))
    res = verifier.run(req)
    assert res.ok and res.report.independent_check.vendor == "openai" and res.report.disputed
    assert res.report.verdict == Verdict.done
