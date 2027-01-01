"""Read the actual generated XML before handing it to Android."""

import csv
import re
import unittest
from xml.etree import ElementTree as xml

from pages import CATALOGUE, HERE, degree, guide, prelude, library, read_bars, table
from score_notes import layout
from contour import figures, midi, RISE

ANDROID = "{http://schemas.android.com/apk/res/android}"


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entries = cls.entries = list(csv.DictReader(CATALOGUE.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
        page, strings = prelude(entries)
        cls.bars = read_bars(entries[0])
        cls.prelude = xml.fromstring(page)
        cls.library = xml.fromstring(library(entries))
        cls.strings = {element.get("name"): element for element in xml.fromstring(strings)}

    def test_catalogue(self):
        buttons = [element.get(ANDROID + "id") for element in self.library.iter("Button")]
        self.assertEqual(buttons, ["@+id/back"] + [f"@+id/score_{i:03}" for i in range(109)])

    def test_prelude_navigation(self):
        buttons = self.prelude.findall("LinearLayout/Button")
        self.assertEqual([item.get(ANDROID + "id") for item in buttons],
                         ["@+id/back", "@+id/library", "@+id/guide"])
        self.assertIn("Back", buttons[0].get(ANDROID + "text"))
        self.assertEqual(buttons[0].get("style"), "@style/Tap")

    def test_neutral_resources(self):
        for path in (HERE / "res").rglob("*.xml"):
            for rgb in re.findall(r"#[0-9a-fA-F]{6}", path.read_text(encoding="utf-8")):
                self.assertEqual(rgb, rgb[:3] + rgb[1:3] * 2, path)
        for entry in self.entries:
            score = xml.fromstring(layout(entry, ["1  C4+E4 · G4"]))
            labels = score.findall("ScrollView/LinearLayout/TextView")
            self.assertEqual(labels[4].get(ANDROID + "textColor"), "#333333")
        self.assertNotIn("marks", self.strings)
        self.assertNotRegex(guide().lower(), r"stripe|color")
        self.assertFalse(any(v.get(ANDROID + "background") for v in self.prelude.iter("View")))

    def test_each_bar_owns_its_detail(self):
        bars = [row for row in self.prelude.iter() if row.get(ANDROID + "id") == "@+id/bar"]
        self.assertEqual(len(bars), 35)
        for number, bar in enumerate(bars, 1):
            detail = [item for item in bar if item.get(ANDROID + "id") == "@+id/detail"]
            self.assertEqual(len(detail), 1)
            self.assertEqual(detail[0].get(ANDROID + "text"), f"@string/run_{number}")
            self.assertEqual(detail[0].get("style"), "@style/Line.Detail")
            image = bar.find("ImageView")
            self.assertEqual(image.get(ANDROID + "src"), f"@drawable/figure_{number:02}")
            self.assertEqual(image.get(ANDROID + "adjustViewBounds"), "true")
            run = self.bars[number-1][-1]
            desc = image.get(ANDROID + "contentDescription")
            self.assertIn(", ".join(run[:8] if number <= 32 else run), desc)
            self.assertEqual("Play twice" in desc, number <= 32)

    def test_all_expanded_notes_and_uniform_ink(self):
        written = 0
        for number, harmony, _, _, run in self.bars:
            printed = self.strings[f"run_{number}"]
            expected = [degree(key) for key in run]
            self.assertEqual([item.text for item in printed if item.get("fgcolor") == "#333333"], expected)
            octaves = "".join(item.text for item in printed if item.get("fgcolor") == "#666666")
            self.assertEqual(octaves.translate(str.maketrans("₂₃₄₅", "2345")), "".join(key[-1] for key in run))
            text = "".join(printed.itertext()).translate(str.maketrans("₂₃₄₅", "2345"))
            self.assertEqual(re.findall(r"[A-G][♯♭]?[2345]", text), run)
            written += len(run)
        self.assertEqual(written, 549)

    def test_shared_groups_and_accidentals(self):
        self.assertEqual(degree("F♯4"), "♯4")
        self.assertEqual(degree("B♭3"), "♭7")
        for i, j, change in [(8, 9, ("B3", "A3")), (16, 17, ("E3", "D3"))]:
            self.assertEqual(self.bars[i-1][1][1:], self.bars[j-1][1][1:])
            left, right = (self.bars[k-1][3] for k in (i, j))
            self.assertEqual(left[1:], right[1:])
            self.assertEqual((left[0], right[0]), change)
        self.assertEqual([int(r[0]) for r in table("bach-groups.tsv")], [1, 5, 12, 20, 24, 32])

    def test_contours(self):
        starts = [int(r[0]) for r in table("bach-groups.tsv")]
        rows = dict(figures(self.bars, starts))
        self.assertEqual(len(rows), 35)
        summary = {}
        for number, group, chord, keys, run in self.bars:
            width, height, glyphs = rows[number]
            labels = "".join(item[0] for item in glyphs)
            self.assertIn(f"Bar {number}", labels)
            for digits in group.split("→"):
                self.assertIn(digits, labels)
            for symbol in chord.split(" → "):
                self.assertIn(symbol, labels)
            self.assertEqual("×2" in labels, number <= 32)
            self.assertEqual("Together" in labels, number == 35)
            for _, scale, x, y, gray in glyphs:
                self.assertTrue(0 <= x <= width-5*scale and 0 <= y <= height-7*scale)
                self.assertIn(gray, (0x33, 0x66))
            printed = run[:8] if number <= 32 else run
            notes = [g for g in glyphs if g[1] == 5]
            self.assertEqual([g[0] for g in notes], [p[0] for p in printed])
            summary[number] = notes
            for i, (p, (_, _, x, y, _)) in enumerate(zip(printed, notes, strict=True)):
                self.assertIn((p[-1], 3, x+25, y+20, 0x66), glyphs)
                if len(p) == 3:
                    self.assertIn((p[1], 3, x+24, y-4, 0x33), glyphs)
                d = degree(p)
                for n, digit in enumerate(d):
                    self.assertIn((digit, 4, x+20-10*len(d)+20*n, y+48, 0x33), glyphs)
                if i % 8:
                    dx = x-notes[i-1][2]
                    self.assertGreaterEqual(dx, 48)
                    expected = 0 if number == 35 else (midi(printed[i-1])-midi(p))*RISE
                    self.assertEqual(y-notes[i-1][3], expected)
            if number <= 32:
                self.assertEqual(printed[2:5], printed[5:])
                self.assertEqual(printed*2, run)
                self.assertEqual([i for i in range(1,8) if notes[i][2]-notes[i-1][2]>50], [2,5])
        for first in (8, 16):
            a, b = summary[first], summary[first+1]
            self.assertEqual(a[1:], b[1:])
            self.assertLess(a[0][3], b[0][3])

    def test_opening_instruction(self):
        self.assertEqual("".join(map(degree, self.bars[0][-1])), "1351351313513513")
        self.assertIn("1 3 · 5 1 3 · 5 1 3", guide())
        self.assertNotIn("replay the top", guide().lower())
