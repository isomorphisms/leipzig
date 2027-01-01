"""Produce native Android pages and bounded grayscale strips for every Leipzig score."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from shutil import copytree, copyfile
import sys
from xml.sax.saxutils import quoteattr

from digits import atlas
from harmony import catalogue
from contour import engrave as engrave_chords
from pages import read_bars, table, button, guide, HERE, library, line, page, prelude
from rhythm import engrave, scale, MINOR, WIDTH
from score_notes import CATALOGUE, CATALOGUE_SHA256, NOTE_ONS, SCORES, checked_events, pitch_name
from strip import render

# Bound decoded pixels even if Android uses four bytes per gray pixel.
MAX_PIXELS = 2_400_000
MAX_STRIPS = 8


@dataclass(frozen=True)
class Panel:
    bar: int
    height: int
    body: str


def description(strip, ppqn):
    """Full intervals, including the original attack tick of a carried note."""
    c = strip.clock
    lines = [f"Ticks {c.start}–{c.end}    ·    {ppqn} per quarter"]
    for part in strip.parts:
        track, channel = part.voice
        lines.append(f"Part {part.number}   ·   Track {track+1}   ·   Channel {channel+1}")
        intervals = []
        for lane in part.lanes:
            for mark in lane:
                n = mark.note
                key = pitch_name(n.pitch)
                action = key if mark.attack else "Hold " + key
                intervals.append((n.start, -n.pitch, f"{action}    {n.start}–{n.end}    ({n.duration})"))
        intervals += [(a, 0, f"Rest    {a}–{b}") for a, b in part.rests]
        lines += [text for _, _, text in sorted(intervals)]
    return "\\n".join(lines).replace("    ", " ").replace("   ", " ")


def panel(index, strip, signature, ppqn, masks, images, generated):
    c = strip.clock
    title = f"Bar {c.bar}"
    if c.parts > 1:
        title += f"   ·   {c.part} of {c.parts}"
    name = f"b{index:03}_{c.bar:04}_{c.part}"
    frame = render(strip, signature, ppqn, masks)
    if frame.height > 2048:
        raise ValueError(f"{name} exceeds texture budget")
    digest = hashlib.sha256(frame.pixels).hexdigest()
    if digest in generated:
        name = generated[digest]
    else:
        generated[digest] = name
        (images / f"{name}.webp").write_bytes(frame.encode())
    detail = quoteattr(description(strip, ppqn))
    return Panel(c.bar, frame.height, f'''<LinearLayout style="@style/Roll" android:id="@+id/bar">
  {line(title, "Line.Strip")}
  <ImageView android:layout_width="match_parent" android:layout_height="wrap_content"
      android:adjustViewBounds="true" android:scaleType="fitCenter" android:src="@drawable/{name}"
      android:contentDescription="{title}. Tap for notes, holds and rests."/>
  <TextView style="@style/Line.Detail" android:id="@+id/detail" android:text={detail}/>
</LinearLayout>
<View style="@style/Rule"/>''')


def paginate(panels):
    sheets = []
    used = 0
    for item in panels:
        cost = item.height * WIDTH
        if cost > MAX_PIXELS:
            raise ValueError("one strip exceeds page budget")
        if not sheets or used + cost > MAX_PIXELS or len(sheets[-1]) == MAX_STRIPS:
            sheets.append([])
            used = 0
        sheets[-1].append(item)
        used += cost
    return sheets


def name_of(index, sheet=0):
    return f"score_{index:03}" + (f"_{sheet:03}" if sheet else "")


def spread(index, row, signature, sheets, position):
    sheet = sheets[position]
    nav = button("back", "‹  Back") + line(f'BWV {row["bwv"]}', "Line.Brand")
    if position:
        nav += button(name_of(index, position-1), "‹  Prev")
    if position + 1 < len(sheets):
        nav += button(name_of(index, position+1), "Next  ›")
    _, reference, degrees = signature
    mode = "natural minor" if degrees == MINOR else "major"
    body = [line(row["title"], "Line.Title"),
            line(f"1 = {reference}   ·   {mode}   ·   Page {position+1} of {len(sheets)}", "Line.Small")]
    if position == 0:
        body.append(line("Tap a bar for keys and exact ticks.", "Line.Small"))
    for item in sheet:
        body.append(item.body)
    if position + 1 < len(sheets):
        body.append(button(name_of(index, position+1), "Continue  ›", "Tap.Piece"))
    if position:
        body.append(button(name_of(index), "First page  ·  Bar index", "Tap.Piece"))
    elif len(sheets) > 2:
        body.append(line("Jump to a page", "Line.Section"))
        for idx, other in enumerate(sheets[1:], 1):
            a, b = other[0].bar, other[-1].bar
            label = f"Bar {a}" if a == b else f"Bars {a}–{b}"
            body.append(button(name_of(index, idx), f"{label}   ›", "Tap.Piece"))
    body += [line(row["edition"], "Line.Small"),
             line(row["origin"] + " · " + row["credit"], "Line.Small")]
    return page(nav, "\n".join(body))


def opening(sample):
    nav = line("Leipzig", "Line.Brand") + button("library", "109 pieces") + button("practice", "Practice")
    return page(nav, "\n".join([
        line("J. S. BACH     /     BWV 784     ·     4/4", "Line.Small"),
        line("Invention in A minor", "Line.Title"),
        line("1 = A   ·   Natural minor", "Line.Small"),
        sample.body,
        line("Three lengths of A", "Line.Section"),
        line("On beat 3, play both 1s together. Hold the lower A for two beats. Above it play 1 5 3 5 in sixteenths, then hold the last 1 for a quarter."),
        button("score_033", "Read BWV 784 from bar 1  ›", "Tap.Piece"),
        '<View style="@style/Rule"/>',
        line("Reading the rows", "Line.Section"),
        line("The top numbers count quarters. Strike aligned digits together. Larger digits last longer. The small number under each digit gives its octave. Middle C is C4."),
        line("Follow the solid line until release. A hook at an edge carries a note across the break. Dots mark a rest. Tap a bar for its start and release ticks. The number in parentheses is the duration.", "Line.Explain"),
        line("Each numbered part follows one MIDI track and channel. Stacked notes in a part share that source. A sharp or flat applies to the digit below it.", "Line.Explain"),
        line("More passages", "Line.Section"),
        button("score_030", "779    ·    A rest before the answer  ›", "Tap.Piece"),
        button("score_000", "846    ·    Hold two keys under a run  ›", "Tap.Piece"),
        button("score_004", "849    ·    Hold C♯ across two bars  ›", "Tap.Piece"),
    ]))


def generate(destination, renderer):
    if hashlib.sha256(CATALOGUE.read_bytes()).hexdigest() != CATALOGUE_SHA256:
        raise ValueError("unexpected Bach catalogue")
    rows = catalogue()
    masks = atlas(renderer, destination / "masks")
    res = destination / "res"
    copytree(HERE / "res", res)
    copyfile(HERE / "practice/practice.xml", res / "layout/practice.xml")
    images = res / "drawable-nodpi"
    images.mkdir()
    count = groups = panels = pages = continuations = rests = 0
    sample = None
    generated = {}
    for index, row in enumerate(rows):
        events = checked_events(row, (CATALOGUE.parent / row["path"]).read_bytes())
        signature = scale(row, events)
        items = []
        for strip in engrave(events):
            items.append(panel(index, strip, signature, events.ppqn, masks, images, generated))
            for mark in strip.marks():
                if mark.attack:
                    count += 1
                else:
                    continuations += 1
            rests += sum(len(p.rests) for p in strip.parts)
        groups += len({n.start for n in events.notes})
        if row["path"] == "bach/inventions/bwv784-invention.mid":
            sample, = (item for item in items if item.bar == 25)
            if index != 33:
                raise ValueError("featured score moved")
        sheets = paginate(items)
        panels += len(items)
        pages += len(sheets)
        for position in range(len(sheets)):
            content = spread(index, row, signature, sheets, position)
            (res / "layout" / (name_of(index, position) + ".xml")).write_text(content, encoding="utf-8")
    if sample is None or (len(rows), count, groups) != (SCORES, NOTE_ONS, 59_733):
        raise ValueError("catalogue or rendering drift")
    with (destination / "framebuffer.tsv").open("w", encoding="ascii") as record:
        for digest, name in generated.items():
            record.write(f"{name}\t{digest}\n")
    bars = read_bars(rows[0])
    chords, strings = prelude(rows, bars)
    starts = [int(row[0]) for row in table("bach-groups.tsv")]
    engrave_chords(bars, starts, destination / "engraver/contour", images)
    for name, content in [("layout/prelude", chords), ("layout/library", library(rows)),
                          ("layout/opening", opening(sample)), ("layout/guide", guide()),
                          ("values/pitches", strings)]:
        (res / f"{name}.xml").write_text(content, encoding="utf-8")
    print(f"{len(rows)} scores, {count} starts, {groups} onset groups, {continuations} carry-ins, "
          f"{rests} rest segments, {panels} strips, {len(generated)} images, {pages} score pages.")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
