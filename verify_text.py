"""Compare the shapes on each line with the text of the Quran.

Every outline in the line files is recognised by its shape and counted against the
letters, dots and marks in the King Fahd Complex text, downloaded from quran.com.
What can't be confirmed this way has to be listed in text_check/exceptions.json, and is
explained in text_check/report.md.
"""

import argparse
import hashlib
import json
import os
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

# pages are already checked in parallel, and numpy's own threads slow that down a lot
for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(variable, "1")

import numpy as np
from svgelements import CubicBezier, Line, Matrix, Move
from svgelements import Path as SvgPath

import verify_lines

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"
CHECK_DIR = ROOT_DIR / "text_check"
TEXT_FILE = CHECK_DIR / "cache" / "text.json"
SHAPES_FILE = CHECK_DIR / "shapes.json"
EXCEPTIONS_FILE = CHECK_DIR / "exceptions.json"
REPORT_FILE = CHECK_DIR / "report.md"
REVIEW_FILE = OUTPUT_DIR / "review.svg"
SURAHS_FILE = OUTPUT_DIR / "surah.json"

TEXT_URL = (
    "https://api.quran.com/api/v4/verses/by_page/{}?words=true&per_page=50&mushaf=1"
    "&word_fields=text_qpc_hafs,v2_page,line_v2"
)
# recorded when the comparison was written, so a change in the text is noticed
TEXT_CHECKSUM = "e1534b3fe483c32e9b500816314e5c481e69d251ef21bfe0efacbd69b2771c79"

PAGE_COUNT = 604
MOVES_PER_PAGE = 40
REVIEW_COLORS = ("#0a7d2c", "#1f4fd8", "#e07b00")
SVG = "{http://www.w3.org/2000/svg}"
SAMPLES = 40
STEPS = np.linspace(0, 1, 9)[1:, None]
BEZIER = np.hstack(
    [
        (1 - STEPS) ** 3,
        3 * (1 - STEPS) ** 2 * STEPS,
        3 * (1 - STEPS) * STEPS**2,
        STEPS**3,
    ]
)
TEXT_CENTER = 0.609
# type on the first two pages is smaller
OPENING_SCALE = 0.79
BASMALA = "بِسۡمِ ٱللَّهِ ٱلرَّحۡمَٰنِ ٱلرَّحِيمِ".split()
# the surahs before these end in ب, which merges into the basmala as a shadda
SHADDA_BASMALAS = (95, 97)
# marks this close from side to side are above one another, in page units
STACKED = 4
# how much further from their letters two marks must get for a swap to be ruled out
CLEARLY_WORSE = 4
# a mark is clearly closer to one letter when it is under this share of the distance
CLOSER = 0.7
# outlines smaller than this are invisible specks left over from the original files
SPECK_AREA = 0.1

# --- what each character of the text looks like when drawn -------------------------

SAJDA_BAR = "\u06e4"
LETTER = "letters"
BELOW = "\u0650\u064d\u0656"
LETTERS = "ءآأؤإئابةتثجحخدذرزسشصضطظعغـفقكلمنهوىيٱ"
NEVER_JOINS_NEXT = "اأإآٱدذرزوؤءة"
ONE_DOT = "بفذجخزغضظن"
TWO_DOTS = "تقة"
THREE_DOTS = "شث"
DRAWN_AS = {
    "\u064e": {"stroke": 1},
    "\u0650": {"stroke": 1},
    "\u064b": {"stroke": 2},
    "\u064d": {"stroke": 2},
    "\u0657": {"stroke": 2},
    "\u0656": {"stroke": 2},
    "\u064f": {"damma": 1},
    "\u064c": {"damma": 1, "dammatan": 1},
    "\u065e": {"damma": 1, "open dammatan": 1},
    "\u0651": {"shadda": 1},
    "\u06e1": {"sukun": 1},
    "\u0652": {"circle": 1},
    "\u0653": {"madda": 1},
    "\u0670": {"small alef": 1},
    "\u0671": {"wasla": 1},
    "\u0621": {"hamza": 1},
    "\u0623": {"hamza": 1},
    "\u0625": {"hamza": 1},
    "\u0626": {"hamza": 1},
    "\u0624": {"hamza": 1},
    "\u0654": {"hamza": 1},
    "\u0655": {"hamza": 1},
    "\u06e5": {"small waw": 1},
    "\u06e6": {"small ya": 1},
    "\u06e7": {"small ya": 1},
    "\u06e2": {"small meem": 1},
    "\u06ed": {"small meem": 1},
    "\u06da": {"pause jeem": 1, "pause jeem dot": 1},
    "\u06d6": {"pause sad": 1},
    "\u06d7": {"pause qaf": 1, "pause qaf dots": 1},
    "\u06d8": {"pause meem": 1},
    "\u06db": {"dots": 3},
    "\u06dc": {"small seen": 1},
    "\u06de": {"star": 7, "star center": 1},
    "\u06e0": {"small circle": 1},
    "\u06e8": {"small noon": 1, "pause jeem dot": 1},
    "\u06e9": {"sajda sign": 1},
    "\u06ea": {"reading dot": 1},
    "\u06ec": {"reading dot": 1},
}


def joined_letters(word):
    """Split a word into the groups of letters that are drawn joined together."""
    letters = [c for c in word if c in LETTERS]
    groups = [""]
    for i, letter in enumerate(letters):
        if letter == "ء":
            groups.append("")
            continue
        groups[-1] += letter
        if letter in NEVER_JOINS_NEXT:
            groups.append("")
    return [group for group in groups if group]


def expected_shapes(word):
    """Return how many outlines of each kind are drawn for a word."""
    # alef with hamza and madda is drawn as hamza, fatha and alef
    word = word.replace("\u0623\u0653", "\u0623\u064e")
    counts = Counter()
    for character in word:
        counts.update(DRAWN_AS.get(character, {}))
    letters = [c for c in word if c in LETTERS]
    for i, letter in enumerate(letters):
        is_final = i == len(letters) - 1 or letters[i + 1] == "ء"
        counts["dots"] += (
            (letter in ONE_DOT)
            + 2 * (letter in TWO_DOTS or (letter == "ي" and not is_final))
            + 3 * (letter in THREE_DOTS)
        )
    groups = joined_letters(word)
    counts["letters"] += len(groups)
    counts["kaf"] += sum(group[-1] == "ك" for group in groups)
    return +counts


def expected_line(words):
    """Return the outlines of each word, placing the bars over words of sajda."""
    counts = [expected_shapes(word) for word in words]
    for i, word in enumerate(words):
        if SAJDA_BAR in word and (i == 0 or SAJDA_BAR not in words[i - 1]):
            counts[i]["sajda bar"] += 1
    return counts


# --- reading and recognising outlines ----------------------------------------------


def sample_outline(segments, matrix):
    """Return evenly spaced points along an outline, in page coordinates."""
    points = []
    for segment in segments:
        if isinstance(segment, Move):
            points.append([[segment.end.x, segment.end.y]])
        elif isinstance(segment, CubicBezier):
            controls = (segment.start, segment.control1, segment.control2, segment.end)
            points.append(BEZIER @ np.array([[p.x, p.y] for p in controls]))
        elif isinstance(segment, Line):
            start = np.array([segment.start.x, segment.start.y])
            end = np.array([segment.end.x, segment.end.y])
            points.append(start + (end - start) * STEPS)
    points = np.vstack(points + [points[0]])
    points = np.stack(
        [
            matrix.a * points[:, 0] + matrix.c * points[:, 1] + matrix.e,
            matrix.b * points[:, 0] + matrix.d * points[:, 1] + matrix.f,
        ],
        axis=1,
    )
    steps = np.hypot(*np.diff(points, axis=0).T)
    distance = np.concatenate([[0], np.cumsum(steps)])
    at = np.linspace(0, distance[-1], SAMPLES * 4, endpoint=False)
    return np.stack([np.interp(at, distance, points[:, i]) for i in (0, 1)], axis=1)


def read_page(filepath):
    """Return (points of every outline, ayah marker index or -1 for each)."""
    outlines, markers = [], []

    def visit(node, matrix, marker):
        if node.get("transform"):
            matrix = Matrix(node.get("transform")) * matrix
        if node.tag == SVG + "path":
            for subpath in SvgPath(node.get("d")).as_subpaths():
                outlines.append(sample_outline(subpath, matrix))
                markers.append(marker)
        for i, child in enumerate(node):
            is_marker = node.get("id") == "ayah_markers"
            visit(child, matrix, i if is_marker else marker)

    visit(ElementTree.parse(str(filepath)).getroot(), Matrix(), -1)
    return np.array(outlines), np.array(markers)


def share_inside(points, polygon):
    x, y = polygon.T
    next_x, next_y = np.roll(x, -1), np.roll(y, -1)
    px, py = points[:, :1], points[:, 1:]
    crosses = (y > py) != (next_y > py)
    with np.errstate(all="ignore"):
        at = (next_x - x) * (py - y) / (next_y - y) + x
    return ((crosses & (px < at)).sum(axis=1) % 2).mean()


def find_parents(outlines):
    """Return the index of the outline around each outline, or -1."""
    low, high = outlines.min(axis=1), outlines.max(axis=1)
    size = (high - low).prod(axis=1)
    parents = np.full(len(outlines), -1)
    for i, points in enumerate(outlines):
        around = (low <= low[i] + 0.05) & (high >= high[i] - 0.05)
        candidates = np.where(around.all(axis=1) & (size > size[i]))[0]
        for j in candidates[np.argsort(size[candidates])]:
            if share_inside(points[::4], outlines[j]) > 0.5:
                parents[i] = j
                break
    return parents


def load_shapes(group):
    shapes = json.loads(SHAPES_FILE.read_text(encoding="utf-8"))[group]
    for shape in shapes:
        points = np.array(shape["points"])
        shape["size"] = np.sqrt((points**2).sum(axis=1).mean())
        scale = np.ptp(points, axis=0) if shape["stretch"] else shape["size"]
        turned = [
            np.roll(p, k, axis=0) / scale
            for p in (points, points[::-1])
            for k in range(SAMPLES)
        ]
        shape["turned"] = np.array(turned).reshape(len(turned), -1).T
    return shapes


def recognise(outlines, group="marks", scale=1):
    """Name each outline by comparing it with samples of every mark or digit."""
    points = outlines[:, ::4]
    points = points - points.mean(axis=1, keepdims=True)
    size = np.sqrt((points**2).sum(axis=2).mean(axis=1)) / scale
    extent = np.ptp(points, axis=1) / scale
    x, y = outlines[..., 0], outlines[..., 1]
    area = (x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1)).sum(axis=1)

    names = np.full(len(outlines), LETTER, dtype=object)
    best = np.full(len(outlines), np.inf)
    for shape in load_shapes(group):
        if shape["stretch"]:
            fits = (extent[:, 0] > 2) & (extent < (19, 12)).all(axis=1)
            normal = points / np.maximum(np.ptp(points, axis=1), 1e-6)[:, None]
        else:
            fits = np.abs(np.log(np.maximum(size, 1e-6) / shape["size"])) < 0.35
            normal = points / np.maximum(size * scale, 1e-6)[:, None, None]
        chosen = np.where(fits)[0]
        flat = normal[chosen].reshape(len(chosen), -1)
        turned = shape["turned"]
        squares = (flat**2).sum(axis=1)[:, None] + (turned**2).sum(axis=0)
        error = np.sqrt(
            np.maximum(squares - 2 * flat @ turned, 0).min(axis=1) / SAMPLES
        )
        better = (error < shape["limit"]) & (error < best[chosen])
        names[chosen[better]] = shape["name"]
        best[chosen[better]] = error[better]
    names[(extent[:, 0] > 20) & (extent[:, 1] < 2)] = "sajda bar"
    names[np.abs(area) / 2 < SPECK_AREA] = "speck"
    return names


def recognise_page(page_number):
    """Return the line, name, position and marker of every outline on a page."""
    page_file = OUTPUT_DIR / f"{page_number:03}.svg"
    line_count = 7 if page_number <= 2 else 15
    lines = verify_lines.match_lines(
        verify_lines.read_outlines(page_file),
        {
            n: verify_lines.read_outlines(OUTPUT_DIR / f"{page_number:03}" / f"{n}.svg")
            for n in range(1, line_count + 1)
        },
    )
    if lines is None:
        raise SystemExit(f"page {page_number} is damaged, run verify_lines.py")
    outlines, markers = read_page(page_file)
    parents = find_parents(outlines)
    scale = OPENING_SCALE if page_number <= 2 else 1
    names = np.where(
        markers < 0,
        recognise(outlines, scale=scale),
        recognise(outlines, "digits", scale),
    )
    return {
        "lines": np.array(lines),
        "markers": markers,
        "parents": parents,
        "names": np.where(parents >= 0, "hole", names),
        "low": outlines.min(axis=1),
        "high": outlines.max(axis=1),
        "points": outlines[:, ::4],
    }


# --- the text ----------------------------------------------------------------------


def download_page(page_number):
    request = urllib.request.Request(
        TEXT_URL.format(page_number), headers={"User-Agent": "quran-svg"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)["verses"]
        except (OSError, ValueError, KeyError):
            if attempt == 4:
                raise
            time.sleep(attempt + 1)


def load_text():
    """Return the words of each ayah as [text, page, line], downloading them once."""
    if not TEXT_FILE.exists():
        print("Downloading the text")
        with ThreadPoolExecutor(5) as pool:
            pages = pool.map(download_page, range(1, PAGE_COUNT + 1))
        ayahs = {}
        for verse in (verse for page in pages for verse in page):
            ayahs[verse["verse_key"]] = [
                [part, word["v2_page"], word["line_v2"]]
                for word in verse["words"]
                if word["char_type_name"] != "end"
                for part in word["text_qpc_hafs"].split()
            ]
        ordered = sorted(ayahs, key=lambda key: tuple(map(int, key.split(":"))))
        TEXT_FILE.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps({key: ayahs[key] for key in ordered}, ensure_ascii=False)
        TEXT_FILE.write_text(content, encoding="utf-8")

    content = TEXT_FILE.read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    if checksum != TEXT_CHECKSUM:
        raise SystemExit(
            f"the text is not the one this check was written for ({checksum}). "
            f"Delete {TEXT_FILE} and try again. If it still differs, quran.com has "
            "changed the text and the difference needs to be reviewed."
        )
    return json.loads(content)


def words_by_page(ayahs):
    """Return {page: [(word, published line, ayah number if it is the last word)]}."""
    pages = defaultdict(list)
    for key, words in ayahs.items():
        for i, (word, page, line) in enumerate(words):
            # the published lines count the surah title on the first two pages
            line = line - 1 if page <= 2 else line
            ends = key.split(":")[1] if i == len(words) - 1 else None
            pages[page].append((word, line, ends))
    return pages


def basmala_words(surah_number):
    if surah_number in SHADDA_BASMALAS:
        return [BASMALA[0].replace("ب", "ب\u0651", 1)] + BASMALA[1:]
    return BASMALA


def heading_lines(surahs):
    """Return {(page, line): words of the basmala, or None for a surah title}."""
    headings = {(2, 1): BASMALA}
    for surah in surahs:
        page = surah["pageNumber"]
        if page > 2:
            line = int((surah["headerPosition"] - 6) // (538 / 15)) + 1
            headings[page, line] = None
            if surah["number"] != 9:
                headings[page, line + 1] = basmala_words(surah["number"])
    return headings


# --- comparing a page with its text ------------------------------------------------


def count_shapes(names):
    counts = Counter(names)
    counts["dots"] += counts.pop("dot", 0) + 2 * counts.pop("two dots", 0)
    for ignored in ("hole", "speck", "letter piece"):
        counts.pop(ignored, None)
    return +counts


def fit_lines(drawn, words):
    """Find which words are on each line from the shapes drawn on it.

    Returns [(first word, end word)] for the split with the fewest differences.
    """
    expected = expected_line(words)
    kinds = sorted(set().union(*expected, *drawn))
    totals = np.array([[c[k] for k in kinds] for c in expected]).cumsum(axis=0)
    totals = np.vstack([np.zeros(len(kinds), int), totals])

    costs = np.full(len(words) + 1, np.inf)
    costs[0] = 0
    history = []
    for counts in drawn:
        target = np.array([counts[k] for k in kinds])
        next_costs = np.full(len(words) + 1, np.inf)
        previous = np.zeros(len(words) + 1, int)
        for end in range(1, len(words) + 1):
            starts = np.arange(max(0, end - 30), end)
            differences = np.abs(totals[end] - totals[starts] - target).sum(axis=1)
            options = costs[starts] + differences
            best = options.argmin()
            next_costs[end], previous[end] = options[best], starts[best]
        costs = next_costs
        history.append(previous)

    spans = []
    end = len(words)
    for previous in reversed(history):
        spans.append((int(previous[end]), end))
        end = int(previous[end])
    return spans[::-1]


def blind_spots(drawn, words, spans):
    """Return moves of one shape to the next line that the counts would not notice."""
    expected = expected_line(words)
    kinds = sorted(set().union(*expected, *drawn))
    totals = np.array([[c[k] for k in kinds] for c in expected]).cumsum(axis=0)
    possible = {tuple(row) for row in totals}
    found = []
    for i, (_, end) in enumerate(spans[:-1]):
        for k, kind in enumerate(kinds):
            for change in (1, -1, 2, -2) if kind == "dots" else (1, -1):
                moved = totals[end - 1].copy()
                moved[k] += change
                if tuple(moved) in possible:
                    found.append((i, kind, change))
    return found


def expected_places(words):
    """Return [(kind, letter group, position across it)] for each mark, and the groups.

    Positions run from 0 at the right of a joined group of letters to 1 at its left.
    """
    places = []
    group = -1
    for word in words:
        word = word.replace("\u0623\u0653", "\u0623\u064e")
        letters = [c for c in word if c in LETTERS]
        spots, sizes, starts = [], Counter(), True
        for letter in letters:
            if letter == "ء":
                spots.append((group, None))
                starts = True
                continue
            group += starts
            spots.append((group, sizes[group]))
            sizes[group] += 1
            starts = letter in NEVER_JOINS_NEXT
        spots = [
            (
                max(g, 0),
                (1.08 if g >= 0 else -0.3) if n is None else (n + 0.5) / sizes[g],
            )
            for g, n in spots
        ]
        at = -1
        for character in word:
            if character in LETTERS:
                at += 1
            spot = spots[max(at, 0)] if at >= 0 else (group + 1, 0)
            for kind, count in DRAWN_AS.get(character, {}).items():
                if kind == "stroke":
                    kind = "kasra" if character in BELOW else "fatha"
                places += [(kind, *spot)] * count
    return places, group + 1


def drawn_strokes(page, line, grid, fatha_count):
    """Return (fathas, kasras) drawn on a line as arrays of outline indexes."""
    chosen = np.where((page["lines"] == line) & (page["names"] == "stroke"))[0]
    chosen = chosen[np.argsort(offset_from_line(page, chosen, grid))]
    return chosen[:fatha_count], chosen[fatha_count:]


def offset_from_line(page, chosen, grid):
    """Return how far outlines are below the middle of their line, in line heights."""
    offset, line_height = grid
    middle = (page["low"][chosen, 1] + page["high"][chosen, 1]) / 2
    return (middle - offset) / line_height - (page["lines"][chosen] - 1) - TEXT_CENTER


def group_edges(page, line, group_count):
    """Return the (right, left) edges of each joined group of letters, right to left."""
    chosen = (page["lines"] == line) & (page["names"] == LETTER)
    edges = sorted(zip(page["high"][chosen, 0], page["low"][chosen, 0]), reverse=True)
    return edges if len(edges) == group_count else None


def stroke_places(page, line, words):
    """Return {"fatha": x positions, "kasra": x positions} expected on a line."""
    places, group_count = expected_places(words)
    edges = group_edges(page, line, group_count)
    if edges is None:
        return None
    expected = {"fatha": [], "kasra": []}
    for kind, group, position in places:
        if kind in expected:
            right, left = edges[min(group, group_count - 1)]
            expected[kind].append(right - position * (right - left))
    return {kind: np.sort(xs) for kind, xs in expected.items()}


def page_grid(page_number):
    """Return (offset, line height, number of lines)."""
    if page_number <= 2:
        return 20, (235 - 40) / 7, 7
    return 6, (550 - 12) / 15, 15


def compare_counts(page_number, page, words, headings):
    """Compare every line of a page with the text.

    Returns the words on each line, {line: (first word, end word)}, {line: {kind: drawn
    - expected}}, and the moves between lines that would go unnoticed.
    """
    line_count = page_grid(page_number)[2]
    in_text = page["markers"] < 0
    drawn = {
        n: count_shapes(page["names"][in_text & (page["lines"] == n)])
        for n in range(1, line_count + 1)
    }
    text_lines = [n for n in drawn if (page_number, n) not in headings]
    counts = [drawn[n] for n in text_lines]
    spans = fit_lines(counts, words)
    line_words = {n: words[i:j] for n, (i, j) in zip(text_lines, spans)}
    for n in drawn:
        if headings.get((page_number, n)):
            line_words[n] = headings[page_number, n]

    differences = {}
    for n, on_line in line_words.items():
        expected = +sum(expected_line(on_line), Counter())
        kinds = set(expected) | set(drawn[n])
        difference = {k: int(drawn[n][k] - expected[k]) for k in sorted(kinds)}
        difference = {k: d for k, d in difference.items() if d}
        if difference:
            differences[n] = difference
    spots = [(text_lines[i], *spot) for i, *spot in blind_spots(counts, words, spans)]
    return line_words, dict(zip(text_lines, spans)), differences, spots


def reach(pages):
    """Return how far each kind of mark is ever drawn from the middle of its line."""
    ranges = {}
    for page_number, page in pages.items():
        chosen = np.where((page["markers"] < 0) & (page["names"] != "hole"))[0]
        grid = page_grid(page_number)[:2]
        heights = offset_from_line(page, chosen, grid)
        for kind in set(page["names"][chosen]) - {"speck", "letter piece"}:
            own = heights[page["names"][chosen] == kind]
            key = (page_number <= 2, "dots" if kind in ("dot", "two dots") else kind)
            low, high = ranges.get(key, (np.inf, -np.inf))
            ranges[key] = (min(low, own.min()), max(high, own.max()))
    return ranges


def possible_swaps(page_number, page, ranges):
    """Return pairs of identical marks that could have been on each other's lines.

    Counting can't tell these apart, as each line would still have the right number.
    """
    offset, line_height, line_count = page_grid(page_number)
    ignored = np.isin(page["names"], ["hole", "speck", "letter piece", LETTER])
    chosen = np.where((page["markers"] < 0) & ~ignored)[0]
    heights = offset_from_line(page, chosen, (offset, line_height))
    upper, lower = defaultdict(list), defaultdict(list)
    for i, height in zip(chosen, heights):
        name, line = page["names"][i], page["lines"][i]
        kind = "dots" if name in ("dot", "two dots") else name
        low, high = ranges[page_number <= 2, kind]
        if line < line_count and low - 0.03 <= height - 1:
            upper[line, kind].append(i)
        if line > 1 and height + 1 <= high + 0.03:
            lower[line - 1, kind].append(i)
    return [
        (int(i), int(j))
        for key in upper
        for i in upper[key]
        for j in lower.get(key, [])
    ]


def letter_distance(page, i, line):
    """Return the distance from an outline to the nearest letter on a line."""
    near = (
        (page["lines"] == line)
        & (page["names"] == LETTER)
        & (page["low"][:, 0] < page["high"][i, 0] + 12)
        & (page["high"][:, 0] > page["low"][i, 0] - 12)
    )
    letters = page["points"][near].reshape(-1, 2)
    if not len(letters):
        return np.inf
    return np.sqrt(
        ((page["points"][i][:, None] - letters[None]) ** 2).sum(axis=2)
    ).min()


def unsettled_swaps(page_number, page, line_words, pairs):
    """Return the pairs where it isn't clear which line each mark belongs to.

    There are three kinds of evidence:
    - when the marks are stacked, the higher one belongs to the higher line
    - swapping them moves the marks away from the letters that need them, or closer
    - each mark is clearly closer to a letter on its own line, or on the other line

    A pair is settled when some evidence supports it and none is against it. All three
    are reversed by swapping the marks, so a swap can't look settled unless the right
    arrangement is reported as unsettled.
    """
    grid = page_grid(page_number)[:2]
    expected, strokes = {}, {}
    for line, words in line_words.items():
        places = stroke_places(page, line, words)
        if places is None:
            continue
        drawn = drawn_strokes(page, line, grid, len(places["fatha"]))
        if [len(d) for d in drawn] == [len(places["fatha"]), len(places["kasra"])]:
            expected[line] = places["fatha"], places["kasra"]
            strokes[line] = drawn
    center = (page["low"] + page["high"]) / 2

    unsettled = []
    for i, j in pairs:
        across, down = center[j] - center[i]
        evidence = [0]
        if abs(across) < STACKED:
            evidence.append(np.sign(down))

        # as a swap, the lower mark would be a kasra of the upper line
        # and the higher mark a fatha of the lower line
        line = page["lines"][i]
        moved = 0
        for on_line, kind, leaves, joins in ((line, 1, i, j), (line + 1, 0, j, i)):
            if on_line in expected and leaves in strokes[on_line][kind]:
                now = strokes[on_line][kind]
                then = np.append(now[now != leaves], joins)
                moved += np.subtract(
                    *(
                        np.abs(
                            np.sort(center[marks, 0]) - expected[on_line][kind]
                        ).sum()
                        for marks in (then, now)
                    )
                )
        if abs(moved) > CLEARLY_WORSE:
            evidence.append(np.sign(moved))

        closeness = [
            letter_distance(page, k, own) / max(letter_distance(page, k, other), 0.01)
            for k, own, other in ((i, line, line + 1), (j, line + 1, line))
        ]
        if max(closeness) < CLOSER:
            evidence.append(1)
        elif min(closeness) > 1 / CLOSER:
            evidence.append(-1)

        if max(evidence) <= 0 or min(evidence) < 0:
            unsettled.append((i, j))
    return unsettled


def check_ayah_numbers(page, words, spans, split_lines):
    """Check that every ayah number is right and comes straight after its ayah.

    Returns [(line, problem)].
    """
    center = (page["low"][:, 0] + page["high"][:, 0]) / 2
    problems, drawn = [], []
    for marker in range(page["markers"].max() + 1):
        chosen = np.where((page["markers"] == marker) & (page["parents"] < 0))[0]
        lines = sorted(set(page["lines"][page["markers"] == marker].tolist()))
        if len(lines) > 1:
            problems.append((lines[0], f"an ayah number is split over lines {lines}"))
        digits = chosen[np.argsort(center[chosen])]
        x = center[chosen].mean()
        letters = (page["lines"] == lines[0]) & (page["names"] == LETTER)
        before = int((center[letters & (page["markers"] < 0)] > x).sum())
        drawn.append((lines[0], before, "".join(page["names"][digits])))
    drawn.sort()

    expected = []
    for line, (start, end) in spans.items():
        groups = 0
        for word, _, ends in words[start:end]:
            groups += len(joined_letters(word))
            if ends:
                expected.append((line, groups, ends))
    if len(drawn) != len(expected):
        return problems + [(1, f"{len(drawn)} ayah numbers, expected {len(expected)}")]
    for (line, before, number), (on_line, groups, ends) in zip(drawn, expected):
        if number != ends:
            problems.append((line, f"ayah number {ends} was read as {number}"))
        follows = line == on_line and before == groups
        starts_next_line = line == on_line + 1 and before == 0
        if line in split_lines:
            continue  # a group drawn in two pieces, so groups can't be counted
        if not follows and not starts_next_line:
            problems.append((line, f"ayah number {ends} is not right after its ayah"))
    return problems


# --- the whole check ---------------------------------------------------------------


class PageResult(NamedTuple):
    words: dict  # line: words on it
    differences: dict  # line: {kind: drawn - expected}
    blind_spots: list  # (line, kind, change)
    pairs: int  # identical marks that could have been swapped
    unsettled: list  # those that nothing rules out
    unsettled_lines: list  # the upper line of each of those
    numbers: list  # (line, problem with an ayah number)
    published: int  # lines that hold the same words as the published edition


def check_page(page_number, page, words, headings, ranges):
    line_words, spans, differences, spots = compare_counts(
        page_number, page, [word for word, _, _ in words], headings
    )
    # a shape that never reaches the next line can't have come from there
    spots = [
        spot
        for spot in spots
        if np.subtract(*ranges[page_number <= 2, spot[1]][::-1]) > 0.94
    ]
    pairs = possible_swaps(page_number, page, ranges)
    unsettled = unsettled_swaps(page_number, page, line_words, pairs)
    return PageResult(
        line_words,
        differences,
        spots,
        len(pairs),
        unsettled,
        [int(page["lines"][i]) for i, _ in unsettled],
        check_ayah_numbers(
            page, words, spans, [n for n, d in differences.items() if LETTER in d]
        ),
        sum(
            all(line == n for _, line, _ in words[start:end])
            for n, (start, end) in spans.items()
        ),
    )


def check_pages(pages, text, headings, ranges):
    numbers = sorted(pages)
    jobs = [(n, pages[n], text[n], headings, ranges) for n in numbers]
    with Pool() as pool:
        return dict(zip(numbers, pool.starmap(check_page, jobs, chunksize=4)))


def recognise_pages():
    numbers = range(1, PAGE_COUNT + 1)
    with Pool() as pool:
        return dict(zip(numbers, pool.map(recognise_page, numbers, chunksize=2)))


# --- testing the check itself ------------------------------------------------------


def count_missed_mistakes(page_number, page, words, headings, ranges):
    """Put marks on the wrong line and count how many mistakes go unnoticed.

    Returns (marks moved, moves missed, pairs swapped, swaps missed).
    """
    rng = np.random.default_rng(page_number)
    before = check_page(page_number, page, words, headings, ranges)

    def is_noticed(changes):
        lines = page["lines"].copy()
        for i, line in changes:
            lines[i] = line
        after = check_page(
            page_number, {**page, "lines": lines}, words, headings, ranges
        )
        return (
            after.differences != before.differences
            or after.numbers != before.numbers
            or not set(after.unsettled) <= set(before.unsettled)
        )

    line_count = page_grid(page_number)[2]
    titles = [n for (p, n), text in headings.items() if p == page_number and not text]
    ignored = np.isin(page["names"], ["hole", "speck", "letter piece"])
    marks = np.where(~ignored & ~np.isin(page["lines"], titles))[0]
    moves = []
    for i in rng.choice(marks, min(MOVES_PER_PAGE, len(marks)), replace=False):
        line = page["lines"][i]
        moves.append(
            [
                (
                    i,
                    (
                        line + 1
                        if line == 1 or line < line_count and rng.random() < 0.5
                        else line - 1
                    ),
                )
            ]
        )

    pairs = [
        pair
        for pair in possible_swaps(page_number, page, ranges)
        if pair not in before.unsettled
    ]
    rng.shuffle(pairs)
    swaps = [
        [(i, page["lines"][j]), (j, page["lines"][i])]
        for i, j in pairs[:MOVES_PER_PAGE]
    ]
    return (
        len(moves),
        sum(not is_noticed(move) for move in moves),
        len(swaps),
        sum(not is_noticed(swap) for swap in swaps),
    )


def self_test(pages, text, headings, ranges):
    jobs = [(n, pages[n], text[n], headings, ranges) for n in sorted(pages)]
    with Pool() as pool:
        results = np.array(pool.starmap(count_missed_mistakes, jobs, chunksize=2))
    return results.sum(axis=0).tolist()


# --- reporting ---------------------------------------------------------------------


def describe(difference):
    return ", ".join(
        f"{abs(count)} {'extra' if count > 0 else 'missing'} ({kind})"
        for kind, count in difference.items()
    )


def write_review_image(pages, results):
    """Draw every unsettled pair, and every line that differs, for checking by eye."""
    crops = []
    for n, result in sorted(results.items()):
        offset, line_height, _ = page_grid(n)
        center = (pages[n]["low"] + pages[n]["high"]) / 2
        for i, j in result.unsettled:
            x, y = (center[i] + center[j]) / 2
            crops.append((n, f"{n}:{pages[n]['lines'][i]}", x - 40, y - 28, 80, (i, j)))
        for line in result.differences:
            y = offset + (line - 0.5) * line_height - 28
            crops.append((n, f"{n}:{line}", 0, y, 345, ()))

    drawings, x, y = [], 0, 0
    outlines = {
        n: read_page(OUTPUT_DIR / f"{n:03}.svg")[0] for n in {c[0] for c in crops}
    }
    for n, label, left, top, width, marks in crops:
        if x + width > 345:
            x, y = 0, y + 68
        page = pages[n]
        inside = (page["low"] < (left + width, top + 56)).all(axis=1) & (
            page["high"] > (left, top)
        ).all(axis=1)
        shapes = []
        for i in np.where(inside & (page["parents"] < 0))[0]:
            # holes are drawn together with the shape around them
            parts = [i, *np.where(page["parents"] == i)[0]]
            d = "".join(
                "M"
                + " ".join(f"{a:.1f} {b:.1f}" for a, b in outlines[n][part][::2])
                + "z"
                for part in parts
            )
            color = REVIEW_COLORS[page["lines"][i] % len(REVIEW_COLORS)]
            shapes.append(f'<path fill="{color}" fill-rule="evenodd" d="{d}"/>')
        for i, color in zip(marks, ("red", "black")):
            (a, b), (w, h) = page["low"][i] - 1, page["high"][i] - page["low"][i] + 2
            shapes.append(
                f'<rect x="{a:.1f}" y="{b:.1f}" width="{w:.1f}" height="{h:.1f}" '
                f'fill="none" stroke="{color}" stroke-width=".5"/>'
            )
        drawings.append(
            f'<text x="{x + 2}" y="{y + 7}" font-size="6">{label}</text>'
            f'<svg x="{x}" y="{y + 9}" width="{width}" height="56" '
            f'viewBox="{left:.1f} {top:.1f} {width} 56">{"".join(shapes)}</svg>'
        )
        x += width + 8
    REVIEW_FILE.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 345 {y + 68}">'
        f'<rect width="345" height="{y + 68}" fill="#fff"/>{"".join(drawings)}</svg>',
        encoding="utf-8",
    )


def unexpected_results(results, exceptions):
    """Return a description of everything that isn't a known exception."""
    problems = []
    lines = {key: entry["difference"] for key, entry in exceptions["lines"].items()}
    unsettled = Counter()
    for n, result in results.items():
        for line, difference in result.differences.items():
            if lines.pop(f"{n}:{line}", None) != difference:
                problems.append(f"page {n} line {line}: {describe(difference)}")
        for line, problem in result.numbers:
            problems.append(f"page {n} line {line}: {problem}")
        for line, kind, _ in result.blind_spots:
            problems.append(f"page {n} line {line}: could hide a moved mark ({kind})")
        unsettled.update(f"{n}:{line}" for line in result.unsettled_lines)
    for key in lines:
        problems.append(f"{key}: listed as an exception but now matches the text")
    for key in sorted(set(unsettled) | set(exceptions["unsettled"])):
        now, known = unsettled[key], exceptions["unsettled"].get(key, 0)
        if now != known:
            problems.append(f"{key}: {now} unsettled pairs of marks, expected {known}")
    return problems


def write_report(pages, results, headings, surahs, exceptions, tested):
    moved, moves_missed, swapped, swaps_missed = tested
    names = Counter(name for page in pages.values() for name in page["names"])
    titles = sorted(key for key, words in headings.items() if words is None)
    title_names = [s for s in surahs if s["pageNumber"] > 2]
    line_count = sum(len(result.words) for result in results.values())
    matching = line_count - sum(len(r.differences) for r in results.values())
    ayahs = sum(page["markers"].max() + 1 for page in pages.values())
    pairs = sum(result.pairs for result in results.values())
    unsettled = [(n, line) for n, r in results.items() for line in r.unsettled_lines]
    published = sum(result.published for result in results.values())
    basmalas = sum(words is not None for words in headings.values())

    def places(name):
        found = Counter(
            (n, line)
            for n, page in pages.items()
            for line in page["lines"][page["names"] == name].tolist()
        )
        return ", ".join(
            f"{n}:{line}" + (f" ({count})" if count > 1 else "")
            for (n, line), count in sorted(found.items())
        )

    text = [
        "# Text check",
        "",
        "Made by `python verify_text.py --report`. Lines are written as page:line.",
        "",
        "## Confirmed",
        "",
        f"- {matching:,} of {line_count:,} lines have exactly the letters, dots and "
        "marks in the text.",
        f"- All {ayahs:,} ayah numbers were read digit by digit and are right. Each one "
        "comes straight after its ayah, except where noted below.",
        f"- {pairs - len(unsettled):,} of {pairs:,} pairs of fathas and kasras that "
        "could have been on each other's lines are settled by the letters around them.",
        f"- {published:,} of {line_count - basmalas:,} lines of text start and end where "
        "they do in the published edition. For the rest, the words on a line are worked "
        "out from what is drawn on it.",
        "",
        f"To test the check, {moved:,} shapes were moved to a neighbouring line and "
        f"{swapped:,} pairs of marks were swapped, leaving out the unsettled pairs "
        f"below. {moves_missed} of the moves and {swaps_missed} of the swaps went "
        "unnoticed.",
        "",
        "## Not confirmed by the program",
        "",
        "Everything in this section needs a person. `output/review.svg` shows the first "
        "two lists.",
        "",
        "### Lines that don't match the text exactly",
        "",
        "| Line | Drawn compared with the text | Reason |",
        "|---|---|---|",
    ]
    for key, entry in exceptions["lines"].items():
        text.append(f"| {key} | {describe(entry['difference'])} | {entry['reason']} |")
    text += [
        "",
        "Where a group of letters is drawn in two pieces, the places of the fathas, "
        "kasras and ayah numbers along that line can't be checked either.",
        "",
        f"### Fathas and kasras close together ({len(unsettled)} pairs)",
        "",
        "A kasra on the first line sits next to a fatha on the line below it. They are "
        "the same shape, so if they were swapped both lines would still have the right "
        "number of marks. The number of pairs is in brackets when there is more than one.",
        "",
        ", ".join(
            f"{n}:{line}" + (f" ({count})" if count > 1 else "")
            for (n, line), count in sorted(Counter(unsettled).items())
        ),
        "",
        f"### Surah titles ({len(titles)})",
        "",
        "The titles are decorative and aren't in the text, so their letters and marks "
        "were not checked. The lines around them have exactly what they should, so no "
        "mark has moved between a title and the text.",
        "",
        ", ".join(
            f"{n}:{line} {surah['nameEnglish']}"
            for (n, line), surah in zip(titles, title_names)
        ),
        "",
        "### Pieces that aren't part of the count",
        "",
        f"- {names['letter piece']} arms of a lam alef drawn as a separate piece: "
        + places("letter piece"),
        f"- {names['speck']} specks too small to see, left over from the original files: "
        + places("speck"),
        "",
        "## What this can't show",
        "",
        "- **Which letter is which.** Joined groups of letters are counted, not read. A "
        "wrong letter in the original drawing would not be noticed.",
        "- **Fatha or kasra.** Both are the same stroke, so they are counted together "
        "and told apart by height. The same goes for the two strokes of a tanween.",
        "- **Mistakes shared by both sources.** The drawings and the text both come from "
        "the King Fahd Complex. This checks that they agree, not that either is right.",
        "- **How it looks.** Shapes are compared before a browser draws them.",
        "",
        "A person who knows the mushaf should still review the pages before they are "
        "published.",
        "",
    ]
    REPORT_FILE.write_text("\n".join(text), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        action="store_true",
        help="also test the check with deliberate mistakes and write the report",
    )
    args = parser.parse_args()

    text = words_by_page(load_text())
    surahs = json.loads(SURAHS_FILE.read_text(encoding="utf-8"))
    headings = heading_lines(surahs)
    exceptions = json.loads(EXCEPTIONS_FILE.read_text(encoding="utf-8"))

    pages = recognise_pages()
    ranges = reach(pages)
    results = check_pages(pages, text, headings, ranges)
    if args.report:
        tested = self_test(pages, text, headings, ranges)
        write_report(pages, results, headings, surahs, exceptions, tested)
        write_review_image(pages, results)
        print(f"Wrote {REPORT_FILE.relative_to(ROOT_DIR)} and output/review.svg")

    problems = unexpected_results(results, exceptions)
    for problem in problems:
        print(problem)
    if problems:
        raise SystemExit(1)
    print(
        f"All {PAGE_COUNT} pages match the text, apart from the "
        f"{len(exceptions['lines'])} lines and {sum(exceptions['unsettled'].values())} "
        "pairs of marks listed in text_check/report.md"
    )


if __name__ == "__main__":
    main()
