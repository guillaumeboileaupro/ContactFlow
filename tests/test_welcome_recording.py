"""A message really sent stays recordable across deletes, restores and reimports.

Regression tests for the #13 review: the record token used to be bound to
contact ids plus a global counter bumped by every delete or restore, so an
unrelated change voided the record of a sent welcome and invited a resend.
"""

from pathlib import Path

from test_imports import row
from test_maintenance import app_client, contacts, restore, take_backup
from test_manual_mail import HEADERS, add_rows


def prepare(client, ids: list[int]) -> str:
    response = client.post(
        "/api/manual-mail/prepare", headers=HEADERS, json={"ids": ids, "limit": 10}
    )
    assert response.status_code == 200
    return response.json()["token"]


def record(client, token: str):
    return client.post(
        "/api/manual-mail/record", headers=HEADERS, json={"token": token, "sent": True}
    )


def delete(client, ids: list[int]) -> None:
    response = client.post(
        "/api/contacts/delete", headers=HEADERS, json={"ids": ids, "confirm": True}
    )
    assert response.status_code == 200


def test_deleting_a_prepared_contact_still_records_the_others(tmp_path: Path) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row(), row("gone@example.test")])
    with client:
        token = prepare(client, [1, 2])
        delete(client, [2])
        assert record(client, token).json() == {"recorded": 1}
        assert contacts(client)["demo@example.test"]["welcomed"] == 1
        # Recorded once: the token is consumed and the contact is welcomed.
        assert record(client, token).status_code == 400


def test_restore_after_preparation_keeps_the_send_recordable(tmp_path: Path) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row(), row("other@example.test")])
    with client:
        backup = take_backup(client)
        token = prepare(client, [1])
        assert restore(client, backup).status_code == 200
        assert record(client, token).json() == {"recorded": 1}
        welcomed = {e: c["welcomed"] for e, c in contacts(client).items()}
    assert welcomed == {"demo@example.test": 1, "other@example.test": 0}


def test_deleted_then_reimported_address_gets_the_record(tmp_path: Path) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row()])
    with client:
        token = prepare(client, [1])
        delete(client, [1])
        add_rows(storage, [row()])
        assert record(client, token).json() == {"recorded": 1}
        assert contacts(client)["demo@example.test"]["welcomed"] == 1


def test_erased_address_records_nothing_and_withdrawn_consent_refuses(
    tmp_path: Path,
) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row(), row("other@example.test")])
    with client:
        erased = prepare(client, [1])
        withdrawn = prepare(client, [2])
        delete(client, [1])
        add_rows(storage, [row("other@example.test", consent="Non")])
        assert record(client, erased).json() == {"recorded": 0}
        assert record(client, withdrawn).status_code == 400
        assert contacts(client)["other@example.test"]["welcomed"] == 0
