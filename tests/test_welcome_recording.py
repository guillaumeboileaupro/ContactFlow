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


def test_erased_address_records_nothing_and_withdrawn_consent_still_records(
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
        assert record(client, withdrawn).json() == {"recorded": 1}
        other = contacts(client)["other@example.test"]
        assert (other["eligible"], other["welcomed"]) == (0, 1)


def test_one_withdrawal_does_not_block_the_rest_of_a_sent_batch(
    tmp_path: Path,
) -> None:
    """#32 review P1: one withdrawn consent used to refuse the whole batch, the
    UI dropped the message, and after expiry A could be welcomed twice."""
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row("a@example.test"), row("b@example.test")])
    with client:
        token = prepare(client, [1, 2])
        add_rows(storage, [row("b@example.test", consent="Non")])
        assert record(client, token).json() == {"recorded": 2}
        welcomed = {e: c["welcomed"] for e, c in contacts(client).items()}
        again = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [1], "limit": 10},
        )
    assert welcomed == {"a@example.test": 1, "b@example.test": 1}
    assert again.status_code == 400  # already welcomed: no second welcome


def test_a_pending_message_can_be_resumed_after_a_reload(tmp_path: Path) -> None:
    """#40 review P2: a reload lost the message while its contacts stayed
    locked; the token kept by the page brings it back."""
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row()])
    with client:
        prepared = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [1], "limit": 10},
        ).json()
        resumed = client.post(
            "/api/manual-mail/resume",
            headers=HEADERS,
            json={"token": prepared["token"]},
        )
        assert resumed.json() == prepared
        assert resumed.headers["cache-control"] == "no-store"
        assert record(client, prepared["token"]).json() == {"recorded": 1}
        gone = client.post(
            "/api/manual-mail/resume",
            headers=HEADERS,
            json={"token": prepared["token"]},
        )
        assert gone.status_code == 400
        assert "ne le renvoyez pas" in gone.json()["error"]
        assert client.post(
            "/api/manual-mail/resume",
            headers=HEADERS | {"origin": "http://evil.test"},
            json={"token": prepared["token"]},
        ).status_code == 400
