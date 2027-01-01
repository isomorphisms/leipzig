"""Shared Android navigation, catalogue and the featured chord guide."""

import re
from pathlib import Path
from xml.sax.saxutils import quoteattr

from contour import midi, degree
from score_notes import CATALOGUE, checked_attacks

HERE = Path(__file__).resolve().parent
COLLECTIONS = {
    "wtc-1": "The Well-Tempered Clavier  ·  I",
    "wtc-2": "The Well-Tempered Clavier  ·  II",
    "inventions": "Two-part inventions",
    "keyboard": "Other keyboard music",
    "counterpoint": "The Musical Offering & The Art of Fugue",
    "cello": "Cello suites",
    "chorales": "Chorales and songs",
    "organ": "Organ music",
}


def table(name):
    return [row.split("\t") for row in (HERE / name).read_text(encoding="utf-8").splitlines()]


def degree_spans(name):
    """Keep accidentals with their digits and give all degrees the same ink."""
    return re.sub(r"[♭♯]?[1-7]", r'<font fgcolor="#333333">\g<0></font>', name)


def pitches(row):
    octave = str.maketrans("2345", "₂₃₄₅")
    return " ".join(f'{pitch[:-1]}<font fgcolor="#666666">{pitch[-1].translate(octave)}</font>'
                    for pitch in row)


def read_bars(entry):
    if entry["path"] != "bach/wtc-1/bwv846-prelude.mid":
        raise ValueError("expected the Kroll prelude first")
    resolution, attacks = checked_attacks(entry, (CATALOGUE.parent / entry["path"]).read_bytes())
    bars = []
    played = []
    for expected, (bar, group, chord, notes) in enumerate(table("bach-bars.tsv"), 1):
        number, keys = int(bar), notes.split()
        length = 16 if number in (33, 34) else 5
        if number != expected or len(keys) != length:
            raise ValueError(f"bad shape at bar {expected}")
        run = (keys + keys[2:]) * 2 if number <= 32 else keys
        for index, key in enumerate(run):
            tick = (number - 1) * 4 * resolution
            if number != 35:
                tick += index * resolution // 4
            played.append((tick, midi(key)))
        bars.append((number, group, chord, keys, run))
    if len(bars) != 35 or played != attacks:
        raise ValueError("BWV 846 reduction differs from the MIDI in pitch, attack time or order")
    return bars


def page(nav, content):
    return f'''<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android" style="@style/LeipzigPage">
  <LinearLayout style="@style/Across.Nav">{nav}</LinearLayout>
  <ScrollView style="@style/LeipzigScroll">
    <LinearLayout style="@style/LeipzigBody">
      {content}
    </LinearLayout>
  </ScrollView>
</LinearLayout>
'''


def line(text, style="Line"):
    return f'<TextView style="@style/{style}" android:text={quoteattr(text.replace(chr(39), "’"))}/>'


def button(name, title, style="Tap"):
    return f'<Button style="@style/{style}" android:id="@+id/{name}" android:text={quoteattr(title.replace(chr(39), "’"))}/>'


def library(entries, introduction="Tap a piece for its rhythm. Tap a bar for the notes and exact times."):
    nav = button("back", "‹  Back") + line("Bach", "Line.Brand")
    body = [line(f"{len(entries)} pieces", "Line.Title"),
            line(introduction)]
    previous = None
    for index, entry in enumerate(entries):
        group = entry["collection"]
        if group != previous:
            body.append(line(COLLECTIONS[group], "Line.Section"))
            previous = group
        body.append(button(f"score_{index:03}", f'BWV {entry["bwv"]} · {entry["title"]}', "Tap.Piece"))
        body.append('<View style="@style/Rule"/>')
    return page(nav, "\n".join(body))


def guide():
    nav = button("back", "‹  Back") + line("Leipzig", "Line.Brand")
    body = [
        line("Read a bar", "Line.Title"),
        line("The left column names the chord. Read the notes to its right in order. Each letter and the degree under it name the same key. Higher notes sit higher in the row. The small gray number is the octave."),
        line("One figure for 32 bars", "Line.Section"),
        line("In bar 1, start with middle C, then E. Hold both. Play G C E, then G C E again. Start the whole row again on beat 3."),
        line("1 3 · 5 1 3 · 5 1 3  ×2", "Line.Harmony"),
        line("The gaps show the groups. All eight notes start one sixteenth apart. Tap a bar to see four notes per beat. Tap again to fold it up."),
        line("Read both lines of bars 33 and 34 once. The five notes of bar 35 sound together."),
        line("Scale degrees in C major", "Line.Section"),
        line("@string/legend", "Line.Harmony"),
        line("1 is C throughout. A sharp or flat comes after its letter and before its degree."),
        line("How close are two chords?", "Line.Section"),
        line("@string/pair", "Line.Harmony"),
        line("Keep F and A. Let C rise to D. The second chord can also be written 246. Putting D in the bass changes how it sounds."),
        line("In bars 16–17 keep F A C F and drop E to D. In bar 23 play the passing C even though it is outside the chord."),
        line("Source", "Line.Section"),
        line("J. S. Bach, The Well-Tempered Clavier I, Prelude in C major. Franz Kroll, Bach-Gesellschaft XIV (1866), pp. 3–4. The harmonies are editorial."),
    ]
    return page(nav, "\n".join(body))


def detail(number, run):
    if number == 35:
        return "Strike all five together. Hold.\\n" + degree_spans(" ".join(map(degree, run))) + " " + pitches(run)
    beats = []
    for start in range(0, 16, 4):
        section = run[start:start + 4]
        digits = degree_spans(" ".join(map(degree, section)))
        beats.append(f"{digits}  {pitches(section)}")
    return "\\n".join(beats)


def prelude(entries, bars=None):
    sections = {int(start): (name, tip) for start, name, tip in table("bach-groups.tsv")}
    nav = button("back", "‹  Back") + button("library", "109 pieces") + button("guide", "Guide")
    body = [line("J. S. BACH  ·  BWV 846  ·  1 = C", "Line.Small"),
            line("Prelude in C major", "Line.Title"),
            line("In bars 1–32, play each row twice. Hold the first two keys through both groups of three."),
            line("Tap a bar for all four beats. C4 is middle C.", "Line.Small")]
    strings = {
        "legend": degree_spans("1 2 3 4 5 6 7") + "\\nC D E F G A B",
        "pair": degree_spans("461 → 462"),
    }
    for number, group, chord, keys, run in (bars if bars is not None else read_bars(entries[0])):
        if number in sections:
            title, tip = sections[number]
            body += [line(title, "Line.Section"), line(tip, "Line.Small")]
        strings[f"run_{number}"] = detail(number, run)
        if number == 33:
            body.append(line("In bars 33 and 34, hold the first two keys through both lines. Play each line once.", "Line.Small"))
        how = "Play twice" if number <= 32 else "Play together" if number == 35 else "Play once"
        notes = run[:8] if number <= 32 else run
        label = f"Bar {number}. {chord}, chord {group}. {how}. " + ", ".join(notes)
        body.append(f'''<LinearLayout style="@style/Roll" android:id="@+id/bar">
  <ImageView android:layout_width="match_parent" android:layout_height="wrap_content"
      android:adjustViewBounds="true" android:scaleType="fitCenter"
      android:src="@drawable/figure_{number:02}" android:contentDescription={quoteattr(label)}/>
  <TextView style="@style/Line.Detail" android:id="@+id/detail" android:text="@string/run_{number}"/>
</LinearLayout>
<View style="@style/Rule"/>''')
    body += [line("Franz Kroll · Leipzig, 1866 · pp. 3–4", "Line.Small"),
             button("score_000", "Read the rhythm of all 549 notes  ›", "Tap.Piece")]
    values = "\n".join(f'  <string name="{name}" translatable="false">{value}</string>' for name, value in strings.items())
    return page(nav, "\n".join(body)), "<resources>\n" + values + "\n</resources>\n"
