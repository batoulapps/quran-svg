import json
from decimal import Decimal
from functools import partial
from multiprocessing import Pool
from optparse import Values
from pathlib import Path
from xml.dom import minidom, NotFoundErr, Node

from scour import scour
from svgelements import Path as SvgPath

ROOT_DIR = Path(__file__).resolve().parent
SVG_DIR = ROOT_DIR / "svg"
OUTPUT_DIR = ROOT_DIR / "output"
SURAHS_FILE = ROOT_DIR / "surah.json"

AYAH_NAMESPACE = "https://quranapp.com/svg"

# the first two pages have a shorter, decorated layout
OPENING_PAGES = (1, 2)
OPENING_WIDTH, OPENING_HEIGHT = 235, 235
STANDARD_WIDTH, STANDARD_HEIGHT = 345, 550


def is_path(node):
    return (
        node.nodeType == Node.ELEMENT_NODE
        and node.tagName == "path"
        and node.hasAttribute("d")
    )


def is_group(node):
    return node.nodeType == Node.ELEMENT_NODE and node.tagName == "g"


def remove_nodes(nodes):
    for node in nodes:
        parent = node.parentNode
        parent.removeChild(node)


def adjust_root_transform(node, page_number):
    horizontal_offset = "-115" if page_number % 2 == 0 else "-55"
    node.setAttribute(
        "transform", f"matrix(1.3333333,0,0,-1.3333333,{horizontal_offset},640)"
    )


def set_viewbox(node, width, height):
    node.setAttribute("width", f"{width}")
    node.setAttribute("height", f"{height}")
    node.setAttribute("viewBox", f"0 0 {width} {height}")


def count_paths(nodes):
    return sum(len(node.getElementsByTagName("path")) for node in nodes)


def check_layout(is_expected, page_number):
    # decorations are removed by position, so an unexpected layout could lose text
    if not is_expected:
        raise ValueError(f"unexpected layout on page {page_number}")


def optimize_opening_page(doc, page_number):
    set_viewbox(doc.firstChild, OPENING_WIDTH, OPENING_HEIGHT)

    root_group = [x for x in doc.firstChild.childNodes if x.tagName == "g"][0]
    root_group.setAttribute("transform", "matrix(1.3333333,0,0,-1.3333333,-136,482)")

    # border, ayah markers, content (text and surah title)
    root_children = root_group.childNodes
    check_layout(
        len(root_children) == 3 and count_paths(root_children[-1:]) == 2, page_number
    )

    content_group = root_children[-1]
    content_group.setAttribute("id", "content")
    ayah_marker_group = root_children[-2]
    ayah_marker_group.setAttribute("id", "ayah_markers")

    # remove decorations
    decorative_nodes = root_children[0:-2]
    remove_nodes(decorative_nodes)

    # remove nested surah title
    remove_nodes([content_group.firstChild.firstChild.lastChild])


def optimize_standard_page(doc, page_number, surahs):
    set_viewbox(doc.firstChild, STANDARD_WIDTH, STANDARD_HEIGHT)

    root_group = [x for x in doc.firstChild.childNodes if x.tagName == "g"][0]
    adjust_root_transform(root_group, page_number)

    # border, page header, ayah markers, any number of empty groups, content
    root_children = root_group.childNodes
    check_layout(
        len(root_children) >= 4
        and count_paths(root_children[3:-1]) == 0
        and len(root_children[-1].childNodes) == 1,
        page_number,
    )

    content_group = root_children[-1]
    content_group.setAttribute("id", "content")
    ayah_marker_group = root_children[2]
    ayah_marker_group.setAttribute("id", "ayah_markers")

    decorative_nodes = root_children[0:2] + root_children[3:-1]

    # figure out surah header position
    page_surahs = [x for x in surahs if x["pageNumber"] == page_number]
    if len(page_surahs) > 0:
        found = get_surah_header_positions(decorative_nodes)

        if len(found) != len(page_surahs):
            raise ValueError(
                f"found {len(found)} surah headers on page {page_number}, "
                f"expected {len(page_surahs)}"
            )

        found_sorted = sorted(found, key=lambda pair: pair[1])
        for i in range(len(page_surahs)):
            s = page_surahs[i]
            f = found_sorted[i]
            s["headerPosition"] = float(round(f[1], 2))

    # remove missed white background elements
    bad_paths = [
        x
        for x in root_group.getElementsByTagName("path")
        if "fill:#ffffff" in x.getAttribute("style")
    ]

    # remove decorations
    remove_nodes(decorative_nodes + bad_paths)

    return page_surahs


def get_surah_header_positions(nodes):
    found = []
    for node in nodes:
        if is_group(node):
            found.extend(get_surah_header_positions(node.childNodes))
        if is_path(node):
            path_definition = node.getAttribute("d")
            xmin, ymin, xmax, ymax = SvgPath(path_definition).bbox()
            width, height = xmax - xmin, ymax - ymin
            if round(width) in range(245, 250) and round(height) in range(25, 30):
                x, y = get_offset(node.parentNode)
                found.append((x, y))

    return found


def set_ayah_numbers(doc):
    ayah_marker_group = doc.getElementById("ayah_markers")
    ayah_markers = ayah_marker_group.childNodes

    for node in ayah_markers:
        # print ayah offset
        x, y = get_offset(node)

        node.setAttribute("ayah:x", str(round(x, 2)))
        node.setAttribute("ayah:y", str(round(y, 2)))


def get_offset(node, x=0, y=0):
    if node.firstChild is not None and is_path(node.firstChild):
        path_definition = node.firstChild.getAttribute("d")
        xmin, ymin, xmax, ymax = SvgPath(path_definition).bbox()
        # use path's bounding box to get the center of the ayah marker
        x += Decimal(xmin + ((xmax - xmin) / 2))
        y += Decimal(ymin + ((ymax - ymin) / 2))

    try:
        transform = scour.svg_transform_parser.parse(node.getAttribute("transform"))
        while len(transform) > 0:
            tr, vals = transform.pop()
            if tr == "translate":
                x += vals[0]
                y += vals[1]
            if tr == "matrix":
                x, y = (
                    vals[0] * x + vals[2] * y + vals[4],
                    vals[1] * x + vals[3] * y + vals[5],
                )
    except NotFoundErr:
        pass
    except AttributeError:
        pass

    if node.parentNode is not None:
        return get_offset(node.parentNode, x, y)

    return x, y


def scour_xml(doc):
    in_string = doc.toxml()
    doc.unlink()

    options = scour.sanitizeOptions(
        Values(
            {
                "remove_descriptive_elements": True,
                "enable_viewboxing": True,
                "strip_ids": True,
                "protect_ids_list": "ayah_markers,content",
            }
        )
    )

    # scour the string
    out_string = scour.scourString(in_string, options)

    # prepare the output xml.dom.minidom object
    doc = minidom.parseString(out_string.encode("utf-8"))

    # since minidom does not seem to parse DTDs properly
    # manually declare all attributes with name "id" to be of type ID
    # (otherwise things like doc.getElementById() won't work)
    all_nodes = doc.getElementsByTagName("*")
    for node in all_nodes:
        try:
            node.setIdAttribute("id")
        except NotFoundErr:
            pass

    return doc


def process_file(filepath, surahs):
    print(f"Opening {filepath.name}")

    page_number = int(filepath.stem)

    doc = minidom.parse(str(filepath))

    if page_number in OPENING_PAGES:
        optimize_opening_page(doc, page_number)
        out = None
    else:
        out = optimize_standard_page(doc, page_number, surahs)

    # remove all clip-path attributes
    all_nodes = doc.getElementsByTagName("*")
    for node in all_nodes:
        try:
            node.removeAttribute("clip-path")
        except NotFoundErr:
            pass

    doc = scour_xml(doc)
    doc.firstChild.setAttribute("xmlns:ayah", AYAH_NAMESPACE)

    set_ayah_numbers(doc)

    out_string = doc.toxml()
    doc.unlink()

    (OUTPUT_DIR / filepath.name).write_text(out_string, encoding="utf-8")
    print(f"Processed {filepath.name}")

    return out


def optimize_svgs():
    with SURAHS_FILE.open(encoding="utf-8") as fp:
        surahs = json.load(fp)

    files = sorted(SVG_DIR.glob("*.svg"))

    with Pool() as p:
        updated_surahs = p.map(partial(process_file, surahs=surahs), files)

    for page_surahs in [x for x in updated_surahs if x is not None]:
        for surah in page_surahs:
            surahs[surah["number"] - 1] = surah

    with (OUTPUT_DIR / "surah.json").open("w", encoding="utf-8") as fp:
        json.dump(surahs, fp, ensure_ascii=False, indent=4, sort_keys=True)


if __name__ == "__main__":
    optimize_svgs()
