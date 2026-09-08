"""Which sources are enabled, from config. Unknown names are reported rather than ignored."""
from __future__ import annotations

from ecp.config import Config
from .base import TaskSource
from .github import GitHubSource
from .jira import JiraSource
from .notes import NotesSource

BUILDERS = {"notes": NotesSource, "github": GitHubSource, "jira": JiraSource}


def build_sources(config: Config) -> tuple[list[TaskSource], list[str]]:
    table = config.data.get("sources", {}) or {"notes": {"enabled": True}, "github": {"enabled": True}}
    sources: list[TaskSource] = []
    problems: list[str] = []
    for name, opts in table.items():
        opts = dict(opts or {})
        if not opts.pop("enabled", True):
            continue
        builder = BUILDERS.get(name)
        if builder is None:
            problems.append(f"unknown source '{name}' in config; known: {', '.join(BUILDERS)}")
            continue
        try:
            sources.append(builder(**opts))
        except TypeError as e:
            problems.append(f"source '{name}': {e}")
    return sources, problems
