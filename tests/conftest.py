import json
from pathlib import Path

import pytest

from merl import config, privacy, store

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    """An empty warehouse in a temporary folder."""
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.duckdb")
    monkeypatch.setattr(privacy, "RUN", tmp_path)
    monkeypatch.setattr(config, "RUN", tmp_path)
    monkeypatch.setenv("MERL_PSEUDONYM_KEY", "test-key")
    return tmp_path


@pytest.fixture
def kobo_json():
    return lambda name: json.loads((FIXTURES / "kobo" / name).read_text())
