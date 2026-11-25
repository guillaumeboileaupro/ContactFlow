from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import create_app


def test_health_checks_sqlite(tmp_path: Path) -> None:
    database = tmp_path / "synthetic.sqlite3"
    with TestClient(create_app(database), base_url="http://localhost") as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert database.is_file()


def test_unavailable_sqlite_returns_generic_status(tmp_path: Path) -> None:
    database = tmp_path / "synthetic.sqlite3"
    database.write_text("synthetic invalid SQLite file")
    with TestClient(create_app(database), base_url="http://localhost") as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_rejects_untrusted_host(tmp_path: Path) -> None:
    database = tmp_path / "synthetic.sqlite3"
    with TestClient(
        create_app(database), base_url="http://untrusted.invalid"
    ) as client:
        response = client.get("/health")
    assert response.status_code == 400
    assert not database.exists()
