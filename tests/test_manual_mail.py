from pathlib import Path

from fastapi.testclient import TestClient
from test_imports import row, workbook

from backend.app import create_app
from backend.imports import migrate, parse_workbook, save_import
from backend.secure_storage import SecureStorage

HEADERS = {"origin": "http://localhost", "content-type": "application/json"}


def add_rows(storage: SecureStorage, values: list[list[str]]) -> None:
    rows, errors = parse_workbook(workbook(values))
    assert not errors
    with storage.open(write=True) as connection:
        migrate(connection)
        save_import(connection, rows)


def test_prepare_confirm_and_prevent_duplicate(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    data = row()
    data[5] = ""
    add_rows(storage, [data])
    with TestClient(
        create_app(db, key_file=key), base_url="http://localhost"
    ) as client:
        response = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [1], "limit": 10, "include_phone": True},
        )
        assert response.status_code == 200
        result = response.json()
        assert result["bcc"] == "demo@example.test"
        assert "numéro de téléphone" in result["body"]
        assert client.post(
            "/api/manual-mail/record",
            headers=HEADERS,
            json={"token": result["token"], "sent": True},
        ).json() == {"recorded": 1}
        assert (
            client.post(
                "/api/manual-mail/prepare",
                headers=HEADERS,
                json={"ids": [1], "limit": 10},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/manual-mail/record",
                headers=HEADERS,
                json={"token": result["token"], "sent": True},
            ).status_code
            == 400
        )
    with storage.open() as connection:
        migrate(connection)
        assert connection.execute(
            "SELECT count(*) FROM welcome_history"
        ).fetchone() == (1,)


def test_consent_withdrawal_blocks_new_preparations_but_not_recording_a_send(
    tmp_path: Path,
) -> None:
    """A send is a fact: a consent withdrawn after it is still recorded as
    welcomed (#32 review), while every new preparation is refused."""
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    add_rows(storage, [row()])
    with TestClient(
        create_app(db, key_file=key), base_url="http://localhost"
    ) as client:
        result = client.post(
            "/api/manual-mail/prepare", headers=HEADERS, json={"ids": [1], "limit": 10}
        ).json()
        add_rows(storage, [row(consent="Non")])
        assert client.post(
            "/api/manual-mail/discard", headers=HEADERS, json={"token": "x" * 43}
        ).json() == {"discarded": False}
        assert client.post(
            "/api/manual-mail/record",
            headers=HEADERS,
            json={"token": result["token"], "sent": True},
        ).json() == {"recorded": 1}
        contact = client.get("/api/contacts").json()["contacts"][0]
        assert (contact["eligible"], contact["welcomed"]) == (0, 1)
        assert client.post(
            "/api/manual-mail/prepare", headers=HEADERS, json={"ids": [1], "limit": 10}
        ).status_code == 400


def test_rejects_bad_origin_limits_and_non_oui(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    add_rows(SecureStorage(db, key), [row(consent="oui")])
    with TestClient(
        create_app(db, key_file=key), base_url="http://localhost"
    ) as client:
        request = {"ids": [1], "limit": 1}
        assert client.post("/api/manual-mail/prepare", json=request).status_code == 400
        assert (
            client.post(
                "/api/manual-mail/prepare", headers=HEADERS, json=request
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/manual-mail/prepare",
                headers=HEADERS,
                json={"ids": [1, 1], "limit": 1},
            ).status_code
            == 400
        )


def test_rejects_mixed_phone_and_address_injection(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    missing = row("missing@example.test")
    missing[5] = ""
    suspicious = row("one,two@example.test")
    add_rows(SecureStorage(db, key), [row(), missing, suspicious])
    app = create_app(db, key_file=key)
    with TestClient(app, base_url="http://localhost") as client:
        mixed = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [1, 2], "limit": 2, "include_phone": True},
        )
        assert mixed.status_code == 400
        injected = client.post(
            "/api/manual-mail/prepare", headers=HEADERS, json={"ids": [3], "limit": 1}
        )
        assert injected.status_code == 400
        assert "one,two@example.test" not in injected.text


def test_migrate_v1_preserves_contacts():
    import sqlite3

    connection = sqlite3.connect(":memory:")
    migrate(connection)
    rows, errors = parse_workbook(workbook([row()]))
    assert not errors
    save_import(connection, rows)
    with connection:
        for table in (
            "welcome_history",
            "settings",
            "suppressions",
            "opt_out_lifts",
            "import_files",
        ):
            connection.execute(f"DROP TABLE {table}")  # noqa: S608 - fixed names
        connection.execute("PRAGMA user_version = 1")
    migrate(connection)
    assert connection.execute("PRAGMA user_version").fetchone() == (5,)
    assert connection.execute("SELECT count(*) FROM contacts").fetchone() == (1,)
    assert connection.execute("SELECT count(*) FROM welcome_history").fetchone() == (0,)


def test_record_is_atomic_when_storage_fails(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    add_rows(storage, [row(), row("other@example.test")])
    with storage.open(write=True) as connection:
        with connection:  # fail on the second insert only
            connection.execute(
                """CREATE TRIGGER fail_second BEFORE INSERT ON welcome_history
                WHEN (SELECT count(*) FROM welcome_history) >= 1
                BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"""
            )
    app = create_app(db, key_file=key)
    with TestClient(app, base_url="http://localhost") as client:
        response = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [1, 2], "limit": 2},
        )
        token = response.json()["token"]
        result = client.post(
            "/api/manual-mail/record",
            headers=HEADERS,
            json={"token": token, "sent": True},
        )
        assert result.status_code == 503
        contacts = client.get("/api/contacts").json()["contacts"]
        assert all(contact["welcomed"] == 0 for contact in contacts)
    with storage.open() as connection:
        assert connection.execute(
            "SELECT count(*) FROM welcome_history"
        ).fetchone() == (0,)


def prepare_token(client: TestClient, ids: list[int]) -> str:
    response = client.post(
        "/api/manual-mail/prepare", headers=HEADERS, json={"ids": ids, "limit": 10}
    )
    assert response.status_code == 200
    return response.json()["token"]


def record_token(client: TestClient, token: str):
    return client.post(
        "/api/manual-mail/record", headers=HEADERS, json={"token": token, "sent": True}
    )


def test_send_is_recorded_after_identical_reimport(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    add_rows(storage, [row()])
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        token = prepare_token(c, [1])
        add_rows(storage, [row()])
        assert record_token(c, token).json() == {"recorded": 1}
        assert record_token(c, token).status_code == 400


def test_token_survives_storage_failure_and_other_preparations(tmp_path: Path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    add_rows(storage, [row(), row("other@example.test")])
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        first = prepare_token(c, [1])
        second = prepare_token(c, [2])
        key.chmod(0o644)
        assert record_token(c, first).status_code == 503
        key.chmod(0o600)
        assert record_token(c, first).json() == {"recorded": 1}
        assert record_token(c, second).json() == {"recorded": 1}


def test_one_pending_message_per_contact_until_recorded_or_discarded(
    tmp_path: Path,
) -> None:
    """#13 review: the same contact could be prepared twice, and only one of
    the two sends could ever be recorded; the oldest token was evicted silently."""
    from backend.manual_mail import MAX_PENDING

    db, key = tmp_path / "db", tmp_path / "key"
    storage = SecureStorage(db, key)
    add_rows(storage, [row(f"u{i}@example.test") for i in range(MAX_PENDING + 1)])
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:

        def prepare(ids: list[int]):
            return c.post(
                "/api/manual-mail/prepare",
                headers=HEADERS,
                json={"ids": ids, "limit": 10},
            )

        def discard(token: str):
            return c.post(
                "/api/manual-mail/discard", headers=HEADERS, json={"token": token}
            )

        first = prepare_token(c, [1])
        again = prepare([1, 2])
        assert again.status_code == 400
        assert "attend déjà" in again.json()["error"]
        assert discard(first).json() == {"discarded": True}
        assert discard(first).json() == {"discarded": False}
        assert record_token(c, first).status_code == 400
        tokens = [prepare_token(c, [i]) for i in range(1, MAX_PENDING + 1)]
        refused = prepare([MAX_PENDING + 1])
        assert refused.status_code == 400
        assert "Trop de messages" in refused.json()["error"]
        # Nothing was evicted: every pending message can still be recorded.
        assert all(record_token(c, t).json() == {"recorded": 1} for t in tokens)
        assert prepare([MAX_PENDING + 1]).status_code == 200


def test_per_message_recipient_cap_is_50(tmp_path: Path) -> None:
    """A cap per message, aligned on Proton Free's hourly limit; the hourly
    rate itself is not enforced (#30 review)."""
    from backend.manual_mail import MAX_RECIPIENTS

    assert MAX_RECIPIENTS == 50
    db, key = tmp_path / "db", tmp_path / "key"
    add_rows(
        SecureStorage(db, key),
        [row(f"u{i}@example.test") for i in range(MAX_RECIPIENTS + 1)],
    )
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        ids = list(range(1, MAX_RECIPIENTS + 2))

        def prepare(selection: list[int], limit: int) -> int:
            return c.post(
                "/api/manual-mail/prepare",
                headers=HEADERS,
                json={"ids": selection, "limit": limit},
            ).status_code

        assert prepare(ids[:MAX_RECIPIENTS], MAX_RECIPIENTS) == 200
        assert prepare(ids, MAX_RECIPIENTS + 1) == 400
        too_many = c.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": ids, "limit": MAX_RECIPIENTS},
        ).json()["error"]
        assert too_many.startswith("50 destinataires au plus")
        assert prepare(ids[:1], MAX_RECIPIENTS + 1) == 400
