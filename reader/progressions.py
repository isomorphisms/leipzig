"""Generate a grayscale Leipzig analysis edition and tab-separated evidence."""

from collections import Counter
import csv
from itertools import groupby
from pathlib import Path
import re
from shutil import copytree
import sys

from figures import find_figures, starting_keys
from harmony import analyse, catalogue
from pages import HERE, button, line, page

PACKAGE = "org.isomorphisms.leipzig.harmony"


def alternative(w, names):
    if not w.best or not w.uncertain or len(w.choices) < 2:
        return ""
    option = w.choices[1]
    if w.best.score - option.score > 80:
        return ""
    return option.symbol(names)


def pitch_name(piece, pitch):
    return piece.names[pitch % 12] + str(pitch // 12 - 1)


def keys(piece, notes):
    return " · ".join("+\u200b".join(pitch_name(piece, n.pitch) for n in group)
                      for _, group in groupby(notes, key=lambda n: n.start))


def details(piece, group, fresh):
    rows = []
    for w in group:
        alt = alternative(w, piece.names)
        prefix = "Low " + pitch_name(piece, w.low) if w.low is not None else "Rest"
        if alt:
            prefix += " · Also possible " + alt
        if w.best:
            outside = sorted(w.tones - set(w.best.tones))
            if outside:
                prefix += " · Outside " + " ".join(piece.names[pc] for pc in outside)
        row = keys(piece, [n for n in fresh if w.start <= n.start < w.end])
        rows.append(prefix + r"\n" + (row or "No new notes"))
    return r"\n".join(rows)


def opened_bar(piece, number):
    group = piece.chords[number-1]
    attacks = piece.bars[number-1][2]
    degrees = " → ".join(w.digits(piece.tonic) for w in group)
    chords = " → ".join(w.name(piece.names) for w in group)
    seed = starting_keys(piece.bars[number-1])
    if seed:
        chords += " · " + " ".join(pitch_name(piece, key) for key in seed)
    notes = details(piece, group, attacks)
    return f'''<LinearLayout style="@style/Roll" android:id="@+id/bar">
  <LinearLayout style="@style/Across">
    <TextView style="@style/Line.Small" android:layout_width="37dp" android:text="{number}"/>
    <LinearLayout android:orientation="vertical" android:layout_width="0dp" android:layout_weight="1"
        android:layout_height="wrap_content">
      {line(degrees, "Line.Harmony")}
      {line(chords, "Line.Small")}
    </LinearLayout>
  </LinearLayout>
  <TextView style="@style/Line.Detail" android:id="@+id/detail" android:text="{notes}"/>
</LinearLayout>
<View style="@style/Rule"/>'''


def render(piece, cues, home=False):
    entry = piece.row
    if home:
        nav = line("Leipzig", "Line.Brand") + button("library", "109 pieces")
    else:
        nav = button("back", "‹  Back") + line("BWV " + entry["bwv"], "Line.Brand")
    nav += button("guide", "Guide")
    body = [line(f'BWV {entry["bwv"]} · 1 = {piece.reference} · {entry["first_meter"]} opening', "Line.Small"),
            line(entry["title"], "Line.Title"),
            line("Tap a bar for notes.  ? tentative  ( ) heard only", "Line.Small")]
    if len(piece.events.keys) > 1:
        body.append(line("The reference stays fixed across key signatures.", "Line.Small"))
    by_bar = {start: (last, cue) for start, last, cue in cues}
    for number in range(1, len(piece.bars)+1):
        if number in by_bar:
            last, cue = by_bar[number]
            span = f"Bars {number}–{last}" if number != last else f"Bar {number}"
            body.append(line(f"{span} · {cue}", "Line.Section"))
        body.append(opened_bar(piece, number))
    body.extend([line("Source", "Line.Section"), line(entry["edition"], "Line.Small"),
                 line(entry["origin"] + " · " + entry["credit"], "Line.Small")])
    return page(nav, "\n".join(body))


def guide_page():
    nav = button("back", "‹  Back") + line("Leipzig", "Line.Brand")
    body = [
        line("Read the progression", "Line.Title"),
        line("Large digits group notes into one chord. Arrows mark changes within a bar. The letter name below gives a possible root. A slash gives the lowest key in that span."),
        line("Keep the upper notes", "Line.Section"),
        line("In BWV 846, bars 16–17 read 3461 → 2461. Repeat F A C F and drop the bass from E to D. Tap the two rows to compare them."),
        line("When the ear has a choice", "Line.Section"),
        line("A question mark flags competing readings, a bass outside the chord or weak support. Parentheses list only the pitch classes heard. A dash means silence. The automatic reading can miss a change or invent one."),
        line("The numbers", "Line.Section"),
        line("1 stays on the starting reference. Count against its major scale even in minor. For example, 1 ♭3 5 is minor. Accidentals are pitch shortcuts. MIDI omits the written spelling."),
        line("The notes", "Line.Section"),
        line("Tap a bar to see note starts. C4 is middle C. A plus joins notes struck together. Dots separate attacks. The analysis also counts held notes. Exact durations and fingerings are omitted."),
        line("Bars and voices", "Line.Section"),
        line("Bars count from the start of the MIDI and restart the grid at a meter change. A pickup can offset printed bar numbers. A track can carry several voices. A run cue may apply to just one part."),
    ]
    return page(nav, "\n".join(body))


def tabular(pieces, cues, out):
    counts = Counter()
    with (out/"Leipzig-harmony.tsv").open("w", encoding="utf-8", newline="") as target:
        write = csv.writer(target, delimiter="\t", lineterminator="\n").writerow
        write(["bwv", "title", "file", "one", "basis", "bar", "tick", "until_tick", "ppqn",
               "degrees", "chord", "lowest", "status", "alternative_root_and_quality",
               "sounding_pitch_classes", "outside_chord", "cue_until_bar", "cue", "starts_in_order"])
        for piece, labels in zip(pieces, cues, strict=True):
            by_bar = {start: (stop, cue) for start, stop, cue in labels}
            counts["scores"] += 1
            counts["bars"] += len(piece.bars)
            counts["cues"] += len(labels)
            counts["opening_only" if labels[0][2].startswith("No clear run") else "detected"] += 1
            for i, (group, bar) in enumerate(zip(piece.chords, piece.bars, strict=True), 1):
                for j, w in enumerate(group):
                    status = ("open" if w.tones else "silent") if not w.best else ("tentative" if w.uncertain else "proposed")
                    counts[status] += 1
                    r = piece.row
                    low = pitch_name(piece, w.low) if w.low is not None else ""
                    sounded = " ".join(piece.names[p] for p in sorted(w.tones))
                    extra = " ".join(piece.names[p] for p in sorted(w.tones - set(w.best.tones))) if w.best else ""
                    label = by_bar.get(i, ("", "")) if j == 0 else ("", "")
                    notes = [n for n in bar[2] if w.start <= n.start < w.end]
                    counts["attacks"] += len(notes)
                    write([r["bwv"], r["title"], r["path"], piece.reference, piece.source, i, w.start,
                           w.end, piece.events.ppqn, w.digits(piece.tonic), w.name(piece.names), low, status,
                           alternative(w, piece.names), sounded, extra, *label, keys(piece, notes).replace("\u200b", "")])
    return counts


def edition(out):
    """Keep this preview separately installable while the practice reader evolves."""
    res = out/"res"
    copytree(HERE/"res", res)
    for name in ("values/styles.xml", "drawable/leipzig.xml"):
        path = res/name
        colors = {"#143F37": "#333333", "#FFFEF9": "#FAFAFA", "#162222": "#333333",
                  "#141819": "#333333", "#4B5756": "#666666", "#DBE5E0": "#DDDDDD",
                  "#ECF3F0": "#EEEEEE", "#FFFFFF": "#FFFFFF"}
        text = re.sub(r"#[0-9A-Fa-f]{6}", lambda m: colors.get(m[0], "#444444"), path.read_text())
        path.write_text(text)
    manifest = (HERE/"AndroidManifest.xml").read_text().replace("org.isomorphisms.leipzig", PACKAGE)
    (out/"AndroidManifest.xml").write_text(manifest.replace('android:label="Leipzig"', 'android:label="Leipzig Harmony"'))
    src = HERE.parent/"examples/autogenerated/piano-reader/Leipzig.idric"
    (out/"src").mkdir()
    (out/"src/Leipzig.idric").write_text(src.read_text().replace("org.isomorphisms.leipzig", PACKAGE))
    return res/"layout"


def generate(executable, out):
    from pages import library
    entries = catalogue()
    pieces = analyse(entries, executable)
    cues = [find_figures(p.bars, p.tonic) for p in pieces]
    if not all(cues):
        raise ValueError("missing playing cues")
    counts = tabular(pieces, cues, out)
    if (counts["scores"], counts["attacks"]) != (109, 106215):
        raise ValueError(counts)
    folder = edition(out)
    for i, (piece, labels) in enumerate(zip(pieces, cues, strict=True)):
        (folder/f"score_{i:03}.xml").write_text(render(piece, labels), encoding="utf-8")
    (folder/"prelude.xml").write_text(render(pieces[0], cues[0], home=True), encoding="utf-8")
    choices = library(entries).replace(
        "Open a piece to read the notes in playing order. The Prelude in C also has a chord view on the opening page.",
        "Choose a piece for the progression, playing cues and notes.")
    (folder/"library.xml").write_text(choices, encoding="utf-8")
    (folder/"guide.xml").write_text(guide_page(), encoding="utf-8")
    print(counts)


if __name__ == "__main__":
    generate(sys.argv[1], Path(sys.argv[2]))
