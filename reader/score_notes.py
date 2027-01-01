"""Generate offline Android score layouts from the checked Leipzig Bach catalogue."""

import argparse
import csv
import hashlib
import io
import struct
from itertools import groupby
from pathlib import Path
from xml.sax.saxutils import quoteattr

CATALOGUE = Path(__file__).resolve().parents[1] / "bach.tsv"
CATALOGUE_SHA256 = "0abec9d319829024f93091379961843ed0320851d0851c972a59f4f57dcf2ed6"
SCORES = 109
NOTE_ONS = 106_215
NAMES = "C C♯ D D♯ E F F♯ G G♯ A A♯ B".split()


def read_smf(data, *, omit_gm_drums=False):
    """SMF 0/1 PPQN subset adapted from Leipzig's inspect_smf.py track walk."""
    pos, end = 0, len(data)

    def take(length):
        nonlocal pos
        if pos + length > end:
            raise ValueError("truncated SMF event or chunk")
        pos += length
        return data[pos - length:pos]

    def varlen():
        value = 0
        for _ in range(4):
            byte = take(1)[0]
            value = 128 * value + (byte & 127)
            if byte < 128:
                return value
        raise ValueError("invalid SMF variable-length quantity")

    if take(8) != b"MThd\x00\x00\x00\x06":
        raise ValueError("invalid SMF header")
    fmt, tracks, ppqn = struct.unpack(">HHH", take(6))
    if fmt not in (0, 1) or not tracks or (fmt == 0 and tracks != 1) or not 0 < ppqn < 32768:
        raise ValueError("expected PPQN format 0 or 1")
    attacks = []
    for _ in range(tracks):
        if take(4) != b"MTrk":
            raise ValueError("missing SMF track")
        size = int.from_bytes(take(4), "big")
        end = pos + size
        if end > len(data):
            raise ValueError("truncated SMF track")
        tick = status = 0
        while pos < end:
            tick += varlen()
            if pos < end and data[pos] >= 128:
                status = take(1)[0]
            if status == 255:
                tag = take(1)[0]
                event = take(varlen())
                status = 0
                if tag == 47:
                    if event or pos != end:
                        raise ValueError("bad end of track")
                    break
            elif status in (240, 247):
                take(varlen())
                status = 0
            elif 128 <= status < 240:
                kind = status >> 4
                event = take(1 if kind in (12, 13) else 2)
                if max(event) >= 128:
                    raise ValueError("invalid SMF channel payload")
                if kind == 9 and event[1] and not (omit_gm_drums and status == 0x99):
                    attacks.append((tick, event[0]))
            else:
                raise ValueError("missing or unsupported SMF status")
        else:
            raise ValueError("missing end of track")
        end = len(data)
    if pos != end or not attacks:
        raise ValueError("unexpected trailing data or empty SMF")
    # Sort ties by register across all tracks. Keep repeated pitches.
    return tracks, ppqn, sorted(attacks)


def checked_attacks(row, data):
    if len(data) != int(row["bytes"]) or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError(f"{row['path']}: MIDI length or SHA-256 mismatch")
    tracks, ppqn, attacks = read_smf(data)
    pitches = [pitch for _, pitch in attacks]
    actual = tracks, ppqn, len(pitches), min(pitches), max(pitches)
    columns = "tracks ppqn note_ons lowest_midi_note highest_midi_note"
    if actual != tuple(int(row[key]) for key in columns.split()):
        raise ValueError(f"{row['path']}: track, PPQN, onset count or range mismatch")
    return ppqn, attacks


def pitch_name(midi):
    return NAMES[midi % 12] + str(midi // 12 - 1)


def quarters(ppqn, attacks, *, pitch_label=pitch_name):
    """One-based quarter windows. No rounding, deduplication or meter inference."""
    for number, window in groupby(attacks, key=lambda event: event[0] // ppqn + 1):
        groups = []
        for _, simultaneous in groupby(window, key=lambda event: event[0]):
            groups.append("+".join(pitch_label(pitch) for _, pitch in simultaneous))
        yield str(number) + "  " + " · ".join(groups)


def label(text, size, color="#162222", gap=8, face="sans-serif", spacing=2):
    # Android's resource compiler collapses ordinary repeated whitespace.
    literal = text.replace("'", "’").replace("  ", " ").replace("\n", r"\n")
    return (
        '      <TextView android:layout_width="match_parent" android:layout_height="wrap_content"\n'
        f'          android:textSize="{size}sp" android:textColor="{color}" android:fontFamily="{face}"\n'
        f'          android:layout_marginBottom="{gap}dp" android:lineSpacingExtra="{spacing}dp"\n'
        '          android:textDirection="ltr" android:breakStrategy="simple" android:hyphenationFrequency="none"\n'
        f'          android:text={quoteattr(literal)} />'
    )


def wrap_chords(line):
    """Let a narrow display break long simultaneous groups directly after +."""
    return line.replace("+", "+\u200b")


def note_blocks(lines):
    # Bound layout inflation and per-view height on narrow screens.
    for start in range(0, len(lines), 16):
        chunk = "\n".join(wrap_chords(line) for line in lines[start:start + 16])
        yield label(chunk, 17, gap=14, spacing=6)


def layout(row, lines):
    pieces = [
        '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android" style="@style/LeipzigPage">',
        '  <include layout="@layout/score_bar"/>',
        '  <ScrollView style="@style/LeipzigScroll">',
        '    <LinearLayout style="@style/LeipzigBody">',
        label(f"J. S. BACH  ·  BWV {row['bwv']}", 14, "#086853", 3, "sans-serif-medium"),
        label(row["title"], 24, face="sans-serif-medium"),
        label("C4 is middle C. Black keys use sharps.\n"
              "C4+E4 together · G4 next", 16, "#1854C6", 5, "sans-serif-medium"),
        label("Numbers count quarter notes from 1. Empty ones are skipped. "
              "Read note starts in order. Exact timing and note lengths are omitted.",
              14, "#4B5756", 14),
    ]
    pieces.extend(note_blocks(lines))
    pieces += [
        label(row["edition"] + "\n" + row["origin"] + " · " + row["credit"], 14, "#4B5756"),
        '    </LinearLayout>',
        '  </ScrollView>',
        '</LinearLayout>',
    ]
    return "\n".join(pieces) + "\n"


def generate(res, catalogue=CATALOGUE):
    source = catalogue.read_bytes()
    if hashlib.sha256(source).hexdigest() != CATALOGUE_SHA256:
        raise ValueError("bach.tsv SHA-256 mismatch, check editions and score ordering")
    rows = csv.DictReader(io.StringIO(source.decode("utf-8")), delimiter="\t")
    pages = []
    count = 0
    for row in rows:
        data = (catalogue.parent / row["path"]).read_bytes()
        ppqn, attacks = checked_attacks(row, data)
        count += len(attacks)
        pages.append(layout(row, list(quarters(ppqn, attacks))))
    if (len(pages), count) != (SCORES, NOTE_ONS):
        raise ValueError(f"unexpected totals: {len(pages)} scores and {count} starts")
    # All checks precede writing any pages.
    target = res / "layout"
    target.mkdir(parents=True, exist_ok=True)
    for index, xml in enumerate(pages):
        (target / f"score_{index:03d}.xml").write_text(xml, encoding="utf-8")
    return len(pages), count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("res", type=Path, help="Android resource directory")
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE)
    arguments = parser.parse_args()
    scores, notes = generate(arguments.res, arguments.catalogue)
    print(f"Generated {scores} layouts from {notes} verified note starts")
