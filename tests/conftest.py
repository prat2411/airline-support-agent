import pytest

import db


@pytest.fixture(autouse=True)
def test_database(tmp_path, monkeypatch):
    """Give every test its own fresh database, so the real one is never touched."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
