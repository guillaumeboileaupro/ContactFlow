"""CSV import under the T07 working hypothesis (synthetic data only)."""

import csv
import io

import pytest
from fastapi.testclient import TestClient
from test_imports import row, workbook

from backend.app import create_app
from backend.csv_import import CSV_CONTENT_TYPE, parse_csv_report
from backend.import_api import CONTENT_TYPE
from backend.imports import HEADERS, MAX_ROWS, ImportErrorDetail, parse_workbook_report

ORIGIN = {"origin": "http://localhost"}


def csv_bytes(
    rows: list[list[str]],
    headers=HEADERS,
    delimiter: str = ";",
    bom: bool = True,
    encoding: str = "utf-8",
) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    data = out.getvalue().encode(encoding)
    return (b"\xef\xbb\xbf" if bom else b"") + data


def test_csv_rows_match_the_xlsx_import() -> None:
    rows = [row(), row("Other@Example.test", consent="Non")]
    rows[1][6] = "1 rue A;\nbâtiment B"
    for delimiter, bom in ((";", True), (",", False)):
        parsed = parse_csv_report(csv_bytes(rows, delimiter=delimiter, bom=bom))
        assert parsed == parse_workbook_report(workbook(rows))
        assert parsed[0][1]["email_key"] == "other@example.test"
        assert parsed[0][1]["Adresse"] == "1 rue A;\nbâtiment B"


def test_header_alias_extra_columns_and_trailing_delimiter() -> None:
    alias = (*HEADERS[:8], "Abonnement à l'actualité du groupe")
    assert parse_csv_report(csv_bytes([row()], headers=alias))[0]
    data = csv_bytes([row() + ["note"]], headers=(*HEADERS, "Statue"))
    rows, errors, warnings = parse_csv_report(data)
    assert len(rows) == 1 and not errors
    assert "note" not in repr(rows)
    assert warnings == ["Colonne ignorée : « Statue » (colonne J)."]
    trailing = csv_bytes([row()]).replace(b"Oui\r\n", b"Oui;\r\n")
    expected = parse_csv_report(csv_bytes([row()]))[0]
    assert parse_csv_report(trailing)[:2] == (expected, [])


@pytest.mark.parametrize(
    ("headers", "message"),
    [
        ((*HEADERS, "E-mail"), "ambigus"),
        (HEADERS[:8], "ambigus"),
        (tuple(reversed(HEADERS)), "ambigus"),
        ((*HEADERS, *[f"x{i}" for i in range(17)]), "colonnes"),
    ],
)
def test_bad_headers_are_rejected(headers, message) -> None:
    with pytest.raises(ImportErrorDetail, match=message):
        parse_csv_report(csv_bytes([row()], headers=headers))


def test_rows_with_errors_are_reported_by_number() -> None:
    bad_date, bad_mail = row(), row("not-an-email")
    bad_date[7] = "2025-12-09"
    short = row()[:5]
    extra = row() + ["unexpected"]
    rows, errors, _ = parse_csv_report(
        csv_bytes([row(), bad_date, bad_mail, short, extra, [""] * 9])
    )
    assert len(rows) == 1
    assert errors == [
        "Ligne 3 : date ISO avec fuseau requise.",
        "Ligne 4 : adresse électronique invalide.",
        "Ligne 5 : nombre de champs ou longueur invalide.",
        "Ligne 6 : nombre de champs ou longueur invalide.",
    ]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "vide"),
        (csv_bytes([row()], bom=False, encoding="cp1252"), "UTF-8"),
        (csv_bytes([row()]).replace(b"demo", b"de\x00mo"), "CSV invalide"),
        (csv_bytes([row()]) + b'"unterminated;x\r\n', "CSV invalide"),
        (csv_bytes([row()]).replace(b";demo;", b';"de"mo;'), "CSV invalide"),
    ],
)
def test_malformed_files_are_rejected(data: bytes, message: str) -> None:
    with pytest.raises(ImportErrorDetail, match=message):
        parse_csv_report(data)


def test_row_limit() -> None:
    rows = [row(f"u{i}@example.test") for i in range(MAX_ROWS + 1)]
    with pytest.raises(ImportErrorDetail, match="Trop de lignes"):
        parse_csv_report(csv_bytes(rows))


def test_csv_preview_confirm_keeps_opt_out_and_binds_type(tmp_path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    csv_headers = ORIGIN | {"content-type": CSV_CONTENT_TYPE}
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        for consent in ("Non", "Oui"):
            data = csv_bytes([row(consent=consent)])
            preview = c.post("/api/import/preview", content=data, headers=csv_headers)
            body = preview.json()
            assert body["errors"] == [] and body["warnings"] == []
            wrong_type = c.post(
                "/api/import/confirm",
                content=data,
                headers=ORIGIN
                | {"content-type": CONTENT_TYPE}
                | {"x-contactflow-preview": body["token"]},
            )
            # Refused by the token check itself (the digest covers the type),
            # not later by the XLSX parser: #15 review, false PASS otherwise.
            assert wrong_type.status_code == 400
            assert wrong_type.json() == {
                "error": "Prévisualisation invalide ou expirée."
            }
            body = c.post(
                "/api/import/preview", content=data, headers=csv_headers
            ).json()
            confirmed = c.post(
                "/api/import/confirm",
                content=data,
                headers=csv_headers | {"x-contactflow-preview": body["token"]},
            )
            assert confirmed.json() == {"imported": 1}
        contacts = c.get("/api/contacts").json()["contacts"]
        assert [(x["email"], x["eligible"]) for x in contacts] == [
            ("demo@example.test", 0)
        ]
        assert c.post(
            "/api/import/preview",
            content=b"x",
            headers=ORIGIN | {"content-type": "application/vnd.ms-excel"},
        ).status_code == 400


# Regression tests for the P3 points of the #15 review (synthetic data only).


def test_errors_name_the_physical_line_after_a_multiline_field() -> None:
    multiline = row()
    multiline[6] = "1 rue A\nbâtiment B\nescalier C"  # lines 2 to 4
    bad_date = row("second@example.test")
    bad_date[7] = "2025-12-09"  # line 5, third record
    _, errors, _ = parse_csv_report(csv_bytes([multiline, bad_date]))
    assert errors == ["Ligne 5 : date ISO avec fuseau requise."]


def test_long_values_in_ignored_columns_are_not_read() -> None:
    data = csv_bytes([row() + ["x" * 5000]], headers=(*HEADERS, "Notes"))
    rows, errors, warnings = parse_csv_report(data)
    assert (len(rows), errors) == (1, [])
    assert len(warnings) == 1
    too_long = row()
    too_long[6] = "x" * 5000
    assert parse_csv_report(csv_bytes([too_long]))[1] == [
        "Ligne 2 : nombre de champs ou longueur invalide."
    ]


def test_trailing_delimiter_is_not_an_untitled_column() -> None:
    data = csv_bytes([row() + [""]], headers=(*HEADERS, ""))
    assert parse_csv_report(data) == (parse_csv_report(csv_bytes([row()]))[0], [], [])
    # A value under the dropped empty title is still refused, not read.
    filled = csv_bytes([row() + ["hidden"]], headers=(*HEADERS, ""))
    assert parse_csv_report(filled)[1] == [
        "Ligne 2 : nombre de champs ou longueur invalide."
    ]
