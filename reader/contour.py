"""Lay out the Prelude for rough.framebuffer's continuous 5×7 alphabet."""
import subprocess

INK, GRAY = 0x33, 0x66
RISE = 1.875  # pixels per semitone at the 630-pixel design width


def midi(pitch):
    letter, accidental, octave = pitch[0], pitch[1:-1], int(pitch[-1])
    return 12 * (octave + 1) + "C D EF G A B".index(letter) + {"♭": -1, "": 0, "♯": 1}[accidental]


def degree(pitch):
    return pitch[1:-1] + str(1 + "CDEFGAB".index(pitch[0]))


def figures(bars, section_starts):
    """Keep a shared pitch origin within each section, including its bass."""
    for start, stop in zip(section_starts, section_starts[1:] + [36]):
        section = bars[start-1:stop-1]
        register = [midi(key) for number, _, _, keys, _ in section if number <= 32 for key in keys]
        for number, group, chord, keys, run in section:
            line = run[:8] if number <= 32 else run
            span = register if number <= 32 else list(map(midi, keys))
            yield number, notation(number, group, chord, line, min(span), max(span))


def notation(number, group, chord, notes, low, high):
    glyphs = []

    def text(s, x, y, scale, color=INK, advance=5.2):
        for ch in s:
            glyphs.append((ch, scale, x, y, color))
            x += advance*scale

    def key(name, cx, y):
        # Stack the accidental above the octave. The letter stays put.
        text(name[0], cx-20, y, 5)
        if name[1:-1]:
            text(name[1:-1], cx+4, y-4, 3)
        text(name[-1], cx+5, y+20, 3, GRAY)
        digits = degree(name)
        text(digits, cx-10*len(digits), y+48, 4, advance=5)

    pitch_span = (high-low)*RISE
    height = max(138, 104+round(pitch_span))
    text(f"Bar {number}", 0, 14, 3, GRAY)
    if number == 33:
        for index, (symbol, digits) in enumerate(zip(chord.split(" → "), group.split("→"))):
            text(symbol, 0, 56+index*height, 3)
            text(digits, 0, 91+index*height, 4)
        text("then", 0, 14+height, 3, GRAY)
    else:
        text(chord, 0, 56, 3)
        text(group, 0, 91, 4 if len(group) < 6 else 3)

    if number == 35:
        # All five attacks coincide. No staircase or repeat sign here.
        text("Together", 145, 12, 3, GRAY)
        for i, name in enumerate(notes):
            key(name, 166+i*110, 49)
            if i:
                text("+", 101+i*110, 61, 4, GRAY)
        return 630, 140, glyphs

    if number <= 32:
        # Two held starts, then the same three high attacks twice.
        centres = (156, 206, 279, 329, 379, 452, 502, 552)
        text("×2", 598, height/2-10.5, 3, GRAY)
    else:
        # The last two runs have sixteen distinct positions. Read both lines once.
        centres = (156, 213, 270, 327, 428, 485, 542, 599)
    for index, name in enumerate(notes):
        y = (height-76-pitch_span)/2 + RISE*(high-midi(name))
        key(name, centres[index % 8], y + height*(index//8))
    return 630, height*(len(notes)//8), glyphs


def rasterize(plan, renderer):
    width, height, glyphs = plan
    spec = f"{width} {height}\n" + "".join(
        f"{ord(c)} {s} {x} {y} {ink}\n" for c, s, x, y, ink in glyphs)
    return subprocess.run([renderer], input=spec.encode(), stdout=subprocess.PIPE, check=True).stdout


def engrave(bars, starts, renderer, destination):
    destination.mkdir(exist_ok=True)
    for number, plan in figures(bars, starts):
        image = rasterize(plan, renderer)
        file = destination / f"figure_{number:02}.png"
        subprocess.run(["convert", "pgm:-", "-strip", "-depth", "8", f"PNG:{file}"],
                       input=image, check=True)
        pixels = subprocess.check_output(["convert", file, "-depth", "8", "gray:-"])
        if pixels != image.split(b"\n", 3)[3]:
            raise ValueError(f"lossy conversion of bar {number}")
