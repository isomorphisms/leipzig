"""Fit chord candidates to overlapping MIDI events using the Idriç scorer."""

import csv
from dataclasses import dataclass
from math import isqrt
from pathlib import Path
import re
import subprocess

from score_events import read_events
from score_notes import CATALOGUE, checked_attacks

SHAPES = {
    "M": (0, 4, 7), "m": (0, 3, 7), "dim": (0, 3, 6), "aug": (0, 4, 8),
    "sus4": (0, 5, 7), "7": (0, 4, 7, 10), "M7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10), "dim7": (0, 3, 6, 9), "hd7": (0, 3, 6, 10),
    "7s4": (0, 5, 7, 10),
}
SUFFIX = {"M": "", "dim": "°", "dim7": "°7", "M7": "maj7", "hd7": "ø7", "7s4": "7sus4", "aug": "+"}
DEGREES = "1 ♭2 2 ♭3 3 4 ♯4 5 ♭6 6 ♭7 7".split()
NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SHARPS = "C C♯ D D♯ E F F♯ G G♯ A A♯ B".split()
FLATS = "C D♭ D E♭ E F G♭ G A♭ A B♭ B".split()


def anchor(row, events):
    """A fixed reference for reading digits, independent of local modulations."""
    title = re.search(r" in ([A-G])([♭♯]?) (major|minor)", row["title"])
    if title:
        letter, sign, _ = title.groups()
        return (NATURAL[letter] + {"♯": 1, "♭": -1, "": 0}[sign]) % 12, letter + sign, "title"
    if not events.keys:
        raise ValueError(f"no reference for {row['title']}")
    _, fifths, minor = events.keys[0]
    pitch = (7 * fifths + (9 if minor else 0)) % 12
    return pitch, (FLATS if fifths < 0 else SHARPS)[pitch], "opening signature"


def degree(pc, tonic):
    return DEGREES[(pc - tonic) % 12]


def spans(events):
    """Count from tick zero. Restart the grid on an actual meter change."""
    if not events.meters or events.meters[0][0]:
        raise ValueError("need a starting meter")
    for index, (at, numerator, denominator) in enumerate(events.meters):
        end = events.meters[index+1][0] if index+1 < len(events.meters) else events.end_tick
        unit = 4 * events.ppqn // denominator
        pulse = 3 * unit if numerator > 3 and numerator % 3 == 0 and denominator >= 8 else unit
        for start in range(at, end, numerator * unit):
            yield start, min(start + numerator * unit, end), pulse


@dataclass(frozen=True)
class Candidate:
    root: int
    quality: str
    score: int

    @property
    def tones(self):
        return tuple((self.root + step) % 12 for step in SHAPES[self.quality])

    def symbol(self, names):
        return names[self.root] + SUFFIX.get(self.quality, self.quality)


@dataclass
class Window:
    start: int
    end: int
    low: int | None
    weights: tuple
    choices: tuple = ()

    def input(self):
        return " ".join(map(str, ((self.low or 0) % 12, *self.weights)))

    @property
    def tones(self):
        return {pc for pc, weight in enumerate(self.weights) if weight}

    @property
    def best(self):
        return self.choices[0] if self.choices and self.choices[0].score >= 600 else None

    @property
    def support(self):
        return sum(self.weights[x] for x in self.best.tones) if self.best else 0

    @property
    def uncertain(self):
        if not self.best or self.support < 790 or self.low % 12 not in self.best.tones:
            return True
        return len(self.choices) > 1 and self.choices[1].score + 35 >= self.best.score

    def digits(self, tonic):
        if not self.best:
            return "(" + " ".join(degree(p, tonic) for p in sorted(self.tones, key=lambda x: (x-tonic) % 12)) + ")" if self.tones else "–"
        tones = self.best.tones
        # Keep a seventh in the bass aligned before the common upper triad.
        if len(tones) == 4 and tones[-1] == self.low % 12 and self.best.quality == "M7":
            tones = tones[-1:] + tones[:-1]
        return "".join(degree(p, tonic) for p in tones) + ("?" if self.uncertain else "")

    def name(self, names):
        if not self.best:
            return "open" if self.tones else "rest"
        chord = self.best.symbol(names)
        if self.low % 12 != self.best.root:
            chord += "/" + names[self.low % 12]
        return chord


def observe(start, end, notes, pulse):
    """Count sounding time, plus an attack accent on the meter grid.

    Square root compression keeps a sustained bass and its doublings from
    drowning out all three upper notes of a broken chord.
    """
    energy, low = [0] * 12, None
    for n in notes:
        duration = min(n.end, end) - max(n.start, start)
        if duration <= 0:
            continue
        low = min(low, n.pitch) if low is not None else n.pitch
        accent = 0
        if n.start >= start:
            accent = pulse // 3 if (n.start - start) % pulse == 0 else pulse // 9
        energy[n.pitch % 12] += duration + accent
    roots = [isqrt(x * 1024) for x in energy]
    total = sum(roots) or 1
    return Window(start, end, low, tuple((v * 1000 + total//2) // total for v in roots))


def score_windows(windows, executable):
    unique = {window.input(): None for window in windows}
    process = subprocess.run([str(Path(executable).resolve())], input="\n".join(unique) + "\n",
                             text=True, capture_output=True, check=True)
    for query, answer in zip(unique, process.stdout.splitlines(), strict=True):
        options = []
        for triple in answer.split():
            root, quality, score = triple.split("/")
            candidate = Candidate(int(root), quality, int(score))
            if not 0 <= candidate.root < 12 or quality not in SHAPES:
                raise ValueError(f"invalid chord response {triple}")
            options.append(candidate)
        unique[query] = tuple(sorted(options, key=lambda option: -option.score))
    for window in windows:
        window.choices = unique[window.input()]
        if any(not set(c.tones) <= window.tones for c in window.choices):
            raise ValueError("the scorer supplied a chord tone absent from the window")


def split_points(start, end, pulse):
    return list(range(start, end, pulse)) + [end]


def prepare(events):
    """Keep attacks for gestures and the overlapping notes for harmony separate."""
    index, active = 0, []
    bars, grids = [], []
    for start, end, pulse in spans(events):
        left = index
        while index < len(events.notes) and events.notes[index].start < end:
            index += 1
        fresh = events.notes[left:index]
        active = [n for n in active if n.end > start] + fresh
        bars.append((start, end, fresh))
        boundaries = split_points(start, end, pulse)
        grids.append({(i, j): observe(a, b, active, pulse)
                      for i, a in enumerate(boundaries[:-1])
                      for j, b in enumerate(boundaries) if i < j})
    if index != len(events.notes):
        raise ValueError("attacks outside clock grid")
    # A persistent low note can be a pedal under a different chord.
    # Retain the bass for display, temper its vote in dense windows only.
    lows = [grid[0, max(j for _, j in grid)].low for grid in grids]
    left = 0
    while left < len(lows):
        right = left + 1
        while right < len(lows) and lows[left] == lows[right]:
            right += 1
        if lows[left] is not None and right - left >= 3:
            pc = lows[left] % 12
            for grid in grids[left:right]:
                for window in grid.values():
                    if window.low == lows[left] and len(window.tones) >= 5:
                        weights = list(window.weights)
                        weights[pc] = max(1, weights[pc] // 4)
                        total = sum(weights)
                        window.weights = tuple(round(1000 * weight / total) for weight in weights)
        left = right
    return bars, grids


def select(grid):
    """Partition one bar at pulses only where better fit pays for a change."""
    count = max(j for _, j in grid)
    best = {0: (0, [])}
    for j in range(1, count + 1):
        options = []
        for i in range(j):
            piece = grid[i, j]
            previous, path = best[i]
            value = piece.best.score if piece.best else 315
            # Let a clear cadence stand even after an unclassified line.
            # Keep adjacent weak fragments together.
            if i and not piece.best and not path[-1].best:
                continue
            if i and piece.best and path[-1].best:
                former = path[-1]
                if set(piece.best.tones) == set(former.best.tones):
                    continue
                # An upper note dropping out above a pedal need not mark a new chord.
                if former.low == piece.low and set(piece.best.tones) < set(former.best.tones):
                    continue
            penalty = 0 if not i else (390 if not piece.best or not path[-1].best else 230)
            gain = value * (j-i) - penalty
            options.append((previous + gain, path + [piece]))
        best[j] = max(options, key=lambda pair: pair[0])
    return best[count][1]


@dataclass
class Piece:
    row: dict
    tonic: int
    reference: str
    source: str
    events: object
    bars: list
    chords: list

    @property
    def names(self):
        return FLATS if "♭" in self.reference or (self.events.keys and self.events.keys[0][1] < 0) else SHARPS


def analyse(rows, executable):
    pieces, batches = [], []
    for row in rows:
        raw = (CATALOGUE.parent / row["path"]).read_bytes()
        checked_attacks(row, raw)
        events = read_events(raw)
        tonic, reference, source = anchor(row, events)
        bars, grids = prepare(events)
        pieces.append(Piece(row, tonic, reference, source, events, bars, []))
        batches.append(grids)
    windows = [w for grids in batches for grid in grids for w in grid.values()]
    score_windows(windows, executable)
    for piece, grids in zip(pieces, batches):
        piece.chords = [select(grid) for grid in grids]
    return pieces


def catalogue():
    return list(csv.DictReader(CATALOGUE.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
