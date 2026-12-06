"""Passphrase-encrypted backups, independent from the local storage key."""

import secrets
import sqlite3
from datetime import datetime

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from backend.imports import EMAIL, SCHEMA_VERSION, migrate
from backend.retention import (
    email_hash,
    erase_contact,
    remember_suppression,
    suppression_salt,
)

MAGIC = b"ContactFlowBackup\x01"
SALT_SIZE = 16
NONCE_SIZE = 12
SCRYPT_LOG2_N, SCRYPT_R, SCRYPT_P = 17, 8, 1
HEADER_SIZE = len(MAGIC) + 3 + SALT_SIZE + NONCE_SIZE
MAX_BACKUP = 32 * 1024 * 1024
TABLES = {
    "contacts",
    "contact_history",
    "welcome_history",
    "settings",
    "suppressions",
    "opt_out_lifts",
    "import_files",
}


class BackupError(ValueError):
    """A safe backup error without contact values."""


def _derive(passphrase: str, salt: bytes, log2_n: int, r: int, p: int) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**log2_n, r=r, p=p).derive(
        passphrase.encode()
    )


def encrypt_backup(plain: bytes, passphrase: str) -> bytes:
    salt = secrets.token_bytes(SALT_SIZE)
    nonce = secrets.token_bytes(NONCE_SIZE)
    header = MAGIC + bytes([SCRYPT_LOG2_N, SCRYPT_R, SCRYPT_P]) + salt + nonce
    key = _derive(passphrase, salt, SCRYPT_LOG2_N, SCRYPT_R, SCRYPT_P)
    return header + AESGCM(key).encrypt(nonce, plain, header)


def decrypt_backup(blob: bytes, passphrase: str) -> bytes:
    if (
        len(blob) > MAX_BACKUP
        or len(blob) < HEADER_SIZE + 16
        or not blob.startswith(MAGIC)
    ):
        raise BackupError("Fichier de sauvegarde invalide.")
    log2_n, r, p = blob[len(MAGIC) : len(MAGIC) + 3]
    if not 15 <= log2_n <= SCRYPT_LOG2_N or r != SCRYPT_R or p != SCRYPT_P:
        raise BackupError("Paramètres de sauvegarde non pris en charge.")
    salt = blob[len(MAGIC) + 3 : len(MAGIC) + 3 + SALT_SIZE]
    nonce = blob[HEADER_SIZE - NONCE_SIZE : HEADER_SIZE]
    key = _derive(passphrase, salt, log2_n, r, p)
    try:
        return AESGCM(key).decrypt(nonce, blob[HEADER_SIZE:], blob[:HEADER_SIZE])
    except InvalidTag:
        raise BackupError(
            "Phrase secrète incorrecte ou sauvegarde altérée."
        ) from None


def _schema(connection: sqlite3.Connection) -> set[tuple[str, str, str | None]]:
    return set(
        connection.execute("SELECT type, name, sql FROM sqlite_master").fetchall()
    )


def _aware_iso(value: object) -> bool:
    try:
        return datetime.fromisoformat(value).utcoffset() is not None  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def _content_is_consistent(connection: sqlite3.Connection) -> bool:
    """Values a valid import could have produced; the schema alone is not enough.

    A crafted backup must not make an opted-out contact eligible again, nor
    store values that break the contact list once restored (#8 review).
    """
    if connection.execute(
        "SELECT 1 FROM contacts WHERE opted_out NOT IN (0, 1) "
        "OR eligible NOT IN (0, 1) OR (opted_out = 1 AND eligible = 1) LIMIT 1"
    ).fetchone():
        return False
    for (key,) in connection.execute("SELECT email_key FROM contacts"):
        if not isinstance(key, str) or not EMAIL.fullmatch(key):
            return False
    for (stamp,) in connection.execute("SELECT registered_at FROM contact_history"):
        if not _aware_iso(stamp):
            return False
    return True


def load_backup(plain: bytes) -> sqlite3.Connection:
    """Open a decrypted image, accepting only this application's own schema."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        connection.deserialize(plain)
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise BackupError("Sauvegarde corrompue.")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        names = {name for kind, name, _ in _schema(connection) if kind == "table"}
        if not 1 <= version <= SCHEMA_VERSION or not names <= TABLES:
            raise BackupError("Version ou structure de sauvegarde non prise en charge.")
        migrate(connection)
        reference = sqlite3.connect(":memory:")
        try:
            migrate(reference)
            expected = _schema(reference)
        finally:
            reference.close()
        if _schema(connection) != expected:
            raise BackupError("Structure de sauvegarde non prise en charge.")
        if connection.execute("PRAGMA foreign_key_check").fetchall() or not (
            _content_is_consistent(connection)
        ):
            raise BackupError("Sauvegarde incohérente.")
    except sqlite3.Error:
        connection.close()
        raise BackupError("Sauvegarde illisible.") from None
    except BaseException:
        connection.close()
        raise
    return connection


def merge_current(current: sqlite3.Connection, restored: sqlite3.Connection) -> None:
    """Keep deletions, opt-outs and welcomes made since the backup was taken."""
    salt = suppression_salt(restored)
    current_suppressions = current.execute(
        "SELECT email_hash, opted_out, welcomed_at FROM suppressions"
    ).fetchall()
    if current_suppressions and suppression_salt(current) != salt:
        raise BackupError(
            "Cette sauvegarde provient d’une autre installation ; "
            "restaurez-la dans une installation vide."
        )
    with restored:
        for digest, opted_out, welcomed_at in current_suppressions:
            restored.execute(
                "INSERT INTO suppressions (email_hash, opted_out, welcomed_at) "
                "VALUES (?, ?, ?) ON CONFLICT(email_hash) DO UPDATE SET "
                "opted_out = MAX(opted_out, excluded.opted_out), "
                "welcomed_at = COALESCE(welcomed_at, excluded.welcomed_at)",
                (digest, opted_out, welcomed_at),
            )
        deleted = {digest for digest, _, _ in current_suppressions}
        for contact_id, key in restored.execute(
            "SELECT id, email_key FROM contacts"
        ).fetchall():
            if email_hash(salt, key) in deleted:
                erase_contact(restored, contact_id)
        for key, opted_out, welcomed_at in current.execute(
            """SELECT c.email_key, c.opted_out, w.recorded_at FROM contacts AS c
               LEFT JOIN welcome_history AS w ON w.contact_id = c.id"""
        ).fetchall():
            row = restored.execute(
                "SELECT id FROM contacts WHERE email_key = ?", (key,)
            ).fetchone()
            if row is None:
                if opted_out or welcomed_at is not None:
                    remember_suppression(restored, salt, key, opted_out, welcomed_at)
                continue
            if opted_out:
                restored.execute(
                    "UPDATE contacts SET opted_out = 1, eligible = 0 WHERE id = ?",
                    row,
                )
            if welcomed_at is not None:
                restored.execute(
                    "INSERT OR IGNORE INTO welcome_history (contact_id, recorded_at) "
                    "VALUES (?, ?)",
                    (row[0], welcomed_at),
                )
    restored.execute("VACUUM")
