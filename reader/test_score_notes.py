"""Run from reader/ with python3 -m unittest test_score_notes."""

import csv
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from score_notes import CATALOGUE, checked_events, generate, pitch_name, quarters, read_smf

ANDROID = "{http://schemas.android.com/apk/res/android}"


def smf(*tracks):
    header = struct.pack(">4sIHHH", b"MThd", 6, int(len(tracks) > 1), len(tracks), 96)
    return header + b"".join(struct.pack(">4sI", b"MTrk", len(t)) + t for t in tracks)


class ScoreNotes(unittest.TestCase):
    def test_tracks_and_clock(self):
        # Running status, velocity-zero release, note-off, multi-byte delta,
        # a doubled note, and a quarter without an attack.
        data = smf(
            bytes.fromhex("00 90 40 40 30 43 40 30 43 00 81 40 3D 40 00 FF 2F 00"),
            bytes.fromhex("00 91 3C 30 60 4A 40 00 4A 40 01 81 3C 00 00 FF 2F 00"),
        )
        tracks, ppqn, attacks = read_smf(data)
        self.assertEqual((tracks, ppqn), (2, 96))
        self.assertEqual(attacks, [(0, 60), (0, 64), (48, 67), (96, 74), (96, 74), (288, 61)])
        self.assertEqual(list(quarters(ppqn, attacks)), ["1  C4+E4 · G4", "2  D5+D5", "4  C♯4"])

    def test_register_and_display_grammar(self):
        self.assertEqual([pitch_name(n) for n in (0, 59, 60, 72, 127)],
                         ["C-1", "B3", "C4", "C5", "G9"])
        attacks = [(0, 60), (0, 64), (1, 67), (2, 74), (2, 74)]
        self.assertEqual(list(quarters(96, attacks)), ["1  C4+E4 · G4 · D5+D5"])

    def test_malformed_smf(self):
        for track in ("00 90 3C 40", "00 90 3C", "00 3C 40", "80 80 80 80 00 90 3C 40",
                      "00 90 3C 40 00 FF 2F 00 00", "00 90 3C 40 00 FF 01 00 00 3C 40"):
            with self.subTest(track=track), self.assertRaises(ValueError):
                read_smf(smf(bytes.fromhex(track)))

    def test_digest_and_counts(self):
        with CATALOGUE.open(encoding="utf-8") as source:
            row = next(csv.DictReader(source, delimiter="\t"))
        data = (CATALOGUE.parent / row["path"]).read_bytes()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            checked_events(row, data[:-1] + bytes([data[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            checked_events(dict(row, note_ons=0), data)
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / "moved.tsv"
            bad.write_bytes(CATALOGUE.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                generate(Path(directory), bad)
            self.assertFalse((bad.parent / "layout").exists())

    def test_edge_audit_rejects_shifted_timing_and_streams(self):
        with CATALOGUE.open(encoding="utf-8") as source:
            row = next(csv.DictReader(source, delimiter="\t"))
        data = (CATALOGUE.parent / row["path"]).read_bytes()
        events = checked_events(row, data)
        first = events.notes[0]
        # All four mutations preserve onset count, pitch range and attack order.
        for field in ("start", "end", "track", "channel"):
            changed = first._replace(**{field: getattr(first, field) + 1})
            wrong = events._replace(notes=[changed, *events.notes[1:]])
            with self.subTest(field=field), patch("score_notes.read_events", return_value=wrong):
                with self.assertRaisesRegex(ValueError, "readers disagree"):
                    checked_events(row, data)

    def test_all_pages(self):
        """Decode the labels back into pitches and compare every onset group."""
        names = "C C♯ D D♯ E F F♯ G G♯ A A♯ B".split()
        pitches = {names[n % 12] + str(n // 12 - 1): n for n in range(128)}
        with CATALOGUE.open(encoding="utf-8") as source:
            rows = list(csv.DictReader(source, delimiter="\t"))
        total = groups = 0
        with tempfile.TemporaryDirectory() as directory:
            res = Path(directory)
            self.assertEqual(generate(res, CATALOGUE), (109, 106215))
            files = sorted((res / "layout").glob("score_*.xml"))
            self.assertEqual(len(files), len(rows))
            for index, (row, path) in enumerate(zip(rows, files)):
                self.assertEqual(path.name, f"score_{index:03d}.xml")
                root = ElementTree.parse(path).getroot()
                self.assertEqual(root.find("include").get("layout"), "@layout/score_bar")
                views = root.findall("ScrollView/LinearLayout/TextView")
                self.assertLessEqual(len(views), 60)
                self.assertEqual({v.get(ANDROID + "textColor") for v in views}, {"#333333", "#666666"})
                labels = [v.get(ANDROID + "text") for v in views]
                self.assertIn("BWV " + row["bwv"], labels[0])
                self.assertEqual(labels[1], row["title"].replace("'", "’"))
                self.assertIn(row["edition"], labels[-1])
                self.assertIn(row["credit"], labels[-1])
                observed = []
                for block in labels[4:-1]:
                    for line in block.replace("\u200b", "").split(r"\n"):
                        number, notes = line.split("\u2003")
                        for group in notes.split(" · "):
                            observed.append((int(number), [pitches[p] for p in group.split("+")]))
                _, ppqn, attacks = read_smf((CATALOGUE.parent / row["path"]).read_bytes())
                by_tick = {}
                for tick, note in attacks:
                    by_tick.setdefault(tick, []).append(note)
                expected = [(t // ppqn + 1, sorted(by_tick[t])) for t in sorted(by_tick)]
                self.assertEqual(observed, expected, path.name)
                total += sum(len(group) for _, group in observed)
                groups += len(observed)
        self.assertEqual((groups, total), (59733, 106215))


if __name__ == "__main__":
    unittest.main()
