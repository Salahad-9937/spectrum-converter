from pathlib import Path

from spectrum_tool.core.formats.sp2d import parse_metadata


def test_existing_sp_sample_is_parsed_as_2d() -> None:
    sample = Path(__file__).parents[1] / "examples" / "spec.sp"

    metadata, points, positions = parse_metadata(sample)

    assert metadata["InstType"] == "LS55"
    assert len(points) == 438
    assert "InstType" in positions
    assert points[0][0] < points[-1][0]
