#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

One editorial-cartoon picture, drawn from scratch with the standard
library only: a golden retriever planted proudly in the crater of a
sofa cushion that has exploded -- burst seam, popped springs, torn
fabric flaps, white stuffing drifting everywhere (including on the
dog) -- one paw raised in a solemn oath, halo tilted, eyes serenely
shut, wearing the calm of a creature who has never met this cushion.

The joke is carried by the sitting spot itself: dead centre of the
blast crater, chest out, while the evidence settles on his head.

Rendering: every shape is scanline-rasterised by hand on a 2048x2048
canvas and box-downsampled to a deterministic 1024x1024 entry.png.
No image libraries, no randomness without a fixed seed, no clock.
"""

import math
import os
import random
import struct
import sys
import zlib

SS = 2                      # supersampling factor
SIZE = 1024                 # final picture is SIZE x SIZE


def rgb(hex_text):
    """'#e8a33d' -> (232, 163, 61)."""
    h = hex_text.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- palette
WALL_TOP = rgb("#f7ead2")
WALL_BOT = rgb("#eed9b4")
FLOOR = rgb("#b9825a")
FLOOR_DARK = rgb("#9c6a45")
RUG = rgb("#a63d40")
RUG_EDGE = rgb("#7e2c30")
SOFA = rgb("#3f7d78")          # teal sofa, pops against golden fur
SOFA_DARK = rgb("#2f605c")
SOFA_LIGHT = rgb("#57938c")
CUSHION = rgb("#4c8a83")
CUSHION_IN = rgb("#e8dcc0")    # torn lining
FLUFF = rgb("#ffffff")
FLUFF_SHADE = rgb("#e9e2d2")
FUR = rgb("#e2a13e")
FUR_DARK = rgb("#c07f27")
FUR_LIGHT = rgb("#f4c56d")
CREAM = rgb("#fbe8c3")
INK = rgb("#33302a")
NOSE = rgb("#2b2320")
TONGUE = rgb("#e88ca0")
HALO = rgb("#f6c945")
SPRING = rgb("#8b8f96")
BANNER = rgb("#fff8ea")
BANNER_EDGE = rgb("#c0392b")


class Painter:
    """Tiny scanline rasteriser. Coordinates are in final-image units;
    everything is scaled by SS internally."""

    def __init__(self):
        self.w = self.h = SIZE * SS
        self.buf = bytearray(self.w * self.h * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(self.w - 1, int(round(x1)))
        if x1 < x0:
            return
        base = y * self.w * 3
        if alpha >= 0.999:
            self.buf[base + x0 * 3:base + (x1 + 1) * 3] = \
                bytes(col) * (x1 - x0 + 1)
        else:
            keep = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = base + x * 3
                self.buf[i] = int(self.buf[i] * keep + col[0] * alpha)
                self.buf[i + 1] = int(self.buf[i + 1] * keep + col[1] * alpha)
                self.buf[i + 2] = int(self.buf[i + 2] * keep + col[2] * alpha)

    # -- shapes (final-image coordinates) ------------------------------
    def rect(self, x, y, w, h, col, alpha=1.0):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x * SS, (x + w) * SS - 1, col, alpha)

    def vgrad(self, x, y, w, h, top, bottom):
        steps = int(h * SS)
        for i in range(steps):
            col = mix(top, bottom, i / max(1, steps - 1))
            self._span(int(y * SS) + i, x * SS, (x + w) * SS - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = (yy / SS - cy) / ry
            if abs(t) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def ring(self, cx, cy, rx, ry, thick, col, alpha=1.0,
             a0=0.0, a1=2 * math.pi):
        """Elliptical outline (full or arc), drawn as stamped dots."""
        steps = max(24, int(max(rx, ry) * 3))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                         thick, thick, col, alpha)

    def line(self, x0, y0, x1, y1, thick, col, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist * 2))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                          thick, thick, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        """Filled polygon via scanline edge intersections."""
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            hits = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    hits.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self._span(yy, hits[i] * SS, hits[i + 1] * SS, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        r = min(r, w / 2, h / 2)
        self.rect(x + r, y, w - 2 * r, h, col, alpha)
        self.rect(x, y + r, w, h - 2 * r, col, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, col, alpha)

    def cloud(self, cx, cy, r, col=FLUFF, shade=FLUFF_SHADE):
        """A puff of stuffing: overlapping circles, shaded underside."""
        blobs = [(0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.16, 0.7),
                 (-0.3, -0.34, 0.62), (0.34, -0.36, 0.66), (0, 0.34, 0.72)]
        for dx, dy, s in blobs:
            self.ellipse(cx + dx * r, cy + dy * r + r * 0.16,
                         r * s, r * s * 0.82, shade)
        for dx, dy, s in blobs:
            self.ellipse(cx + dx * r, cy + dy * r, r * s, r * s * 0.82, col)


# ------------------------------------------------------------------- font
# Minimal 5x7 bitmaps, only the glyphs the caption needs.
GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_text(p, cx, y, text, scale, col):
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    for ch in text:
        glyph = GLYPHS[ch]
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "#":
                    p.rect(x + col_i * scale, y + row_i * scale,
                           scale, scale, col)
        x += 6 * scale


# ------------------------------------------------------------------ scene
def spring(p, x, y, height, lean):
    """A popped sofa spring: a wobbling coil leaning out of the crater."""
    turns = 5
    pts = []
    for i in range(turns * 14 + 1):
        t = i / (turns * 14)
        ang = t * turns * 2 * math.pi
        pts.append((x + lean * t + 15 * math.cos(ang),
                    y - height * t + 5 * math.sin(ang)))
    for i in range(len(pts) - 1):
        p.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
               3.2, SPRING)
    p.ellipse(pts[-1][0], pts[-1][1], 6, 6, SPRING)


def torn_flap(p, base_x, base_y, tip_x, tip_y, width, col):
    """A triangle of ripped cushion fabric curling away from the burst."""
    mx, my = (base_x + tip_x) / 2, (base_y + tip_y) / 2
    dx, dy = tip_x - base_x, tip_y - base_y
    norm = max(1.0, math.hypot(dx, dy))
    px, py = -dy / norm * width, dx / norm * width
    p.poly([(base_x + px, base_y + py), (base_x - px, base_y - py),
            (tip_x, tip_y)], col)
    p.poly([(base_x + px * 0.55, base_y + py * 0.55),
            (base_x - px * 0.55, base_y - py * 0.55),
            (mx + dx * 0.18, my + dy * 0.18)], CUSHION_IN)
    # stitching along the burst edge
    for i in range(6):
        t = i / 5
        sx = base_x + px + (tip_x - base_x - px) * t
        sy = base_y + py + (tip_y - base_y - py) * t
        p.line(sx, sy, sx + 9, sy - 4, 2.0, BANNER_EDGE, 0.8)


def dog(p):
    """The accused. Sitting bolt upright, chest out, conscience clear."""
    cx = 512
    # tail sweeping out of the crater, wagging with pride
    for i in range(26):
        t = i / 25
        x = cx + 120 + 150 * t
        y = 742 - 96 * math.sin(t * math.pi * 0.85)
        p.ellipse(x, y, 30 - 13 * t, 24 - 10 * t,
                  mix(FUR, FUR_LIGHT, t))
    # haunches spread wide in the crater
    p.ellipse(cx - 128, 742, 104, 78, FUR)
    p.ellipse(cx + 128, 742, 104, 78, FUR)
    p.ellipse(cx - 150, 788, 74, 34, FUR_DARK)     # back paws
    p.ellipse(cx + 150, 788, 74, 34, FUR_DARK)
    for side in (-1, 1):                            # toe beans
        for k in range(3):
            p.ellipse(cx + side * 150 + (k - 1) * 30, 782, 11, 9, CREAM)
    # torso: a proud pear, cream chest bib
    p.ellipse(cx, 628, 138, 168, FUR)
    p.ellipse(cx, 648, 92, 140, CREAM)
    for i in range(7):                              # chest feathering
        y = 548 + i * 30
        p.line(cx - 34, y, cx, y + 20, 4.5, FUR_LIGHT, 0.85)
        p.line(cx + 34, y, cx, y + 20, 4.5, FUR_LIGHT, 0.85)
    # left foreleg planted straight down, paw flat on the evidence
    p.rrect(cx - 118, 640, 52, 150, 24, FUR)
    p.ellipse(cx - 92, 798, 44, 24, FUR_LIGHT)
    for k in range(3):
        p.line(cx - 112 + k * 20, 786, cx - 112 + k * 20, 804, 3, FUR_DARK)
    # right foreleg raised in a solemn oath
    p.line(cx + 104, 606, cx + 196, 478, 27, FUR)
    p.line(cx + 196, 478, cx + 214, 402, 24, FUR)
    p.ellipse(cx + 218, 382, 34, 42, FUR_LIGHT)     # oath paw
    for k in range(4):                              # spread toes
        ang = -0.9 + k * 0.55
        p.line(cx + 218, 356, cx + 218 + 34 * math.sin(ang),
               356 - 30 * math.cos(ang), 8.5, FUR_LIGHT)
        p.ellipse(cx + 218 + 36 * math.sin(ang), 354 - 32 * math.cos(ang),
                  9, 9, FUR_DARK)
    # neck ruff
    for k in range(9):
        ang = math.pi * (0.12 + 0.76 * k / 8)
        p.ellipse(cx + 108 * math.cos(ang), 512 + 52 * math.sin(ang),
                  34, 30, FUR_LIGHT)
    # ears: long, floppy, one flipped by the blast
    p.ellipse(cx - 118, 408, 46, 104, FUR_DARK)
    p.ellipse(cx - 112, 428, 30, 78, mix(FUR_DARK, FUR, 0.45))
    p.poly([(cx + 92, 322), (cx + 196, 268), (cx + 168, 392),
            (cx + 104, 430)], FUR_DARK)             # flipped ear
    p.poly([(cx + 108, 330), (cx + 176, 292), (cx + 156, 380)],
           mix(FUR_DARK, TONGUE, 0.35))
    # head
    p.ellipse(cx, 398, 124, 112, FUR)
    p.ellipse(cx, 352, 104, 72, mix(FUR, FUR_LIGHT, 0.35))
    # muzzle
    p.ellipse(cx, 462, 66, 50, CREAM)
    p.ellipse(cx, 436, 30, 21, NOSE)
    p.ellipse(cx - 10, 429, 10, 6, rgb("#6b5a52"))  # nose shine
    p.line(cx, 456, cx, 476, 4, INK)
    # the smirk: one corner lifted, the other serene
    p.ring(cx - 26, 468, 27, 17, 4.2, INK, 1.0, 0.15 * math.pi, 0.95 * math.pi)
    p.ring(cx + 30, 462, 27, 19, 4.2, INK, 1.0, 0.05 * math.pi, 0.8 * math.pi)
    p.ellipse(cx + 58, 478, 7, 5, INK)             # smirk dimple
    # tongue tip peeking, utterly unbothered
    p.ellipse(cx - 16, 492, 17, 22, TONGUE)
    p.line(cx - 16, 478, cx - 16, 504, 3, mix(TONGUE, BANNER_EDGE, 0.4))
    # eyes serenely shut; brows raised in wounded innocence
    for side in (-1, 1):
        ex = cx + side * 58
        p.ring(ex, 392, 25, 15, 5, INK, 1.0, 0.08 * math.pi, 0.92 * math.pi)
        p.ring(ex, 356, 27, 13, 5.5, FUR_DARK, 1.0,
               1.12 * math.pi, 1.88 * math.pi)
        p.ellipse(ex + side * 30, 424, 20, 12, TONGUE, 0.35)   # blush
    # halo, tilted by the explosion, still somehow earned
    for thick, col, alpha in ((11, HALO, 0.35), (6.5, HALO, 1.0)):
        steps = 90
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            x = cx - 8 + 86 * math.cos(a)
            y = 252 + 24 * math.sin(a) + 20 * math.cos(a)   # jaunty tilt
            p.ellipse(x, y, thick, thick * 0.62, col, alpha)
    p.line(cx + 62, 216, cx + 78, 198, 3.5, HALO)   # sparkle
    p.line(cx + 70, 206, cx + 70, 224, 3.5, HALO)


def scene():
    p = Painter()
    rng = random.Random(20261215)

    # room
    p.vgrad(0, 0, SIZE, 760, WALL_TOP, WALL_BOT)
    p.rect(0, 760, SIZE, SIZE - 760, FLOOR)
    for i in range(6):                              # floorboards
        y = 786 + i * 42
        p.line(0, y, SIZE, y, 2.5, FLOOR_DARK, 0.55)
    for x in (140, 420, 700, 920):
        p.line(x, 760, x - 60, SIZE, 2.5, FLOOR_DARK, 0.4)
    # picture frame on the wall, knocked crooked by the blast
    p.poly([(96, 108), (300, 84), (316, 248), (112, 272)], rgb("#8a5a33"))
    p.poly([(116, 126), (284, 106), (296, 232), (128, 252)], rgb("#dcebf2"))
    p.ellipse(206, 168, 34, 26, FUR)                # a very good boy, framed
    p.ellipse(206, 196, 40, 26, FUR)
    p.ellipse(186, 158, 12, 24, FUR_DARK)
    p.ellipse(226, 158, 12, 24, FUR_DARK)
    p.ellipse(206, 176, 9, 6, NOSE)
    # wall clock, stopped at the moment of the incident
    p.ellipse(856, 172, 66, 66, BANNER)
    p.ring(856, 172, 66, 66, 7, INK)
    for k in range(12):
        a = k * math.pi / 6
        p.line(856 + 52 * math.cos(a), 172 + 52 * math.sin(a),
               856 + 60 * math.cos(a), 172 + 60 * math.sin(a), 3, INK)
    p.line(856, 172, 856, 124, 5, INK)
    p.line(856, 172, 892, 196, 5, INK)
    p.ellipse(856, 172, 7, 7, BANNER_EDGE)
    # rug
    p.ellipse(512, 884, 452, 104, RUG_EDGE)
    p.ellipse(512, 878, 436, 96, RUG)
    p.ring(512, 878, 380, 76, 4, BANNER, 0.5)

    # sofa: back, arms, base
    p.rrect(96, 330, 832, 330, 56, SOFA_DARK)
    p.rrect(120, 306, 784, 330, 56, SOFA)
    for x in (150, 512, 874):                       # back cushions seams
        p.line(x, 330, x, 560, 4, SOFA_DARK, 0.7)
    for side_x in (84, 812):                        # rolled arms
        p.rrect(side_x, 470, 128, 330, 48, SOFA)
        p.ellipse(side_x + 64, 486, 66, 52, SOFA_LIGHT)
        p.ring(side_x + 64, 486, 40, 30, 5, SOFA_DARK, 0.8)
    p.rrect(120, 742, 784, 74, 26, SOFA_DARK)       # base rail
    for x in (176, 848):                            # little wooden feet
        p.poly([(x - 22, 812), (x + 22, 812), (x + 14, 852), (x - 14, 852)],
               rgb("#7a4c28"))
    # intact side cushions, smugly whole
    for x in (172, 670):
        p.rrect(x, 580, 182, 168, 34, CUSHION)
        p.rrect(x + 14, 594, 154, 140, 26, SOFA_LIGHT)
        p.ellipse(x + 91, 664, 12, 12, SOFA_DARK)   # button
    # the crime scene: exploded centre cushion crater, wide and unmissable
    p.ellipse(512, 706, 268, 132, SOFA_DARK)
    p.ellipse(512, 698, 252, 120, CUSHION_IN)
    p.ellipse(512, 706, 206, 94, mix(CUSHION_IN, FLUFF_SHADE, 0.6))
    # burst seam: jagged red stitching round the crater rim
    for i in range(44):
        a = 2 * math.pi * i / 44
        x = 512 + 256 * math.cos(a)
        y = 700 + 122 * math.sin(a)
        p.line(x, y, x + 13 * math.cos(a + 0.7), y + 13 * math.sin(a + 0.7),
               3, BANNER_EDGE, 0.85)
    # torn flaps curling outward
    torn_flap(p, 306, 644, 204, 530, 38, CUSHION)
    torn_flap(p, 718, 644, 826, 524, 38, CUSHION)
    torn_flap(p, 392, 796, 302, 878, 34, CUSHION)
    torn_flap(p, 638, 796, 730, 882, 34, CUSHION)
    # popped springs either side of the accused, tall and proud
    spring(p, 330, 706, 196, -46)
    spring(p, 694, 706, 214, 52)
    spring(p, 438, 724, 110, -16)
    # stuffing mounded in the crater, before the dog sits on it
    for cx, cy, r in ((368, 712, 52), (656, 712, 56), (512, 756, 64),
                      (428, 748, 48), (600, 750, 50)):
        p.cloud(cx, cy, r)

    dog(p)

    # evidence settling on the dog himself
    p.cloud(470, 290, 28)                           # fluff hat
    p.cloud(550, 298, 20)
    p.cloud(388, 470, 18)                           # on the ear tip
    p.cloud(512, 422, 12)                           # on the nose
    p.cloud(724, 356, 18)                           # on the oath paw
    p.cloud(420, 640, 24)                           # shoulder
    p.cloud(612, 700, 26)                           # haunch
    # fluff drift: everywhere, densest near the blast
    for _ in range(64):
        ang = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(150, 470)
        x = 512 + dist * math.cos(ang) * 1.08
        y = 620 + dist * math.sin(ang) * 0.78
        if 60 < x < 964 and 70 < y < 900:
            if 380 < x < 650 and 300 < y < 540:
                continue        # never cover the innocent face
            p.cloud(x, y, rng.uniform(9, 30))
    for _ in range(26):                             # floor drifts
        p.cloud(rng.uniform(50, 974), rng.uniform(820, 918),
                rng.uniform(12, 34))
    p.cloud(150, 452, 30)                           # on the sofa arms
    p.cloud(880, 440, 34)
    p.cloud(856, 120, 18)                           # on the clock
    p.cloud(212, 96, 16)                            # on the picture frame

    # caption banner
    p.rrect(72, 922, 880, 76, 20, BANNER_EDGE)
    p.rrect(80, 930, 864, 60, 15, BANNER)
    for x in range(104, 930, 30):                   # stitched border
        p.line(x, 938, x + 15, 938, 2.6, BANNER_EDGE, 0.75)
        p.line(x, 982, x + 15, 982, 2.6, BANNER_EDGE, 0.75)
    draw_text(p, 512, 947, "IT WAS LIKE THIS WHEN I GOT HERE.", 3.9, INK)
    return p


def downsample(p):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB."""
    out = bytearray(SIZE * SIZE * 3)
    src, sw = p.buf, p.w
    for y in range(SIZE):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        orow = y * SIZE * 3
        for x in range(SIZE):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            o = orow + 3 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] +
                          src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] +
                          src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb_bytes):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb_bytes[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    n = write_png(path, downsample(scene()))
    print(f"wrote {path} {SIZE}x{SIZE} {n} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
