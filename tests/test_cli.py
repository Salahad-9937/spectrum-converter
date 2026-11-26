import json
from pathlib import Path

from spectrum_tool.cli import main


def test_convert_events_are_valid_ndjson(tmp_path: Path, capsys) -> None:
    source = tmp_path / "set#01.txt"
    source.write_text("".join([f"header {i}\n" for i in range(32)] + ["300 10\n", "301 11\n"]), encoding="utf-8")

    exit_code = main(["convert", str(source), "--mode", "origin", "--events"])

    captured = capsys.readouterr()
    events = [json.loads(line) for line in captured.out.splitlines()]
    assert exit_code == 0
    assert events[0]["event"] == "started"
    assert any(event["event"] == "progress" for event in events)
    assert events[-1]["event"] == "report"
    assert events[-1]["report"]["protocol_version"] == 1
