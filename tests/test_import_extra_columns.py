"""Columns after the nine expected ones are ignored with a warning (synthetic data)."""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from test_imports import row, workbook

from backend.app import create_app
from backend.import_api import CONTENT_TYPE
from backend.imports import (
    HEADERS,
    MAX_EXTRA_COLUMNS,
    ImportErrorDetail,
    parse_workbook,
    parse_workbook_report,
)

SECRET = "valeur-colonne-ignoree"


def test_partly_filled_extra_column_is_ignored_with_warning() -> None:
    data = workbook(
        [row() + [SECRET], row("other@example.test")],
        headers=(*HEADERS, "Statue"),
    )
    rows, errors, warnings = parse_workbook_report(data)
    assert not errors
    assert [r["email_key"] for r in rows] == ["demo@example.test", "other@example.test"]
    assert all(set(r) == {*HEADERS, "email_key"} for r in rows)
    assert SECRET not in repr(rows)
    assert warnings == ["Colonne ignorée : « Statue » (colonne J)."]
    assert parse_workbook(data) == (rows, errors)


def test_untitled_and_formula_extra_columns_are_ignored() -> None:
    book = Workbook()
    book.active.append((*HEADERS, None, "Notes"))
    book.active.append([*row(), "=1+1", "x"])
    data = io.BytesIO()
    book.save(data)
    rows, errors, warnings = parse_workbook_report(data.getvalue())
    assert not errors and len(rows) == 1
    assert warnings == [
        "Colonne J sans en-tête ignorée.",
        "Colonne ignorée : « Notes » (colonne K).",
    ]


@pytest.mark.parametrize(
    "duplicate", ["E-mail", " e-mail ", "Abonnement à l'actualité du groupe"]
)
def test_extra_column_repeating_a_known_header_is_ambiguous(duplicate: str) -> None:
    data = workbook([row() + ["x"]], headers=(*HEADERS, duplicate))
    with pytest.raises(ImportErrorDetail, match="ambigus"):
        parse_workbook(data)


def test_too_many_extra_columns_are_rejected() -> None:
    extra = tuple(f"Extra {i}" for i in range(MAX_EXTRA_COLUMNS + 1))
    data = workbook([row() + [""] * len(extra)], headers=(*HEADERS, *extra))
    with pytest.raises(ImportErrorDetail, match="colonnes|trop grandes"):
        parse_workbook(data)
    allowed = workbook([row()], headers=(*HEADERS, *extra[:MAX_EXTRA_COLUMNS]))
    assert len(parse_workbook_report(allowed)[2]) == MAX_EXTRA_COLUMNS


def test_preview_returns_warnings_and_confirm_imports(tmp_path) -> None:
    db, key = tmp_path / "db", tmp_path / "key"
    data = workbook([row() + [SECRET]], headers=(*HEADERS, "Statue"))
    headers = {"origin": "http://localhost", "content-type": CONTENT_TYPE}
    with TestClient(create_app(db, key_file=key), base_url="http://localhost") as c:
        preview = c.post("/api/import/preview", content=data, headers=headers).json()
        assert preview["errors"] == []
        assert preview["warnings"] == ["Colonne ignorée : « Statue » (colonne J)."]
        assert SECRET not in str(preview["rows"])
        confirmed = c.post(
            "/api/import/confirm",
            content=data,
            headers=headers | {"x-contactflow-preview": preview["token"]},
        )
        assert confirmed.json() == {"imported": 1}
        assert SECRET not in c.get("/api/contacts").text
