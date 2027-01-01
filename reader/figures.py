"""Short playing cues inferred from attacks. No hand or fingering assignments."""

from collections import defaultdict
from itertools import groupby, pairwise

from harmony import degree



def _shape(pitches):
    """Keep pitch order and repetitions as a chord changes under a figure."""
    rank = {p: i for i, p in enumerate(sorted(set(pitches)))}
    return tuple(rank[p] for p in pitches)


def _loop(pitches):
    for width in range(3, len(pitches) // 2 + 1):
        times, remainder = divmod(len(pitches), width)
        part = pitches[:width]
        if not remainder and part * times == pitches and len(set(part)) >= 3:
            return _shape(part), times
    return None


def starting_keys(bar):
    """Read a repeated ascending roll from the distinct keys of its first pass."""
    start, end, notes = bar
    if len(notes) < 6 or any((n.start - start) * len(notes) != i * (end - start)
                             for i, n in enumerate(notes)):
        return []
    pitches = [note.pitch for note in notes]
    pattern = _loop(pitches)
    if not pattern:
        return []
    shape, _ = pattern
    count = len(set(shape))
    if shape[:count] == tuple(range(count)) and shape[count:] == tuple(range(count-3, count)):
        return pitches[:count]
    return []


def _loop_cue(shape, times, starts, tonic):
    count = "Twice" if times == 2 else f"{times} times"
    if shape == (0, 1, 2, 3, 4, 2, 3, 4):
        return f"Climb five, replay the top three. {count} per bar."
    if shape[:5] == (0, 1, 3, 2, 3) and len(set(starts)) == 1:
        return f"From {degree(starts[0], tonic)}, climb, dip and return. {count} per bar."
    if len(shape) % 2 == 0 and len(set(shape[1::2])) == 1:
        return f"Revisit one key every other note. {len(shape)} notes ×{times}."
    return f"Keep the {len(shape)}-note shape. {count} per bar."


def _sequence(pitches, tonic):
    """Three or more copies of a turning figure moving in one direction."""
    for width in range(3, len(pitches) // 3 + 1):
        if len(pitches) % width:
            continue
        starts = pitches[::width]
        moves = [b - a for a, b in pairwise(starts)]
        if not (min(moves) > 0 or max(moves) < 0) or max(moves) - min(moves) > 1:
            continue
        part = pitches[:width]
        if all(a <= b for a, b in pairwise(part)) or all(a >= b for a, b in pairwise(part)):
            continue
        # A step can be a tone or a semitone. Check both contour and size.
        if any(_shape(pitches[i:i + width]) != _shape(part) or
               any(abs((pitches[i + j] - pitches[i]) - (p - part[0])) > 1
                   for j, p in enumerate(part))
               for i in range(width, len(pitches), width)):
            continue
        direction = "up" if moves[0] > 0 else "down"
        path = " → ".join(degree(p, tonic) for p in starts[:4])
        if len(starts) > 4:
            path += " …"
        return f"{width} notes ×{len(starts)} · shift starts {direction} {path}"
    return None


def _bar_patterns(lines, tonic):
    """Only call it a repeated roll when every attack fits the bar's grid."""
    loops = {}
    pedals = {}
    for i, (start, end, notes) in enumerate(lines):
        if len(notes) < 6 or any((n.start - start) * len(notes) != j * (end - start)
                                 for j, n in enumerate(notes)):
            continue
        pitches = [n.pitch for n in notes]
        loop = _loop(pitches)
        if loop:
            loops[i] = loop
        sequence = _sequence(pitches, tonic)
        if sequence:
            yield 3, i, i, sequence
        if len(notes) >= 10 and len(notes) % 2 == 0 and len(set(pitches)) >= 3:
            for parity in (0, 1):
                if len(set(pitches[parity::2])) == 1:
                    pedals[i] = parity, pitches[parity]

    for key, bars in groupby(range(len(lines)), key=loops.get):
        group = list(bars)
        if key and len(group) >= 2:
            starts = [lines[i][2][0].pitch for i in group]
            yield 5, group[0], group[-1], _loop_cue(*key, starts, tonic)
    for key, bars in groupby(range(len(lines)), key=pedals.get):
        group = list(bars)
        if key and len(group) >= 2:
            yield 4, group[0], group[-1], f"Return to {degree(key[1], tonic)} every other note."


def _echoes(voices, tonic):
    """Require the same attack offsets and an exact transposition in another part."""
    matches = defaultdict(list)
    for voice, lines in voices.items():
        for i, (start, end, notes) in enumerate(lines):
            if len(notes) < 5 or len({n.pitch for n in notes}) < 3:
                continue
            if any(a.start == b.start for a, b in pairwise(notes)):
                continue
            for other, answers in voices.items():
                if other == voice:
                    continue
                for j in range(i + 1, min(i + 3, len(lines))):
                    later, stop, reply = answers[j]
                    if stop - later != end - start or len(notes) != len(reply):
                        continue
                    shift = reply[0].pitch - notes[0].pitch
                    if all((b.start - a.start, b.pitch - a.pitch) == (later - start, shift)
                           for a, b in zip(notes, reply)):
                        matches[voice, other, j - i, shift].append(i)
    for (voice, _, lag, shift), indices in matches.items():
        for _, run in groupby(enumerate(indices), lambda pair: pair[1] - pair[0]):
            group = [i for _, i in run]
            first = voices[voice][group[0]][2][0].pitch
            when = "one bar later" if lag == 1 else "two bars later"
            direction = "higher" if shift > 0 else "lower"
            where = {0: "at the same pitch", 12: f"an octave {direction}"}.get(
                abs(shift), f"on {degree(first + shift, tonic)}")
            yield 6, group[0], group[-1] + lag, f"Answer {where}, {when}."


def _runs(lines, tonic):
    # Split simultaneous attacks instead of inventing a melody through a chord.
    stream = []
    for i, (_, _, notes) in enumerate(lines):
        for _, attack in groupby(notes, key=lambda n: n.start):
            first = next(attack)
            stream.append((i, first if next(attack, None) is None else None))

    def step(pair):
        (i, a), (j, b) = pair
        if a is None or b is None or j > i + 1:
            return None
        distance = b.pitch - a.pitch
        if not 0 < abs(distance) <= 7:
            return None
        return b.start - a.start, distance > 0, abs(distance) <= 2

    for key, motion in groupby(pairwise(stream), key=step):
        if key is None:
            continue
        edges = list(motion)
        _, up, scalar = key
        if len(edges) < (5 if scalar else 4):
            continue
        start, a = edges[0][0]
        stop, b = edges[-1][1]
        if stop > start + 1:
            continue
        if not scalar:
            pcs = {a.pitch % 12} | {n.pitch % 12 for _, (_, n) in edges}
            if not 3 <= len(pcs) <= 4:
                continue
        direction = "up" if up else "down"
        kind = "Run" if scalar else "Arpeggio"
        span = f"{degree(a.pitch, tonic)} → {degree(b.pitch, tonic)}"
        if abs(a.pitch - b.pitch) == 12:
            span = f"an octave from {degree(a.pitch, tonic)}"
        # Favour a longer run if several fall in the same bar.
        priority = 2 if len(edges) >= 7 else 1
        yield priority, start, stop, f"{kind} {direction} {span} · {len(edges) + 1} notes."


def _opening(bars, tonic):
    """When no extended pattern qualifies, describe only the opening attacks."""
    for i, (_, _, notes) in enumerate(bars, 1):
        if not notes:
            continue
        groups = [sorted({n.pitch for n in attack})
                  for _, attack in groupby(notes, key=lambda n: n.start)]
        chords = [g for g in groups if len(g) > 1]
        if len(groups) >= 3 and all(len(g) == 2 for g in groups):
            cue = f"Strike {len(groups)} pairs in a row."
        elif len(chords) >= 2 and len({g[-1] for g in chords}) == 1:
            cue = f"Return to {degree(chords[0][-1], tonic)} atop all {len(chords)} groups."
        elif len(chords) >= 3 and len(chords) * 2 >= len(groups):
            top = " → ".join(degree(g[-1], tonic) for g in chords[:3])
            cue = f"First 3 groups, top keys {top}."
        elif len(groups) >= 3:
            # A part's ordered attacks can cross another part. Keep them separate.
            parts = defaultdict(list)
            for n in notes:
                parts[n.track, n.channel].append(n)
            line = max(parts.values(), key=len)
            if len(line) >= 3 and line[0].start < line[1].start < line[2].start:
                path = degree(line[0].pitch, tonic)
                for a, b in pairwise(line[:3]):
                    arrow = "↑" if b.pitch > a.pitch else "↓" if b.pitch < a.pitch else "→"
                    path += f" {arrow} {degree(b.pitch, tonic)}"
                cue = f"Trace {path} in one part."
            else:
                cue = f"Follow {len(chords)} groups and {len(groups) - len(chords)} singles."
        else:
            cue = f"Start on {degree(groups[0][0], tonic)} at the bottom."
        return [(i, i, f"No clear run. {cue}")]
    return []


def find_figures(bars, tonic):
    """Return non-overlapping (first bar, last bar, cue), one-based inclusive.

    Each bar is (start tick, end tick, attacks) in time order. Use the whole
    keyboard for interlocking rolls, but compare separate MIDI parts for echoes.
    Degree numbers refer to the major scale on tonic even in minor.
    """
    parts = defaultdict(lambda: [[] for _ in bars])
    for i, (_, _, notes) in enumerate(bars):
        for note in notes:
            parts[note.track, note.channel][i].append(note)
    voices = {part: [(start, end, ns) for (start, end, _), ns in zip(bars, groups)]
              for part, groups in parts.items()}
    candidates = list(_echoes(voices, tonic))
    if len(voices) > 1:
        candidates.extend(_bar_patterns(bars, tonic))
    for lines in voices.values():
        candidates.extend(_bar_patterns(lines, tonic))
        candidates.extend(_runs(lines, tonic))

    # Prefer a single instruction covering several bars to local details.
    taken = set()
    result = []
    for priority, first, last, cue in sorted(candidates, key=lambda c: (-c[0], c[1] - c[2], c[1])):
        region = range(first, last + 1)
        # Leave space around a short local run. Avoid a new cue in every bar.
        if priority == 1 and (first - 1 in taken or last + 1 in taken):
            continue
        if taken.isdisjoint(region):
            taken.update(region)
            result.append((first + 1, last + 1, cue))
    return sorted(result) or _opening(bars, tonic)
