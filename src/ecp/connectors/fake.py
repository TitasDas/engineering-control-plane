"""In-memory connector for tests and the end-to-end run. Behaves like a real one, touches nothing."""
from __future__ import annotations

import hashlib

from ecp.domain import Source
from .protocol import Capability, SearchHit


class FakeConnector:
    name = "fake"
    capabilities = {Capability.search, Capability.fetch, Capability.post}

    def __init__(self, provider: str = "fake", documents: dict[str, dict] | None = None):
        self.provider = provider
        self.name = provider
        self.documents = documents or {}
        self.posted: list[tuple[str, str, str]] = []

    def search(self, query: str, limit: int = 10) -> list[SearchHit]:
        q = query.lower()
        hits = [SearchHit(provider=self.provider, kind=d.get("kind", "doc"), ref=ref, url=d.get("url", ""),
                          title=d.get("title", ""), excerpt=d.get("text", "")[:160])
                for ref, d in self.documents.items() if q in (d.get("title", "") + d.get("text", "")).lower()]
        return hits[:limit]

    def fetch(self, kind: str, ref: str, work_id: str) -> Source:
        d = self.documents.get(ref)
        if d is None:
            raise KeyError(f"{self.provider}: no such {kind} {ref}")
        text = d.get("text", "")
        return Source(work_id=work_id, provider=self.provider, kind=kind, ref=ref, url=d.get("url", ""),
                      title=d.get("title", ""), excerpt=text[:400], author=d.get("author", ""),
                      content_hash=hashlib.sha256(text.encode()).hexdigest()[:16])

    def post(self, action: str, target: str, payload: str) -> str:
        self.posted.append((action, target, payload))
        return f"{self.provider}:{target}:{len(self.posted)}"
