from xml.dom import minidom

import optimize
import positions
import pytest


def test_all():
    optimize.optimize_svgs()
    positions.generate_positions()


def test_find_page_files_ignores_split_lines(tmp_path):
    for page_number in range(1, positions.PAGE_COUNT + 1):
        (tmp_path / f"{page_number:03}.svg").touch()
    (tmp_path / "003").mkdir()
    (tmp_path / "003" / "1.svg").touch()

    files = positions.find_page_files(tmp_path)

    assert len(files) == positions.PAGE_COUNT
    assert all(file.parent == tmp_path for file in files.values())


def test_find_page_files_rejects_missing_page(tmp_path):
    with pytest.raises(FileNotFoundError, match="001.svg"):
        positions.find_page_files(tmp_path)


def test_number_ayahs_rejects_missing_marker():
    surahs = [{"number": 1, "ayahCount": 2}, {"number": 2, "ayahCount": 1}]

    with pytest.raises(ValueError, match="found 2 ayah markers, expected 3"):
        positions.number_ayahs({1: [(20.0, 5.0), (10.0, 5.0)]}, surahs)


def test_get_offset_applies_full_matrix():
    doc = minidom.parseString(
        '<g transform="matrix(0 1 -1 0 5 7)"><g transform="translate(10 20)"/></g>'
    )

    # a quarter turn maps (10, 20) to (-20, 10), then shifts by (5, 7)
    assert optimize.get_offset(doc.firstChild.firstChild) == (-15, 17)


def test_optimize_standard_page_rejects_unexpected_text():
    doc = minidom.parseString(
        "<svg><g><g/><g/><g/><g><path/></g><g><g><path/></g></g></g></svg>"
    )

    with pytest.raises(ValueError, match="unexpected layout on page 3"):
        optimize.optimize_standard_page(doc, 3, [])
