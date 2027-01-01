"""Read the actual generated XML before handing it to Android."""

import csv
import re
import unittest
from xml.etree import ElementTree as xml

from pages import CATALOGUE, degree, group_mark, prelude, library, read_bars, table

ANDROID = "{http://schemas.android.com/apk/res/android}"


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entries = list(csv.DictReader(CATALOGUE.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
        page, strings = prelude(entries)
        cls.bars = read_bars(entries[0])
        cls.prelude = xml.fromstring(page)
        cls.library = xml.fromstring(library(entries, include_jazz=True))
        cls.harmony = xml.fromstring(library(entries))
        cls.strings = {element.get("name"): element for element in xml.fromstring(strings)}

    def test_catalogue(self):
        buttons = [element.get(ANDROID + "id") for element in self.library.iter("Button")]
        scores = [f"@+id/score_{i:03}" for i in range(109)]
        self.assertEqual(buttons, ["@+id/back", "@+id/jazz_corea", "@+id/jazz"] + scores)
        harmony = [element.get(ANDROID + "id") for element in self.harmony.iter("Button")]
        self.assertEqual(harmony, ["@+id/back"] + scores)

    def test_each_bar_owns_its_detail(self):
        bars = [row for row in self.prelude.iter() if row.get(ANDROID + "id") == "@+id/bar"]
        self.assertEqual(len(bars), 35)
        for number, bar in enumerate(bars, 1):
            detail = [item for item in bar if item.get(ANDROID + "id") == "@+id/detail"]
            self.assertEqual(len(detail), 1)
            self.assertEqual(detail[0].get(ANDROID + "text"), f"@string/run_{number}")
            self.assertEqual(detail[0].get("style"), "@style/Line.Detail")
            self.assertIn(f"@string/group_{number}", [item.get(ANDROID + "text") for item in bar.iter()])

    def test_all_expanded_notes_and_colors(self):
        written = 0
        for number, harmony, _, _, run in self.bars:
            printed = self.strings[f"run_{number}"]
            expected = [degree(key) for key in run]
            self.assertEqual([item.text for item in printed], expected)
            text = "".join(printed.itertext()).translate(str.maketrans("₂₃₄₅", "2345"))
            self.assertEqual(re.findall(r"[A-G][♯♭]?[2345]", text), run)
            group = self.strings[f"group_{number}"]
            self.assertEqual("".join(group.itertext()).replace(r"\n", ""), harmony)
            for item in list(printed) + list(group):
                digit = item.text[-1]
                color = "#000000" if digit in "15" else "#1854C6" if digit in "236" else "#BF4C00"
                self.assertEqual(item.get("fgcolor"), color)
            written += len(run)
        self.assertEqual(written, 549)

    def test_shared_groups_and_accidentals(self):
        self.assertEqual(group_mark("7135"), group_mark("6135"))
        self.assertEqual(group_mark("3461"), group_mark("2461"))
        self.assertNotEqual(group_mark("2♯461"), group_mark("2461"))
        self.assertEqual(len({group_mark(k) for k in ("135", "461", "572", "246")}), 4)
        for i, j, change in [(8, 9, ("B3", "A3")), (16, 17, ("E3", "D3"))]:
            left, right = (self.bars[k-1][3] for k in (i, j))
            self.assertEqual(left[1:], right[1:])
            self.assertEqual((left[0], right[0]), change)
        self.assertEqual([int(r[0]) for r in table("bach-groups.tsv")], [1, 5, 12, 20, 24, 32])
