#!/usr/bin/env python3
"""SNOOZE BUTTON - a wordless Christmas Eve picture.

Santa's reindeer is fast asleep in the snow in front of the waiting
sleigh, harness half on: the collar and chest strap are buckled with
their bells, the second strap trails loose and unbuckled across the
snow, and the reins sag slack. One front hoof rests squarely on the
alarm clock's snooze button while it rings beside his ear. Santa sits
in the sleigh among the presents, arms crossed, waiting.

Pure standard library: the scene is rasterised by hand at double size
(supersampling for smooth edges), box-downsampled to 1024x1024 and
written with a small hand-rolled PNG encoder. No third-party imports,
no network, no fonts, no letters anywhere in the picture.
"""

import math
import os
import random
import struct
import zlib

SS = 2                 # supersampling factor
W = 1024 * SS          # internal canvas is 2048x2048
H = 1024 * SS
OUT = "/output/entry.png"

buf = bytearray(W * H * 3)


def _blend(i, r, g, b, a):
    if a >= 1.0:
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b
    elif a > 0.0:
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + r * a)
        buf[i + 1] = int(buf[i + 1] * ia + g * a)
        buf[i + 2] = int(buf[i + 2] * ia + b * a)


def rect(x0, y0, x1, y1, col, a=1.0):
    r, g, b = col
    xa, xb = max(0, int(x0 * SS)), min(W, int(x1 * SS))
    ya, yb = max(0, int(y0 * SS)), min(H, int(y1 * SS))
    for y in range(ya, yb):
        base = y * W * 3
        for x in range(xa, xb):
            _blend(base + x * 3, r, g, b, a)


def ellipse(cx, cy, rx, ry, col, rot=0.0, a=1.0):
    """Filled (optionally rotated) ellipse, coords in 1024-space."""
    r, g, b = col
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
    eyt = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
    xa = max(0, int((cx - ext) * SS))
    xb = min(W - 1, int((cx + ext) * SS))
    ya = max(0, int((cy - eyt) * SS))
    yb = min(H - 1, int((cy + eyt) * SS))
    irx, iry = 1.0 / (rx * rx), 1.0 / (ry * ry)
    for py in range(ya, yb + 1):
        dy = (py + 0.5) / SS - cy
        base = py * W * 3
        for px in range(xa, xb + 1):
            dx = (px + 0.5) / SS - cx
            u = dx * cr + dy * sr
            v = -dx * sr + dy * cr
            if u * u * irx + v * v * iry <= 1.0:
                _blend(base + px * 3, r, g, b, a)


def circle(cx, cy, rad, col, a=1.0):
    ellipse(cx, cy, rad, rad, col, 0.0, a)


def ring(cx, cy, rad, width, col, a=1.0, a0=0.0, a1=2 * math.pi):
    """Stroked circle / arc, drawn as a chain of small discs."""
    span = a1 - a0
    steps = max(8, int(abs(span) * rad / max(2.0, width * 0.35)))
    for i in range(steps + 1):
        t = a0 + span * i / steps
        circle(cx + rad * math.cos(t), cy + rad * math.sin(t),
               width / 2.0, col, a)


def poly(points, col, a=1.0):
    """Filled polygon via scanline even-odd fill."""
    r, g, b = col
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    ya, yb = max(0, int(min(ys))), min(H - 1, int(max(ys)))
    n = len(pts)
    for py in range(ya, yb + 1):
        yc = py + 0.5
        nodes = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        base = py * W * 3
        for k in range(0, len(nodes) - 1, 2):
            xa = max(0, int(nodes[k]))
            xb = min(W - 1, int(nodes[k + 1]))
            for px in range(xa, xb + 1):
                _blend(base + px * 3, r, g, b, a)


def capsule(p1, p2, width, col, a=1.0):
    """Thick line segment with round caps."""
    r, g, b = col
    x1, y1 = p1
    x2, y2 = p2
    hw = width / 2.0
    xa = max(0, int((min(x1, x2) - hw) * SS))
    xb = min(W - 1, int((max(x1, x2) + hw) * SS))
    ya = max(0, int((min(y1, y2) - hw) * SS))
    yb = min(H - 1, int((max(y1, y2) + hw) * SS))
    dx, dy = x2 - x1, y2 - y1
    len2 = dx * dx + dy * dy or 1.0
    hw2 = hw * hw
    for py in range(ya, yb + 1):
        yy = (py + 0.5) / SS
        base = py * W * 3
        for px in range(xa, xb + 1):
            xx = (px + 0.5) / SS
            t = ((xx - x1) * dx + (yy - y1) * dy) / len2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            ex = xx - (x1 + t * dx)
            ey = yy - (y1 + t * dy)
            if ex * ex + ey * ey <= hw2:
                _blend(base + px * 3, r, g, b, a)


def bezier(p0, p1, p2, p3, width, col, a=1.0, steps=48):
    prev = p0
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
             + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
        y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
             + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
        capsule(prev, (x, y), width, col, a)
        prev = (x, y)


def outlined_ellipse(cx, cy, rx, ry, col, line, rot=0.0, lw=7.0, a=1.0):
    ellipse(cx, cy, rx + lw, ry + lw, line, rot, a)
    ellipse(cx, cy, rx, ry, col, rot, a)


# ---------------------------------------------------------------- palette
INK = (43, 32, 54)          # warm dark outline, never pure black
SKY_TOP = (27, 52, 105)
SKY_MID = (52, 98, 156)
SKY_LOW = (126, 178, 214)
MOON = (253, 240, 196)
SNOW = (238, 246, 252)
SNOW_SH = (186, 211, 236)
PINE = (24, 84, 78)
PINE_D = (16, 62, 62)
BROWN = (166, 102, 44)      # reindeer coat, saturated
BROWN_D = (128, 74, 30)
CREAM = (244, 214, 166)
TAN = (214, 164, 104)
ANTLER = (196, 150, 96)
RED = (206, 32, 44)
RED_D = (158, 20, 34)
GOLD = (246, 184, 48)
GOLD_D = (206, 140, 24)
GREEN = (34, 150, 84)
TEAL = (24, 150, 160)
PURPLE = (128, 84, 190)
PINK = (244, 150, 170)
SKIN = (252, 200, 160)
WHITE = (255, 252, 246)


def sky():
    # vertical gradient in three bands, row by row
    for py in range(H):
        t = py / H
        if t < 0.42:
            u = t / 0.42
            c = tuple(int(SKY_TOP[i] + (SKY_MID[i] - SKY_TOP[i]) * u)
                      for i in range(3))
        elif t < 0.72:
            u = (t - 0.42) / 0.30
            c = tuple(int(SKY_MID[i] + (SKY_LOW[i] - SKY_MID[i]) * u)
                      for i in range(3))
        else:
            c = SKY_LOW
        row = bytes(c) * W
        buf[py * W * 3:(py + 1) * W * 3] = row
    rng = random.Random(1224)
    for _ in range(150):                       # stars
        x, y = rng.uniform(8, 1016), rng.uniform(8, 560)
        rad = rng.uniform(1.4, 3.4)
        circle(x, y, rad, WHITE, rng.uniform(0.35, 0.95))
    # big warm moon, top right, with a soft halo
    for rad, al in ((168, 0.05), (146, 0.06), (126, 0.08), (108, 0.10), (94, 0.12)):
        circle(868, 148, rad, MOON, al)
    circle(868, 148, 84, INK)
    circle(868, 148, 78, MOON)
    circle(838, 122, 13, (238, 220, 168))
    circle(896, 176, 10, (238, 220, 168))
    circle(884, 108, 8, (238, 220, 168))


def pine(x, base, h, col):
    w = h * 0.34
    rect(x - 7, base - 26, x + 7, base, (96, 58, 34))
    for i, frac in enumerate((1.0, 0.78, 0.54)):
        top = base - h + i * h * 0.26
        bot = base - 14 - i * h * 0.20
        half = w * frac / 2.0
        poly([(x, top), (x - half, bot), (x + half, bot)], col)
        poly([(x, top), (x - half * 0.42, bot - h * 0.16),
              (x + half * 0.42, bot - h * 0.16)], SNOW, 0.38)


def ground():
    for x, base, h in ((36, 700, 300), (104, 688, 220), (958, 692, 270),
                       (1010, 706, 330), (170, 676, 160), (902, 678, 180)):
        pine(x, base, h, PINE_D if x % 2 else PINE)
    # snow hill the whole scene rests on
    pts = [(0, 1024), (0, 716)]
    for i in range(33):
        x = i * 32
        pts.append((x, 700 - 34 * math.sin(i / 32 * math.pi)
                    + 10 * math.sin(i * 1.7)))
    pts += [(1024, 716), (1024, 1024)]
    poly(pts, SNOW)
    ellipse(512, 1010, 620, 120, SNOW_SH, a=0.35)
    ellipse(430, 880, 360, 58, SNOW_SH, a=0.8)      # reindeer shadow
    ellipse(790, 760, 250, 40, SNOW_SH, a=0.8)      # sleigh shadow


def gift(x, y, w, h, col, ribbon, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)

    def tr(px, py):
        return (x + px * cr - py * sr, y + px * sr + py * cr)
    poly([tr(-w / 2 - 5, -h / 2 - 5), tr(w / 2 + 5, -h / 2 - 5),
          tr(w / 2 + 5, h / 2 + 5), tr(-w / 2 - 5, h / 2 + 5)], INK)
    poly([tr(-w / 2, -h / 2), tr(w / 2, -h / 2),
          tr(w / 2, h / 2), tr(-w / 2, h / 2)], col)
    capsule(tr(0, -h / 2), tr(0, h / 2), 15, ribbon)
    capsule(tr(-w / 2, 0), tr(w / 2, 0), 15, ribbon)
    ellipse(*tr(-w * 0.16, -h / 2 - 12), 20, 12, ribbon, rot - 0.5)
    ellipse(*tr(w * 0.16, -h / 2 - 12), 20, 12, ribbon, rot + 0.5)


def sleigh():
    """The waiting sleigh, back right, piled with presents."""
    # presents heaped behind the seat
    gift(884, 452, 128, 104, GREEN, GOLD, 0.10)
    gift(952, 512, 104, 88, PURPLE, PINK, -0.12)
    gift(836, 520, 92, 78, TEAL, WHITE, 0.16)
    gift(918, 378, 84, 70, RED, GOLD, -0.08)
    # gold runner with the classic front curl
    bezier((598, 742), (760, 772), (940, 762), (986, 716), 17, INK)
    bezier((598, 742), (760, 772), (940, 762), (986, 716), 10, GOLD)
    ring(612, 716, 30, 15, INK, a0=math.pi * 0.4, a1=math.pi * 2.15)
    ring(612, 716, 30, 8, GOLD, a0=math.pi * 0.4, a1=math.pi * 2.15)
    capsule((680, 736), (672, 648), 15, INK)
    capsule((680, 736), (672, 648), 8, GOLD_D)
    capsule((912, 740), (918, 640), 15, INK)
    capsule((912, 740), (918, 640), 8, GOLD_D)
    # red body: high scrolled back on the right, low prow on the left
    body = [(618, 596), (660, 640), (700, 668), (880, 672), (948, 636),
            (972, 540), (966, 452), (916, 428), (896, 520), (880, 596),
            (760, 612), (664, 606)]
    poly([(x, y + 8) for x, y in body], INK)
    poly(body, RED)
    bezier((632, 612), (760, 650), (900, 648), (956, 560), 13, GOLD)
    bezier((940, 470), (952, 540), (936, 600), (896, 634), 10, GOLD)
    circle(952, 452, 17, INK)
    circle(952, 452, 12, GOLD)
    # seat cushion
    ellipse(788, 606, 108, 30, RED_D)
    ellipse(788, 600, 100, 24, (232, 84, 92))


def santa():
    """Santa in the sleigh, arms crossed, pointedly waiting."""
    cx = 762
    # boots poking over the sleigh side, one foot tapping
    capsule((724, 612), (668, 648), 34, INK)
    capsule((724, 612), (668, 648), 24, (52, 40, 48))
    ellipse(656, 654, 30, 17, INK, 0.35)
    ellipse(656, 650, 26, 13, (52, 40, 48), 0.35)
    ring(640, 622, 26, 6, INK, a0=math.pi * 1.05, a1=math.pi * 1.55)
    ring(626, 612, 38, 6, INK, a0=math.pi * 1.05, a1=math.pi * 1.55)
    # round red torso with white trim and black belt
    outlined_ellipse(cx, 528, 88, 92, RED, INK, lw=7)
    capsule((cx, 452), (cx, 596), 26, WHITE)
    capsule((cx - 82, 566), (cx + 82, 566), 34, (52, 40, 48))
    rect(cx - 24, 548, cx + 24, 586, GOLD)
    rect(cx - 13, 557, cx + 13, 577, (52, 40, 48))
    # arms folded tight across the chest - the universal "I'm waiting"
    capsule((cx - 78, 492), (cx + 58, 548), 40, INK)
    capsule((cx - 78, 492), (cx + 58, 548), 30, RED_D)
    capsule((cx + 78, 492), (cx - 58, 548), 40, INK)
    capsule((cx + 78, 492), (cx - 58, 548), 30, RED)
    circle(cx + 62, 550, 19, INK)
    circle(cx + 62, 550, 14, SKIN)
    circle(cx - 62, 550, 19, INK)
    circle(cx - 62, 550, 14, SKIN)
    # head: face, huge beard, hat with pom-pom
    outlined_ellipse(cx, 404, 62, 58, SKIN, INK, lw=6)
    ellipse(cx, 452, 66, 62, INK)
    ellipse(cx, 446, 60, 58, WHITE)
    ellipse(cx - 34, 486, 30, 34, WHITE)
    ellipse(cx + 34, 486, 30, 34, WHITE)
    ellipse(cx, 498, 32, 36, WHITE)
    ellipse(cx, 420, 34, 20, WHITE)               # moustache
    circle(cx, 408, 13, (240, 140, 120))          # nose
    circle(cx - 34, 422, 15, PINK, 0.75)          # cheeks
    circle(cx + 34, 422, 15, PINK, 0.75)
    # eyes slid sideways toward the reindeer, one brow raised
    circle(cx - 24, 392, 7, INK)
    circle(cx + 18, 392, 7, INK)
    capsule((cx - 40, 372), (cx - 10, 366), 9, WHITE)
    capsule((cx + 4, 362), (cx + 34, 368), 9, WHITE)
    # hat flopped to one side
    poly([(cx - 64, 374), (cx + 64, 374), (cx + 78, 288)], INK)
    poly([(cx - 56, 370), (cx + 56, 370), (cx + 72, 300)], RED)
    capsule((cx - 64, 370), (cx + 64, 370), 30, WHITE)
    circle(cx + 78, 288, 24, INK)
    circle(cx + 78, 288, 19, WHITE)


def antler(base, lean, scale, col):
    """Branching antler grown from a few tapered capsules."""
    x, y = base
    main = [(x, y),
            (x + lean * 30 * scale, y - 92 * scale),
            (x + lean * 66 * scale, y - 168 * scale),
            (x + lean * 104 * scale, y - 224 * scale)]
    for i in range(len(main) - 1):
        capsule(main[i], main[i + 1], (30 - i * 7) * scale, INK)
        capsule(main[i], main[i + 1], (21 - i * 6) * scale, col)
    tines = [(main[1], (x + lean * 96 * scale, y - 128 * scale)),
             (main[2], (x + lean * 138 * scale, y - 196 * scale)),
             (main[1], (x - lean * 26 * scale, y - 158 * scale))]
    for p1, p2 in tines:
        capsule(p1, p2, 17 * scale, INK)
        capsule(p1, p2, 11 * scale, col)


def alarm_clock():
    """Ringing alarm clock in the snow, hoof about to snooze it."""
    cx, cy, rad = 726, 884, 70
    # ringing motion arcs
    for r_off in (26, 48):
        ring(cx, cy, rad + r_off, 8, GOLD_D,
             a0=math.pi * 1.18, a1=math.pi * 1.62)
        ring(cx, cy, rad + r_off, 8, GOLD_D,
             a0=math.pi * 1.38, a1=math.pi * 1.82)
    # legs
    capsule((cx - 40, cy + 48), (cx - 56, cy + 86), 15, INK)
    capsule((cx + 40, cy + 48), (cx + 56, cy + 86), 15, INK)
    # bells on top, hammer between them
    ellipse(cx - 52, cy - 66, 34, 24, INK, -0.6)
    ellipse(cx - 52, cy - 68, 28, 18, GOLD, -0.6)
    ellipse(cx + 52, cy - 66, 34, 24, INK, 0.6)
    ellipse(cx + 52, cy - 68, 28, 18, GOLD, 0.6)
    capsule((cx, cy - 58), (cx - 14, cy - 92), 11, INK)
    circle(cx - 16, cy - 94, 13, INK)
    circle(cx - 16, cy - 94, 9, RED)
    # body and face (tick marks only - no numerals, no letters)
    circle(cx, cy, rad + 8, INK)
    circle(cx, cy, rad, RED)
    circle(cx, cy, rad - 15, WHITE)
    for k in range(12):
        t = k * math.pi / 6
        capsule((cx + (rad - 30) * math.cos(t), cy + (rad - 30) * math.sin(t)),
                (cx + (rad - 21) * math.cos(t), cy + (rad - 21) * math.sin(t)),
                6, INK)
    capsule((cx, cy), (cx - 6, cy - 34), 10, INK)          # hour hand
    capsule((cx, cy), (cx + 30, cy + 12), 8, INK)          # minute hand
    circle(cx, cy, 8, RED)
    # snooze button on top, waiting for the hoof
    rect(cx - 20, cy - rad - 16, cx + 20, cy - rad + 4, INK)
    rect(cx - 15, cy - rad - 12, cx + 15, cy - rad + 2, GOLD)


def reindeer():
    """The star: enormous, saturated, dead asleep in the snow."""
    # gift sack used as a pillow under the head
    ellipse(196, 778, 158, 92, INK)
    ellipse(196, 770, 150, 86, RED_D)
    ellipse(150, 736, 92, 44, RED)
    ellipse(120, 742, 52, 30, (232, 84, 92), 0.4)

    # far-side legs tucked under, dark hooves poking out
    capsule((300, 842), (470, 862), 52, INK)
    capsule((300, 842), (470, 862), 40, BROWN_D)
    ellipse(492, 864, 34, 22, INK, 0.1)
    capsule((560, 848), (700, 862), 52, INK)
    capsule((560, 848), (700, 862), 40, BROWN_D)

    # huge body sprawled on its side, filling the frame
    outlined_ellipse(452, 688, 302, 158, BROWN, INK, rot=-0.05, lw=8)
    ellipse(470, 762, 205, 74, CREAM, -0.04)               # pale belly
    ellipse(268, 640, 120, 92, (186, 120, 58), -0.3)       # rump light
    for sx, sy, sr in ((560, 606, 26), (640, 648, 20), (492, 648, 17),
                       (612, 580, 15)):
        ellipse(sx, sy, sr, sr * 0.62, CREAM, -0.3, a=0.32)  # coat spots
    # little tail flicking out from under the blanket
    ellipse(178, 700, 42, 26, INK, 0.7)
    ellipse(182, 696, 36, 20, CREAM, 0.7)

    # near hind leg folded, hoof up in the air in total relaxation
    capsule((330, 788), (452, 830), 62, INK)
    capsule((330, 788), (452, 830), 50, BROWN)
    capsule((452, 830), (540, 800), 48, INK)
    capsule((452, 830), (540, 800), 37, BROWN)
    ellipse(562, 796, 36, 24, INK, -0.25)
    ellipse(562, 792, 30, 18, (74, 48, 40), -0.25)

    # antlers first (behind the head), big and unmistakable
    antler((292, 540), 1, 1.0, ANTLER)
    antler((238, 528), -1, 0.92, (176, 130, 80))

    # head resting sideways on the sack, face toward the viewer
    outlined_ellipse(232, 640, 142, 112, BROWN, INK, rot=0.32, lw=8)
    ellipse(196, 700, 96, 66, TAN, 0.32)                   # muzzle
    ellipse(150, 736, 62, 38, CREAM, 0.32)
    # flopped ear
    ellipse(308, 562, 54, 27, INK, 0.85)
    ellipse(308, 560, 46, 20, BROWN_D, 0.85)
    ellipse(310, 562, 29, 11, PINK, 0.85)
    # glowing red nose, the one light still on
    for rad, al in ((86, 0.10), (64, 0.14)):
        circle(96, 700, rad, (255, 90, 80), al)
    circle(96, 700, 40, INK)
    circle(96, 700, 34, (232, 36, 44))
    circle(82, 686, 11, (255, 170, 160))
    # blissfully closed eye, raised cheek, open smiling mouth
    ring(238, 622, 34, 11, INK, a0=math.pi * 0.12, a1=math.pi * 0.88)
    ellipse(196, 668, 30, 17, PINK, 0.3, a=0.8)
    ring(168, 724, 30, 10, INK, a0=math.pi * 0.05, a1=math.pi * 0.62)
    ellipse(176, 744, 20, 12, (196, 84, 96), 0.3)          # tongue tip
    # forelock tuft between the antlers
    ellipse(268, 536, 46, 30, BROWN_D, -0.3)
    ellipse(238, 528, 36, 24, BROWN_D, 0.3)

    # ---- harness, HALF on: collar + chest strap buckled, rest loose
    # collar with jingle bells around the neck
    bezier((330, 560), (392, 620), (404, 716), (372, 800), 40, INK)
    bezier((330, 560), (392, 620), (404, 716), (372, 800), 29, RED)
    for bx, by in ((366, 612), (388, 676), (388, 742)):
        circle(bx, by, 21, INK)
        circle(bx, by, 16, GOLD)
        capsule((bx - 9, by + 6), (bx + 9, by + 6), 5, GOLD_D)
        circle(bx, by - 4, 4, GOLD_D)
    # chest strap buckled across the body
    bezier((470, 548), (540, 640), (556, 756), (520, 848), 38, INK)
    bezier((470, 548), (540, 640), (556, 756), (520, 848), 27, RED)
    rect(516, 682, 566, 730, INK)
    rect(524, 690, 558, 722, GOLD)
    rect(534, 698, 548, 714, RED_D)
    for bx, by in ((512, 606), (548, 786)):
        circle(bx, by, 19, INK)
        circle(bx, by, 14, GOLD)
        capsule((bx - 8, by + 5), (bx + 8, by + 5), 5, GOLD_D)
    # the other strap never got buckled: it trails loose in the snow
    bezier((548, 820), (660, 884), (792, 872), (884, 916), 30, INK)
    bezier((548, 820), (660, 884), (792, 872), (884, 916), 20, RED_D)
    rect(876, 894, 928, 940, INK)                          # open buckle
    rect(884, 902, 920, 932, GOLD)
    rect(894, 910, 910, 924, SNOW)
    capsule((884, 916), (852, 884), 9, GOLD_D)             # loose pin
    # slack reins sagging from collar to the sleigh prow
    bezier((392, 628), (512, 724), (618, 664), (698, 562), 13, INK)
    bezier((392, 628), (512, 724), (618, 664), (698, 562), 7, (120, 72, 36))


    # sleep bubbles drifting up from the nose
    for bx, by, br in ((128, 596, 17), (104, 540, 24), (132, 470, 33),
                       (108, 392, 44)):
        ring(bx, by, br, 7, (214, 238, 252), a=0.9)
        circle(bx - br * 0.35, by - br * 0.35, br * 0.18, WHITE, 0.85)


def snooze_hoof():
    """Front leg stretched out, hoof squarely on the snooze button."""
    capsule((598, 742), (700, 788), 60, INK)
    capsule((598, 742), (700, 788), 48, BROWN)
    ellipse(726, 796, 44, 28, INK, 0.1)
    ellipse(726, 792, 38, 22, (74, 48, 40), 0.1)


def snowfall():
    rng = random.Random(25)
    for _ in range(170):
        x, y = rng.uniform(4, 1020), rng.uniform(4, 1010)
        circle(x, y, rng.uniform(2.0, 5.2), WHITE, rng.uniform(0.35, 0.9))


def write_png(path):
    """Box-downsample 2048 -> 1024 and encode a PNG by hand."""
    size = 1024
    raw = bytearray()
    for y in range(size):
        raw.append(0)  # filter: none
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(size):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for c in range(3):
                raw.append((buf[i0 + c] + buf[i0 + 3 + c]
                            + buf[i1 + c] + buf[i1 + 3 + c] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    sky()
    ground()
    sleigh()
    santa()
    reindeer()      # the reindeer owns the foreground
    alarm_clock()   # clock in front of the loose strap and far leg
    snooze_hoof()   # hoof lands on the snooze button
    snowfall()
    write_png(OUT)


if __name__ == "__main__":
    main()
