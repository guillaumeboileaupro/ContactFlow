"""Encrypted SQLite snapshots, with atomic writes and a separate local key."""

import fcntl
import os
import secrets
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"ContactFlowDB\x01"
NONCE_SIZE = 12
KEY_SIZE = 32


class StorageUnavailable(RuntimeError):
    """Secure storage could not be opened without risking existing data."""


def sync_directory(path: Path) -> None:
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


class SecureStorage:
    def __init__(self, database: Path, key_file: Path):
        self.database = database
        self.key_file = key_file
        # Bumped when contacts are replaced or deleted, to void pending tokens.
        self.generation = 0

    def _key(self) -> bytes:
        try:
            fd = os.open(self.key_file, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            if self.database.exists():
                raise StorageUnavailable(
                    "Clé absente pour la base existante."
                ) from None
            try:
                fd = os.open(
                    self.key_file,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                )
            except FileExistsError:
                return self._key()
            with os.fdopen(fd, "wb") as output:
                key = secrets.token_bytes(KEY_SIZE)
                output.write(key)
                output.flush()
                os.fsync(output.fileno())
            sync_directory(self.key_file.parent)
            return key
        with os.fdopen(fd, "rb") as key_stream:
            if os.fstat(key_stream.fileno()).st_mode & 0o077:
                raise StorageUnavailable("Permissions de clé non sécurisées.")
            key = key_stream.read(KEY_SIZE + 1)
        if len(key) != KEY_SIZE:
            raise StorageUnavailable("Clé de stockage invalide.")
        return key

    @contextmanager
    def open(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        try:
            lock_path = self.database.with_suffix(self.database.suffix + ".lock")
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            with os.fdopen(lock_fd, "r+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                key = self._key()
                connection = sqlite3.connect(":memory:")
                try:
                    connection.execute("PRAGMA foreign_keys = ON")
                    connection.execute("PRAGMA temp_store = MEMORY")
                    connection.execute("PRAGMA secure_delete = ON")
                    if self.database.exists():
                        encrypted = self.database.read_bytes()
                        if (
                            not encrypted.startswith(MAGIC)
                            or len(encrypted) < len(MAGIC) + 28
                        ):
                            raise StorageUnavailable("Base chiffrée invalide.")
                        nonce = encrypted[len(MAGIC) : len(MAGIC) + NONCE_SIZE]
                        try:
                            plain = AESGCM(key).decrypt(
                                nonce, encrypted[len(MAGIC) + NONCE_SIZE :], MAGIC
                            )
                        except InvalidTag:
                            raise StorageUnavailable(
                                "Clé incorrecte ou données altérées."
                            ) from None
                        connection.deserialize(plain)
                        connection.execute("PRAGMA schema_version").fetchone()
                    yield connection
                    if write:
                        self._save(connection, key)
                finally:
                    connection.close()
        except (OSError, sqlite3.Error) as exc:
            raise StorageUnavailable("Stockage sécurisé indisponible.") from exc

    def _save(self, connection: sqlite3.Connection, key: bytes) -> None:
        if connection.in_transaction:
            raise StorageUnavailable("Transaction SQLite non terminée.")
        nonce = secrets.token_bytes(NONCE_SIZE)
        ciphertext = (
            MAGIC + nonce + AESGCM(key).encrypt(nonce, connection.serialize(), MAGIC)
        )
        fd, temporary = tempfile.mkstemp(
            prefix=".contactflow-", dir=self.database.parent
        )
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(ciphertext)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.database)
            sync_directory(self.database.parent)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
