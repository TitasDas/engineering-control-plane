import pytest

from ecp.config import Config
from ecp.service import Service
from ecp.store import SQLiteRepository


@pytest.fixture
def repo(tmp_path):
    return SQLiteRepository(tmp_path / "t.sqlite")


@pytest.fixture
def svc(repo):
    return Service(repo, Config({}))
