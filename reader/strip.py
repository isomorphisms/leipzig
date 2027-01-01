"""Compose the framebuffer glyphs, shared quarter clock and interval marks."""

from io import BytesIO

from PIL import Image

from digits import ALTERATION, OCTAVE, PAPER, SECONDARY, TIME
from rhythm import WIDTH


class StripBuffer:
    def __init__(self, masks):
        self.masks = masks
        self.pixels = bytearray()

    @property
    def height(self):
        return len(self.pixels) // WIDTH

    def extend(self, count):
        self.pixels.extend(bytes([PAPER]) * (WIDTH * count))

    def rect(self, x, y, width, height, gray):
        if not (0 <= x <= x + width <= WIDTH and 0 <= y <= y + height <= self.height):
            raise ValueError("line exceeds strip")
        data = bytes([gray]) * width
        for i in range(y, y + height):
            pos = i * WIDTH + x
            self.pixels[pos:pos + width] = data

    def stamp(self, x, y, size, symbol):
        mask = self.masks[size, symbol]
        x -= mask.width // 2
        y -= mask.height // 2
        if not (0 <= x <= WIDTH - mask.width and 0 <= y <= self.height - mask.height):
            raise ValueError("glyph exceeds strip")
        pos = y * WIDTH + x
        for row in mask.rows:
            # Fully blank side bearings may overlap on tightly set notes.
            l = len(row) - len(row.lstrip(b'\xfa'))
            r = len(row.rstrip(b'\xfa'))
            if r > l:
                if self.pixels[pos+l:pos+r].count(PAPER) != r-l:
                    raise ValueError(f"glyph collision at {x}, {y}")
                self.pixels[pos+l:pos+r] = row[l:r]
            pos += WIDTH

    def number(self, x, y, size, number):
        digits = str(abs(number))
        x -= 9 * (len(digits) - 1)
        if number < 0:
            self.rect(x-18, y-1, 8, 2, SECONDARY)
        for i, digit in enumerate(digits):
            self.stamp(x + 18 * i, y, size, digit)

    def encode(self):
        # The only codec step. Preserve the gray plane byte-for-byte, even
        # at the edges of the smallest digits. Android loads nodpi WebP.
        encoded = BytesIO()
        frame = Image.frombytes("L", (WIDTH, self.height), bytes(self.pixels))
        frame.save(encoded, format="WEBP", lossless=True, method=2)
        return encoded.getvalue()


def display_clock(frame, clock, ppqn):
    frame.extend(44)
    first = (clock.start - clock.bar_start + ppqn - 1) // ppqn
    for i, at in enumerate(range(clock.bar_start + first * ppqn, clock.end, ppqn), first + 1):
        x = clock.x(at)
        frame.number(x, 18, TIME, i)
        distance = clock.x(min(at + ppqn, clock.end)) - x
        if distance > 50:
            frame.rect(x+23, 17, distance-42, 2, 218)


def draw_lane(frame, lane, tonic, degrees, rests, clock):
    pitched = [(m, degrees[(m.note.pitch - tonic) % 12]) for m in lane if m.attack]
    # Compute both extents with the pitch offsets, including accidentals
    # above and the small octave below. One common translation for the row.
    if pitched:
        top = min(m.offset - m.size//2 - (28 if len(d) > 1 else 0) for m, d in pitched)
        bottom = max(m.offset + m.size//2 + 28 for m, _ in pitched)
        middle = frame.height + 7 - top
        frame.extend(bottom - top + 29)
        for mark, degree in pitched:
            x, y = mark.x, middle + mark.offset
            frame.stamp(x, y, mark.size, degree[-1])
            if len(degree) > 1:
                frame.stamp(x, y - mark.size//2 - 15, ALTERATION, degree[0])
            frame.number(x, y + mark.size//2 + 15, OCTAVE, mark.note.octave)
        rule = frame.height - 11
    else:
        # A full hold has no second digit. A truly silent part gets dots.
        frame.extend(48)
        rule = frame.height - 24
    for start, end in rests:
        x, stop = clock.x(start), clock.x(end)
        if stop - x < 6:
            # Even a one-tick release merits a dot. Put it just below the
            # time line when it cannot fit in the gap at this resolution.
            frame.rect(x-2, rule+4, 5, 4, SECONDARY)
        for dot in range(x+2, stop-3, 10):
            frame.rect(dot, rule-1, 4, 3, 155)
    for i, mark in enumerate(lane):
        x, stop = mark.x, mark.until
        # A solid stroke follows actual key-down time. Break before a
        # reattack. A hook on either cut edge means continuation.
        gap = 3 if i+1 < len(lane) and lane[i+1].x == stop else 0
        frame.rect(x, rule-1, max(1, stop - x - gap), 3, SECONDARY)
        if mark.attack:
            frame.rect(x, rule-5, 3, 7, SECONDARY)
        else:
            frame.rect(x-10, rule-1, 10, 3, SECONDARY)
            frame.rect(x-10, rule-7, 3, 8, SECONDARY)
        if mark.continues:
            frame.rect(stop-2, rule-1, 3, 8, SECONDARY)


def render(strip, signature, ppqn, masks):
    tonic, _, degrees = signature
    frame = StripBuffer(masks)
    display_clock(frame, strip.clock, ppqn)
    for part in strip.parts:
        start = frame.height
        for index, lane in enumerate(part.lanes or [[]]):
            draw_lane(frame, lane, tonic, degrees, part.rests if not index else (), strip.clock)
        frame.number(22, (frame.height + start) // 2, TIME, part.number)
        frame.rect(45, start + 6, 2, frame.height-start-12, 217)
        frame.extend(9)
    return frame
