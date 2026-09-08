from ecp.domain import PROFILES, Evidence, IndependentCheck, Report, Stance, Verdict


def test_seven_profiles_cover_every_family():
    from ecp.domain import Family
    assert {f.value for f in Family} == set(PROFILES)


def test_report_renders_in_order_and_marks_dispute():
    r = Report(work_id="WORK-1", run_id="r1", understood="a review", done_means="a GitHub review",
               verdict=Verdict.done, verdict_line="four findings", did=["read the diff"],
               evidence=[Evidence(label="E1", kind="diff", ref="x", proves="the bug")],
               check_in_two_minutes=["run the tests"], not_done=["nothing"],
               independent_check=IndependentCheck(vendor="openai", stance=Stance.disputes, notes=["query ran on dev"]))
    md = r.to_markdown()
    order = [md.index(h) for h in ["## 1 ", "## 2 ", "## 3 ", "## 4 ", "## 5 ", "## 6 ", "## 7 "]]
    assert order == sorted(order)
    assert r.disputed
    assert "same vendor" not in md
