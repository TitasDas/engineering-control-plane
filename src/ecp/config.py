"""Configuration from a TOML file plus environment variables. Secrets come from the environment only."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

DEFAULT_CONFIG_PATH = "~/.config/ecp/config.toml"


class MissingSecret(RuntimeError):
    pass


def require_env(name: str, purpose: str = "") -> str:
    """Return an environment variable or fail naming it, so a lost .env is a one-line fix."""
    v = os.environ.get(name)
    if not v:
        why = f" It is needed for {purpose}." if purpose else ""
        raise MissingSecret(f"Environment variable {name} is not set.{why} Add it to your .env or shell and retry.")
    return v


class Config:
    def __init__(self, data: dict[str, Any], path: Path | None = None):
        self.data = data
        self.path = path

    @classmethod
    def load(cls, path: str | None = None) -> "Config":
        p = Path(os.path.expanduser(path or os.environ.get("ECP_CONFIG", DEFAULT_CONFIG_PATH)))
        if p.exists():
            with p.open("rb") as fh:
                return cls(tomllib.load(fh), p)
        return cls({}, p)

    @property
    def workspace_id(self) -> str:
        return self.data.get("workspace", {}).get("id", "default")

    @property
    def user(self) -> str:
        return self.data.get("workspace", {}).get("user", os.environ.get("USER", "me"))

    @property
    def db_path(self) -> str:
        return os.environ.get("ECP_DB") or self.data.get("store", {}).get("path", "~/.local/share/ecp/ecp.sqlite")

    def verification_mode(self, family: str | None = None) -> str:
        v = self.data.get("verification", {})
        if family and family in v.get("by_family", {}):
            return v["by_family"][family]
        return v.get("default", "off")

    @property
    def runners(self) -> dict[str, dict[str, str]]:
        return self.data.get("runners", {})

    @property
    def policy_table(self) -> dict[str, dict[str, str]]:
        return self.data.get("policy", {})

    def write_default(self) -> Path:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            example = Path(__file__).resolve().parents[2] / "ecp.example.toml"
            self.path.write_text(example.read_text() if example.exists() else "[workspace]\nid = \"default\"\n")
        return self.path
