# Quran SVG
SVG files for the pages of the Quran


### Origin

The files were batch converted with [Inkscape](https://inkscape.org) from the Adobe Illustrator files available from the official [Quran Printing Complex](http://dm.qurancomplex.gov.sa) to SVG.


### Usage

The scripts need Python 3.

```sh
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python optimize.py      # clean up the pages in svg/ and save them to output/
python positions.py     # save the position of each ayah marker as JSON
python line_split.py    # split every page into lines, e.g. output/003/1.svg
python verify_lines.py  # check that every shape is still on the right line
```

To split a single page use `python line_split.py 3`. Adding `--debug` also saves `output/003/debug.svg`, which shows each line in a different color.


### How it works

#### Trimming the pages

The original pages have a green border, a shape behind each ayah number, and the juz and surah names along the top. `optimize.py` removes these, crops the page to the text and makes the file smaller. Numbers in the drawing are rounded to do this, which moves shapes by at most 0.05 on a page 550 units tall, far too little to see.

It knows what to remove from where it sits in the file. If a page isn't laid out as expected it stops with an error, so it can't remove text by mistake. It also saves the position of each surah title and ayah number.

#### Finding the ayahs

`positions.py` sorts the ayah numbers on each page from top to bottom and right to left, which is the order they are read in. It then counts through the surahs to work out which ayah each one belongs to. If the total isn't the expected 6,236 it stops, because one missing number would make every ayah after it wrong.

#### Splitting the lines

A page is a collection of separate shapes: joined letters, dots and marks. The hard part is the marks between two lines, which could belong to either. The closest line is often the wrong one.

The original files give a better clue, because the shapes are stored almost entirely one line at a time. `line_split.py` goes through them in that order, and a mark between two lines goes with the line being drawn at that point. A few shapes are stored out of order. Those go with the nearest letter.

The shapes themselves are copied, never redrawn.


### Checking the lines

A mark on the wrong line changes the text, so run both checks after any change to `line_split.py`.

```sh
python verify_lines.py

pip install -r requirements-text.txt
python verify_text.py            # about a minute
python verify_text.py --report   # also tests the check and rewrites the report
```

#### Is anything missing or changed?

`verify_lines.py` compares the line files with the page they came from. Every shape has to be there exactly once, in the same place and with the same outline. It also compares the line each shape is on with `line_checksums.json`, a record of the last split that was checked.

If a page is reported, run `verify_text.py`, then look at the debug image of the page and compare it with a printed mushaf. Once you are sure it is right, `verify_lines.py --update` saves the new split as the checked one. It doesn't check that the lines are right, so a mistake would be saved too.

#### Is everything on the right line?

`verify_text.py` compares each line with the King Fahd Complex text, which it downloads from quran.com the first time. It recognises the marks by their shape, then counts everything on the line. If the text of a line has 12 dots, 3 shaddas and 20 groups of joined letters, the drawing has to have the same. A mark on the wrong line makes one line short and gives the other one too many.

Counting would miss two identical marks that had swapped lines. Only a kasra and the fatha on the line below it are close enough for that, and they are the same shape. For those it also checks which letters they sit next to.

The ayah numbers are read digit by digit and have to come after the right ayah.

#### Why trust it?

It doesn't use the code that splits the lines, so a mistake there isn't repeated in the check.

It is also tested with mistakes made on purpose. `--report` puts about 24,000 shapes on the wrong line and swaps about 19,000 pairs of marks, then counts how many it fails to notice. The last run missed none.

When it isn't sure, it says so. [The report](text_check/report.md) lists every place it couldn't confirm, and any new one makes the check fail.

#### What it can't tell you

Letters are counted, not read, so it wouldn't notice a wrong letter in the original drawings. Surah titles aren't in the text, so they aren't checked. The drawings and the text also both come from the King Fahd Complex, so a mistake in both would go unnoticed.

Someone who knows the mushaf should still review the pages, starting with the places in the report. `output/review.svg` shows most of them.
