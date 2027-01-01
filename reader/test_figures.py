"""Run from reader/ with python3 -B -m unittest test_figures."""

import unittest

from figures import find_figures, starting_keys
from harmony import anchor, catalogue, prepare
from score_events import Note, read_events
from score_notes import CATALOGUE


def bar(pitches, start=0, channel=0):
    notes = [Note(start + i, start + i + 1, p, 1, channel) for i, p in enumerate(pitches)]
    return start, start + len(notes), notes


class Figures(unittest.TestCase):
    def test_short_form_keeps_order_and_register(self):
        notes = [60, 64, 67, 72, 76, 67, 72, 76]
        self.assertEqual(starting_keys(bar(notes * 2)), notes[:5])
        self.assertEqual(starting_keys(bar(notes + notes[::-1])), [])
        self.assertEqual(starting_keys(bar([60, 64, 67, 64] * 4)), [])

    def test_run_crossing_a_bar_line(self):
        bars = [bar([62, 64, 66, 67]), bar([69, 71, 73, 74], 4)]
        self.assertEqual(find_figures(bars, 2), [(1, 2, "Run up an octave from 1 · 8 notes.")])
        # Neither a gap nor an unrelated part completes a scale.
        for last in [bar([69, 71, 73, 74], 8), bar([69, 71, 73, 74], 4, 1)]:
            self.assertIn("No clear run", find_figures([bars[0], last], 2)[0][2])

    def test_arpeggio_and_accidentals(self):
        self.assertEqual(find_figures([bar([78, 75, 72, 66, 63])], 0),
                         [(1, 1, "Arpeggio down ♯4 → ♭3 · 5 notes.")])

    def test_sequence_with_whole_and_half_steps(self):
        sequence = bar([60, 64, 62, 64, 62, 65, 64, 65, 64, 67, 65, 67])
        self.assertEqual(find_figures([sequence], 0),
                         [(1, 1, "4 notes ×3 · shift starts up 1 → 2 → 3")])

    def test_echo_requires_matching_offsets_and_intervals(self):
        call = bar([60, 64, 60, 67, 60])
        reply = bar([48, 52, 48, 55, 48], 5, 1)
        self.assertEqual(find_figures([call, reply], 0),
                         [(1, 2, "Answer an octave lower, one bar later.")])
        altered = bar([48, 51, 48, 55, 48], 5, 1)
        self.assertIn("No clear run", find_figures([call, altered], 0)[0][2])
        reply[2][0] = Note(6, 7, 48, 1, 1)
        self.assertIn("No clear run", find_figures([call, reply], 0)[0][2])

    def test_chords_and_silence(self):
        self.assertEqual(find_figures([], 0), [])
        empty = (0, 4, [])
        self.assertEqual(find_figures([empty], 0), [])
        pairs = [Note(t, t + 1, p, 1, 0) for t in range(4, 8) for p in (60, 67)]
        self.assertEqual(find_figures([empty, (4, 8, pairs)], 0),
                         [(2, 2, "No clear run. Strike 4 pairs in a row.")])

    def test_catalogue(self):
        readings = {}
        for row in catalogue():
            with self.subTest(path=row["path"]):
                events = read_events((CATALOGUE.parent / row["path"]).read_bytes())
                bars, _ = prepare(events)
                cues = find_figures(bars, anchor(row, events)[0])
                self.assertTrue(cues)
                previous = 0
                for start, end, cue in cues:
                    self.assertTrue(previous < start <= end <= len(bars))
                    self.assertTrue(0 < len(cue) <= 52)
                    previous = end
                readings[row["path"]] = cues
        self.assertEqual(len(readings), 109)
        self.assertEqual(readings["bach/wtc-1/bwv846-prelude.mid"],
                         [(1, 32, "Climb five, replay the top three. Twice per bar.")])
        invention = readings["bach/inventions/bwv779-invention.mid"]
        self.assertEqual(invention[0], (1, 7, "Answer an octave lower, one bar later."))
        self.assertIn((8, 8, "4 notes ×3 · shift starts down 2 → 7 → 5"), invention)
        cello = readings["bach/cello/bwv1007-01-prelude.mid"]
        self.assertIn((1, 3, "From 1, climb, dip and return. Twice per bar."), cello)
        self.assertIn((32, 36, "Return to 2 every other note."), cello)
        self.assertIn("No clear run", readings["bach/chorales/bwv454.mid"][0][2])


if __name__ == "__main__":
    unittest.main()
