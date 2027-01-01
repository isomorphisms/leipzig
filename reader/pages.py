"""Build the featured prelude and the catalogue around score_notes' MIDI pages."""

import csv
import re
from pathlib import Path
from shutil import copytree
from sys import argv
from xml.sax.saxutils import quoteattr

from score_notes import CATALOGUE, checked_attacks, generate, note_blocks, quarters, read_smf, wrap_chords

HERE = Path(__file__).resolve().parent
INK = {degree: color for group, color in [
    ("15", "#000000"), ("236", "#1854C6"), ("47", "#BF4C00")
] for degree in group}
MARK = {"135": "#93509B", "461": "#00856C", "572": "#B63750"}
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


def midi(pitch):
    letter, accidental, octave = pitch[0], pitch[1:-1], int(pitch[-1])
    return 12 * (octave + 1) + "C D EF G A B".index(letter) + {"♭": -1, "": 0, "♯": 1}[accidental]


def degree(pitch):
    return pitch[1:-1] + str(1 + "CDEFGAB".index(pitch[0]))


def colored(name):
    def paint(match):
        return f'<font fgcolor="{INK[match[0][-1]]}">{match[0]}</font>'
    return re.sub(r"[♭♯]?[1-7]", paint, name)


def group_mark(group):
    """Mark a written three-note group even if another degree precedes it."""
    tokens = re.findall(r"[♭♯]?[1-7]", group.split("→")[0])
    for start in range(len(tokens) - 2):
        triple = "".join(tokens[start:start + 3])
        if triple in MARK:
            return MARK[triple]
    return "#CDD7D2"


def pitches(row):
    return " ".join(row).translate(str.maketrans("2345", "₂₃₄₅"))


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


def supplied_jazz(directory, known):
    solos, songs = {}, {}
    if directory is None:
        return solos, songs
    for path in directory.iterdir():
        if path.suffix.lower() not in (".mid", ".midi"):
            continue
        solo = re.fullmatch(r"solo([0-9]+)", path.stem, re.I)
        song = re.fullmatch(
            r"(?:corea|(?:chick[ _-]+corea[ _-]+)?children['’]?s[ _-]+songs?(?:[ _-]+no\.?)?)"
            r"[ _-]*([0-9]{1,2})", path.stem, re.I)
        if not path.is_file():
            raise ValueError(f"{path.name}: expected a MIDI file")
        if solo and solo[1] in known:
            files, key = solos, solo[1]
        elif song and 1 <= int(song[1]) <= 20:
            files, key = songs, int(song[1])
        else:
            raise ValueError(f"{path.name}: use solo<ID>.mid or corea01.mid through corea20.mid")
        if key in files:
            raise ValueError(f"{path.name} and {files[key].name} select the same entry")
        files[key] = path
    if not solos and not songs:
        raise ValueError("no jazz MIDI files in the supplied directory")
    return solos, songs


def web_link(url):
    return (f'<TextView style="@style/Line.Small" android:autoLink="web" '
            f'android:minHeight="48dp" android:gravity="center_vertical" '
            f'android:text={quoteattr(url)}/>')


def corea_notes(ppqn, attacks):
    """Pair keys with expandable fixed-C degrees. Group by onset, never assume 4/4."""
    degrees = "1 ♯1 2 ♯2 3 4 ♯4 5 ♯5 6 ♯6 7".split()
    keys = list(quarters(ppqn, attacks))
    digits = list(quarters(ppqn, attacks, pitch_label=lambda pitch: degrees[pitch % 12]))
    for start in range(0, len(keys), 4):
        block = next(note_blocks(keys[start:start + 4]))
        detail = r"\n".join(wrap_chords(row.replace("  ", " ")) for row in digits[start:start + 4])
        yield (f'<LinearLayout style="@style/Roll" android:id="@+id/bar">\n'
               f'{block}\n'
               f'<TextView style="@style/Line.Detail" android:id="@+id/detail" '
               f'android:text={quoteattr(detail)}/>\n'
               f'</LinearLayout>\n<View style="@style/Rule"/>')


def corea_pages(files):
    with (HERE.parent / "jazz/children.tsv").open(encoding="utf-8") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    if [row["song"] for row in rows] != [str(i) for i in range(1, 21)]:
        raise ValueError("expected Children’s Songs 1–20 in order")
    nav = button("back", "‹  Back") + line("Chick Corea", "Line.Brand")
    index = [line("Children’s Songs", "Line.Title"),
             line(f"Notes for {len(files)} of 20" if files else "20 pieces · Catalogue only", "Line.Small"),
             line("ECM 1267 · Piano", "Line.Section"),
             line("Nos. 16 and 17 share track 16. Track 20 is the Addendum. "
                  "Times below are for the recording."),
             line("The MIDI listings for Nos. 19 and 20 include a band.", "Line.Small")]
    pages, seen = {}, {}
    for row in rows:
        number = int(row["song"])
        name = f"jazz_corea_{number:02}"
        length = row["ecm_track_length"]
        shared = " shared" if number in (16, 17) else ""
        recording = f"Track {row['ecm_track']} · {length}{shared}"
        suffix = " · Notes" if number in files else ""
        index.extend([button(name, f"No. {number} · {recording}{suffix}", "Tap.Piece"),
                      '<View style="@style/Rule"/>'])
        body = [line(f"Children’s Song No. {number}", "Line.Title"),
                line(f"ECM 1267 · {recording}", "Line.Small")]
        if number in (16, 17):
            body.append(line("The time covers Nos. 16 and 17 together.", "Line.Small"))
        if number in files:
            path = files[number]
            try:
                _, ppqn, attacks = read_smf(path.read_bytes(), omit_gm_drums=True)
            except ValueError as error:
                raise ValueError(f"{path.name}: {error}") from error
            signature = (ppqn, tuple(attacks))
            if signature in seen:
                raise ValueError(f"{path.name} repeats the notes for No. {seen[signature]}")
            seen[signature] = number
            body += [line(f"Notes · {len(attacks):,} starts", "Line.Section"),
                     line("Tap a group for degrees with C = 1. Numbers at left count quarters. "
                          "A plus joins simultaneous keys. A dot separates attacks. "
                          "All channels except GM percussion are combined.", "Line.Small")]
            body.extend(corea_notes(ppqn, attacks))
        else:
            body.append(line("No local MIDI in this build.", "Line.Section"))
        body += [line("Independent MIDI arrangement", "Line.Section"),
                 line(row["listed_instruments"]), web_link(row["midi_listing"])]
        pages[name] = page(nav, "\n".join(body))
    index += [line("Album and track times", "Line.Section"),
              web_link("https://ecmrecords.com/product/childrens-songs-chick-corea/")]
    pages["jazz_corea"] = page(nav, "\n".join(index))
    return pages


def jazz_pages(directory=None):
    with (HERE.parent / "jazz/solos.tsv").open(encoding="utf-8") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    ids = {row["solo_id"] for row in rows}
    expected = {str(i) for i in (*range(215, 235), *range(309, 328))}
    if len(rows) != len(expected) or ids != expected:
        raise ValueError("missing, duplicate or unexpected Weimar solo ID")
    files, songs = supplied_jazz(directory, ids)
    back = button("back", "‹  Back")
    index = [line("Davis & Coltrane", "Line.Title"),
             line(f"39 solos  ·  Notes for {len(files)}" if files
                  else "39 solos  ·  Catalogue only", "Line.Small"),
             line("Choose a solo for the album, time in the track and Weimar link.")]
    pages = corea_pages(songs)
    previous = None
    for row in rows:
        solo, player, title = row["solo_id"], row["performer"], row["title"]
        name = f"jazz_{solo}"
        if player != previous:
            index.append(line(player, "Line.Section"))
            previous = player
        suffix = " · Notes" if solo in files else ""
        index.append(button(name, f"{title} · {row['year']}{suffix}", "Tap.Piece"))
        index.append('<View style="@style/Rule"/>')
        notes = int(row["notes"])
        body = [line(title, "Line.Title"), line(f"{player} · {row['instrument']}"),
                line("Recording", "Line.Section"), line(f"{row['album']} · {row['year']}"),
                line(f"{row['position']} · {notes:,} notes"),
                line(f"Weimar Jazz Database · {solo}", "Line.Section"),
                web_link(row["source"])]
        if solo in files:
            _, ppqn, attacks = read_smf(files[solo].read_bytes())
            if len(attacks) != notes:
                raise ValueError(f"solo {solo}: expected {notes} note starts, got {len(attacks)}")
            body += [line("Notes", "Line.Section"),
                     line("Numbers count quarters in the MIDI. A dot separates note starts. "
                          "A plus joins simultaneous notes. C4 is middle C.", "Line.Small")]
            body.extend(note_blocks(list(quarters(ppqn, attacks))))
        else:
            body.append(line("This build has no MIDI for this solo.", "Line.Small"))
        pages[name] = page(back + line("Jazz", "Line.Brand"), "\n".join(body))
    pages["jazz"] = page(back + line("Jazz", "Line.Brand"), "\n".join(index))
    return pages


def library(entries, *, include_jazz=False):
    # The separate Harmony preview builds only the Bach layouts.
    nav = button("back", "‹  Back") + line("Library" if include_jazz else "Bach", "Line.Brand")
    body = []
    if include_jazz:
        body += [button("jazz_corea", "Chick Corea · Children’s Songs ›", "Tap.Piece"),
                 '<View style="@style/Rule"/>',
                 button("jazz", "Davis & Coltrane · 39 solos ›", "Tap.Piece"),
                 '<View style="@style/Rule"/>']
    prefix = "Bach · " if include_jazz else ""
    body += [line(f"{prefix}{len(entries)} pieces", "Line.Title"),
             line("Open a piece to read the notes in playing order. The Prelude in C also has a chord view on the opening page.")]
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
        line("The small number on the left counts bars. The large digits name the chord. Read the keys on the right from left to right."),
        line("One figure for 32 bars", "Line.Section"),
        line("Play C₄ E₄ G₄ C₅ E₅. Replay just G₄ C₅ E₅. Repeat those eight notes. Hold the low pair as the top notes move. C₄ is middle C."),
        line("Tap a bar to see its notes in order, four to a beat. Tap again to fold it up. The last chord sounds all at once."),
        line("The colors stay with the digits", "Line.Section"),
        line("@string/legend", "Line.Harmony"),
        line("1 is C throughout. A sharp or flat goes with the digit after it. The stripe marks a group of three, even inside a larger chord."),
        line("@string/marks", "Line.Harmony"),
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
        return "Strike all five together. Hold.\\n" + colored(" ".join(map(degree, run))) + " " + pitches(run)
    beats = []
    for start in range(0, 16, 4):
        section = run[start:start + 4]
        digits = colored(" ".join(map(degree, section)))
        beats.append(f"{digits}  {pitches(section)}")
    return "\\n".join(beats)


def prelude(entries):
    sections = {int(start): (name, tip) for start, name, tip in table("bach-groups.tsv")}
    nav = line("Leipzig", "Line.Brand") + button("library", "Library") + button("guide", "Guide")
    body = [line("J. S. BACH  ·  BWV 846  ·  1 = C", "Line.Small"),
            line("Prelude in C major", "Line.Title"),
            line("Climb five notes. Replay the top three. Do that twice per bar. Hold the low pair."),
            line("Tap a bar for every note. C₄ is middle C.", "Line.Small")]
    strings = {
        "legend": colored("1 2 3 4 5 6 7") + "\\nC D E F G A B",
        "marks": " ".join(f'<font fgcolor="{color}">▌</font>{colored(group)}' for group, color in MARK.items()),
        "pair": colored("461 → 462"),
    }
    for number, group, chord, keys, run in read_bars(entries[0]):
        if number in sections:
            title, tip = sections[number]
            body += [line(title, "Line.Section"), line(tip, "Line.Small")]
        mark = group_mark(group)
        strings[f"group_{number}"] = colored(group.replace("→", "→\\n"))
        strings[f"run_{number}"] = detail(number, run)
        if number <= 32:
            summary = pitches(keys[:2]) + " " + pitches(keys[2:])
        elif number == 35:
            summary = "Together\\n" + pitches(keys)
        else:
            cue = "Up to F, down to D" if number == 33 else "Leap to G, turn at F"
            summary = cue + "\\n" + pitches(keys[:2]) + " · " + pitches(keys[2:6]) + "\\n" + pitches(keys[6:11]) + "\\n" + pitches(keys[11:])
        body.append(f'''<LinearLayout style="@style/Roll" android:id="@+id/bar">
  <LinearLayout style="@style/Across">
    <TextView style="@style/Line.Small" android:layout_width="25dp" android:text="{number}"/>
    <View android:layout_width="4dp" android:layout_height="40dp" android:background="{mark}"/>
    <LinearLayout android:orientation="vertical" android:layout_width="99dp" android:paddingLeft="7dp"
        android:layout_height="wrap_content" android:paddingRight="3dp">
      {line(f"@string/group_{number}", "Line.Harmony")}
      {line(chord, "Line.Small")}
    </LinearLayout>
    {line(summary, "Line.Keys")}
  </LinearLayout>
  <TextView style="@style/Line.Detail" android:id="@+id/detail" android:text="@string/run_{number}"/>
</LinearLayout>
<View style="@style/Rule"/>''')
    body += [line("Franz Kroll · Leipzig, 1866 · pp. 3–4", "Line.Small"),
             button("score_000", "Read all 549 note starts  ›", "Tap.Piece")]
    values = "\n".join(f'  <string name="{name}" translatable="false">{value}</string>' for name, value in strings.items())
    return page(nav, "\n".join(body)), "<resources>\n" + values + "\n</resources>\n"


def build(destination, jazz_directory=None):
    jazz = jazz_pages(jazz_directory)
    entries = list(csv.DictReader(CATALOGUE.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    main, strings = prelude(entries)
    copytree(HERE / "res", destination)
    count, attacks = generate(destination)
    for name, content in jazz.items():
        (destination / "layout" / f"{name}.xml").write_text(content, encoding="utf-8")
    for name, content in [("layout/prelude", main), ("layout/library", library(entries, include_jazz=True)),
                          ("layout/guide", guide()), ("values/pitches", strings)]:
        (destination / f"{name}.xml").write_text(content, encoding="utf-8")
    print(f"{count} scores, {attacks} starts. BWV 846 matches all 549 attacks in 35 bars.")


if __name__ == "__main__":
    build(*map(Path, argv[1:]))
