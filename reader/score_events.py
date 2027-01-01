"""Read note intervals and signature changes from Leipzig's PPQN MIDI scores.

Times are absolute ticks. A note covers [start, end), ending at key release.
The reader does not extend durations for pedal or infer missing signatures.
"""

from collections import defaultdict, deque
from io import BytesIO
import struct
from typing import NamedTuple


class Note(NamedTuple):
    start: int
    end: int
    pitch: int
    track: int
    channel: int

    @property
    def duration(self) -> int:
        """Key-down length in the source file's ticks."""
        return self.end - self.start

    @property
    def octave(self) -> int:
        """Scientific pitch register, with middle C (MIDI 60) in octave 4."""
        return self.pitch // 12 - 1

    @property
    def voice(self) -> tuple[int, int]:
        """Zero-based source stream. A stream may itself be polyphonic."""
        return self.track, self.channel


class Events(NamedTuple):
    ppqn: int
    notes: list[Note]
    meters: list[tuple[int, int, int]]
    keys: list[tuple[int, int, bool]]
    end_tick: int
    tracks: int


def _take(stream, count):
    chunk = stream.read(count)
    if len(chunk) != count:
        raise ValueError("truncated SMF event or chunk")
    return chunk


def _varlen(stream):
    value = 0
    for _ in range(4):
        byte = _take(stream, 1)[0]
        value = 128 * value + (byte & 127)
        if byte < 128:
            return value
    raise ValueError("invalid SMF variable-length quantity")


def _signature(changes, tick, value):
    # Multiple tracks often repeat the same declaration at the same tick.
    # Keep explicit restatements later in the score.
    if changes.setdefault(tick, value) != value:
        raise ValueError(f"conflicting SMF signatures at tick {tick}")


def _track(chunk, track, notes, meters, keys):
    stream = BytesIO(chunk)
    tick = status = 0
    active = defaultdict(deque)
    while stream.tell() < len(chunk):
        tick += _varlen(stream)
        if stream.tell() < len(chunk) and chunk[stream.tell()] >= 128:
            status = _take(stream, 1)[0]
        if status == 0xFF:
            tag = _take(stream, 1)[0]
            event = _take(stream, _varlen(stream))
            status = 0
            if tag == 0x2F:
                if event or stream.tell() != len(chunk):
                    raise ValueError("bad end of track")
                if any(active.values()):
                    raise ValueError(f"unreleased note in track {track}")
                return tick
            if tag == 0x58:
                if len(event) != 4 or not event[0]:
                    raise ValueError("invalid SMF time signature")
                _signature(meters, tick, (event[0], 1 << event[1]))
            if tag == 0x59:
                if len(event) != 2:
                    raise ValueError("invalid SMF key signature")
                sharps, mode = struct.unpack(">bB", event)
                if not -7 <= sharps <= 7 or mode not in (0, 1):
                    raise ValueError("invalid SMF key signature")
                _signature(keys, tick, (sharps, bool(mode)))
        elif status in (0xF0, 0xF7):
            _take(stream, _varlen(stream))
            status = 0
        elif 0x80 <= status < 0xF0:
            kind, channel = divmod(status, 16)
            event = _take(stream, 1 if kind in (12, 13) else 2)
            if max(event) >= 128:
                raise ValueError("invalid SMF channel payload")
            if kind not in (8, 9):
                continue
            pitch, velocity = event
            pending = active[channel, pitch]
            if kind == 9 and velocity:
                pending.append(tick)
                continue
            # Both note-off and zero-velocity note-on release one attack.
            # FIFO resolves overlapping unisons within one track and channel.
            if not pending:
                raise ValueError(f"unmatched note release in track {track} at tick {tick}")
            start = pending.popleft()
            if start >= tick:
                raise ValueError(f"nonpositive duration in track {track} at tick {tick}")
            notes.append(Note(start, tick, pitch, track, channel))
        else:
            raise ValueError("missing or unsupported SMF status")
    raise ValueError("missing end of track")


def read_events(data: bytes) -> Events:
    """Merge format 0/1 tracks, keeping pitch duplicates and the latest track end."""
    stream = BytesIO(data)
    if _take(stream, 8) != b"MThd\x00\x00\x00\x06":
        raise ValueError("invalid SMF header")
    fmt, tracks, ppqn = struct.unpack(">HHH", _take(stream, 6))
    if fmt not in (0, 1) or not tracks or (fmt == 0 and tracks != 1) or not 0 < ppqn < 32768:
        raise ValueError("expected PPQN format 0 or 1")
    notes, meters, keys = [], {}, {}
    end_tick = 0
    for track in range(tracks):
        if _take(stream, 4) != b"MTrk":
            raise ValueError("missing SMF track")
        size = int.from_bytes(_take(stream, 4), "big")
        tick = _track(_take(stream, size), track, notes, meters, keys)
        end_tick = max(end_tick, tick)
    if stream.read(1) or not notes:
        raise ValueError("unexpected trailing data or empty SMF")
    notes.sort(key=lambda n: (n.start, n.pitch, n.track, n.channel))
    return Events(ppqn, notes,
                  [(tick, *value) for tick, value in sorted(meters.items())],
                  [(tick, *value) for tick, value in sorted(keys.items())],
                  end_tick, tracks)
