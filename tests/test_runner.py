from pathlib import Path

from spectrum_tool.core.runner import build_execution_plan, run_task


def _origin_spectrum(path: Path, values: list[tuple[str, str]]) -> None:
    header = [f"header {index}\n" for index in range(32)]
    rows = [f"{x}\t{y}\n" for x, y in values]
    path.write_text("".join(header + rows), encoding="utf-8")


def test_origin_conversion_creates_book(tmp_path: Path) -> None:
    first = tmp_path / "series#01.txt"
    second = tmp_path / "series#02.txt"
    _origin_spectrum(first, [("300", "10"), ("301", "11"), ("302", "12")])
    _origin_spectrum(second, [("300", "20"), ("301", "21"), ("302", "22")])

    report = run_task([tmp_path], mode="origin")

    assert report.error_count == 0
    assert report.ok_count == 1
    book = tmp_path / "Book1.txt"
    assert book.is_file()
    content = book.read_text(encoding="utf-8")
    assert "Средняя интенсивность" in content
    assert "300\t" in content


def test_origin_conversion_writes_nonempty_book_for_winlab_metadata_names(tmp_path: Path) -> None:
    first = tmp_path / "spec_metadata#1.txt"
    second = tmp_path / "spec_metadata#2.txt"
    values = [(str(300 + index), str(index)) for index in range(438)]
    _origin_spectrum(first, values)
    _origin_spectrum(second, values)

    report = run_task([tmp_path], mode="origin")

    output = tmp_path / "Book1.txt"
    assert report.error_count == 0
    assert report.ok_count == 1
    assert output.is_file()
    assert output.stat().st_size > 0
    assert "#1\t#2" in output.read_text(encoding="utf-8")


def test_dry_run_does_not_write_outputs(tmp_path: Path) -> None:
    spectrum = tmp_path / "sample#01.txt"
    _origin_spectrum(spectrum, [("300", "10"), ("301", "11")])

    plan = build_execution_plan([spectrum], mode="origin")
    report = run_task([spectrum], mode="origin", dry_run=True)

    assert len(plan.actions) == 1
    assert report.ok_count == 1
    assert not (tmp_path / "Book1.txt").exists()


def test_sp3_is_not_sent_through_sp2_parser(tmp_path: Path) -> None:
    sample = tmp_path / "volume.sp3"
    sample.write_bytes(b"not a 2d spectrum")

    report = run_task([sample])

    assert report.skipped_count == 1
    assert report.results[0].file_type == "sp3d"
    assert "исследуется" in report.results[0].message


def test_details_are_not_planned_by_default(tmp_path: Path) -> None:
    spectrum = tmp_path / "sample.sp"
    spectrum.write_bytes(b"sample")

    plan = build_execution_plan([spectrum], mode="sp2d")

    assert plan.actions[0].planned_outputs == [str(tmp_path / "sample_metadata.txt")]


def test_details_can_be_enabled_explicitly(tmp_path: Path) -> None:
    spectrum = tmp_path / "sample.sp"
    spectrum.write_bytes(b"sample")

    plan = build_execution_plan([spectrum], mode="sp2d", write_details=True)

    assert plan.actions[0].planned_outputs == [
        str(tmp_path / "sample_metadata.txt"),
        str(tmp_path / "sample_metadata_details.txt"),
    ]


def test_origin_metadata_suffix_is_used_in_measurement_labels(tmp_path: Path) -> None:
    from spectrum_tool.core.formats.origin import HeaderProcessor

    line = HeaderProcessor.prepare_third_line([
        str(tmp_path / "series#01_metadata.txt"),
        str(tmp_path / "series#02_metadata.txt"),
    ])

    assert line.endswith("#01\t#02\n")


def test_origin_groups_do_not_merge_different_directories(tmp_path: Path) -> None:
    from spectrum_tool.core.formats.origin import DataProcessor

    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()
    first = left / "series#01_metadata.txt"
    second = right / "series#01_metadata.txt"
    _origin_spectrum(first, [("300", "10")])
    _origin_spectrum(second, [("300", "20")])

    groups = DataProcessor.group_files([str(first), str(second)])

    assert len(groups) == 2


def test_auto_mode_does_not_guess_origin_postprocessing(tmp_path: Path) -> None:
    first = tmp_path / "series#01.txt"
    second = tmp_path / "series#02.txt"
    _origin_spectrum(first, [("300", "10")])
    _origin_spectrum(second, [("300", "20")])

    report = run_task([tmp_path], mode="auto")

    assert report.error_count == 0
    assert report.ok_count == 0
    assert not (tmp_path / "Book1.txt").exists()


def test_origin_report_explains_each_included_and_excluded_file(tmp_path: Path) -> None:
    first = tmp_path / "series#01.txt"
    second = tmp_path / "series#02.txt"
    third = tmp_path / "series#03.txt"
    _origin_spectrum(first, [("300", "10"), ("301", "11"), ("302", "12")])
    _origin_spectrum(second, [("300", "20"), ("301", "21"), ("302", "22")])
    _origin_spectrum(third, [("300", "30")])

    report = run_task([tmp_path], mode="origin")
    details = report.to_dict()["results"][0]["details"]

    assert details["target_length"] == 3
    assert len(details["included_files"]) == 2
    assert details["excluded_files"] == [str(third)]
    excluded = next(item for item in details["file_diagnostics"] if item["file"] == str(third))
    assert excluded["status"] == "excluded"
    assert excluded["point_count"] == 1
    assert excluded["threshold"] == 3
    assert excluded["reason_code"] == "POINT_COUNT_BELOW_THRESHOLD"
