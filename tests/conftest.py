from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    db_file = tmp_path / "test_homeance.db"
    app = create_app(db_path=str(db_file))
    with TestClient(app) as test_client:
        yield test_client
