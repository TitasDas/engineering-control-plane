"""The Learning tab: courses I am working through, read from the folders where the work happens.

This deliberately keeps nothing in the database. A course already has a home on disk, a repo with
the syllabus, the plan and the progress in it, and that repo is the source of truth. The ECP reads
those files and writes back only when I tick something here, which keeps one copy of the answer
instead of two that drift.

A course folder is anything with a `data/` directory holding syllabus.json and progress.json in the
shape `bin/cs146s` writes. Folders are listed in config under [learning]; nothing is discovered by
scanning the disk, so the ECP can only read and write where I said it could.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ecp.logging import log

ITEM_LABEL = {"slides": "Slides", "reading": "Reading", "recap": "Recap",
              "assignment": "Assignment", "writeup": "Writeup", "notes": "Notes"}
ITEM_ORDER = list(ITEM_LABEL)


class UnknownCourse(KeyError):
    pass


@dataclass
class Week:
    n: int
    name: str
    items: dict[str, bool]                  # only the items this week can have, in ITEM_ORDER
    done_on: str | None = None
    goal: str = ""
    hours: int | None = None
    slides: list[dict] = field(default_factory=list)     # {label, url}
    recap: dict | None = None
    assignment: dict | None = None
    reading_count: int = 0

    @property
    def done(self) -> int:
        return sum(1 for v in self.items.values() if v)

    def as_dict(self) -> dict:
        return {"n": self.n, "name": self.name, "done_on": self.done_on, "goal": self.goal,
                "hours": self.hours, "slides": self.slides, "recap": self.recap,
                "assignment": self.assignment, "reading_count": self.reading_count,
                "items": [{"key": k, "label": ITEM_LABEL[k], "done": v} for k, v in self.items.items()],
                "done": self.done, "total": len(self.items)}


@dataclass
class Course:
    id: str
    title: str
    root: Path
    weeks: list[Week]
    org: str | None = None
    site: str = ""
    note: str = ""                          # where I write about it, usually a vault note
    render: str = ""                        # optional command that regenerates the readable files
    error: str = ""

    def as_dict(self) -> dict:
        done = sum(w.done for w in self.weeks)
        total = sum(len(w.items) for w in self.weeks)
        return {"id": self.id, "title": self.title, "root": str(self.root), "org": self.org,
                "site": self.site, "note": self.note, "error": self.error,
                "items_done": done, "items_total": total,
                "weeks_closed": sum(1 for w in self.weeks if w.done_on),
                "weeks_total": len(self.weeks),
                "next": next(({"n": w.n, "name": w.name, "item": k, "label": ITEM_LABEL[k]}
                              for w in self.weeks for k, v in w.items.items() if not v), None),
                "weeks": [w.as_dict() for w in self.weeks]}


def _applicable(week: dict) -> list[str]:
    """Which items a week can have. Mirrors bin/cs146s so both agree on the denominator."""
    out = ["slides"] if any(l.get("label") == "Slides"
                            for s in week.get("sessions") or [] for l in s.get("links") or []) else []
    if week.get("reading"):
        out.append("reading")
    if week.get("recap"):
        out.append("recap")
    if week.get("assignment"):
        out += ["assignment", "writeup"]
    out.append("notes")
    return out


class Learning:
    def __init__(self, config):
        self.config = config

    @property
    def entries(self) -> list[dict]:
        """Configured courses. A bare string is shorthand for {path = ...}."""
        raw = (self.config.data.get("learning") or {}).get("courses") or []
        out = []
        for e in raw:
            out.append({"path": e} if isinstance(e, str) else dict(e))
        return out

    def courses(self) -> list[Course]:
        return [self._read(e) for e in self.entries]

    def get(self, course_id: str) -> Course:
        for c in self.courses():
            if c.id == course_id:
                return c
        raise UnknownCourse(f"no course '{course_id}' in [learning] in {self.config.path}")

    # ---- reading ----

    def _read(self, entry: dict) -> Course:
        root = Path(os.path.expanduser(entry["path"]))
        cid = entry.get("id") or root.name
        try:
            syl = json.loads((root / "data" / "syllabus.json").read_text())
            prog = json.loads((root / "data" / "progress.json").read_text())
        except FileNotFoundError as e:
            return Course(id=cid, title=entry.get("title") or cid, root=root, weeks=[],
                          org=entry.get("org"), note=entry.get("note", ""),
                          render=entry.get("render", ""),
                          error=f"{Path(str(e.filename)).name} is missing under {root}/data. "
                                f"Run bin/cs146s render in that repo, or fix the path in [learning].")
        except json.JSONDecodeError as e:
            return Course(id=cid, title=entry.get("title") or cid, root=root, weeks=[],
                          org=entry.get("org"), note=entry.get("note", ""),
                          render=entry.get("render", ""),
                          error=f"data files under {root}/data are not valid JSON: {e}")

        plan_by_n: dict[int, dict] = {}
        try:
            plan = json.loads((root / "data" / "plan.json").read_text())
            plan_by_n = {p["n"]: p for p in plan.get("weeks", [])}
        except (FileNotFoundError, json.JSONDecodeError):
            pass                                    # the plan is optional, progress is not

        course = syl.get("course") or {}
        weeks = []
        for w in syl.get("weeks", []):
            st = (prog.get("weeks") or {}).get(str(w["n"])) or {}
            p = plan_by_n.get(w["n"], {})
            weeks.append(Week(
                n=w["n"], name=w.get("name", ""),
                items={k: bool(st.get(k)) for k in _applicable(w)},
                done_on=st.get("done_on"), goal=p.get("goal", ""), hours=p.get("hours"),
                slides=[{"label": s["date"].rstrip(":"), "url": l["href"]}
                        for s in w.get("sessions") or [] for l in s.get("links") or []
                        if l.get("label") == "Slides"],
                recap=w.get("recap"), assignment=w.get("assignment"),
                reading_count=len(w.get("reading") or [])))
        title = entry.get("title") or (f"{course.get('code')}: {course.get('title')}"
                                       if course.get("code") else cid)
        return Course(id=cid, title=title, root=root, weeks=weeks, org=entry.get("org"),
                      site=course.get("archive_2025") or course.get("site", ""),
                      note=os.path.expanduser(entry.get("note", "")), render=entry.get("render", ""))

    # ---- writing ----

    def set_item(self, course_id: str, week_n: int, item: str, done: bool) -> Course:
        """Tick or untick one item, in the course's own progress.json. The only write this makes."""
        course = self.get(course_id)
        if course.error:
            raise ValueError(course.error)
        week = next((w for w in course.weeks if w.n == week_n), None)
        if week is None:
            raise ValueError(f"{course.id} has no week {week_n}")
        if item not in week.items:
            raise ValueError(f"week {week_n} has no '{item}'. It has: {', '.join(week.items)}")

        path = course.root / "data" / "progress.json"
        prog = json.loads(path.read_text())
        st = (prog.setdefault("weeks", {})
                  .setdefault(str(week_n), {k: False for k in week.items} | {"done_on": None}))
        st[item] = done
        st["done_on"] = date.today().isoformat() if all(st.get(k) for k in week.items) else None
        path.write_text(json.dumps(prog, indent=2) + "\n")
        self._render(course)
        return self.get(course_id)

    def _render(self, course: Course) -> None:
        """Regenerate the course's own readable files, if it told us how.

        A tick here should show up in the repo's checklist and in the Obsidian note, otherwise the
        UI becomes the one place that knows the truth. A failure is logged and swallowed: the tick
        itself already succeeded, and there is nothing for the user to decide about it.
        """
        if not course.render:
            return
        try:
            out = subprocess.run(shlex.split(course.render), cwd=course.root, capture_output=True,
                                 text=True, timeout=60)
            if out.returncode != 0:
                log("learning.render_failed", course=course.id,
                    error=(out.stderr or out.stdout).strip()[:200])
        except Exception as e:                       # a broken render must not lose the tick
            log("learning.render_failed", course=course.id, error=f"{type(e).__name__}: {e}")
