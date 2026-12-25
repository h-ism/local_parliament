"""Local inbox for manually saved DB-Search transcripts."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterator
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

import typer

from prefectural_transcripts.importers.dbsearch import parse_document
from prefectural_transcripts.storage import SpeechCsvWriter, TranscriptStore


def snapshot(folder: Path) -> dict[Path, tuple[int, int]]:
    files = {}
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() != ".txt" or path.name.startswith(".") or path.is_symlink():
            continue
        try:
            stat = path.stat()
            if path.is_file():
                files[path] = (stat.st_size, stat.st_mtime_ns)
        except FileNotFoundError:
            continue
    return files


def stable_files(folder: Path, once: bool, interval: float) -> Iterator[Path]:
    previous = snapshot(folder)
    handled: dict[Path, tuple[int, int]] = {}
    while True:
        time.sleep(interval)
        current = snapshot(folder)
        for path, stamp in current.items():
            if previous.get(path) == stamp and handled.get(path) != stamp:
                yield path
                handled[path] = stamp
        if once:
            return
        handled = {p: s for p, s in handled.items() if p in current}
        previous = current


def run(root: Path, prefecture: str, once: bool, interval: float) -> None:
    import fcntl

    base = root / prefecture
    inbox = base / "inbox"
    archive = base / "archive"
    output = base / "output"
    for folder in (inbox, archive, output):
        folder.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        lock = stack.enter_context((base / ".lock").open("a"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise typer.BadParameter("この自治体の監視は既に起動しています") from None
        typer.echo(f"保存先 {inbox.resolve()}\n出力先 {output.resolve()}")
        # Archive is authoritative. Rebuild derived files after interrupted writes.
        temporary = base / "rebuild"
        temporary.mkdir(exist_ok=True)
        seen: dict[tuple[str, str], str] = {}
        total = 0

        def process(path: Path, *, restore: bool) -> None:
            nonlocal total
            raw = path.read_bytes()
            try:
                result = parse_document(raw, prefecture=prefecture, source_file=path.name)
                meeting = result.meeting
                if meeting is None or not meeting.speeches or result.gaps:
                    raise ValueError("本文以外、発言なし、または発言番号に欠落があります")
            except ValueError as exc:
                if restore:
                    raise
                typer.echo(f"要確認 {path.name} {str(exc)[:120]}")
                return
            digest = hashlib.sha256(raw).hexdigest()
            key = (str(meeting.date), result.header.title)
            if key in seen:
                status = "重複" if seen[key] == digest else "要確認 同日・同名で内容が異なります"
                typer.echo(f"{status} {path.name}")
                return
            name = f"{meeting.date}_{digest}.txt"
            if not restore:
                target = archive / name
                tmp = archive / ".saving"
                tmp.write_bytes(raw)
                tmp.replace(target)
            meeting.source_file = name
            meeting.retrieved_at = datetime.fromtimestamp((archive / name).stat().st_mtime, UTC)
            store.write(meeting)
            csv.write(meeting)
            seen[key] = digest
            total += len(meeting.speeches)
            if not restore or result.unattributed:
                typer.echo(
                    f"{path.name} → {meeting.date} {len(meeting.speeches)}発言 "
                    f"話者不明 {len(result.unattributed)} 累計 {len(seen)}件 {total}発言"
                )

        staging = TranscriptStore(temporary, prefecture)
        for file in (staging.path, staging.path.with_suffix(".csv")):
            file.write_bytes(b"")
        with staging as store, SpeechCsvWriter(temporary, prefecture) as csv:
            for path in sorted(archive.glob("*.txt")):
                process(path, restore=True)
        for file in (staging.path, staging.path.with_suffix(".csv")):
            file.replace(output / file.name)
        store = stack.enter_context(TranscriptStore(output, prefecture))
        csv = stack.enter_context(SpeechCsvWriter(output, prefecture))
        typer.echo(
            f"保存済み {len(seen)}件 {total}発言" + ("" if once else "  監視中（Ctrl+Cで終了）")
        )
        for path in stable_files(inbox, once, interval):
            try:
                process(path, restore=False)
            except FileNotFoundError:
                if path.exists():
                    raise
