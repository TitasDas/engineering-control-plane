"""One JSON line per event on stderr, always carrying work_id and run_id when they are known."""
from __future__ import annotations

import contextvars
import json
import sys
from datetime import datetime, timezone

_work_id: contextvars.ContextVar[str] = contextvars.ContextVar("work_id", default="")
_run_id: contextvars.ContextVar[str] = contextvars.ContextVar("run_id", default="")


def bind(work_id: str = "", run_id: str = "") -> None:
    if work_id:
        _work_id.set(work_id)
    if run_id:
        _run_id.set(run_id)


def log(event: str, **fields) -> None:
    rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event,
           "work_id": _work_id.get(), "run_id": _run_id.get()}
    rec.update(fields)
    sys.stderr.write(json.dumps(rec, default=str) + "\n")
