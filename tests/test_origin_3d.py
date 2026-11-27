from pathlib import Path

from spectrum_tool.core.formats.origin_3d import group_3d_slices, prepare_3d_tables


def _slice(path: Path, values: list[tuple[str, str]]) -> None:
    header = [f"header {index}\n" for index in range(32)]
    rows = [f"{x}\t{z}\n" for x, z in values]
    path.write_text("".join(header + rows), encoding="utf-8")


def test_3d_assembly_uses_numbered_slices_and_common_length(tmp_path: Path) -> None:
    first = tmp_path / "scene#02_metadata.txt"
    second = tmp_path / "scene#01_metadata.txt"
    third = tmp_path / "scene#03_metadata.txt"
    _slice(first, [("300", "20"), ("301", "21"), ("302", "22")])
    _slice(second, [("300", "10"), ("301", "11"), ("302", "12")])
    _slice(third, [("300", "30"), ("301", "31")])

    results = prepare_3d_tables([first, second, third], start_y=300, step_y=10)

    assert len(results) == 1
    assert results[0]["status"] == "ok"
    assert results[0]["included_files"] == [str(second), str(first)]
    lines = (tmp_path / "3D_Group_1.txt").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "X\tY\tZ"
    assert lines[1:4] == ["300\t300\t10", "301\t300\t11", "302\t300\t12"]
    assert lines[4:7] == ["300\t310\t20", "301\t310\t21", "302\t310\t22"]


def test_3d_groups_are_separated_by_directory(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()
    left_file = left / "scene#01.txt"
    right_file = right / "scene#01.txt"
    _slice(left_file, [("300", "1")])
    _slice(right_file, [("300", "2")])

    groups = group_3d_slices([left_file, right_file])

    assert len(groups) == 2
    assert {Path(files[0]).parent.name for files in groups.values()} == {"left", "right"}


def test_3d_dry_run_does_not_write_output(tmp_path: Path) -> None:
    source = tmp_path / "scene#01.txt"
    _slice(source, [("300", "1")])

    results = prepare_3d_tables([source], dry_run=True)

    assert results[0]["status"] == "ok"
    assert not (tmp_path / "3D_Group_1.txt").exists()


def test_3d_report_explains_excluded_slice(tmp_path: Path) -> None:
    accepted = tmp_path / "scene#01.txt"
    rejected = tmp_path / "scene#02.txt"
    _slice(accepted, [("300", "1"), ("301", "2"), ("302", "3")])
    _slice(rejected, [("300", "1")])

    result = prepare_3d_tables([accepted, rejected], dry_run=True)[0]

    assert result["target_length"] == 3
    assert result["included_files"] == [str(accepted)]
    assert result["excluded_files"][0]["file"] == str(rejected)
    assert result["excluded_files"][0]["point_count"] == 1
    assert result["excluded_files"][0]["reason_code"] == "POINT_COUNT_MISMATCH"
