"""The GitHub source, through the `gh` CLI so it uses the login already on the machine.

Two things I owe on GitHub: reviews other people are waiting for, and my own open pull requests.
A merged or closed PR disappears from the search, and that is a real close, so those tasks are
closed by the source rather than left quiet.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, datetime

from ecp.domain import TaskCandidate, TaskKind
from .base import SourceStatus

FIELDS = "number,title,repository,url,createdAt,isDraft"


class GitHubSource:
    name = "github"
    closes_its_own = True      # absence from the search means merged or closed, so sync may close

    def __init__(self, limit: int = 40, timeout: int = 60, include_own_prs: bool = True):
        self.limit = limit
        self.timeout = timeout
        self.include_own_prs = include_own_prs

    def _gh(self, *args: str) -> list[dict]:
        exe = shutil.which("gh")
        if not exe:
            raise FileNotFoundError("gh is not on PATH")
        out = subprocess.run([exe, *args], capture_output=True, text=True, timeout=self.timeout)
        if out.returncode != 0:
            raise RuntimeError((out.stderr or out.stdout).strip()[:200])
        return json.loads(out.stdout or "[]")

    def status(self) -> SourceStatus:
        exe = shutil.which("gh")
        if not exe:
            return SourceStatus(name=self.name, available=False, detail="gh is not installed")
        out = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=self.timeout)
        if out.returncode != 0:
            return SourceStatus(name=self.name, available=False, detail="gh is not signed in. Run: gh auth login")
        who = [ln.strip() for ln in (out.stdout + out.stderr).splitlines() if "Logged in to" in ln]
        return SourceStatus(name=self.name, available=True, detail="; ".join(w.replace("✓ ", "") for w in who)[:120])

    @staticmethod
    def _first_seen(pr: dict):
        try:
            return datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00")).date()
        except Exception:
            return date.today()

    def fetch(self) -> list[TaskCandidate]:
        tasks: list[TaskCandidate] = []
        seen: set[str] = set()

        def add(pr: dict, kind: TaskKind, prefix: str) -> None:
            repo = pr["repository"]["nameWithOwner"]
            ref = f"{repo}#{pr['number']}"
            if ref in seen:
                return
            seen.add(ref)
            tasks.append(TaskCandidate(
                source=self.name, ref=ref, kind=kind, project=repo, url=pr["url"],
                text=f"{prefix}: {pr['title']}", first_seen=self._first_seen(pr),
                correlate=[("github", ref)]))

        for pr in self._gh("search", "prs", "--review-requested=@me", "--state=open",
                           "--json", FIELDS, "--limit", str(self.limit)):
            add(pr, TaskKind.review, "Review")
        if self.include_own_prs:
            for pr in self._gh("search", "prs", "--author=@me", "--state=open",
                               "--json", FIELDS, "--limit", str(self.limit)):
                add(pr, TaskKind.next_action, "Draft, land it" if pr.get("isDraft") else "My open PR")
        return tasks
