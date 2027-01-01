"""Staff-free engraving in MIDI time. No rounding until the final pixel grid."""

from collections import defaultdict
from dataclasses import dataclass
from statistics import median

from digits import SIZES
from harmony import anchor, spans
from score_events import Note

WIDTH, LEFT, RIGHT = 768, 80, 720
MAJOR = "1 ♭2 2 ♭3 3 4 ♯4 5 ♭6 6 ♭7 7".split()
MINOR = "1 ♭2 2 3 ♯3 4 ♯4 5 6 ♯6 7 ♯7".split()


def scale(row, events):
    tonic, name, basis = anchor(row, events)
    minor = " minor" in row["title"] if basis == "title" else events.keys[0][2]
    return tonic, name, MINOR if minor else MAJOR


def size_for(duration, ppqn):
    # Integer thresholds in sixteenths. Exact duration stays on the hold line.
    return SIZES[sum(4 * duration >= step * ppqn for step in (1, 2, 3, 4, 6, 8, 12, 16))]


@dataclass(frozen=True)
class Clock:
    bar: int
    part: int
    parts: int
    start: int
    end: int
    scale_ticks: int
    bar_start: int

    def x(self, tick):
        return LEFT + ((tick - self.start) * (RIGHT - LEFT) + self.scale_ticks // 2) // self.scale_ticks


@dataclass(frozen=True)
class Mark:
    note: Note
    start: int
    end: int
    x: int
    until: int
    size: int
    offset: int

    @property
    def attack(self):
        return self.start == self.note.start

    @property
    def continues(self):
        return self.end < self.note.end


@dataclass
class Part:
    number: int
    voice: tuple[int, int]
    lanes: list[list[Mark]]
    rests: list[tuple[int, int]]


@dataclass
class Strip:
    clock: Clock
    parts: list[Part]

    def marks(self):
        return (mark for part in self.parts for lane in part.lanes for mark in lane)


def split_bar(bar, start, end, notes, ppqn):
    # Split long bars and rapid runs, never individual voices. The second
    # half gets the same magnification even when the run ends in the first.
    last = {}
    rapid = 0
    for note in notes:
        before = last.get(note.voice, note.start)
        if 0 < (note.start - before) * 4 < ppqn:
            rapid += 1
        last[note.voice] = note.start
    limit = (2 if rapid >= 2 else 4) * ppqn
    length = end - start
    count = (length + limit - 1) // limit
    # Prefer a quarter boundary when one fits. Preserve pickups and short
    # final bars without stretching a stray final tick over a whole screen.
    step = (length + count - 1) // count
    if count > 1 and length % ppqn == 0:
        step = ((step + ppqn - 1) // ppqn) * ppqn
    parts = (length + step - 1) // step
    for i, at in enumerate(range(start, end, step)):
        yield Clock(bar, i+1, parts, at, min(at+step, end), max(ppqn, step), start)


def stream_part(number, voice, notes, center, clock, ppqn, carrying):
    # Allocate rows only for actual overlaps or for glyphs that would touch.
    # A row is engraving space, not an inferred hand or contrapuntal voice.
    lanes = []
    rests = []
    through = clock.start
    for note in notes:
        start, end = max(clock.start, note.start), min(clock.end, note.end)
        if start >= end:
            continue
        if through < start:
            rests.append((through, start))
        through = max(through, end)
        x, until = clock.x(start), clock.x(end)
        size = size_for(note.duration, ppqn)
        offset = max(-25, min(25, round((center - note.pitch) * 2.5)))
        mark = Mark(note, start, end, x, until, size, offset)
        for lane in lanes:
            previous = lane[-1]
            # The widest actual ink is <0.74 of the nominal height.
            if previous.end <= start and (not previous.attack or
                    x - previous.x >= .38 * (previous.size + size) + 3):
                lane.append(mark)
                break
        else:
            lanes.append([mark])
    if through < clock.end:
        rests.append((through, clock.end))
    lanes.sort(key=lambda lane: -median(mark.note.pitch for mark in lane))
    # The median of the next run can change around two held pitches. Keep
    # their relative order at the break, including repeated unisons.
    carried = [i for i, lane in enumerate(lanes) if not lane[0].attack]
    ordered = sorted((lanes[i] for i in carried), key=lambda lane: carrying[id(lane[0].note)])
    for i, lane in zip(carried, ordered):
        lanes[i] = lane
    return Part(number, voice, lanes, rests)


def engrave(events):
    """Sweep once. Each start belongs to one strip, each hold to every strip it crosses."""
    pitches = defaultdict(list)
    for note in events.notes:
        pitches[note.voice].append(note.pitch)
    centers = {voice: median(values) for voice, values in pitches.items()}
    voices = sorted(centers, key=lambda v: (-centers[v], v))
    index, active, carrying = 0, [], {}
    for bar, (start, end, _) in enumerate(spans(events), 1):
        active = [note for note in active if note.end > start]
        while index < len(events.notes) and events.notes[index].start < end:
            active.append(events.notes[index])
            index += 1
        by_voice = defaultdict(list)
        for note in sorted(active, key=lambda n: (n.start, -n.pitch)):
            by_voice[note.voice].append(note)
        for clock in split_bar(bar, start, end, active, events.ppqn):
            strip = Strip(clock, [
                stream_part(i, voice, by_voice[voice], centers[voice], clock, events.ppqn, carrying)
                for i, voice in enumerate(voices, 1)
            ])
            carrying = {id(lane[-1].note): i for part in strip.parts
                        for i, lane in enumerate(part.lanes) if lane[-1].continues}
            yield strip
