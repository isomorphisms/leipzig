"""Assert the visible timing contract on the complete collection and small edge cases."""

from collections import Counter
from functools import lru_cache
import unittest

from harmony import catalogue
from rhythm import engrave, scale, size_for, LEFT, RIGHT, WIDTH
from rhythm_pages import description, paginate, Panel, MAX_PIXELS, MAX_STRIPS
from score_events import Events, Note
from score_notes import CATALOGUE, checked_events


@lru_cache(maxsize=4)
def score(index):
    row = catalogue()[index]
    events = checked_events(row, (CATALOGUE.parent / row["path"]).read_bytes())
    return events, list(engrave(events))


class Rhythm(unittest.TestCase):
    def test_same_pitch_class_three_lengths_in_784(self):
        events, strips = score(33)
        tonic, name, degrees = scale(catalogue()[33], events)
        self.assertEqual((tonic, name, degrees[3]), (9, "A", "3"))
        last = strips[-1]
        self.assertEqual(last.clock.bar, 25)
        examples = sorted((m.note.duration, m.size, m.x, m.note.octave)
                          for m in last.marks() if m.note.pitch % 12 == tonic and m.x >= 400)
        self.assertEqual(examples, [(96, 32, 400, 4), (384, 52, 560, 3), (768, 65, 400, 2)])
        self.assertEqual([m.x for m in last.parts[0].lanes[0][-5:]], [400, 440, 480, 520, 560])

    def test_hold_under_run_and_final_chord_846(self):
        events, strips = score(0)
        first, final = strips[0], strips[-1]
        run, bass = first.parts
        self.assertEqual(run.rests, [(0, 192), (768, 960)])
        self.assertEqual(len(bass.lanes), 2)
        self.assertFalse(bass.rests)
        self.assertEqual([(lane[0].x, lane[0].until) for lane in bass.lanes], [(120, 400), (80, 400)])
        self.assertEqual([m.note.pitch for m in final.marks()], [72, 67, 64, 48, 36])
        self.assertEqual({(m.x, m.until) for m in final.marks()}, {(LEFT, RIGHT)})
        self.assertEqual(sum(m.attack for s in strips for m in s.marks()), 549)

    def test_rests_register_and_alignment_779(self):
        events, strips = score(30)
        self.assertEqual(strips[0].parts[0].rests, [(0, 192)])
        self.assertEqual(strips[0].parts[1].rests, [(0, 1152)])
        self.assertIn("Rest", description(strips[0], events.ppqn))
        run = strips[0].parts[0].lanes[0]
        self.assertLess(run[1].offset, run[0].offset)
        self.assertEqual(run[2].offset, run[0].offset)
        together = [m for m in strips[1].marks() if m.start == 1344]
        self.assertEqual(len({m.x for m in together}), 1)
        self.assertEqual({m.size for m in together}, {32, 40})

    def test_multi_bar_hold_and_unquantized_end_849(self):
        events, strips = score(4)
        bass = [m for s in strips for m in s.marks() if m.note == events.notes[0]]
        self.assertEqual([m.attack for m in bass], [True, False, False, False, False])
        self.assertEqual([m.continues for m in bass], [True, True, True, True, False])
        self.assertEqual(sum(m.end - m.start for m in bass), 4608)
        self.assertIn("Hold C♯3", description(strips[2], events.ppqn))
        short = next(m for m in strips[2].marks() if m.note.end == 2446)
        self.assertFalse(short.attack)
        self.assertEqual((short.start, short.end, short.until), (2304, 2446, LEFT + 118))

    def test_spacing_is_independent_of_key_release(self):
        notes = [Note(at, at+d, 60, 0, 0) for at, d in [(0, 6), (24, 96), (120, 24), (144, 24)]]
        events = Events(96, notes, [(0, 4, 4)], [], 768, 1)
        first, silent = engrave(events)
        x = [m.x for m in first.marks()]
        self.assertEqual(x[2]-x[1], 4 * (x[1]-x[0]))
        self.assertEqual(first.parts[0].rests, [(6, 24), (168, 384)])
        self.assertEqual(silent.parts[0].rests, [(384, 768)])
        self.assertFalse(list(silent.marks()))
        self.assertLess(size_for(6, 96), size_for(24, 96))

    def test_overlapping_unisons_and_rapid_restrike(self):
        notes = [Note(0, 240, 60, 0, 0), Note(0, 240, 60, 0, 0),
                 Note(240, 241, 60, 0, 0), Note(241, 250, 61, 0, 0)]
        strips = list(engrave(Events(96, notes, [(0, 2, 4)], [], 384, 1)))
        self.assertEqual([len(p.lanes) for s in strips for p in s.parts], [2, 2])
        self.assertEqual(Counter(m.note for s in strips for m in s.marks() if m.attack), Counter(notes))
        self.assertEqual(strips[1].parts[0].rests, [(250, 384)])

    def test_whole_collection(self):
        count = groups = holds = 0
        for i in range(109):
            events, strips = score(i)
            last = 0
            carried = {}
            visible = []
            for strip in strips:
                c = strip.clock
                self.assertEqual(c.start, last)
                last = c.end
                for part in strip.parts:
                    incoming = [id(lane[0].note) for lane in part.lanes if not lane[0].attack]
                    self.assertEqual(incoming, carried.get(part.voice, []))
                    carried[part.voice] = [id(lane[-1].note) for lane in part.lanes if lane[-1].continues]
                    holds += len(incoming)
                    intervals = []
                    for lane in part.lanes:
                        previous = c.start
                        for m in lane:
                            self.assertEqual(m.note.voice, part.voice)
                            self.assertLessEqual(previous, m.start)
                            self.assertLess(m.start, m.end)
                            self.assertEqual(m.start, max(c.start, m.note.start))
                            self.assertEqual(m.end, min(c.end, m.note.end))
                            self.assertLess(m.x, m.until)
                            for tick, x in [(m.start, m.x), (m.end, m.until)]:
                                self.assertAlmostEqual(x, LEFT + (RIGHT-LEFT)*(tick-c.start)/c.scale_ticks,
                                                       delta=.501)
                            previous = m.end
                            intervals.append((m.start, m.end))
                            if m.attack:
                                visible.append(m.note)
                    silent, until = [], c.start
                    for start, end in sorted(intervals):
                        if start > until:
                            silent.append((until, start))
                        until = max(until, end)
                    if until < c.end:
                        silent.append((until, c.end))
                    self.assertEqual(silent, part.rests)
            self.assertFalse(any(carried.values()))
            self.assertEqual(events.end_tick, last)
            self.assertEqual(Counter(visible), Counter(events.notes))
            count += len(visible)
            groups += len({n.start for n in visible})
        self.assertEqual((count, groups, holds), (106215, 59733, 3500))

    def test_decoded_bitmap_budget(self):
        items = [Panel(i, height, "") for i, height in enumerate([500]*20 + [1606]*2)]
        sheets = paginate(items)
        self.assertEqual([p for sheet in sheets for p in sheet], items)
        for sheet in sheets:
            self.assertLessEqual(len(sheet), MAX_STRIPS)
            self.assertLessEqual(sum(p.height for p in sheet) * WIDTH, MAX_PIXELS)
