"""Build Leipzig's scale-degree masters with rough.framebuffer on the host.

A path is a list of strokes in a 60 × 100 design box, each a sequence of
straight, quadratic or cubic segments. Keep intersecting strokes in one
coverage plane so joins receive ink exactly once. Pixel storage is one
gray byte per sample after the 8 × 8 framebuffer resolve.
"""

import csv
from dataclasses import dataclass
from pathlib import Path
import subprocess

PAPER = 250
INK, SECONDARY = 51, 102
SIZES = (24, 32, 40, 46, 52, 58, 65, 73, 80)
OCTAVE, TIME, ALTERATION = 20, 22, 23
# The first pair starts a stroke. Each following tuple ends one segment.
MASTERS = {
    '0': [[(30, 0), (69, 0, 69, 100, 30, 100), (-9, 100, -9, 0, 30, 0)]],
    '1': [[(10, 18), (34, 0), (34, 100)], [(12, 100), (56, 100)]],
    '2': [[(3, 23), (9, -9, 57, -8, 57, 23), (57, 39, 44, 51, 34, 62),
           (1, 100), (59, 100)]],
    '3': [[(5, 13), (17, -7, 55, -5, 55, 22), (55, 36, 45, 46, 25, 46)],
          [(25, 46), (44, 46, 59, 54, 59, 73), (59, 104, 17, 109, 2, 87)]],
    '4': [[(47, 100), (47, 0), (1, 68), (63, 68)]],
    '5': [[(55, 0), (9, 0), (5, 44), (26, 30, 58, 39, 58, 68),
           (58, 102, 19, 110, 2, 88)]],
    '6': [[(50, 0), (18, 12, 1, 42, 1, 69), (1, 110, 59, 110, 59, 69),
           (59, 32, 12, 29, 1, 63)]],
    '7': [[(1, 0), (59, 0), (16, 100)]],
    '8': [[(30, 47), (64, 35, 61, 0, 30, 0), (-1, 0, -4, 35, 30, 47),
           (72, 62, 65, 100, 30, 100), (-5, 100, -12, 62, 30, 47)]],
    '9': [[(10, 100), (42, 88, 59, 58, 59, 31), (59, -10, 1, -10, 1, 31),
           (1, 68, 48, 71, 59, 37)]],
    '♯': [[(22, 5), (12, 100)], [(51, 0), (41, 95)],
          [(1, 41), (62, 25)], [(-2, 75), (59, 59)]],
    '♭': [[(11, 0), (11, 100), (88, 62, 48, 27, 11, 59)]],
}


@dataclass(frozen=True)
class Mask:
    width: int
    height: int
    rows: tuple[bytes, ...]


def paths(symbols, size, color):
    """Render at the final pixel size. The gutter isolates adjacent masks."""
    weight = .15 if color == INK else .132
    scale = (size - 2) / (100 * (1 + weight))
    cell = 2 * round(.43 * size + 1)
    width, height = cell * len(symbols), size + 2
    pen = 100 * weight * scale
    lines = ["SUBPIXEL-PATH 1", f"canvas {width} {height} fffafafa",
             f"shape 1 ff{color:02x}{color:02x}{color:02x} 1 {pen:.7f}"]
    for index, symbol in enumerate(symbols):
        x = (index + .5) * cell - .5 - 30 * scale
        y = 1.5 + pen / 2
        for start, *segments in MASTERS[symbol]:
            for segment in segments:
                command = {2: "line", 4: "quad", 6: "cubic"}[len(segment)]
                points = start + segment
                coords = [v * scale + (y if i % 2 else x) for i, v in enumerate(points)]
                lines.append(command + " " + " ".join(f"{v:.7f}" for v in coords))
                start = segment[-2:]
    return "\n".join(lines + ["end", ""]), cell, width, height


def atlas(renderer: Path, directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    result = {}
    specs = [(s, '1234567', INK) for s in SIZES] + [
        (OCTAVE, '0123456789', SECONDARY), (TIME, '0123456789', SECONDARY),
        (ALTERATION, '♯♭', INK)]
    for size, symbols, color in specs:
        description, cell, width, height = paths(symbols, size, color)
        source, raster, metrics = [directory / f"glyphs-{size}.{ext}" for ext in ('txt', 'ppm', 'tsv')]
        source.write_text(description, encoding='ascii')
        subprocess.run([renderer, 'auto', source, raster, metrics], check=True)
        with metrics.open() as file:
            report, = csv.DictReader(file, delimiter='\t')
        if report['strategy'] not in ('quadratic-3x3', 'cubic-5x5') or int(report['worst_xor_bits']) > 2:
            raise ValueError("unqualified framebuffer resolve")
        header = f"P6\n{width} {height}\n255\n".encode('ascii')
        ppm = raster.read_bytes()
        gray = ppm[len(header)::3]
        if (not ppm.startswith(header) or len(ppm) != len(header) + 3 * width * height
                or gray != ppm[len(header)+1::3] or gray != ppm[len(header)+2::3]
                or min(gray) != color or max(gray) != PAPER or len(set(gray)) < 10):
            raise ValueError("invalid grayscale mask")
        for index, symbol in enumerate(symbols):
            rows = tuple(gray[pos:pos+cell] for pos in range(index * cell, len(gray), width))
            if (min(map(min, rows)) != color or min(rows[0] + rows[-1]) != PAPER
                    or any(row[0] != PAPER or row[-1] != PAPER for row in rows)):
                raise ValueError(f"empty or clipped {symbol} at {size}")
            result[size, symbol] = Mask(cell, height, rows)
    return result
