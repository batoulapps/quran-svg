"""Check the line files made by line_split.py.

Compares them with the pages they came from, using a separate SVG parser, and with
line_checksums.json, which records the line every shape was on when the split was last
checked against the text of the Quran.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from xml.etree import ElementTree

from svgelements import Matrix, Path as SvgPath

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"
CHECKSUMS_FILE = ROOT_DIR / "line_checksums.json"

PAGE_COUNT = 604
PATH_TAG = "{http://www.w3.org/2000/svg}path"
# largest difference allowed between two copies of a point, on a 345 x 550 page
TOLERANCE = 1e-6


def read_outlines(filepath):
    """Return the points of every outline in a file, in page coordinates."""
    outlines = []

    def visit(node, matrix):
        if node.get("transform"):
            matrix = Matrix(node.get("transform")) * matrix
        if node.tag == PATH_TAG:
            for subpath in SvgPath(node.get("d")).as_subpaths():
                points = []
                for segment in subpath:
                    for name in ("control1", "control2", "end"):
                        point = getattr(segment, name, None)
                        if point is not None:
                            points.extend(matrix.point_in_matrix_space(point))
                outlines.append(points)
        for child in node:
            visit(child, matrix)

    visit(ElementTree.parse(str(filepath)).getroot(), Matrix())
    return outlines


def is_same(first, second):
    return all(abs(a - b) <= TOLERANCE for a, b in zip(first, second))


def match_lines(page, lines):
    """Return the line of each outline on a page, or None if any do not pair up."""
    unmatched = defaultdict(list)
    for number, outlines in lines.items():
        for outline in outlines:
            unmatched[len(outline)].append((number, outline))

    numbers = []
    for outline in page:
        candidates = unmatched[len(outline)]
        for i, (number, candidate) in enumerate(candidates):
            if is_same(outline, candidate):
                numbers.append(number)
                del candidates[i]
                break
        else:
            return None
    return None if any(unmatched.values()) else numbers


def check_page(page_number):
    """Return (problem or None, checksum) for a page."""
    page_file = OUTPUT_DIR / f"{page_number:03}.svg"
    line_count = 7 if page_number <= 2 else 15
    lines = {
        n: read_outlines(OUTPUT_DIR / f"{page_number:03}" / f"{n}.svg")
        for n in range(1, line_count + 1)
    }
    numbers = match_lines(read_outlines(page_file), lines)
    if numbers is None:
        return "line files do not contain exactly the shapes on the page", None

    paths = [path.get("d") for path in ElementTree.parse(str(page_file)).iter(PATH_TAG)]
    content = json.dumps([paths, numbers])
    return None, hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def verify(update=False):
    pages = range(1, PAGE_COUNT + 1)
    with Pool() as pool:
        results = dict(zip(pages, pool.map(check_page, pages, chunksize=4)))

    problems = {n: problem for n, (problem, _) in results.items() if problem}
    checksums = {f"{n:03}": checksum for n, (_, checksum) in results.items()}
    if problems:
        return problems
    if update:
        with CHECKSUMS_FILE.open("w", encoding="utf-8") as fp:
            json.dump(checksums, fp, indent=2)
            fp.write("\n")

    with CHECKSUMS_FILE.open(encoding="utf-8") as fp:
        expected = json.load(fp)
    return {
        n: "shapes are on different lines from the checked version"
        for n in pages
        if checksums[f"{n:03}"] != expected[f"{n:03}"]
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--update",
        action="store_true",
        help="record the current split as correct, only after checking it again",
    )
    problems = verify(parser.parse_args().update)
    for page_number, problem in problems.items():
        print(f"page {page_number:03}: {problem}")
    if problems:
        raise SystemExit(1)
    print(f"All {PAGE_COUNT} pages match")
