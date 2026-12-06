"""T14 interim pass: regressions for the findings of the self-review."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.imports import migrate
from backend.secure_storage import SecureStorage

ROOT = Path(__file__).resolve().parents[1]


def test_compose_inbox_default_is_outside_the_repository() -> None:
    compose = (ROOT / "compose.yaml").read_text()
    # Without HOME, Compose must fail rather than mount /ContactFlow-inbox.
    assert (
        "${CONTACTFLOW_INBOX_DIR:-${HOME:?set HOME or CONTACTFLOW_INBOX_DIR}"
        "/ContactFlow-inbox}" in compose
    )
    assert "${CONTACTFLOW_INBOX_DIR:-./" not in compose


def test_health_reports_unavailable_for_a_newer_database(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    with storage.open(write=True) as connection:
        migrate(connection)
        connection.execute("PRAGMA user_version = 99")
    before = db.read_bytes()
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        assert c.get("/health").status_code == 503
    assert db.read_bytes() == before
