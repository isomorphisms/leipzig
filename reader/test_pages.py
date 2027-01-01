"""Read the actual generated XML before handing it to Android."""

import csv
import re
import unittest
from xml.etree import ElementTree as xml

from pages import CATALOGUE, HERE, degree, guide, prelude, library, read_bars, table
from score_notes import layout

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
            self.assertIn(f"@string/group_{number}", [item.get(ANDROID + "text") for item in bar.iter()])

    def test_all_expanded_notes_and_uniform_ink(self):
        written = 0
        for number, harmony, _, _, run in self.bars:
            printed = self.strings[f"run_{number}"]
            expected = [degree(key) for key in run]
            self.assertEqual([item.text for item in printed], expected)
            text = "".join(printed.itertext()).translate(str.maketrans("₂₃₄₅", "2345"))
            self.assertEqual(re.findall(r"[A-G][♯♭]?[2345]", text), run)
            group = self.strings[f"group_{number}"]
            self.assertEqual("".join(group.itertext()).replace(r"\n", ""), harmony)
            self.assertEqual([item.text for item in group], re.findall(r"[♭♯]?[1-7]", harmony))
            for item in list(printed) + list(group):
                self.assertEqual(item.get("fgcolor"), "#333333")
            written += len(run)
        self.assertEqual(written, 549)

    def test_shared_groups_and_accidentals(self):
        self.assertEqual([item.text for item in self.strings["group_6"]], ["2", "♯4", "6", "1"])
        self.assertEqual([item.text for item in self.strings["group_2"]], ["2", "4", "6", "1"])
        for i, j, change in [(8, 9, ("B3", "A3")), (16, 17, ("E3", "D3"))]:
            self.assertEqual(self.bars[i-1][1][1:], self.bars[j-1][1][1:])
            left, right = (self.bars[k-1][3] for k in (i, j))
            self.assertEqual(left[1:], right[1:])
            self.assertEqual((left[0], right[0]), change)
        self.assertEqual([int(r[0]) for r in table("bach-groups.tsv")], [1, 5, 12, 20, 24, 32])
