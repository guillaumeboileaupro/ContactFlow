"""Write a synthetic contact workbook for the manual checklist.

Usage: PYTHONPATH=. uv run python tests/make_synthetic_workbook.py [path]
       [--invalid] [--csv]

Every value is invented (example.test domain). The default path is inside the
ignored .test-tmp/ directory. --invalid adds one row with a date that has no
time zone, to check that the preview reports an error. --csv writes a UTF-8
CSV (BOM, semicolon, CRLF) with the same rows instead of a workbook.
"""

import csv
import sys
from pathlib import Path

from openpyxl import Workbook

from backend.imports import HEADERS

ROWS = [
    ("Animatrice", "alice", "Martin", "Alice", "alice@example.test", "",
     "1 rue A", "Oui"),
    ("Membre actif du groupe", "bruno", "Petit", "Bruno", "bruno@example.test",
     "+33100000001", "", "Oui"),
    ("Membre", "chloe", "Durand", "Chloé", "chloe@example.test", "", "", "Non"),
    ("Membre", "david", "", "", "david@example.test", "", "", ""),
    ("Membre gestionnaire", "emma", "Leroy", "Emma", "Emma@Example.test",
     "+33100000002", "", "Oui"),
]


def main(argv: list[str]) -> Path:
    args = [a for a in argv if a not in {"--invalid", "--csv"}]
    as_csv = "--csv" in argv
    default = ".test-tmp/synthetic-contacts." + ("csv" if as_csv else "xlsx")
    target = Path(args[0]) if args else Path(default)
    target.parent.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    sheet = book.active
    sheet.append(HEADERS)
    for number, (status, pseudo, nom, prenom, email, phone, address, consent) in (
        enumerate(ROWS, start=1)
    ):
        sheet.append([
            status, pseudo, nom, prenom, email, phone, address,
            f"2025-0{number}-1{number}T10:00:00+01:00", consent,
        ])
    if "--invalid" in argv:
        sheet.append(["Membre", "fanny", "", "", "fanny@example.test", "", "",
                      "2025-06-16T10:00:00", "Oui"])
    if as_csv:
        with target.open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
            writer.writerows(sheet.iter_rows(values_only=True))
    else:
        book.save(target)
    return target


if __name__ == "__main__":
    print(main(sys.argv[1:]))
