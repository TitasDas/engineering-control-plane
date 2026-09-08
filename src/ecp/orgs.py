"""Which organisation a piece of work belongs to.

The rule is the one `worksplit` already uses on this machine: a repository in the client's GitHub
org is client work, anything else is your own. That is extended here to the other sources, because a
task's org has to be decided the same way wherever it came from, or the two lists disagree.

Nothing is guessed from wording. If no rule matches, the task lands in the default org and says so,
rather than being filed somewhere plausible.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecp.config import Config

UNASSIGNED = "unassigned"


class Org(BaseModel):
    id: str
    name: str
    kind: str = "own"                                  # client | own | personal
    github_owners: list[str] = Field(default_factory=list)
    notes_sources: list[str] = Field(default_factory=list)   # loops' own source names: advance, hobby, todo
    jira_projects: list[str] = Field(default_factory=list)
    slack_channels: list[str] = Field(default_factory=list)
    default: bool = False


DEFAULT_ORGS: dict[str, dict] = {
    "example-client": {
        "name": "Example Client", "kind": "client",
        "github_owners": ["Example-Client"],
        "notes_sources": ["advance"],
        "jira_projects": ["PROJ", "BUG"],
    },
    "implant-intelligence": {
        "name": "Implant Intelligence", "kind": "own",
        "notes_sources": ["hobby"],
        "default": True,        # anything of mine that no other org claims is mine
    },
    "personal": {
        "name": "Personal", "kind": "personal",
        "notes_sources": ["todo"],
    },
}


class Orgs:
    def __init__(self, config: Optional[Config] = None):
        table = (config.data.get("orgs") if config else None) or DEFAULT_ORGS
        self.orgs: dict[str, Org] = {k: Org(id=k, **v) for k, v in table.items()}
        defaults = [o for o in self.orgs.values() if o.default]
        self.default_id = defaults[0].id if defaults else (next(iter(self.orgs), UNASSIGNED))

    def __iter__(self):
        return iter(self.orgs.values())

    def get(self, org_id: str) -> Optional[Org]:
        return self.orgs.get(org_id)

    def name(self, org_id: str) -> str:
        o = self.orgs.get(org_id)
        return o.name if o else "Unassigned"

    def classify(self, source: str, project: str = "", ref: str = "", origin: str = "") -> str:
        """source is the task source (github, notes, jira, slack); project is the repo, journal
        heading, board key or channel; origin is the source's own sub-bucket, which for notes is
        loops' advance, hobby or todo."""
        if source == "github":
            owner = (project or ref).split("/")[0]
            for o in self.orgs.values():
                if owner and owner in o.github_owners:
                    return o.id
        if source == "notes" and origin:
            for o in self.orgs.values():
                if origin in o.notes_sources:
                    return o.id
        if source == "jira":
            key = (ref or project).split("-")[0]
            for o in self.orgs.values():
                if key and key in o.jira_projects:
                    return o.id
        if source == "slack" and project:
            channel = project.lstrip("#")
            for o in self.orgs.values():
                if channel in [c.lstrip("#") for c in o.slack_channels]:
                    return o.id
        return self.default_id
