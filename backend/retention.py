"""Local contact deletion with minimal pseudonymous suppression records.

Each deleted contact leaves a suppression record holding a salted HMAC of the
normalized email (never the address itself), its opt-out flag and the date of
any recorded welcome. A later import consumes the record and keeps the opt-out
and welcome; restoring an older backup deletes the contact again.
"""

import hashlib
import hmac
import sqlite3


def suppression_salt(connection: sqlite3.Connection) -> bytes:
    row = connection.execute(
        "SELECT value FROM settings WHERE name = 'suppression_salt'"
    ).fetchone()
    if row is None or not isinstance(row[0], bytes) or len(row[0]) < 16:
        raise ValueError("Paramètre de suppression invalide.")
    return row[0]


def email_hash(salt: bytes, email_key: str) -> str:
    return hmac.new(salt, email_key.encode(), hashlib.sha256).hexdigest()


def apply_suppression(
    connection: sqlite3.Connection, contact_id: int, email_key: str
) -> None:
    """Carry a previous deletion's opt-out and welcome onto a reimported contact."""
    digest = email_hash(suppression_salt(connection), email_key)
    row = connection.execute(
        "SELECT opted_out, welcomed_at FROM suppressions WHERE email_hash = ?",
        (digest,),
    ).fetchone()
    if row is None:
        return
    if row[0]:
        connection.execute(
            "UPDATE contacts SET opted_out = 1, eligible = 0 WHERE id = ?",
            (contact_id,),
        )
    if row[1] is not None:
        connection.execute(
            "INSERT OR IGNORE INTO welcome_history (contact_id, recorded_at) "
            "VALUES (?, ?)",
            (contact_id, row[1]),
        )
    connection.execute("DELETE FROM suppressions WHERE email_hash = ?", (digest,))


def remember_suppression(
    connection: sqlite3.Connection,
    salt: bytes,
    email_key: str,
    opted_out: int,
    welcomed_at: str | None,
) -> None:
    connection.execute(
        "INSERT INTO suppressions (email_hash, opted_out, welcomed_at) "
        "VALUES (?, ?, ?) ON CONFLICT(email_hash) DO UPDATE SET "
        "opted_out = MAX(opted_out, excluded.opted_out), "
        "welcomed_at = COALESCE(welcomed_at, excluded.welcomed_at)",
        (email_hash(salt, email_key), opted_out, welcomed_at),
    )


def erase_contact(connection: sqlite3.Connection, contact_id: int) -> None:
    for statement in (
        "DELETE FROM welcome_history WHERE contact_id = ?",
        "DELETE FROM opt_out_lifts WHERE contact_id = ?",
        "DELETE FROM contact_history WHERE contact_id = ?",
        "DELETE FROM contacts WHERE id = ?",
    ):
        connection.execute(statement, (contact_id,))


def delete_contacts(connection: sqlite3.Connection, ids: list[int]) -> int:
    """Delete all listed contacts atomically, then compact the database image."""
    salt = suppression_salt(connection)
    with connection:
        for contact_id in ids:
            row = connection.execute(
                """SELECT c.email_key, c.opted_out,
                   (SELECT recorded_at FROM welcome_history WHERE contact_id = c.id)
                   FROM contacts AS c WHERE c.id = ?""",
                (contact_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Contact introuvable ; actualisez la liste.")
            remember_suppression(connection, salt, row[0], row[1], row[2])
            erase_contact(connection, contact_id)
    connection.execute("VACUUM")
    return len(ids)
