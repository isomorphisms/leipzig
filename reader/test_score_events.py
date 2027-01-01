"""Duration and signature regression tests for the host MIDI reader."""

import csv
import hashlib
import struct
import unittest

from score_events import Note, read_events
from score_notes import CATALOGUE, CATALOGUE_SHA256, checked_events


def smf(*track_hex):
    header = struct.pack(">4sIHHH", b"MThd", 6, int(len(track_hex) > 1), len(track_hex), 96)
    chunks = [bytes.fromhex(text) for text in track_hex]
    return header + b"".join(struct.pack(">4sI", b"MTrk", len(chunk)) + chunk for chunk in chunks)


class ScoreEvents(unittest.TestCase):
    def test_register(self):
        pitches = (0, 59, 60, 72, 127)
        self.assertEqual([Note(0, 1, p, 0, 0).octave for p in pitches], [-1, 3, 4, 5, 9])

    def test_tracks_channels_and_running_status(self):
        # Equal pitches in three separate streams. The longest track ends in silence.
        result = read_events(smf(
            "00 90 3C 40 00 91 3C 40 10 81 3C 40 10 90 3C 00 81 00 FF 2F 00",
            "00 90 3C 40 08 3C 00 00 3C 40 10 3C 00 00 FF 2F 00",
        ))
        self.assertEqual((result.ppqn, result.tracks, result.end_tick), (96, 2, 160))
        self.assertEqual(result.notes, [
            Note(0, 32, 60, 0, 0), Note(0, 16, 60, 0, 1),
            Note(0, 8, 60, 1, 0), Note(8, 24, 60, 1, 0),
        ])
        self.assertEqual([n.voice for n in result.notes], [(0, 0), (0, 1), (1, 0), (1, 0)])
        self.assertEqual((result.meters, result.keys), ([], []))

    def test_overlap_and_unrelated_events(self):
        result = read_events(smf(
            "00 C1 02 00 D1 40 00 F0 02 01 F7 00 F7 01 00 "
            "00 91 3C 40 08 3C 40 04 B1 40 7F 04 81 3C 40 08 3C 40 "
            "08 B1 40 00 00 FF 2F 00"
        ))
        self.assertEqual(result.notes, [Note(0, 16, 60, 0, 1), Note(8, 24, 60, 0, 1)])
        self.assertEqual(result.end_tick, 32)

    def test_signature_order_doubling_and_restatement(self):
        result = read_events(smf(
            "00 FF 58 04 06 03 18 08 00 FF 59 02 FD 01 "
            "60 FF 59 02 04 00 00 FF 58 04 02 01 18 08 00 FF 2F 00",
            "00 FF 58 04 06 03 18 08 00 FF 59 02 FD 01 "
            "00 90 3C 40 30 3C 00 00 FF 59 02 FD 01 00 FF 2F 00",
        ))
        self.assertEqual(result.keys, [(0, -3, True), (48, -3, True), (96, 4, False)])
        self.assertEqual(result.meters, [(0, 6, 8), (96, 2, 2)])
        self.assertIs(result.keys[0][2], True)
        self.assertIs(result.keys[-1][2], False)
        self.assertEqual(result.end_tick, 96)

    def test_bad_intervals(self):
        for notes in (
            "00 90 3C 40",                     # no release
            "10 80 3C 40",                     # no attack
            "00 90 3C 40 00 3C 00",           # zero duration
            "00 90 3C 40 10 81 3C 00",        # wrong channel
        ):
            with self.subTest(notes=notes), self.assertRaises(ValueError):
                read_events(smf(notes + " 00 FF 2F 00"))

    def test_bad_signatures(self):
        for meta in (
            "00 FF 58 03 04 02 18",
            "00 FF 58 04 00 02 18 08",
            "00 FF 59 01 00",
            "00 FF 59 02 00 02",
            "00 FF 59 02 F8 01",
            "00 FF 59 02 08 00",
            "00 FF 59 02 00 01 00 FF 59 02 03 01",
            "00 FF 58 04 03 02 18 08 00 FF 58 04 04 02 18 08",
        ):
            with self.subTest(meta=meta), self.assertRaisesRegex(ValueError, "signature"):
                read_events(smf(meta + " 00 90 3C 40 10 3C 00 00 FF 2F 00"))

    def test_bad_track_structure(self):
        good = "00 90 3C 40 10 3C 00"
        for track in (good, good + " 00 FF 2F 00 00", good + " 80 80 80 80 00 FF 2F 00",
                      "00 90 3C", "00 90 3C FF", "00 90 3C 40 10 FF 01 00 10 3C 00"):
            with self.subTest(track=track), self.assertRaises(ValueError):
                read_events(smf(track))
        data = smf(good + " 00 FF 2F 00")
        for corrupted in (b"", data[:-1], data + b"x", data[:12] + b"\x80\x18" + data[14:]):
            with self.subTest(corrupted=corrupted), self.assertRaises(ValueError):
                read_events(corrupted)

    def test_invention_779_rest_and_answer(self):
        events = read_events((CATALOGUE.parent / "bach/inventions/bwv779-invention.mid").read_bytes())
        self.assertEqual(events.ppqn, 384)
        self.assertEqual(events.notes[0], Note(192, 384, 65, 1, 1))
        # The second stream enters one bar later, with a longer note at the same onset.
        answer = next(n for n in events.notes if n.voice == (2, 2))
        self.assertEqual(answer, Note(1344, 1536, 53, 2, 2))
        self.assertEqual([n.duration for n in events.notes if n.start == answer.start], [192, 96])
        self.assertEqual({n.duration for n in events.notes}, {96, 192, 384})

    def test_prelude_849_sustain_and_off_grid_release(self):
        events = read_events((CATALOGUE.parent / "bach/wtc-1/bwv849-prelude.mid").read_bytes())
        bass = events.notes[0]
        self.assertEqual(bass, Note(0, 4608, 49, 2, 1))
        self.assertEqual(bass.duration, 12 * events.ppqn)
        # One key releases at the bar line, the other 142 ticks later.
        self.assertEqual([n for n in events.notes if n.start == 1920], [
            Note(1920, 2304, 66, 1, 0), Note(1920, 2446, 69, 1, 0),
        ])

    def test_catalogue(self):
        self.assertEqual(hashlib.sha256(CATALOGUE.read_bytes()).hexdigest(), CATALOGUE_SHA256)
        with CATALOGUE.open(encoding="utf-8") as source:
            rows = list(csv.DictReader(source, delimiter="\t"))
        self.assertEqual(len(rows), 109)
        key_exceptions, meter_changes = {}, {}
        total = groups = 0
        for index, row in enumerate(rows):
            with self.subTest(path=row["path"]):
                data = (CATALOGUE.parent / row["path"]).read_bytes()
                events = checked_events(row, data)
                self.assertTrue(all(0 <= n.start < n.end <= events.end_tick
                                    and 0 <= n.track < events.tracks and 0 <= n.channel < 16
                                    for n in events.notes))
                first, numerator, denominator = events.meters[0]
                self.assertEqual((first, f"{numerator}/{denominator}"), (0, row["first_meter"]))
                if len(events.meters) > 1:
                    meter_changes[index] = events.meters
                if len(events.keys) != 1 or events.keys[0][0]:
                    key_exceptions[index] = events.keys
                total += len(events.notes)
                groups += len({n.start for n in events.notes})
        self.assertEqual((total, groups), (106215, 59733))
        self.assertEqual(meter_changes, {
            47: [(0, 4, 4), (27648, 3, 2), (94442, 4, 4), (228096, 6, 8)]
        })
        self.assertEqual(key_exceptions, {
            21: [], 22: [], 33: [],
            69: [(0, 0, False), (43008, -2, True)],
            77: [(0, 1, True), (47616, 1, True)],
        })


if __name__ == "__main__":
    unittest.main()
