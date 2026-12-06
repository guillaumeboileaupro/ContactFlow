"""Validation of CSV contact exports, producing the same rows as the XLSX import.

Working hypothesis (T07, to confirm with a real export in T08): the nine XLSX
columns in the same order, UTF-8 with or without BOM, a semicolon or comma
delimiter detected from the header line, RFC 4180 quoting. Columns after the
nine expected ones are ignored with a warning, as for XLSX.
"""

import csv
import io

from backend.imports import (
    HEADERS,
    MAX_COLUMNS,
    MAX_FILE,
    MAX_ROWS,
    ImportErrorDetail,
    check_header,
    check_values,
)

CSV_CONTENT_TYPE = "text/csv"
DELIMITERS = (";", ",")
MAX_FIELD = 4096


def _decode(data: bytes) -> str:
    if not data or len(data) > MAX_FILE:
        raise ImportErrorDetail("Fichier vide ou trop volumineux.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportErrorDetail("Encodage non pris en charge : UTF-8 requis.") from None
    if "\x00" in text:
        raise ImportErrorDetail("Fichier CSV invalide.")
    return text


def _reader(text: str, delimiter: str):
    return csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)


def _delimiter(text: str) -> str:
    """Pick the only delimiter whose header row starts with the nine headers."""
    candidates = []
    for delimiter in DELIMITERS:
        try:
            header = next(_reader(text, delimiter), [])
            check_header(header[: len(HEADERS)])
        except (ImportErrorDetail, csv.Error):
            continue
        candidates.append(delimiter)
    if len(candidates) != 1:
        raise ImportErrorDetail("En-têtes manquants, ambigus ou dans le mauvais ordre.")
    return candidates[0]


def parse_csv_report(
    data: bytes,
) -> tuple[list[dict[str, str]], list[str], list[str]]:
    """Return valid rows, blocking row errors and non-blocking warnings."""
    text = _decode(data)
    delimiter = _delimiter(text)
    reader = _reader(text, delimiter)
    valid: list[dict[str, str]] = []
    errors: list[str] = []
    try:
        header = next(reader)
        if len(header) > MAX_COLUMNS:
            raise ImportErrorDetail("Nombre de colonnes invalide.")
        # A trailing delimiter is not an untitled column: drop empty titles at
        # the end. Values under them must stay empty (checked below).
        while len(header) > len(HEADERS) and not header[-1].strip():
            header.pop()
        warnings = check_header(header)
        records = 1
        while True:
            line = reader.line_num + 1  # first physical line of the record
            fields = next(reader, None)
            if fields is None:
                break
            records += 1
            if records > MAX_ROWS + 1:
                raise ImportErrorDetail("Trop de lignes.")
            if not any(field.strip() for field in fields):
                continue
            values = fields[: len(HEADERS)]
            # Ignored columns are never read, so only the nine values are
            # length-checked, as for XLSX.
            if (
                len(values) < len(HEADERS)
                or any(f.strip() for f in fields[len(header) :])
                or any(len(f) > MAX_FIELD for f in values)
            ):
                errors.append(
                    f"Ligne {line} : "
                    "nombre de champs ou longueur invalide."
                )
                continue
            checked, error = check_values(line, values)
            if checked is None:
                errors.append(error)
            else:
                valid.append(checked)
    except csv.Error:
        raise ImportErrorDetail("Fichier CSV invalide.") from None
    return valid, errors, warnings
