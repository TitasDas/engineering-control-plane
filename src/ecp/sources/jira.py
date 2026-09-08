"""The Jira source, over the REST API with a token from the environment.

A headless process cannot borrow the Atlassian session a chat client holds, so this needs its own
credentials. Without them the source reports itself unavailable and names the variables, rather
than failing somewhere later. An agent session that does have Jira tools can push the same tasks
in through `task_upsert` instead.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

from ecp.domain import TaskCandidate, TaskKind
from .base import SourceStatus

ENV = ("ATLASSIAN_SITE", "ATLASSIAN_EMAIL", "ATLASSIAN_API_TOKEN")
# Wider than "assigned to me" on purpose: an issue I raised and someone else now owns is context I want
# on the board, sitting aside, rather than something I only discover when it is late.
DEFAULT_JQL = ("(assignee = currentUser() OR reporter = currentUser()) "
               "AND statusCategory != Done ORDER BY updated DESC")


class JiraSource:
    name = "jira"

    def __init__(self, jql: str = DEFAULT_JQL, limit: int = 50, timeout: int = 30):
        self.jql = jql
        self.limit = limit
        self.timeout = timeout

    def _creds(self) -> tuple[str, str, str]:
        missing = [v for v in ENV if not os.environ.get(v)]
        if missing:
            raise RuntimeError("set " + ", ".join(missing))
        site = os.environ["ATLASSIAN_SITE"].rstrip("/")
        if not site.startswith("http"):
            site = f"https://{site}"
        return site, os.environ["ATLASSIAN_EMAIL"], os.environ["ATLASSIAN_API_TOKEN"]

    def _get(self, path: str, params: dict) -> dict:
        site, email, token = self._creds()
        url = f"{site}{path}?{urllib.parse.urlencode(params)}"
        auth = base64.b64encode(f"{email}:{token}".encode()).decode()
        req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:   # noqa: S310  (fixed https host from config)
            return json.loads(r.read().decode())

    def status(self) -> SourceStatus:
        try:
            self._creds()
        except RuntimeError as e:
            return SourceStatus(name=self.name, available=False,
                                detail=f"not configured: {e}. Until then, an agent session can push Jira tasks in.")
        try:
            me = self._get("/rest/api/3/myself", {})
        except urllib.error.HTTPError as e:
            return SourceStatus(name=self.name, available=False, detail=f"HTTP {e.code} from Jira. Check the token.")
        except Exception as e:
            return SourceStatus(name=self.name, available=False, detail=f"{type(e).__name__}: {e}")
        return SourceStatus(name=self.name, available=True, detail=f"as {me.get('displayName', 'unknown')}")

    def fetch(self) -> list[TaskCandidate]:
        data = self._get("/rest/api/3/search/jql", {"jql": self.jql, "maxResults": self.limit,
                                                    "fields": "summary,status,priority,created,project,assignee"})
        site, _, _ = self._creds()
        me = self._get("/rest/api/3/myself", {})
        my_id, my_name = me.get("accountId", ""), me.get("displayName", "")
        out: list[TaskCandidate] = []
        for issue in data.get("issues", []):
            f = issue.get("fields", {})
            created = f.get("created", "")
            try:
                first = datetime.fromisoformat(created.replace("Z", "+00:00")).date()
            except Exception:
                first = date.today()
            who = f.get("assignee") or {}
            assignee = who.get("displayName", "")
            # Unassigned counts as mine to pick up. Assigned to someone else sits aside until I claim it.
            is_me = (not who) or who.get("accountId") == my_id or assignee == my_name
            out.append(TaskCandidate(
                source=self.name, ref=issue["key"], kind=TaskKind.ticket,
                project=(f.get("project") or {}).get("key", ""),
                url=f"{site}/browse/{issue['key']}",
                text=f"{f.get('summary', '')} [{(f.get('status') or {}).get('name', '')}]",
                assignee=assignee or ("unassigned" if not who else ""), assignee_is_me=is_me,
                first_seen=first, correlate=[("jira", issue["key"])]))
        return out
