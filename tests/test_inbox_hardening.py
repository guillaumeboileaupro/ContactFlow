"""Regression tests for the post-merge reviews of #20 and #22 (synthetic data).

- A FIFO swapped in after a scan used to block preview, and with it the whole
  event loop, until a writer opened the pipe.
- The scan cache, keyed on size and mtime only, kept a stale result for a file
  rewritten in place with its mtime restored.
- "Already imported" was refreshed only by the next scan, so the status and the
  inbox list stayed stale after an upload, a restore or a deletion.
"""

import asyncio
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_csv_import import csv_bytes
from test_import_status import upload
from test_imports import row, workbook
from test_inbox import confirm, history_rows, make, preview, scan
from test_maintenance import restore, take_backup

from backend.inbox import TOKEN_LIFETIME, Inbox
from backend.secure_storage import SecureStorage, StorageUnavailable

STATUS = "/api/import/status"


def finishes(action, seconds: float = 5) -> tuple[bool, list]:
    """Run action in a daemon thread; report whether it returned in time."""
    result: list = []
    worker = threading.Thread(target=lambda: result.append(action()), daemon=True)
    worker.start()
    worker.join(seconds)
    return not worker.is_alive(), result


def unblock(fifo: Path) -> None:
    """Release a reader stuck on the FIFO, if any, so the test never hangs."""
    try:
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
    except OSError:
        pass


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX FIFO required")
def test_fifo_swapped_in_after_scan_is_refused_without_blocking(
    tmp_path: Path,
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        assert scan(client)["a.csv"]["status"] == "valid"
        (inbox / "a.csv").unlink()
        os.mkfifo(inbox / "a.csv")
        try:
            done, result = finishes(lambda: preview(client, "a.csv"))
        finally:
            unblock(inbox / "a.csv")
        assert done, "preview blocked on a FIFO"
        assert result == [{"error": "Fichier illisible."}]
        assert client.get("/api/inbox").status_code == 200


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX FIFO required")
def test_read_bytes_refuses_special_files_immediately(tmp_path: Path) -> None:
    folder = tmp_path / "inbox"
    folder.mkdir()
    os.mkfifo(folder / "pipe.csv")
    inbox = Inbox(folder, storage=None)  # type: ignore[arg-type]
    try:
        done, result = finishes(
            lambda: pytest.raises(OSError, inbox._read_bytes, "pipe.csv")
        )
    finally:
        unblock(folder / "pipe.csv")
    assert done and result


def test_rewrite_in_place_with_restored_mtime_is_rescanned(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    path = inbox / "a.csv"
    good = csv_bytes([row()])
    bad_row = row()
    bad_row[7] = bad_row[7].replace("0", "x", 1)  # same length, invalid date
    bad = csv_bytes([bad_row])
    assert len(bad) == len(good)
    path.write_bytes(good)
    with client:
        assert scan(client)["a.csv"]["status"] == "valid"
        before = path.stat()
        path.write_bytes(bad)  # same inode, same size
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert path.stat().st_mtime_ns == before.st_mtime_ns
        assert scan(client)["a.csv"]["status"] == "invalid"


def test_status_and_list_follow_uploads_and_restores_without_a_scan(
    tmp_path: Path,
) -> None:
    inbox, client, _ = make(tmp_path)
    data = workbook([row()])
    (inbox / "a.xlsx").write_bytes(data)
    with client:
        empty = take_backup(client)
        scan(client)
        upload(client, data)  # the same file, through the upload form
        status = client.get(STATUS).json()["inbox"]
        assert (status["awaiting_confirmation"], status["already_imported"]) == (0, 1)
        listed = client.get("/api/inbox").json()["files"]
        assert listed[0]["imported_at"] is not None
        assert restore(client, empty).status_code == 200
        status = client.get(STATUS).json()["inbox"]
        assert (status["awaiting_confirmation"], status["already_imported"]) == (1, 0)
        assert client.get("/api/inbox").json()["files"][0]["imported_at"] is None
        token = preview(client, "a.xlsx")["token"]
        assert confirm(client, "a.xlsx", token).status_code == 200
        assert client.get(STATUS).json()["inbox"]["already_imported"] == 1


# Tests the #20 review found missing (synthetic data only).


def test_expired_preview_token_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        token = preview(client, "a.csv")["token"]
        later = time.monotonic() + TOKEN_LIFETIME + 1
        # Only the inbox module's clock moves; time.monotonic itself is untouched.
        clock = SimpleNamespace(monotonic=lambda: later, time=time.time)
        monkeypatch.setattr("backend.inbox.time", clock)
        response = confirm(client, "a.csv", token)
        assert client.get("/api/contacts").json()["contacts"] == []
    assert response.status_code == 400
    assert "expirée" in response.json()["error"]


def test_path_names_are_refused_even_if_listed(tmp_path: Path) -> None:
    folder = tmp_path / "inbox"
    folder.mkdir()
    (tmp_path / "outside.csv").write_bytes(csv_bytes([row()]))
    inbox = Inbox(folder, storage=None)  # type: ignore[arg-type]
    inbox.files = {"../outside.csv": {"status": "valid"}}
    with pytest.raises(ValueError, match="introuvable"):
        inbox.read("../outside.csv")


def test_symlink_swapped_in_after_scan_is_not_followed(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    (tmp_path / "outside.csv").write_bytes(csv_bytes([row("outside@example.test")]))
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        (inbox / "a.csv").unlink()
        os.symlink(tmp_path / "outside.csv", inbox / "a.csv")
        assert preview(client, "a.csv") == {"error": "Fichier illisible."}


def test_storage_outage_at_confirm_keeps_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, storage = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        token = preview(client, "a.csv")["token"]
        with monkeypatch.context() as patch:

            def unavailable(*args, **kwargs):
                raise StorageUnavailable

            patch.setattr(SecureStorage, "open", unavailable)
            assert confirm(client, "a.csv", token).status_code == 503
        assert confirm(client, "a.csv", token).status_code == 200
    assert history_rows(storage) == 1


def test_import_counts_are_distinct_files_under_their_latest_source(
    tmp_path: Path,
) -> None:
    """#22 review: the counts are files, not import events (labels say so)."""
    inbox, client, _ = make(tmp_path)
    data = workbook([row()])
    (inbox / "a.xlsx").write_bytes(data)
    with client:
        upload(client, data)
        scan(client)
        imports = client.get(STATUS).json()["imports"]
    assert imports == {"total": 1, "upload": 1, "inbox": 0}


# Regression tests for the review of #37.


def test_concurrent_confirmations_use_a_token_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, storage = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    original = Inbox.read
    reading, release = threading.Event(), threading.Event()

    def slow_read(self: Inbox, name: str):
        reading.set()
        assert release.wait(5)
        return original(self, name)

    with client:
        scan(client)
        token = preview(client, "a.csv")["token"]
        monkeypatch.setattr(Inbox, "read", slow_read)
        first: list = []
        worker = threading.Thread(
            target=lambda: first.append(confirm(client, "a.csv", token)), daemon=True
        )
        worker.start()
        try:
            assert reading.wait(5)
            # The first confirmation is suspended in its read. Released after a
            # moment so a server that accepts the second one answers it too.
            threading.Timer(0.5, release.set).start()
            second = confirm(client, "a.csv", token)
        finally:
            release.set()
            worker.join(5)
        assert first[0].status_code == 200
        assert second.status_code == 400
        assert "invalide ou expirée" in second.json()["error"]
    assert history_rows(storage) == 1


def test_inbox_files_are_read_and_parsed_outside_the_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    in_loop: list[bool] = []
    original = Inbox.read

    def spy(self: Inbox, name: str):
        try:
            asyncio.get_running_loop()
            in_loop.append(True)
        except RuntimeError:
            in_loop.append(False)
        return original(self, name)

    monkeypatch.setattr(Inbox, "read", spy)
    with client:
        scan(client)
        token = preview(client, "a.csv")["token"]
        assert confirm(client, "a.csv", token).status_code == 200
    assert in_loop == [False, False]
