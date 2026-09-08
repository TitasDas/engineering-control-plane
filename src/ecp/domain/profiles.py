"""Seven context profiles. Each says what to fetch, what done means by default, what evidence the report must carry,
and where results usually go. Derived from the survey of a year of the engineer's Slack."""
from __future__ import annotations

from pydantic import BaseModel, Field

from .models import Family


class Profile(BaseModel):
    name: str
    fetch: list[str]                 # source kinds worth pulling into the context package
    done_means: str                  # default done condition; a WORK item's goal refines it
    evidence: list[str]              # evidence kinds the report must carry
    publish_targets: list[str]
    can: str                         # do fully | prepare | diagnose
    instructions: list[str] = Field(default_factory=list)


PROFILES: dict[str, Profile] = {
    "review": Profile(
        name="review",
        fetch=["github:pr", "github:diff", "github:checks", "github:comments", "jira:issue", "slack:thread"],
        done_means="A review with each finding tied to a line and proven with a concrete input, plus a one-line status for the channel.",
        evidence=["diff", "test_output", "link"],
        publish_targets=["github:review", "slack:paste"],
        can="do fully",
        instructions=[
            "State the family and the done condition first.",
            "Prove every finding with a concrete input walked through the code to a yes or no.",
            "Flag falsy defaulting, derived-versus-source disagreement, and rows that vanish from a total.",
            "Never approve or request changes yourself. Propose the review text; the human posts it.",
        ],
    ),
    "build": Profile(
        name="build",
        fetch=["jira:issue", "slack:thread", "github:pr", "confluence:page", "decisions", "requirements"],
        done_means="Working code on a branch in the worktree, tests run, a draft PR description, and what to click to see it.",
        evidence=["diff", "test_output", "config"],
        publish_targets=["github:draft_pr", "jira:comment", "slack:paste"],
        can="prepare",
        instructions=[
            "Work only inside the worktree. Never push, publish or merge.",
            "Put the WORK id in the branch name as work/<n>-<short-name>.",
            "Run the tests and include the output as evidence, failing or not.",
        ],
    ),
    "investigate": Profile(
        name="investigate",
        fetch=["slack:thread", "jira:issue", "snowflake:query", "keboola:job", "github:commits", "azure:logs"],
        done_means="The failing step named at the query or code level, a count of what is affected, and a fix prepared but not applied.",
        evidence=["query", "count", "link"],
        publish_targets=["slack:paste", "jira:comment", "confluence:page"],
        can="do fully, read-only",
        instructions=[
            "Read-only. Never apply a transformation, rerun a production job or change data.",
            "Every number in the report comes with the query that produced it and the environment it ran against.",
            "Separate confirmed cause, likely cause and unknown.",
        ],
    ),
    "operate": Profile(
        name="operate",
        fetch=["slack:message", "db:row", "process:doc"],
        done_means="The row or account checked, the action identified, and the exact mutation written up for approval.",
        evidence=["count", "link", "config"],
        publish_targets=["slack:paste", "jira:comment"],
        can="check; act with approval",
        instructions=["Prepare the exact mutation as an approval payload. Do not execute it."],
    ),
    "design": Profile(
        name="design",
        fetch=["confluence:page", "github:file", "decisions", "requirements", "adr"],
        done_means="Options with trade-offs and one recommendation, citing the code paths and prior decisions it rests on.",
        evidence=["link"],
        publish_targets=["slack:paste", "confluence:page", "github:comment"],
        can="draft",
    ),
    "coordinate": Profile(
        name="coordinate",
        fetch=["slack:thread", "jira:issue", "task_links"],
        done_means="Tickets drafted or transitions proposed, each linked to its source, and what is overdue listed with ages.",
        evidence=["ticket", "link"],
        publish_targets=["jira:create", "jira:transition", "slack:paste"],
        can="do fully; create with approval",
    ),
    "communicate": Profile(
        name="communicate",
        fetch=["work:closed_this_week", "decisions", "github:pr", "jira:issue"],
        done_means="The text, in one of the user's eight shapes, with every item linked to a ticket or PR.",
        evidence=["link"],
        publish_targets=["slack:paste", "email:draft", "confluence:page"],
        can="draft",
        instructions=["Run claim-check, voice and humanizer before proposing the text."],
    ),
}


def profile_for_family(family: Family | str) -> Profile:
    key = family.value if isinstance(family, Family) else str(family)
    return PROFILES[key]
