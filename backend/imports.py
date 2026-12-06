"""Validation and transactional import of synthetic or user-supplied workbooks."""

import io
import re
import secrets
import sqlite3
import zipfile
from datetime import datetime

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError
from defusedxml.ElementTree import iterparse as safe_iterparse
from openpyxl import load_workbook
from openpyxl.utils.cell import (
    column_index_from_string,
    coordinate_from_string,
    get_column_letter,
)
from openpyxl.utils.exceptions import CellCoordinatesException

from backend.retention import apply_suppression

HEADERS = (
    "Statut",
    "Pseudo",
    "Nom",
    "Prénom",
    "E-mail",
    "Téléphone",
    "Adresse",
    "Membre depuis le",
    "Abonnement à l’actualité du groupe",
)
MAX_FILE = 5 * 1024 * 1024
MAX_EXPANDED = 40 * 1024 * 1024
MAX_ROWS = 10000
SCHEMA_VERSION = 5
MAX_EXTRA_COLUMNS = 16
MAX_COLUMNS = len(HEADERS) + MAX_EXTRA_COLUMNS
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class ImportErrorDetail(ValueError):
    """A safe validation error without contact values."""


def validate_populated_range(sheet, data: bytes) -> tuple[int, int]:
    """Check actual XML coordinates before openpyxl applies worksheet dimensions."""
    last_row = last_column = 0
    declared_row, declared_column = sheet.max_row, sheet.max_column
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        with archive.open(sheet._worksheet_path) as source:
            for _, element in safe_iterparse(source, events=("end",)):
                if (
                    element.tag
                    == "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"
                ):
                    column, row = coordinate_from_string(element.attrib["r"])
                    column_number = column_index_from_string(column)
                    if row > MAX_ROWS + 1 or column_number > MAX_COLUMNS:
                        raise ImportErrorDetail("Dimensions du classeur trop grandes.")
                    if (declared_row and row > declared_row) or (
                        declared_column and column_number > declared_column
                    ):
                        raise ImportErrorDetail("Dimensions du classeur incohérentes.")
                    last_row = max(last_row, row)
                    last_column = max(last_column, column_number)
                element.clear()
    return last_row, last_column


def _normalized_header(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("l'actualité", "l’actualité").strip().casefold()


def extra_titles_warnings(titles: list[object]) -> list[str]:
    """Warnings for ignored columns after the nine expected ones (titles only)."""
    if len(titles) > MAX_EXTRA_COLUMNS:
        raise ImportErrorDetail("Nombre de colonnes invalide.")
    known = {_normalized_header(header) for header in HEADERS}
    warnings = []
    for offset, title in enumerate(titles, start=len(HEADERS) + 1):
        letter = get_column_letter(offset)
        if _normalized_header(title) in known:
            raise ImportErrorDetail(
                "En-têtes manquants, ambigus ou dans le mauvais ordre."
            )
        name = "".join(c for c in str(title or "") if c.isprintable()).strip()[:60]
        warnings.append(
            f"Colonne ignorée : « {name} » (colonne {letter})."
            if name
            else f"Colonne {letter} sans en-tête ignorée."
        )
    return warnings


def check_header(titles: list[object]) -> list[str]:
    """Require the nine headers first, in order; return extra-column warnings."""
    expected = [
        x.replace("l'actualité", "l’actualité") if isinstance(x, str) else x
        for x in titles[: len(HEADERS)]
    ]
    if tuple(expected) != HEADERS:
        raise ImportErrorDetail("En-têtes manquants, ambigus ou dans le mauvais ordre.")
    return extra_titles_warnings(list(titles[len(HEADERS) :]))


def check_values(number: int, values: list[str]) -> tuple[dict[str, str] | None, str]:
    """Validate one row of nine text values; return the row or a safe error."""
    email = values[4].strip().casefold()
    try:
        stamp = datetime.fromisoformat(values[7])
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError
    except ValueError:
        return None, f"Ligne {number} : date ISO avec fuseau requise."
    if not EMAIL.fullmatch(email):
        return None, f"Ligne {number} : adresse électronique invalide."
    return dict(zip(HEADERS, values, strict=True)) | {"email_key": email}, ""


def extra_column_warnings(sheet, last_column: int) -> list[str]:
    """Describe ignored columns after the nine expected ones; never read their cells."""
    if last_column <= len(HEADERS):
        return []
    titles = next(
        sheet.iter_rows(
            min_row=1,
            max_row=1,
            min_col=len(HEADERS) + 1,
            max_col=last_column,
            values_only=True,
        ),
        (),
    )
    return extra_titles_warnings(list(titles))


def parse_workbook(data: bytes) -> tuple[list[dict[str, str]], list[str]]:
    rows, errors, _ = parse_workbook_report(data)
    return rows, errors


def parse_workbook_report(
    data: bytes,
) -> tuple[list[dict[str, str]], list[str], list[str]]:
    """Return valid rows, blocking row errors and non-blocking warnings."""
    if not data or len(data) > MAX_FILE:
        raise ImportErrorDetail("Fichier vide ou trop volumineux.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if (
                len(entries) > 1000
                or sum(x.file_size for x in entries) > MAX_EXPANDED
                or any(x.flag_bits & 1 for x in entries)
            ):
                raise ImportErrorDetail("Archive XLSX trop volumineuse ou chiffrée.")
            if any("vbaproject" in x.filename.lower() for x in entries):
                raise ImportErrorDetail("Les macros sont interdites.")
        workbook = load_workbook(
            io.BytesIO(data), read_only=True, data_only=False, keep_links=False
        )
    except ImportErrorDetail:
        raise
    except (
        zipfile.BadZipFile,
        OSError,
        ValueError,
        KeyError,
        ParseError,
        DefusedXmlException,
    ) as exc:
        raise ImportErrorDetail("Fichier XLSX invalide.") from exc
    try:
        if len(workbook.worksheets) != 1:
            raise ImportErrorDetail("Le classeur doit contenir une seule feuille.")
        sheet = workbook.worksheets[0]
        if sheet.max_column and sheet.max_column > MAX_COLUMNS:
            raise ImportErrorDetail("Nombre de colonnes invalide.")
        if sheet.max_row and sheet.max_row > MAX_ROWS + 1:
            raise ImportErrorDetail("Trop de lignes.")
        last_row, last_column = validate_populated_range(sheet, data)
        sheet.reset_dimensions()
        rows = sheet.iter_rows(max_row=last_row, max_col=len(HEADERS))
        header = next(rows, None)
        if header is None:
            raise ImportErrorDetail("En-têtes absents.")
        check_header([cell.value for cell in header])
        warnings = extra_column_warnings(sheet, last_column)
        valid = []
        errors = []
        for number, cells in enumerate(rows, start=2):
            if number > MAX_ROWS + 1:
                raise ImportErrorDetail("Trop de lignes.")
            if all(c.value is None for c in cells):
                continue
            if len(cells) != len(HEADERS) or any(c.data_type == "f" for c in cells):
                errors.append(
                    f"Ligne {number} : formule ou nombre de colonnes invalide."
                )
                continue
            values = [c.value if c.value is not None else "" for c in cells]
            if any(not isinstance(x, str) for x in values):
                errors.append(
                    f"Ligne {number} : toutes les valeurs doivent être du texte."
                )
                continue
            checked, error = check_values(number, values)
            if checked is None:
                errors.append(error)
            else:
                valid.append(checked)
        return valid, errors, warnings
    except ImportErrorDetail:
        raise
    except (
        zipfile.BadZipFile,
        ParseError,
        DefusedXmlException,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        CellCoordinatesException,
    ):
        raise ImportErrorDetail("Fichier XLSX invalide.") from None
    finally:
        workbook.close()


def migrate(connection: sqlite3.Connection) -> None:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise ImportErrorDetail("Version de base non prise en charge.")
    if version == 0:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY, email_key TEXT NOT NULL UNIQUE,
                opted_out INTEGER NOT NULL DEFAULT 0 CHECK (opted_out IN (0, 1)),
                eligible INTEGER NOT NULL DEFAULT 0 CHECK (eligible IN (0, 1)))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS contact_history (
                id INTEGER PRIMARY KEY,
                contact_id INTEGER NOT NULL REFERENCES contacts(id),
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                statut TEXT NOT NULL, pseudo TEXT NOT NULL, nom TEXT NOT NULL,
                prenom TEXT NOT NULL, email TEXT NOT NULL, telephone TEXT NOT NULL,
                adresse TEXT NOT NULL, registered_at TEXT NOT NULL,
                consent TEXT NOT NULL)""")
            connection.execute("PRAGMA user_version = 1")
        version = 1
    if version == 1:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE welcome_history (
                contact_id INTEGER PRIMARY KEY REFERENCES contacts(id),
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            connection.execute("PRAGMA user_version = 2")
        version = 2
    if version == 2:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE settings (
                name TEXT PRIMARY KEY, value BLOB NOT NULL)""")
            connection.execute(
                "INSERT INTO settings (name, value) VALUES ('suppression_salt', ?)",
                (secrets.token_bytes(32),),
            )
            connection.execute("""CREATE TABLE suppressions (
                email_hash TEXT PRIMARY KEY,
                opted_out INTEGER NOT NULL CHECK (opted_out IN (0, 1)),
                welcomed_at TEXT,
                deleted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            connection.execute("PRAGMA user_version = 3")
        version = 3
    if version == 3:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE opt_out_lifts (
                id INTEGER PRIMARY KEY,
                contact_id INTEGER NOT NULL REFERENCES contacts(id),
                reason TEXT NOT NULL
                    CHECK (reason IN ('consent_verified', 'import_error')),
                lifted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            connection.execute("PRAGMA user_version = 4")
        version = 4
    if version == 4:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE import_files (
                digest TEXT PRIMARY KEY,
                kind TEXT NOT NULL CHECK (kind IN ('xlsx', 'csv')),
                source TEXT NOT NULL CHECK (source IN ('upload', 'inbox')),
                row_count INTEGER NOT NULL,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            connection.execute("PRAGMA user_version = 5")


def record_import_file(
    connection: sqlite3.Connection, digest: str, kind: str, source: str, rows: int
) -> None:
    """Remember an imported file by its SHA-256 (no name, no content)."""
    with connection:
        connection.execute(
            "INSERT INTO import_files (digest, kind, source, row_count) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(digest) DO UPDATE SET "
            "imported_at = CURRENT_TIMESTAMP, source = excluded.source",
            (digest, kind, source, rows),
        )


def imported_at(connection: sqlite3.Connection, digest: str) -> str | None:
    row = connection.execute(
        "SELECT imported_at FROM import_files WHERE digest = ?", (digest,)
    ).fetchone()
    return None if row is None else row[0]


def save_import(
    connection: sqlite3.Connection, rows: list[dict[str, str]]
) -> dict[str, int]:
    """Apply rows atomically; return how many contacts were new, changed, unchanged.

    Idempotent: a row identical to the contact's latest history adds nothing.
    Several rows for one address (case variants) all count for consent: one
    refusal or opt-out wins. Only the last of them is compared with and added
    to the history, and the contact is counted once, so importing the same
    file again changes nothing.
    """
    denied = {row["email_key"] for row in rows if row[HEADERS[8]] != "Oui"}
    last = {row["email_key"]: index for index, row in enumerate(rows)}
    existed = {
        key
        for key in last
        if connection.execute(
            "SELECT 1 FROM contacts WHERE email_key = ?", (key,)
        ).fetchone()
    }
    counts = {"new": 0, "changed": 0, "unchanged": 0}
    with connection:
        for index, row in enumerate(rows):
            key = row["email_key"]
            consent = row[HEADERS[8]].strip().casefold()
            yes = key not in denied
            opted_out = consent == "non"
            connection.execute(
                "INSERT INTO contacts(email_key, opted_out, eligible) VALUES (?, ?, ?) "
                "ON CONFLICT(email_key) DO UPDATE SET "
                "opted_out = MAX(opted_out, excluded.opted_out), "
                "eligible = CASE WHEN opted_out = 1 OR excluded.opted_out = 1 "
                "THEN 0 ELSE excluded.eligible END",
                (key, int(opted_out), int(yes)),
            )
            contact_id = connection.execute(
                "SELECT id FROM contacts WHERE email_key = ?", (key,)
            ).fetchone()[0]
            apply_suppression(connection, contact_id, key)
            if index != last[key]:
                continue
            values = tuple(row[header] for header in HEADERS)
            latest = connection.execute(
                "SELECT statut, pseudo, nom, prenom, email, telephone, adresse, "
                "registered_at, consent FROM contact_history "
                "WHERE contact_id = ? ORDER BY id DESC LIMIT 1",
                (contact_id,),
            ).fetchone()
            if latest == values:
                counts["unchanged"] += 1
                continue
            counts["changed" if key in existed else "new"] += 1
            connection.execute(
                "INSERT INTO contact_history (contact_id, statut, pseudo, nom, "
                "prenom, email, telephone, adresse, registered_at, consent) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (contact_id, *values),
            )
    return counts
