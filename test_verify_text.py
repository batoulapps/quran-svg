import pytest

np = pytest.importorskip("numpy")

import verify_text

WORDS = "إِنَّ ٱلَّذِينَ كَفَرُواْ سَوَآءٌ عَلَيۡهِمۡ لَا يُؤۡمِنُونَ خَتَمَ ٱللَّهُ عَلَىٰ".split()
FIRST_LINE = 5


def make_page():
    """Return a standard page with five words on each of its first two lines."""
    names, lines = [], []
    for line, words in ((1, WORDS[:FIRST_LINE]), (2, WORDS[FIRST_LINE:])):
        for counts in verify_text.expected_line(words):
            for kind, count in counts.items():
                names += ["dot" if kind == "dots" else kind] * count
                lines += [line] * count
    return {
        "names": np.array(names, dtype=object),
        "lines": np.array(lines),
        "markers": np.full(len(names), -1),
    }


def compare(page):
    headings = {(3, line): None for line in range(3, 16)}
    return verify_text.compare_counts(3, page, WORDS, headings)


def test_finds_words_on_each_line():
    line_words, _, differences, _ = compare(make_page())

    assert line_words[1] == WORDS[:FIRST_LINE]
    assert line_words[2] == WORDS[FIRST_LINE:]
    assert differences == {}


@pytest.mark.parametrize("kind", ["stroke", "sukun", "dot", "letters"])
def test_reports_shape_on_wrong_line(kind):
    page = make_page()
    moved = np.where((page["lines"] == 1) & (page["names"] == kind))[0][0]
    page["lines"][moved] = 2

    assert compare(page)[2]


def test_expected_shapes_follow_how_words_are_drawn():
    # alef with hamza and madda is drawn as hamza, fatha and alef
    assert verify_text.expected_shapes("ٱلۡأٓخِرِ") == {
        "wasla": 1,
        "sukun": 1,
        "hamza": 1,
        "stroke": 3,
        "dots": 1,
        "letters": 3,
    }
    assert verify_text.joined_letters("ٱشۡتَرَىٰهُ") == ["ٱ", "شتر", "ىه"]
