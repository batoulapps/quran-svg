from xml.dom import minidom

import line_split
import optimize
import positions
import pytest
import verify_lines


def test_all():
    optimize.optimize_svgs()
    positions.generate_positions()
    line_split.split_pages()
    assert verify_lines.verify() == {}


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


GRID = line_split.Grid(width=345, line_count=15, line_height=36, offset=6)


def make_shape(x, line, position=line_split.TEXT_CENTER, height=20):
    y = GRID.offset + (line - 1 + position) * GRID.line_height
    points = [(x, y - height / 2), (x + 2, y + height / 2)]
    return line_split.Shape("", points, "", "#000", False)


def make_line(line):
    return [make_shape(x, line) for x in range(330, 0, -10)]


@pytest.mark.parametrize("order", [[3, 4, 5], [5, 4, 3]])
def test_mark_above_line_end_stays_with_its_line(order):
    # closer to the middle of line 3, but drawn along with line 4
    mark = make_shape(12, 4, position=-0.08, height=3)
    shapes, expected = [], []
    for line in order:
        line_shapes = make_line(line)
        if line == 4:
            line_shapes.insert(-1, mark)
        shapes += line_shapes
        expected += [line] * len(line_shapes)

    assert line_split.assign_lines(shapes, GRID) == expected


def test_mark_drawn_apart_from_its_line_joins_nearest_letter():
    # closer to the middle of line 3, but just above a tall letter on line 4
    mark = make_shape(170, 4, position=0.05, height=3)
    tall_letter = make_shape(172, 4, height=38)
    shapes = [mark] + make_line(5) + make_line(4) + [tall_letter] + make_line(3)

    assert line_split.assign_lines(shapes, GRID)[0] == 4


def test_split_path_keeps_outlines_in_place():
    outlines = line_split.split_path("m10 10 5 0 0 5zm1.5-2c1 0 2 1 2 2")

    assert [d for d, _ in outlines] == ["M10 10l5 0l0 5z", "M11.5 8c1 0 2 1 2 2"]
