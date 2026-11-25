import os
import sqlite3
from pathlib import Path

import pytest
from test_imports import row, workbook

from backend.imports import migrate, parse_workbook, save_import
from backend.secure_storage import SecureStorage, StorageUnavailable


def test_encryption_and_restart(tmp_path: Path) -> None:
    database = tmp_path / "data"
    key = tmp_path / "key"
    rows, errors = parse_workbook(workbook([row()]))
    assert not errors
    storage = SecureStorage(database, key)
    with storage.open(write=True) as connection:
        migrate(connection)
        save_import(connection, rows)
    encrypted = database.read_bytes()
    assert b"demo@example.test" not in encrypted
    assert not encrypted.startswith(b"SQLite format 3")
    assert key.stat().st_mode & 0o777 == 0o600
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(database).execute("SELECT * FROM contacts").fetchall()
    with SecureStorage(database, key).open() as connection:
        assert connection.execute("SELECT email_key FROM contacts").fetchone() == (
            "demo@example.test",
        )
    assert database.read_bytes() == encrypted


def test_missing_wrong_or_invalid_key_never_overwrites_database(tmp_path: Path) -> None:
    database = tmp_path / "data"
    key = tmp_path / "key"
    with SecureStorage(database, key).open(write=True) as connection:
        migrate(connection)
    original = database.read_bytes()
    key.unlink()
    with pytest.raises(StorageUnavailable):
        with SecureStorage(database, key).open(write=True):
            pass
    assert not key.exists()
    assert database.read_bytes() == original
    key.write_bytes(os.urandom(32))
    key.chmod(0o600)
    with pytest.raises(StorageUnavailable):
        with SecureStorage(database, key).open(write=True):
            pass
    assert database.read_bytes() == original
    key.write_bytes(b"bad")
    with pytest.raises(StorageUnavailable):
        with SecureStorage(database, key).open(write=True):
            pass
    assert database.read_bytes() == original


def test_failure_rolls_back_snapshot(tmp_path: Path) -> None:
    database, key = tmp_path / "data", tmp_path / "key"
    storage = SecureStorage(database, key)
    with storage.open(write=True) as connection:
        migrate(connection)
    before = database.read_bytes()
    with pytest.raises(RuntimeError):
        with storage.open(write=True) as connection:
            connection.execute(
                "INSERT INTO contacts(email_key) VALUES ('fake@example.test')"
            )
            connection.commit()
            raise RuntimeError("synthetic")
    assert database.read_bytes() == before
