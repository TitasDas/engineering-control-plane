"""Read, prepare, publish. Configured per connector and action; the defaults are the safe ones."""
from __future__ import annotations

from enum import Enum


class Authority(str, Enum):
    read = "read"          # runs automatically
    prepare = "prepare"    # runs automatically, publishes nothing
    publish = "publish"    # needs an approval record


DEFAULT_POLICY: dict[str, dict[str, str]] = {
    "slack": {"search": "read", "fetch": "read", "post": "publish", "mode": "paste"},
    "jira": {"search": "read", "fetch": "read", "comment": "publish", "transition": "publish", "create": "publish"},
    "confluence": {"search": "read", "fetch": "read", "update": "publish", "create": "publish"},
    "github": {"search": "read", "fetch": "read", "review": "publish", "comment": "publish",
               "draft_pr": "prepare", "publish_pr": "publish", "merge": "publish"},
    "email": {"search": "read", "fetch": "read", "send": "publish", "mode": "draft"},
    "snowflake": {"query": "read", "write": "publish"},
    "keboola": {"fetch": "read", "run_job": "publish"},
    "azure": {"fetch": "read", "mutate": "publish"},
}

# Tools an agent run must never have, whatever the policy says. Publishing goes through approvals only.
DENIED_TOOL_PATTERNS = [
    "mcp__claude_ai_Slack__slack_send_message", "mcp__claude_ai_Slack__slack_send_message_draft",
    "mcp__claude_ai_Slack__slack_schedule_message", "mcp__claude_ai_Slack__slack_add_reaction",
    "mcp__claude_ai_Microsoft_365__outlook_send_mail", "mcp__claude_ai_Microsoft_365__outlook_send_draft",
    "mcp__claude_ai_Microsoft_365__teams_send_chat_message", "mcp__claude_ai_Microsoft_365__teams_send_channel_message",
    "mcp__claude_ai_Atlassian__transitionJiraIssue", "mcp__claude_ai_Atlassian__editJiraIssue",
    "mcp__claude_ai_Atlassian__addCommentToJiraIssue", "mcp__claude_ai_Atlassian__createJiraIssue",
    "mcp__claude_ai_Atlassian__updateConfluencePage", "mcp__claude_ai_Atlassian__createConfluencePage",
    "mcp__keboola__run_job", "mcp__keboola__update_config", "mcp__keboola__create_config",
]


class Policy:
    def __init__(self, table: dict[str, dict[str, str]] | None = None):
        self.table = {k: dict(v) for k, v in DEFAULT_POLICY.items()}
        for k, v in (table or {}).items():
            self.table.setdefault(k, {}).update(v)

    def authority(self, connector: str, action: str) -> Authority:
        level = self.table.get(connector, {}).get(action, "publish")   # unknown actions wait for a human
        return Authority(level)

    def mode(self, connector: str) -> str:
        return self.table.get(connector, {}).get("mode", "post")

    def needs_approval(self, connector: str, action: str) -> bool:
        return self.authority(connector, action) == Authority.publish
