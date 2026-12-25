import argparse
import re
from decimal import Decimal
from itertools import groupby
from math import floor, hypot
from multiprocessing import Pool
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"

PAGE_COUNT = 604
ALL_PAGES = range(1, PAGE_COUNT + 1)
SVG_NAMESPACE = "http://www.w3.org/2000/svg"

# the first two pages have a shorter, decorated layout
OPENING_PAGES = (1, 2)
OPENING_LINES, OPENING_OFFSET = 7, 20
STANDARD_LINES, STANDARD_OFFSET = 15, 6

# how far down its line the middle of the text sits, as a fraction of line height
TEXT_CENTER = 0.609
# marks can sit this far from the middle of their own line, in line heights
MARK_REACH = 0.75
# shapes shorter than this, in line heights, could be marks rather than letters
MARK_HEIGHT = 0.25
# costs of moving between consecutive shapes, see follow_lines
LINE_CHANGE_COST = 0.2
SHORT_MOVE_COST = 1.2
LONG_MOVE_COST = 0.6
MARK_DISTANCE_WEIGHT = 0.5
# runs with fewer shapes than this are not a whole line, see find_strays
STRAY_RUN = 20
MIN_LINE_HEIGHT = 50

DEBUG_COLORS = ("#e6194b", "#0a7d2c", "#1f4fd8", "#e07b00", "#7b1fa2")

TOKEN = re.compile(r"([a-zA-Z])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([\s,]+)")
ARGUMENT_COUNTS = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "z": 0}


class Shape(NamedTuple):
    d: str  # path data, moved to an absolute start but otherwise untouched
    points: list  # points along the outline, in page coordinates
    transform: str
    fill: str
    is_marker: bool

    @property
    def top(self):
        return min(y for _, y in self.points)

    @property
    def bottom(self):
        return max(y for _, y in self.points)

    @property
    def middle(self):
        return (self.top + self.bottom) / 2

    @property
    def center_x(self):
        xs = [x for x, _ in self.points]
        return (min(xs) + max(xs)) / 2


class Grid(NamedTuple):
    width: float
    line_count: int
    line_height: float
    offset: float

    def center(self, line):
        return self.offset + (line - 1 + TEXT_CENTER) * self.line_height

    def distance(self, y, line):
        """Distance in line heights from y to the middle of the text on a line."""
        return abs(y - self.center(line)) / self.line_height

    def is_letter(self, shape):
        """Whether a shape is tall enough, and placed, to be sure of its line."""
        if shape.bottom - shape.top < MARK_HEIGHT * self.line_height:
            return False
        line = self.nearest_line(shape.middle)
        return shape.top <= self.center(line) <= shape.bottom

    def nearest_line(self, y):
        return min(range(1, self.line_count + 1), key=lambda n: self.distance(y, n))


def parse_commands(d):
    """Yield (command, arguments) from path data, keeping arguments as strings."""
    tokens = []
    position = 0
    while position < len(d):
        match = TOKEN.match(d, position)
        if match is None:
            raise ValueError(f"cannot read path data at {d[position:position + 20]!r}")
        if not match.group(3):
            tokens.append(match.group())
        position = match.end()

    index = 0
    command = None
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
            if command not in ARGUMENT_COUNTS:
                raise ValueError(f"unsupported path command {command!r}")
        elif command in (None, "z"):
            raise ValueError("path data has numbers without a command")
        count = ARGUMENT_COUNTS[command]
        arguments = tokens[index : index + count]
        if len(arguments) != count or any(a.isalpha() for a in arguments):
            raise ValueError(f"path command {command!r} is missing numbers")
        index += count
        yield command, arguments
        if command == "m":
            command = "l"


def curve_points(p0, p1, p2, p3, steps=8):
    for step in range(1, steps + 1):
        t = step / steps
        a, b, c, e = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t**2, t**3
        yield (
            a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0],
            a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1],
        )


def split_path(d):
    """Split path data into (path data, points) for each separate outline.

    Every command is relative, so only the start of an outline has to change for it to
    stand alone. Decimal keeps that start exact.
    """
    outlines = []
    x = y = start_x = start_y = Decimal(0)
    control = None
    for command, arguments in parse_commands(d):
        values = [Decimal(a) for a in arguments]
        here = (float(x), float(y))
        if command == "m":
            x, y = x + values[0], y + values[1]
            start_x, start_y = x, y
            outlines.append(([f"M{x} {y}"], [(float(x), float(y))]))
            control = None
            continue
        if not outlines:
            raise ValueError("path data does not start with a move")
        text, points = outlines[-1]
        if text[-1] == "z":
            raise ValueError("path data draws after closing without a move")
        text.append(command + " ".join(arguments))

        if command == "z":
            x, y = start_x, start_y
            control = None
        elif command in "lhv":
            dx = values[0] if command in "lh" else 0
            dy = values[-1] if command in "lv" else 0
            x, y = x + dx, y + dy
            for t in (0.25, 0.5, 0.75, 1):
                points.append(
                    (here[0] + float(dx) * t, here[1] + float(dy) * t),
                )
            control = None
        else:
            absolute = [
                float((x if i % 2 == 0 else y) + v) for i, v in enumerate(values)
            ]
            if command == "s":
                first = (
                    (2 * here[0] - control[0], 2 * here[1] - control[1])
                    if control
                    else here
                )
                second, end = tuple(absolute[:2]), tuple(absolute[2:])
            else:
                first, second = tuple(absolute[:2]), tuple(absolute[2:4])
                end = tuple(absolute[4:])
            points.extend(curve_points(here, first, second, end))
            control = second
            x, y = x + values[-2], y + values[-1]

    return [("".join(text), points) for text, points in outlines]


def parse_transform(transform):
    match = re.fullmatch(r"(matrix|translate)\(([^)]*)\)", transform.strip())
    if match is None:
        raise ValueError(f"unsupported transform {transform!r}")
    values = [float(v) for v in re.split(r"[\s,]+", match.group(2).strip())]
    if match.group(1) == "translate":
        return (1, 0, 0, 1, values[0], values[1] if len(values) > 1 else 0)
    return tuple(values)


def apply_transforms(points, transforms):
    for transform in reversed(transforms):
        a, b, c, d, e, f = parse_transform(transform)
        points = [(a * x + c * y + e, b * x + d * y + f) for x, y in points]
    return points


def read_shapes(root):
    """Return every separate outline on the page, in file order."""
    shapes = []

    def visit(node, transforms, is_marker):
        if node.get("transform"):
            transforms = transforms + [node.get("transform")]
        is_marker = is_marker or node.get("id") == "ayah_markers"
        if node.tag == f"{{{SVG_NAMESPACE}}}path":
            if node.get("fill-rule") != "evenodd":
                raise ValueError("expected every path to use the evenodd fill rule")
            for d, points in split_path(node.get("d")):
                shapes.append(
                    Shape(
                        d,
                        apply_transforms(points, transforms),
                        " ".join(transforms),
                        node.get("fill"),
                        is_marker,
                    )
                )
        for child in node:
            visit(child, transforms, is_marker)

    visit(root, [], False)
    return shapes


def follow_lines(shapes, grid):
    """Assign lines by following file order.

    Shapes are stored line by line, so a mark sitting between two lines belongs to the
    line being drawn at that point in the file. This finds the cheapest sequence of
    lines, given that:

    - letters should be close to the middle of their line, marks only within reach
    - moving to another line should come with a jump across the page, and staying on
      the same line should not
    """
    numbers = range(1, grid.line_count + 1)

    def position_cost(shape, is_letter, line):
        distance = grid.distance(shape.middle, line)
        if is_letter or distance > MARK_REACH:
            return distance**2
        return MARK_DISTANCE_WEIGHT * distance**2

    costs = None
    history = []
    for i, shape in enumerate(shapes):
        is_letter = grid.is_letter(shape)
        position = {n: position_cost(shape, is_letter, n) for n in numbers}
        if costs is None:
            costs = position
            continue
        jump = min(1, abs(shape.center_x - shapes[i - 1].center_x) / grid.width)
        best = min(costs, key=costs.get)
        change = costs[best] + LINE_CHANGE_COST + SHORT_MOVE_COST * (1 - jump)
        stay = {n: costs[n] + LONG_MOVE_COST * jump for n in numbers}
        history.append({n: n if stay[n] <= change else best for n in numbers})
        costs = {n: min(stay[n], change) + position[n] for n in numbers}

    line = min(costs, key=costs.get)
    lines = [line]
    for previous in reversed(history):
        line = previous[line]
        lines.append(line)
    return lines[::-1]


def find_strays(lines):
    """Return indexes of shapes stored apart from the rest of their line."""
    strays = []
    for _, group in groupby(range(len(lines)), key=lambda i: lines[i]):
        indexes = list(group)
        if len(indexes) < STRAY_RUN:
            strays.extend(indexes)
    return strays


def nearest_letter_line(shape, letters, grid):
    """Return the line of the closest letter within reach of a mark."""
    nearest = None
    for letter, line in letters:
        if grid.distance(shape.middle, line) > MARK_REACH:
            continue
        distance = min(
            hypot(px - qx, py - qy)
            for px, py in letter.points
            for qx, qy in shape.points
        )
        if nearest is None or distance < nearest[0]:
            nearest = (distance, line)
    return nearest[1]


def assign_lines(shapes, grid):
    lines = follow_lines(shapes, grid)
    letters = [(s, line) for s, line in zip(shapes, lines) if grid.is_letter(s)]
    for i in find_strays(lines):
        if not grid.is_letter(shapes[i]):
            lines[i] = nearest_letter_line(shapes[i], letters, grid)
    return lines


def page_grid(root, page_number):
    _, _, width, height = map(float, root.get("viewBox").split())
    if page_number in OPENING_PAGES:
        line_count, offset = OPENING_LINES, OPENING_OFFSET
    else:
        line_count, offset = STANDARD_LINES, STANDARD_OFFSET
    return Grid(width, line_count, (height - offset * 2) / line_count, offset)


def split_page(root, page_number):
    """Return {line number: shapes} for a page."""
    grid = page_grid(root, page_number)
    shapes = read_shapes(root)
    text = [shape for shape in shapes if not shape.is_marker]
    markers = [shape for shape in shapes if shape.is_marker]

    lines = {n: [] for n in range(1, grid.line_count + 1)}
    for shape, line in zip(text, assign_lines(text, grid)):
        lines[line].append(shape)
    for shape in markers:
        lines[grid.nearest_line(shape.middle)].append(shape)

    empty = [n for n, line_shapes in lines.items() if not line_shapes]
    if empty:
        raise ValueError(f"nothing found on lines {empty} of page {page_number}")
    if sum(map(len, lines.values())) != len(shapes):
        raise ValueError(f"lost shapes on page {page_number}")
    return lines


def render(shapes, view_box, color=None):
    # outlines sharing a transform stay in one path so that holes are still cut out
    paths = []
    for (transform, fill), group in groupby(
        shapes, key=lambda s: (s.transform, s.fill)
    ):
        d = "".join(shape.d for shape in group)
        paths.append(
            f'<path transform="{transform}" fill="{color or fill}" '
            f'fill-rule="evenodd" d="{d}"/>'
        )
    return (
        f'<svg xmlns="{SVG_NAMESPACE}" version="1.1" viewBox="{view_box}">'
        f"{''.join(paths)}</svg>"
    )


def process_page(page_number, debug=False):
    root = ElementTree.parse(str(OUTPUT_DIR / f"{page_number:03}.svg")).getroot()
    lines = split_page(root, page_number)

    page_dir = OUTPUT_DIR / f"{page_number:03}"
    page_dir.mkdir(exist_ok=True)
    width = root.get("viewBox").split()[2]

    for number, shapes in lines.items():
        top = floor(min(shape.top for shape in shapes))
        bottom = max(shape.bottom for shape in shapes)
        height = max(MIN_LINE_HEIGHT, floor(bottom - top) + 1)
        svg = render(shapes, f"0 {top} {width} {height}")
        (page_dir / f"{number}.svg").write_text(svg, encoding="utf-8")

    if debug:
        colored = [
            render(shapes, "", DEBUG_COLORS[n % len(DEBUG_COLORS)])
            for n, shapes in lines.items()
        ]
        paths = "".join(re.sub(r"</?svg[^>]*>", "", svg) for svg in colored)
        (page_dir / "debug.svg").write_text(
            f'<svg xmlns="{SVG_NAMESPACE}" viewBox="{root.get("viewBox")}">{paths}</svg>',
            encoding="utf-8",
        )


def split_pages(pages=ALL_PAGES, debug=False):
    with Pool() as pool:
        pool.starmap(process_page, [(n, debug) for n in pages])


def page_number_argument(value):
    number = int(value)
    if not 1 <= number <= PAGE_COUNT:
        raise argparse.ArgumentTypeError(f"must be from 1 to {PAGE_COUNT}")
    return number


def main():
    parser = argparse.ArgumentParser(description="Split pages into one SVG per line.")
    parser.add_argument(
        "pages", nargs="*", type=page_number_argument, help="defaults to every page"
    )
    parser.add_argument(
        "--debug", action="store_true", help="also save each page colored by line"
    )
    args = parser.parse_args()

    pages = args.pages or ALL_PAGES
    split_pages(pages, args.debug)
    print(f"Split {len(pages)} pages")


if __name__ == "__main__":
    main()
