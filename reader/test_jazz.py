"""Exercise the jazz catalogue with synthetic single-tone MIDI only."""

import csv
from pathlib import Path
import re
import tempfile
import unittest
from xml.etree import ElementTree as xml

from pages import jazz_pages
from test_score_notes import ANDROID, smf


def pulses(count):
    # One isolated A4 per quarter, half a quarter of silence between attacks.
    first = bytes.fromhex("00 90 45 40 30 80 45 00")
    repeat = bytes.fromhex("30 90 45 40 30 80 45 00")
    return smf(first + repeat * (count - 1) + bytes.fromhex("00 FF 2F 00"))


def note_lines(page):
    texts = (view.get(ANDROID + "text", "") for view in xml.fromstring(page).iter("TextView"))
    return [line for text in texts for line in text.split(r"\n") if re.match(r"^\d+\u2003[A-G]", line)]


class Jazz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "jazz" / "solos.tsv"
        with path.open(encoding="utf-8") as source:
            cls.rows = {row["solo_id"]: row
                        for row in csv.DictReader(source, delimiter="\t")}

    def test_catalogue(self):
        pages = jazz_pages()
        self.assertEqual(len(self.rows), 39)
        self.assertEqual(sum(int(row["notes"]) for row in self.rows.values()), 26162)
        for number, row in self.rows.items():
            self.assertEqual(row["performer"], "John Coltrane" if int(number) < 300 else "Miles Davis")
            self.assertEqual(row["source"], f"https://jazzomat.hfm-weimar.de/dbformat/synopsis/solo{number}.html")
        names = ["jazz_" + number for number in self.rows]
        self.assertEqual({k for k in pages if not k.startswith("jazz_corea")}, {"jazz", *names})
        buttons = [b.get(ANDROID + "id") for b in xml.fromstring(pages["jazz"]).iter("Button")]
        self.assertCountEqual(buttons, ["@+id/back"] + ["@+id/" + name for name in names])
        for number, row in self.rows.items():
            page = pages["jazz_" + number]
            views = list(xml.fromstring(page).iter("TextView"))
            labels = "\n".join(v.get(ANDROID + "text", "") for v in views)
            for field in ("performer", "title", "position"):
                self.assertIn(row[field].replace("'", "’"), labels, number)
            self.assertIn(row["source"], [v.get(ANDROID + "text") for v in views
                                          if v.get(ANDROID + "autoLink") == "web"])
            self.assertEqual(note_lines(page), [])

    def test_partial_and_full_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for i, (number, row) in enumerate(self.rows.items()):
                extension = "mid" if i % 2 else "midi"
                (path / f"solo{number}.{extension}").write_bytes(pulses(int(row["notes"])))
                if i == 0:
                    subset = jazz_pages(path)
                    self.assertEqual([key for key in subset if note_lines(subset[key])], ["jazz_" + number])
            pages = jazz_pages(path)
            for number, row in self.rows.items():
                expected = [f"{i + 1}\u2003A4" for i in range(int(row["notes"]))]
                self.assertEqual(note_lines(pages["jazz_" + number]), expected, number)

    def test_bad_input(self):
        number, row = next(iter(self.rows.items()))
        name = f"solo{number}.mid"
        count = int(row["notes"])
        valid = pulses(count)
        cases = [{}, {"solo999.mid": valid}, {"unknown.mid": valid}, {name: valid, name + "i": valid},
                 {name: pulses(count + 1)}, {name: valid[:-1]}]
        for files in cases:
            with self.subTest(names=list(files)), tempfile.TemporaryDirectory() as folder:
                for filename, data in files.items():
                    (Path(folder) / filename).write_bytes(data)
                with self.assertRaises(ValueError):
                    jazz_pages(Path(folder))
