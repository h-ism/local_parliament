import csv
import json
from pathlib import Path

from typer.testing import CliRunner

from prefectural_transcripts.cli import app

BODY = """令和８年２月臨時会（第１号）　本文 : 2026-02-03
----------------------------------------------------------------
1:
◯議長（渡辺淳也君）開会します。
"""


def test_assist(tmp_path: Path) -> None:
    args = ["assist", "山梨県", "--root", str(tmp_path), "--once", "--interval", "0.1"]
    runner = CliRunner()
    assert runner.invoke(app, args).exit_code == 0
    base = tmp_path / "山梨県"
    inbox = base / "inbox"
    for name, body in {
        "a.txt": BODY,
        "b.TXT": BODY,
        "c.txt": BODY.replace("開会", "閉会"),
        "d.txt": "invalid",
        "e.txt": BODY.replace("1:", "2:"),
        "f.txt.part": BODY,
    }.items():
        (inbox / name).write_text(body, encoding="utf8")
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.exception
    assert "重複 b.TXT" in result.output
    assert result.output.count("要確認") == 3
    assert "f.txt" not in result.output
    assert (inbox / "a.txt").read_text() == BODY
    output = base / "output" / "山梨県.jsonl"
    expected = output.read_bytes()
    record = json.loads(expected)
    assert (base / "archive" / record["source_file"]).read_text() == BODY
    assert len(list((base / "archive").glob("*.txt"))) == 1
    output.write_bytes(b"broken")
    assert runner.invoke(app, args).exit_code == 0
    assert output.read_bytes() == expected
    with output.with_suffix(".csv").open(encoding="utf-8-sig") as fh:
        assert len(list(csv.DictReader(fh))) == 1
