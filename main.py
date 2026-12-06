#!/usr/bin/env python3
"""Mochi — a ginger kitten portrait, drawn entirely in code.

Entry for make.fun's "Cutest Cat Photo Contest"
(u-mfnakmal-cutest-cat-photo-contest-a8f65d39).

The program renders a 1024x1024 illustration of a wide-eyed ginger
kitten (big glossy eyes, pink toe beans, a butterfly on one ear, a
little heart) and writes it to /output/entry.png, the path the
competition's gate scorer reads. Pure standard library: no network,
no third-party packages, deterministic output — the same bytes on
every run.

Run locally:  python3 main.py            (writes /output/entry.png)
  or:  ENTRY_OUTPUT=output/entry.png python3 main.py
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image, square, per the gate
SS = 2               # supersample factor (anti-aliasing)
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
CREAM_BG_TOP = (255, 233, 201)
CREAM_BG_BOT = (255, 211, 163)
SUN_GLOW = (255, 246, 216)
RUG = (251, 227, 194)
RUG_RING = (239, 192, 138)
GINGER = (246, 168, 94)
GINGER_DARK = (224, 138, 60)
GINGER_DEEP = (205, 118, 45)
CREAM = (255, 241, 220)
PINK_EAR = (247, 168, 184)
PINK_NOSE = (242, 125, 141)
PINK_BEAN = (244, 154, 193)
PINK_BLUSH = (248, 150, 170)
BROWN_LINE = (138, 90, 59)
WHISKER = (201, 138, 90)
IRIS = (176, 122, 42)
PUPIL = (43, 27, 18)
WHITE = (255, 255, 255)
SKY = (127, 200, 248)
HEART = (242, 109, 125)
FRAME = (255, 248, 236)
DARK_BODY = (60, 42, 32)

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)


def _row_span(y, x0, x1, color):
    """Fill buf row y, columns [x0, x1), with a flat colour (fast path)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    r, g, b = color
    start = (y * W + x0) * 3
    buf[start:(y * W + x1) * 3] = bytes((r, g, b)) * (x1 - x0)


def _blend_span(y, x0, x1, color, alpha):
    """Alpha-blend a flat colour over buf row y, columns [x0, x1)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    r, g, b = color
    inv = 1.0 - alpha
    base = (y * W + x0) * 3
    for i in range(x1 - x0):
        o = base + i * 3
        buf[o] = int(buf[o] * inv + r * alpha)
        buf[o + 1] = int(buf[o + 1] * inv + g * alpha)
        buf[o + 2] = int(buf[o + 2] * inv + b * alpha)


def _sx(v):
    """1024-space coordinate -> supersampled buffer coordinate."""
    return int(round(v * SS))


def fill_circle(cx, cy, r, color):
    cx, cy, r = _sx(cx), _sx(cy), _sx(r)
    for y in range(cy - r, cy + r + 1):
        dy = y - cy
        dx = int(math.sqrt(max(0, r * r - dy * dy)))
        _row_span(y, cx - dx, cx + dx + 1, color)


def blend_circle(cx, cy, r, color, alpha):
    cx, cy, r = _sx(cx), _sx(cy), _sx(r)
    for y in range(cy - r, cy + r + 1):
        dy = y - cy
        dx = int(math.sqrt(max(0, r * r - dy * dy)))
        _blend_span(y, cx - dx, cx + dx + 1, color, alpha)


def fill_ellipse(cx, cy, rx, ry, color):
    cx, cy, rx, ry = _sx(cx), _sx(cy), _sx(rx), _sx(ry)
    for y in range(cy - ry, cy + ry + 1):
        dy = y - cy
        t = 1.0 - (dy * dy) / float(ry * ry)
        if t < 0:
            continue
        dx = int(rx * math.sqrt(t))
        _row_span(y, cx - dx, cx + dx + 1, color)


def blend_ellipse(cx, cy, rx, ry, color, alpha):
    cx, cy, rx, ry = _sx(cx), _sx(cy), _sx(rx), _sx(ry)
    for y in range(cy - ry, cy + ry + 1):
        dy = y - cy
        t = 1.0 - (dy * dy) / float(ry * ry)
        if t < 0:
            continue
        dx = int(rx * math.sqrt(t))
        _blend_span(y, cx - dx, cx + dx + 1, color, alpha)


def fill_polygon(points, color):
    """Scanline fill; points are (x, y) in 1024-space."""
    pts = [(_sx(x), _sx(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(min(ys), max(ys) + 1):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if y1 == y2:
                continue
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row_span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])) + 1, color)


def stroke_line(x1, y1, x2, y2, width, color):
    """A thick straight line, stamped as circles along its length."""
    x1, y1, x2, y2 = _sx(x1), _sx(y1), _sx(x2), _sx(y2)
    length = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(length / max(1, width // 2)) + 1)
    r = max(1, width // 2)
    for i in range(steps + 1):
        t = i / steps
        cx = int(x1 + (x2 - x1) * t)
        cy = int(y1 + (y2 - y1) * t)
        for y in range(cy - r, cy + r + 1):
            dy = y - cy
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            _row_span(y, cx - dx, cx + dx + 1, color)


def polyline(points, width, color):
    for i in range(len(points) - 1):
        stroke_line(points[i][0], points[i][1],
                    points[i + 1][0], points[i + 1][1], width, color)


def sparkle(cx, cy, size, color):
    """A tiny four-point star."""
    fill_polygon([(cx, cy - size), (cx + size * 0.28, cy - size * 0.28),
                  (cx + size, cy), (cx + size * 0.28, cy + size * 0.28),
                  (cx, cy + size), (cx - size * 0.28, cy + size * 0.28),
                  (cx - size, cy), (cx - size * 0.28, cy - size * 0.28)],
                 color)


# ---------------------------------------------------------------- scene
def draw():
    # Warm vertical-gradient background.
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(CREAM_BG_TOP[i] + (CREAM_BG_BOT[i] - CREAM_BG_TOP[i]) * t)
                  for i in range(3))
        _row_span(y, 0, W, c)

    # Soft sun glow, top left, and a few pale dots.
    fill_circle(180, 170, 150, SUN_GLOW)
    fill_circle(880, 120, 46, SUN_GLOW)
    fill_circle(120, 830, 34, SUN_GLOW)
    fill_circle(920, 830, 28, SUN_GLOW)

    # Rug the kitten sits on.
    fill_ellipse(512, 940, 430, 95, RUG)
    fill_ellipse(512, 940, 380, 72, RUG_RING)
    fill_ellipse(512, 940, 360, 62, RUG)

    # Tail, curled up on the kitten's left (viewer's right): one smooth
    # quadratic curve, tapering towards the darker tip.
    p0, p1, p2 = (690, 890), (890, 850), (835, 625)
    for s in range(41):
        t = s / 40
        cx = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        cy = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        fill_circle(cx, cy, 44 - 14 * t, GINGER)
    fill_circle(p2[0], p2[1], 30, GINGER_DARK)  # darker tail tip

    # Body and cream belly.
    fill_ellipse(512, 770, 250, 185, GINGER)
    fill_ellipse(512, 810, 145, 105, CREAM)

    # Ears (outer ginger, inner pink).
    fill_polygon([(318, 318), (330, 168), (452, 272)], GINGER)
    fill_polygon([(706, 318), (694, 168), (572, 272)], GINGER)
    fill_polygon([(340, 286), (348, 206), (420, 262)], PINK_EAR)
    fill_polygon([(684, 286), (676, 206), (604, 262)], PINK_EAR)

    # Head, with cheek tufts.
    fill_circle(296, 470, 42, GINGER)
    fill_circle(728, 470, 42, GINGER)
    fill_circle(512, 430, 228, GINGER)

    # Forehead tabby stripes.
    fill_polygon([(498, 216), (526, 216), (524, 282), (500, 282)], GINGER_DARK)
    fill_polygon([(452, 224), (476, 232), (466, 292), (446, 282)], GINGER_DARK)
    fill_polygon([(572, 224), (548, 232), (558, 292), (578, 282)], GINGER_DARK)

    # Eyes: big, glossy, amber.
    for ex in (425, 599):
        fill_ellipse(ex, 432, 58, 66, WHITE)
        fill_circle(ex, 438, 36, IRIS)
        fill_circle(ex, 440, 19, PUPIL)
        fill_circle(ex - 13, 420, 13, WHITE)
        fill_circle(ex + 15, 454, 5, WHITE)

    # Blush.
    blend_ellipse(360, 545, 42, 26, PINK_BLUSH, 0.38)
    blend_ellipse(664, 545, 42, 26, PINK_BLUSH, 0.38)

    # Nose and little "w" mouth (two soft upward curls).
    fill_polygon([(484, 505), (540, 505), (512, 538)], PINK_NOSE)
    fill_circle(502, 512, 4, (255, 255, 255))
    polyline([(512, 540), (502, 558), (488, 566), (474, 558)], 7, BROWN_LINE)
    polyline([(512, 540), (522, 558), (536, 566), (550, 558)], 7, BROWN_LINE)

    # Whiskers.
    for (x1, y1, x2, y2) in [(330, 505, 205, 480), (328, 535, 210, 535),
                             (332, 565, 215, 590)]:
        stroke_line(x1, y1, x2, y2, 5, WHISKER)
        stroke_line(1024 - x1, y1, 1024 - x2, y2, 5, WHISKER)

    # Front paws with pink toe beans.
    for px in (425, 599):
        fill_ellipse(px, 890, 75, 58, CREAM)
        fill_ellipse(px, 902, 16, 12, PINK_BEAN)
        fill_ellipse(px - 26, 878, 9, 11, PINK_BEAN)
        fill_ellipse(px + 26, 878, 9, 11, PINK_BEAN)

    # Butterfly resting on the left ear.
    fill_circle(318, 148, 24, SKY)
    fill_circle(352, 148, 24, SKY)
    fill_circle(322, 182, 14, SKY)
    fill_circle(348, 182, 14, SKY)
    fill_ellipse(335, 165, 6, 18, DARK_BODY)
    stroke_line(330, 148, 318, 122, 4, DARK_BODY)
    stroke_line(340, 148, 352, 122, 4, DARK_BODY)

    # Little heart, top right, and sparkles.
    fill_circle(812, 168, 20, HEART)
    fill_circle(848, 168, 20, HEART)
    fill_circle(830, 180, 14, HEART)
    fill_polygon([(796, 182), (864, 182), (830, 228)], HEART)
    sparkle(880, 260, 14, (255, 214, 130))
    sparkle(140, 300, 11, (255, 214, 130))
    sparkle(905, 470, 10, (255, 214, 130))

    # Thin cream photo frame.
    for x0, x1 in [(20, 1004)]:
        _row_span(_sx(20), _sx(x0), _sx(x1), FRAME)
        _row_span(_sx(1004), _sx(x0), _sx(x1), FRAME)
    for y in range(_sx(20), _sx(1004) + 1):
        _row_span(y, _sx(20), _sx(32), FRAME)
        _row_span(y, _sx(992), _sx(1004), FRAME)


# ---------------------------------------------------------------- PNG out
def downsample():
    """2x2 box average of the supersampled buffer -> 1024x1024 RGB."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            acc = [0, 0, 0]
            for dy in (0, 1):
                for dx in (0, 1):
                    o = ((y * SS + dy) * W + (x * SS + dx)) * 3
                    acc[0] += buf[o]
                    acc[1] += buf[o + 1]
                    acc[2] += buf[o + 2]
            o = (y * SIZE + x) * 3
            out[o] = acc[0] // 4
            out[o + 1] = acc[1] // 4
            out[o + 2] = acc[2] // 4
    return out


def write_png(path, rgb):
    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    draw()
    rgb = downsample()
    n = write_png(out_path, rgb)
    print(f"wrote {out_path}: {SIZE}x{SIZE}, {n} bytes "
          f"({'OK' if n <= 1048576 else 'OVER 1 MiB!'})")


if __name__ == "__main__":
    main()
