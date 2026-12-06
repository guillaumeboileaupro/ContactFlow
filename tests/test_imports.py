import io
import sqlite3

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from backend.app import create_app
from backend.import_api import CONTENT_TYPE
from backend.imports import (
    HEADERS,
    ImportErrorDetail,
    migrate,
    parse_workbook,
    save_import,
)


def workbook(rows, headers=HEADERS):
    book = Workbook()
    book.active.append(headers)
    for row in rows:
        book.active.append(row)
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def row(email="demo@example.test", consent="Oui"):
    return [
        "Membre",
        "demo",
        "",
        "",
        email,
        "+33123456789",
        "",
        "2025-12-09T14:33:03+01:00",
        consent,
    ]


def test_headers_and_invalid_rows():
    aliases = list(HEADERS)
    aliases[-1] = aliases[-1].replace("l’", "l'")
    assert len(parse_workbook(workbook([row()], aliases))[0]) == 1
    with pytest.raises(ImportErrorDetail):
        parse_workbook(workbook([row()], HEADERS[:-1]))
    assert parse_workbook(workbook([row("not-an-email")]))[1]
    formula = row()
    formula[1] = "=1+1"
    assert parse_workbook(workbook([formula]))[1]


def test_history_duplicate_and_persistent_optout():
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    migrate(connection)
    rows, errors = parse_workbook(
        workbook([row("Demo@example.test"), row(consent="Non")])
    )
    assert not errors
    save_import(connection, rows)
    later, _ = parse_workbook(workbook([row()]))
    save_import(connection, later)
    assert connection.execute(
        "SELECT opted_out, eligible FROM contacts"
    ).fetchall() == [(1, 0)]
    # One history row for the two case variants of the first file (the last
    # one), one for the later, different row.
    assert connection.execute("SELECT count(*) FROM contact_history").fetchone()[0] == 2


def test_in_file_duplicates_are_idempotent_on_reimport():
    """#16 review: re-importing a file holding one address twice used to add
    two history rows and count them as changed on every import."""
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    rows, errors = parse_workbook(
        workbook([row("Demo@Example.test"), row("demo@example.test", consent="Non")])
    )
    assert not errors
    assert save_import(connection, rows) == {"new": 1, "changed": 0, "unchanged": 0}
    for _ in range(2):
        assert save_import(connection, rows) == {
            "new": 0,
            "changed": 0,
            "unchanged": 1,
        }
    history = connection.execute(
        "SELECT email, consent FROM contact_history"
    ).fetchall()
    assert history == [("demo@example.test", "Non")]
    assert connection.execute(
        "SELECT opted_out, eligible FROM contacts"
    ).fetchall() == [(1, 0)]


def test_refusal_anywhere_in_the_file_wins_over_a_later_yes():
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    rows, _ = parse_workbook(
        workbook([row("demo@example.test", consent="Non"), row("Demo@Example.test")])
    )
    save_import(connection, rows)
    assert connection.execute(
        "SELECT opted_out, eligible FROM contacts"
    ).fetchall() == [(1, 0)]


def test_preview_requires_same_origin_and_confirmation(tmp_path):
    database = tmp_path / "test.sqlite3"
    data = workbook([row()])
    headers = {
        "origin": "http://localhost",
        "content-type": CONTENT_TYPE,
    }
    app = create_app(database, key_file=tmp_path / "key")
    with TestClient(app, base_url="http://localhost") as client:
        assert client.post("/api/import/preview", content=data).status_code == 400
        response = client.post("/api/import/preview", content=data, headers=headers)
        assert response.status_code == 200
        assert not database.exists()
        token = response.json()["token"]
        response = client.post(
            "/api/import/confirm",
            content=data,
            headers=headers | {"x-contactflow-preview": token},
        )
        assert response.json() == {"imported": 1}
        assert (
            client.post(
                "/api/import/confirm",
                content=data,
                headers=headers | {"x-contactflow-preview": token},
            ).status_code
            == 400
        )


def test_large_import_and_conflicting_unknown_consent():
    entries = [row(f"demo{i}@example.test") for i in range(500)]
    entries.extend(
        [row("conflict@example.test", "Oui"), row("conflict@example.test", "?")]
    )
    rows, errors = parse_workbook(workbook(entries))
    assert not errors
    assert len(rows) == 502
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    save_import(connection, rows)
    assert connection.execute(
        "SELECT eligible FROM contacts WHERE email_key = ?", ("conflict@example.test",)
    ).fetchone() == (0,)


def test_failed_import_rolls_back_all_rows():
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    rows, errors = parse_workbook(workbook([row(), row("other@example.test")]))
    assert not errors
    del rows[1]["Statut"]
    with pytest.raises(KeyError):
        save_import(connection, rows)
    assert connection.execute("SELECT count(*) FROM contacts").fetchone() == (0,)
    assert connection.execute("SELECT count(*) FROM contact_history").fetchone() == (0,)


def test_rejects_archive_macros_and_oversized_dimension():
    import zipfile

    source = workbook([row()])
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(source)) as original,
        zipfile.ZipFile(output, "w") as modified,
    ):
        for entry in original.infolist():
            modified.writestr(entry, original.read(entry))
        modified.writestr("xl/vbaProject.bin", b"synthetic")
    with pytest.raises(ImportErrorDetail, match="macros"):
        parse_workbook(output.getvalue())
    huge = Workbook()
    huge.active.cell(row=1, column=1000, value="synthetic")
    data = io.BytesIO()
    huge.save(data)
    with pytest.raises(ImportErrorDetail, match="colonnes"):
        parse_workbook(data.getvalue())


@pytest.mark.parametrize("consent", ["oui", "OUI", " Oui", "Oui ", "Non", "", "?"])
def test_only_literal_oui_allows_eligibility(consent):
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    rows, errors = parse_workbook(workbook([row(consent=consent)]))
    assert not errors
    save_import(connection, rows)
    assert connection.execute("SELECT eligible FROM contacts").fetchone() == (0,)


def test_import_rejects_missing_key_without_changing_encrypted_data(tmp_path):
    database, key = tmp_path / "data", tmp_path / "key"
    app = create_app(database, key_file=key)
    headers = {"origin": "http://localhost", "content-type": CONTENT_TYPE}
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/health").status_code == 200
        original = database.read_bytes()
        key.unlink()
        response = client.post(
            "/api/import/preview", content=workbook([row()]), headers=headers
        )
        assert response.status_code == 503
        assert client.get("/health").status_code == 503
        assert database.read_bytes() == original
        assert not key.exists()


def rewrite_sheet(data, before, after):
    import zipfile

    result = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(result, "w") as target,
    ):
        for entry in source.infolist():
            content = source.read(entry)
            if entry.filename == "xl/worksheets/sheet1.xml":
                assert before in content
                content = content.replace(before, after, 1)
            target.writestr(entry, content)
    return result.getvalue()


def test_understated_dimensions_rejected_before_consent_is_lost():
    source = workbook([row(consent="Oui"), row(consent="Non")])
    damaged = rewrite_sheet(source, b'ref="A1:I3"', b'ref="A1:I2"')
    with pytest.raises(ImportErrorDetail):
        parse_workbook(damaged)


def test_bad_numeric_cell_returns_safe_error_without_value(tmp_path):
    source = workbook([row()])
    damaged = rewrite_sheet(
        source,
        b'<c r="B2" t="inlineStr"><is><t>demo</t></is></c>',
        b'<c r="B2" t="n"><v>private-synthetic-marker</v></c>',
    )
    with pytest.raises(ImportErrorDetail) as error:
        parse_workbook(damaged)
    assert "private-synthetic-marker" not in str(error.value)
    with TestClient(
        create_app(tmp_path / "data", key_file=tmp_path / "key"),
        base_url="http://localhost",
    ) as client:
        response = client.post(
            "/api/import/preview",
            content=damaged,
            headers={"origin": "http://localhost", "content-type": CONTENT_TYPE},
        )
        assert response.status_code == 400
        assert "private-synthetic-marker" not in response.text


def test_invalid_cell_coordinate_is_a_safe_validation_error():
    source = workbook([row()])
    damaged = rewrite_sheet(source, b'r="B2"', b'r="bad-coordinate"')
    with pytest.raises(ImportErrorDetail):
        parse_workbook(damaged)
