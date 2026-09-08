"""The notes source: what `loops` derives from the journals and the to-do list.

`loops` already does the hard part, ageing every commitment out of files that are written for other
reasons, and refusing to claim anything is finished. This reads its JSON and changes nothing about
that contract.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date

from ecp.domain import TaskCandidate, TaskKind
from .base import SourceStatus

KIND = {"next": TaskKind.next_action, "pending": TaskKind.waiting_for,
        "todo": TaskKind.todo, "action": TaskKind.next_action}


class NotesSource:
    name = "notes"

    def __init__(self, command: str = "loops", timeout: int = 20):
        self.command = command
        self.timeout = timeout

    def _run(self) -> dict:
        exe = shutil.which(self.command)
        if not exe:
            raise FileNotFoundError(f"{self.command} is not on PATH")
        out = subprocess.run([exe, "--json"], capture_output=True, text=True, timeout=self.timeout)
        if out.returncode != 0:
            raise RuntimeError((out.stderr or out.stdout).strip()[:200])
        return json.loads(out.stdout)

    def status(self) -> SourceStatus:
        try:
            d = self._run()
        except Exception as e:
            return SourceStatus(name=self.name, available=False,
                                detail=f"{type(e).__name__}: {e}. Install linux-automations or set the notes command.")
        return SourceStatus(name=self.name, available=True,
                            detail=f"{len(d.get('open', []))} open, {len(d.get('quiet', []))} gone quiet")

    def fetch(self) -> list[TaskCandidate]:
        d = self._run()
        out: list[TaskCandidate] = []
        for loop in d.get("open", []):
            first = loop.get("first_seen")
            out.append(TaskCandidate(
                source=self.name, ref=loop["id"], text=loop["text"],
                kind=KIND.get(loop.get("kind", ""), TaskKind.next_action),
                project=loop.get("project", ""),
                origin=loop.get("source", ""),
                first_seen=date.fromisoformat(first) if first else None))
        return out
