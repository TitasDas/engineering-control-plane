"""Knows every configured runner and its vendor. Resolves the verification lever."""
from __future__ import annotations

from typing import Optional

from .protocol import Runner


class RunnerRegistry:
    def __init__(self, runners: list[Runner] | None = None):
        self._runners: dict[str, Runner] = {r.name: r for r in (runners or [])}

    def add(self, runner: Runner) -> None:
        self._runners[runner.name] = runner

    def get(self, name: str) -> Runner:
        return self._runners[name]

    def names(self) -> list[str]:
        return list(self._runners)

    def pick_verifier(self, worker: Runner, mode: str) -> tuple[Optional[Runner], bool]:
        """Returns (verifier, same_vendor). mode: off | cross-vendor | always.
        cross-vendor: a runner from another vendor, or None if there is none.
        always: another vendor if possible, otherwise any available runner and same_vendor=True."""
        if mode == "off":
            return None, False
        others = [r for r in self._runners.values() if r.vendor != worker.vendor and r.available()]
        if others:
            return others[0], False
        if mode == "always":
            same = [r for r in self._runners.values() if r.available()]
            return (same[0], True) if same else (None, False)
        return None, False
