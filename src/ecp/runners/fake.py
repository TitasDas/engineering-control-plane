"""A runner that returns a canned report. Lets the loop be tested end to end without a model."""
from __future__ import annotations

from typing import Callable, Optional

from ecp.domain import Evidence, IndependentCheck, Report, Stance, Verdict
from .protocol import RunRequest, RunResult


class FakeRunner:
    def __init__(self, name: str = "fake", vendor: str = "none",
                 make_report: Optional[Callable[[RunRequest], Report]] = None, stance: Stance = Stance.agrees):
        self.name = name
        self.vendor = vendor
        self.make_report = make_report
        self.stance = stance
        self.requests: list[RunRequest] = []

    def available(self) -> bool:
        return True

    def run(self, request: RunRequest) -> RunResult:
        self.requests.append(request)
        if request.role == "verifier":
            base = Report.model_validate(request.report_under_check)
            base.independent_check = IndependentCheck(vendor=self.vendor, model=self.name, stance=self.stance,
                                                      notes=[f"{self.name} re-read the evidence"])
            return RunResult(ok=True, report=base)
        if self.make_report:
            return RunResult(ok=True, report=self.make_report(request))
        return RunResult(ok=True, report=Report(
            work_id=request.work_id, run_id=request.run_id,
            understood=f"A {request.profile} task.", done_means="the fake definition of done",
            verdict=Verdict.done, verdict_line="fake run completed",
            did=["read the context package"], evidence=[Evidence(label="E1", kind="link", ref="fake://", proves="nothing real")],
            check_in_two_minutes=["nothing to check, this is a fake"], not_done=[], assumptions=[]))
