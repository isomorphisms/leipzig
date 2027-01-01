"""Exercise all 20 song numbers with generated test pulses only."""

import csv
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as xml

from pages import jazz_pages
from test_jazz import note_lines, pulses
from test_score_notes import ANDROID, smf

SONGS = [f"jazz_corea_{n:02}" for n in range(1, 21)]
DRUM = bytes.fromhex("00 99 24 40 30 89 24 00 00 FF 2F 00")


def buttons(page):
    return [(b.get(ANDROID + "id"), b.get(ANDROID + "text"))
            for b in xml.fromstring(page).iter("Button")]


class Corea(unittest.TestCase):
    def test_catalogue(self):
        pages = jazz_pages()
        index = pages["jazz_corea"]
        self.assertIn("Children’s Songs", index)
        self.assertEqual([key for key, _ in buttons(index)],
                         ["@+id/back"] + ["@+id/" + name for name in SONGS])
        path = Path(__file__).resolve().parents[1] / "jazz" / "children.tsv"
        with path.open(encoding="utf-8") as source:
            rows = list(csv.DictReader(source, delimiter="\t"))
        self.assertEqual([int(r["song"]) for r in rows], list(range(1, 21)))
        self.assertEqual([int(r["ecm_track"]) for r in rows], [*range(1, 17), 16, 17, 18, 19])
        self.assertEqual([r["ecm_track_length"] for r in rows[15:17]], ["01:55"] * 2)
        for name, row in zip(SONGS, rows):
            page = pages[name]
            label = buttons(index)[int(row["song"])][1]
            self.assertIn(f"No. {row['song']} · Track {row['ecm_track']} · {row['ecm_track_length']}", label)
            self.assertNotIn("Notes", label)
            self.assertIn("@+id/back", [key for key, _ in buttons(page)])
            self.assertTrue(row["midi_listing"].endswith("/children-s-song-no-" + row["song"]))
            links = [v.get(ANDROID + "text") for v in xml.fromstring(page).iter("TextView")
                     if v.get(ANDROID + "autoLink") == "web"]
            self.assertIn(row["midi_listing"], links)
            self.assertEqual(note_lines(page), [], name)

    def test_all_songs_in_reverse_input_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for number in range(20, 0, -1):
                (path / f"Corea{number:02}.MID").write_bytes(pulses(number))
            pages = jazz_pages(path)
            labels = buttons(pages["jazz_corea"])
            for number, name in enumerate(SONGS, 1):
                expected = [f"{n}\u2003A4" for n in range(1, number + 1)]
                self.assertEqual(note_lines(pages[name]), expected, name)
                self.assertIn("Notes", labels[number][1])

    def test_subset_with_solo_and_multitrack_percussion(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            piano = bytes.fromhex("00 90 45 40 30 80 45 00 00 FF 2F 00")
            (path / "Children’s Song No. 1.midi").write_bytes(smf(DRUM, piano))
            (path / "solo309.mid").write_bytes(pulses(432))
            pages = jazz_pages(path)
            self.assertEqual(note_lines(pages[SONGS[0]]), ["1\u2003A4"])
            self.assertEqual(len(note_lines(pages["jazz_309"])), 432)
            labels = buttons(pages["jazz_corea"])
            self.assertEqual([key for key, text in labels if "Notes" in text], ["@+id/jazz_corea_01"])
            self.assertFalse(any(note_lines(pages[name]) for name in SONGS[1:]))

    def test_degree_labels_follow_grouping_and_keep_tracks_together(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            # Two attacks at tick zero, then a repeated upper key with running status.
            lower = bytes.fromhex("00 90 3D 40 60 80 3D 00 00 FF 2F 00")
            upper = bytes.fromhex("00 91 45 40 18 45 00 18 45 40 18 45 00 00 FF 2F 00")
            (path / "Chick Corea - Children's Song No. 17.mid").write_bytes(smf(upper, DRUM, lower))
            page = xml.fromstring(jazz_pages(path)[SONGS[16]])
            group, = [v for v in page.iter() if v.get(ANDROID + "id") == "@+id/bar"]
            keys, degrees = list(group)
            self.assertEqual(group.get("style"), "@style/Roll")
            self.assertEqual(degrees.get(ANDROID + "id"), "@+id/detail")
            self.assertEqual(keys.get(ANDROID + "text").replace("\u200b", ""), "1\u2003C♯4+A4 · A4")
            self.assertEqual(degrees.get(ANDROID + "text").replace("\u200b", ""), "1\u2003♯1+6 · 6")

    def test_bad_song_inputs(self):
        valid = pulses(1)
        for files in ({"corea1.mid": valid, "corea01.midi": pulses(2)},
                      {"corea1.mid": valid, "corea2.mid": valid},
                      {"corea00.mid": valid}, {"corea21.mid": valid}, {"corea16-17.mid": valid},
                      {"corea01.mid": valid[:-1]}, {"corea01.mid": smf(DRUM)}):
            with self.subTest(names=list(files)), tempfile.TemporaryDirectory() as folder:
                for filename, data in files.items():
                    (Path(folder) / filename).write_bytes(data)
                with self.assertRaises(ValueError):
                    jazz_pages(Path(folder))
