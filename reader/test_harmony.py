"""Exercise the actual checked scorer and passages in six other scores."""

import os
from pathlib import Path
import re
import subprocess
import unittest

from harmony import analyse, catalogue, observe, score_windows, Window
from score_events import Note

PROGRAM = os.environ.get("LEIPZIG_HARMONY")


class TestWeights(unittest.TestCase):
    def test_held_notes_before_boundary(self):
        notes = [Note(0, 20, 36, 1, 0), Note(0, 10, 37, 1, 0), Note(10, 20, 64, 1, 0),
                 Note(10, 20, 67, 1, 0), Note(20, 30, 68, 1, 0)]
        w = observe(10, 20, notes, 10)
        self.assertEqual((w.low, w.tones), (36, {0, 4, 7}))


@unittest.skipUnless(PROGRAM, "Set LEIPZIG_HARMONY to the checked host executable")
class TestScorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        labels = [0, 6, 30, 58, 65, 71, 72]
        pieces = analyse([catalogue()[i] for i in labels], PROGRAM)
        cls.samples = dict(zip(labels, pieces))

    def test_invalid(self):
        queries = ["0 1", "12 " + "0 " * 12, "0 " + "1 " * 11 + "-1", "x " + "0 " * 12]
        result = subprocess.run([PROGRAM], text=True, capture_output=True, check=True, input="\n".join(queries)+"\n")
        self.assertEqual(result.stdout.splitlines(), ["invalid"] * len(queries))

    def test_transpose_and_invert(self):
        for root in range(12):
            chord = [(root+i) % 12 for i in (0, 4, 7)]
            weights = tuple(333 if p in chord else 0 for p in range(12))
            bars = [Window(0, 1, low, weights) for low in chord]
            score_windows(bars, PROGRAM)
            for w in bars:
                self.assertEqual((w.best.root, w.best.quality), (root, "M"))
                self.assertEqual(w.digits(root), "135")

    def test_symmetric_roots(self):
        w = Window(0, 1, 0, tuple([250, 0, 0] * 4))
        score_windows([w], PROGRAM)
        self.assertEqual({c.root for c in w.choices if c.quality == "dim7"}, {0, 3, 6, 9})
        self.assertTrue(w.uncertain)

    def test_independent_reduction(self):
        # The hand table is an evaluation input only. Compare sets and explicitly
        # count a missed internal change as a disagreement.
        reference = (Path(__file__).parent / "bach-bars.tsv").read_text().splitlines()
        matched, symbols = [], []
        scale = [0, 2, 4, 5, 7, 9, 11]
        piece = self.samples[0]
        for row, group in zip(reference, piece.chords, strict=True):
            bar, digits, symbol, _ = row.split("\t")
            expected = [{(scale[int(n)-1]+{"":0,"♭":-1,"♯":1}[sign]) % 12
                         for sign,n in re.findall(r"([♭♯]?)([1-7])", value)}
                        for value in digits.split("→")]
            if expected == [set(w.best.tones) if w.best else set() for w in group]:
                matched.append(int(bar))
            if symbol == " → ".join(w.name(piece.names) for w in group):
                symbols.append(int(bar))
        self.assertEqual(set(range(1,36)) - set(matched), {33})
        self.assertEqual(set(range(1,36)) - set(symbols), {12,14,23,28,33})
        self.assertEqual([piece.chords[i][0].digits(0) for i in (15,16)], ["3461","2461"])
        self.assertEqual([piece.chords[i][0].low for i in (1,16)], [60,50])
        self.assertEqual(piece.chords[22][0].tones - set(piece.chords[22][0].best.tones), {0})

    def test_cadences(self):
        for index, names in [(6, ["Dm/A", "A7", "D"]), (71, ["D7", "G"]), (72, ["E7", "A"]),
                             (65, ["C"]), (30, ["F"])]:
            piece = self.samples[index]
            self.assertEqual([w.name(piece.names) for w in piece.chords[-1]], names)

    def test_cello(self):
        p = self.samples[58]
        self.assertEqual([g[0].low for g in p.chords[:3]], [43,43,43])
        third = p.chords[2][0]
        self.assertEqual(third.tones, {7, 6, 0, 11})
        self.assertIsNone(third.best)
