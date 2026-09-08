"""The report an agent hands back. Seven parts in a fixed order. This is the interface the human checks."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    done = "done"
    done_with_caveats = "done_with_caveats"
    blocked = "blocked"
    needs_decision = "needs_decision"


class Evidence(BaseModel):
    label: str                   # "Query A"
    kind: str                    # diff | test_output | query | count | screenshot | link | ticket | config
    ref: str = ""                # path, url, or inline value
    proves: str                  # what this piece of evidence establishes


class MessageMode(str, Enum):
    post = "post"                # the ECP posts it after approval
    paste = "paste"              # handed to the user paste-ready
    draft = "draft"              # placed as a draft in the user's own tool


class ProposedMessage(BaseModel):
    target: str                  # slack:#channel | jira:PROJ-616 | github:org/repo#289 | email:support@
    mode: MessageMode
    text: str


class QuestionForUser(BaseModel):
    question: str
    draft_answer: str = ""


class Stance(str, Enum):
    agrees = "agrees"
    disputes = "disputes"
    cannot_tell = "cannot_tell"


class IndependentCheck(BaseModel):
    vendor: str
    model: str = ""
    same_vendor: bool = False    # true when the lever asked for cross-vendor and none was available
    stance: Stance
    notes: list[str] = Field(default_factory=list)


class Report(BaseModel):
    id: str = ""
    work_id: str
    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # 1
    understood: str
    done_means: str
    # 2
    verdict: Verdict
    verdict_line: str
    # 3
    did: list[str] = Field(default_factory=list)
    # 4
    evidence: list[Evidence] = Field(default_factory=list)
    # 5
    check_in_two_minutes: list[str] = Field(default_factory=list)
    # 6
    not_done: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    # 7
    independent_check: Optional[IndependentCheck] = None
    # after the seven parts
    proposed_messages: list[ProposedMessage] = Field(default_factory=list)
    questions_for_user: list[QuestionForUser] = Field(default_factory=list)

    @property
    def disputed(self) -> bool:
        return self.independent_check is not None and self.independent_check.stance == Stance.disputes

    def to_markdown(self) -> str:
        out = [f"# {self.work_id} report", ""]
        out += ["## 1 What I understood", self.understood, f"Done means: {self.done_means}", ""]
        out += ["## 2 Verdict", f"{self.verdict.value}: {self.verdict_line}", ""]
        out += ["## 3 What I did"] + [f"- {x}" for x in self.did] + [""]
        out += ["## 4 Evidence"] + [f"- {e.label} ({e.kind}): {e.ref} proves {e.proves}" for e in self.evidence] + [""]
        out += ["## 5 Check it in two minutes"] + [f"- {x}" for x in self.check_in_two_minutes] + [""]
        out += ["## 6 Not done, assumed"] + [f"- not done: {x}" for x in self.not_done] + [f"- assumed: {x}" for x in self.assumptions] + [""]
        if self.independent_check:
            c = self.independent_check
            same = " (same vendor, no other configured)" if c.same_vendor else ""
            out += [f"## 7 Independent check by {c.vendor}{same}", f"{c.stance.value}"] + [f"- {n}" for n in c.notes] + [""]
        if self.questions_for_user:
            out += ["## Questions for me"] + [f"- {q.question}  draft: {q.draft_answer}" for q in self.questions_for_user] + [""]
        if self.proposed_messages:
            out += ["## Proposed messages"] + [f"- [{m.mode.value}] {m.target}: {m.text}" for m in self.proposed_messages] + [""]
        return "\n".join(out)
