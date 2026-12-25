import json
from math import ceil
from pathlib import Path
from xml.etree import ElementTree

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"
SURAHS_FILE = ROOT_DIR / "surah.json"

PAGE_COUNT = 604
AYAH_NAMESPACE = "https://quranapp.com/svg"

# the first two pages have a shorter, decorated layout
OPENING_PAGES = (1, 2)
OPENING_LINES, OPENING_OFFSET = 7, 20
STANDARD_LINES, STANDARD_OFFSET = 15, 6


def find_page_files(output_dir):
    files = {n: output_dir / f"{n:03}.svg" for n in range(1, PAGE_COUNT + 1)}
    missing = [file.name for file in files.values() if not file.is_file()]
    if missing:
        raise FileNotFoundError(
            f"{len(missing)} of {PAGE_COUNT} pages missing from {output_dir}, "
            f"starting with {missing[0]}. Run optimize.py first."
        )
    return files


def read_markers(filepath, page_number):
    """Return the (x, y) position of each ayah marker on a page, in reading order."""
    root = ElementTree.parse(str(filepath)).getroot()
    page_height = float(root.get("viewBox").split()[3])

    if page_number in OPENING_PAGES:
        lines, offset = OPENING_LINES, OPENING_OFFSET
    else:
        lines, offset = STANDARD_LINES, STANDARD_OFFSET
    line_height = (page_height - (offset * 2)) / lines

    group = root.find(".//*[@id='ayah_markers']")
    if group is None:
        raise ValueError(f"no ayah_markers group in {filepath}")

    markers = [
        (
            float(node.get(f"{{{AYAH_NAMESPACE}}}x")),
            float(node.get(f"{{{AYAH_NAMESPACE}}}y")),
        )
        for node in group
    ]

    # top to bottom, then right to left
    return sorted(markers, key=lambda m: (ceil((m[1] - offset) / line_height), -m[0]))


def number_ayahs(page_markers, surahs):
    """Match markers to ayahs, returning the per-page and whole-Quran positions."""
    ayahs = [
        (surah["number"], ayah_number)
        for surah in surahs
        for ayah_number in range(1, surah["ayahCount"] + 1)
    ]
    marker_count = sum(len(markers) for markers in page_markers.values())
    if marker_count != len(ayahs):
        raise ValueError(f"found {marker_count} ayah markers, expected {len(ayahs)}")

    pages = {}
    all_markers = []
    for page_number, markers in sorted(page_markers.items()):
        pages[page_number] = []
        for x, y in markers:
            surah_number, ayah_number = ayahs[len(all_markers)]
            pages[page_number].append(
                {
                    "surahNumber": surah_number,
                    "ayahNumber": ayah_number,
                    "x": x,
                    "y": y,
                }
            )
            all_markers.append(
                {"page": page_number, "ayah": len(all_markers) + 1, "x": x, "y": y}
            )

    return pages, all_markers


def generate_positions():
    with SURAHS_FILE.open(encoding="utf-8") as fp:
        surahs = json.load(fp)

    page_markers = {
        page_number: read_markers(filepath, page_number)
        for page_number, filepath in find_page_files(OUTPUT_DIR).items()
    }
    pages, all_markers = number_ayahs(page_markers, surahs)

    for page_number, items in pages.items():
        with (OUTPUT_DIR / f"{page_number:03}.json").open("w", encoding="utf-8") as fp:
            json.dump(items, fp, indent=4, sort_keys=True)

    with (OUTPUT_DIR / "markers.json").open("w", encoding="utf-8") as fp:
        json.dump(all_markers, fp, indent=4)


if __name__ == "__main__":
    generate_positions()
