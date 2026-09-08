"""A connector wraps one provider. It declares what it can do; the core never assumes more."""
from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from ecp.domain import Source


class Capability(str, Enum):
    search = "search"
    fetch = "fetch"
    ingest = "ingest"        # can produce events (webhook or poll)
    post = "post"            # can publish an approved payload


class SearchHit(BaseModel):
    provider: str
    kind: str
    ref: str
    url: str = ""
    title: str = ""
    excerpt: str = ""


@runtime_checkable
class Connector(Protocol):
    name: str
    capabilities: set[Capability]

    def search(self, query: str, limit: int = 10) -> list[SearchHit]: ...
    def fetch(self, kind: str, ref: str, work_id: str) -> Source:
        """Return a Source pointing at the original, with a short excerpt and a content hash."""
        ...
    def post(self, action: str, target: str, payload: str) -> str:
        """Publish an approved payload. Returns a reference to what was created. Only called from an approval."""
        ...
