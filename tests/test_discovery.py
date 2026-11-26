from pathlib import Path

from spectrum_tool.core.discovery import discover_files, summarize_origin_groups


def test_discover_files_classifies_extensions(tmp_path: Path) -> None:
    (tmp_path / "a.sp").write_bytes(b"sp")
    (tmp_path / "b.SP3").write_bytes(b"sp3")
    (tmp_path / "sample#01.txt").write_text("data", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("notes", encoding="utf-8")

    found = discover_files([tmp_path])

    assert [p.name for p in found["sp2d"]] == ["a.sp"]
    assert [p.name for p in found["sp3d"]] == ["b.SP3"]
    assert [p.name for p in found["txt"]] == ["sample#01.txt"]
    assert [p.name for p in found["other"]] == ["notes.txt"]


def test_recursive_discovery_excludes_output_directory(tmp_path: Path) -> None:
    source = tmp_path / "source"
    output = tmp_path / "output"
    source.mkdir()
    output.mkdir()
    (source / "a.sp").write_bytes(b"sp")
    (output / "generated.sp").write_bytes(b"sp")

    found = discover_files([tmp_path], recursive=True, exclude_dir=output)

    assert [p.name for p in found["sp2d"]] == ["a.sp"]


def test_origin_grouping_uses_prefix_before_hash() -> None:
    groups = summarize_origin_groups([
        "/spectra/B#02.txt", "/spectra/A#01.txt", "/spectra/B#01.txt",
    ])

    assert list(groups) == ["A", "B"]
    assert [Path(item).name for item in groups["B"]] == ["B#01.txt", "B#02.txt"]


def test_discovery_ignores_generated_3d_tables(tmp_path: Path) -> None:
    (tmp_path / "scene#01_metadata.txt").write_text("slice", encoding="utf-8")
    (tmp_path / "3D_Group_1.txt").write_text("X Y Z", encoding="utf-8")
    (tmp_path / "sample#01_metadata_details.txt").write_text("details", encoding="utf-8")

    found = discover_files([tmp_path])

    assert [path.name for path in found["txt"]] == ["scene#01_metadata.txt"]
