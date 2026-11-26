from pathlib import Path

from spectrum_tool.core.formats.sp3d import inspect_sp3_file


def test_sp3_inspection_reports_raw_facts(tmp_path: Path) -> None:
    sample = tmp_path / "sample.sp3"
    sample.write_bytes(b"HEAD\x00\x01LS55 TEST\x00" + bytes(range(32)))

    result = inspect_sp3_file(sample, preview_bytes=8)

    assert result["format_status"] == "undocumented"
    assert result["size_bytes"] == sample.stat().st_size
    assert len(result["sha256"]) == 64
    assert result["header_hex"].startswith("48 45 41 44")
    assert any(item["text"].startswith("HEAD") for item in result["ascii_strings"])
