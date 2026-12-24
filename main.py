#!/usr/bin/env python3
"""Caught on the night shift: one cat secretly running a Christmas bakery.

Stdlib-only deterministic rasterizer. Writes a 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (or /output/entry.png).
The gag must read in two seconds at thumbnail size: a huge orange cat in a
chef hat and flour-dusted apron, frozen mid-shift behind the counter,
holding a tray of gingerbread men, flour on its face and paws, oven glowing,
a CLOSED sign flipped on the door side, flour pawprints giving it away.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor, downsampled at the end
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(clamp(v * f) for v in c)


# palette -----------------------------------------------------------------
WALL_TOP = (43, 62, 66)
WALL_BOT = (24, 38, 42)
FLOOR = (74, 48, 34)
WOOD = (122, 79, 48)
WOOD_D = (92, 58, 35)
WOOD_L = (150, 102, 63)
CREAM = (250, 238, 214)
FLOUR = (253, 250, 240)
CAT = (238, 138, 52)
CAT_D = (205, 102, 34)
CAT_L = (252, 176, 96)
BELLY = (255, 226, 178)
PINK = (244, 140, 150)
RED = (196, 44, 44)
RED_D = (150, 30, 34)
GREEN = (46, 112, 66)
GREEN_D = (32, 84, 50)
GREEN_L = (74, 150, 88)
GOLD = (248, 196, 84)
OVEN_GLOW = (255, 156, 52)
OVEN_HOT = (255, 214, 120)
BRICK = (146, 78, 58)
BRICK_D = (116, 60, 46)
NIGHT = (26, 44, 84)
NIGHT_L = (52, 82, 132)
BREAD = (214, 150, 82)
BREAD_D = (176, 112, 56)
GINGER = (168, 104, 54)
DARK = (38, 26, 22)
WHITE = (255, 255, 255)


def span(y, x0, x1, c):
    if y < 0 or y >= CH:
        return
    x0 = max(0, int(x0))
    x1 = min(CW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    n = x1 - x0 + 1
    buf[i:i + n * 3] = bytes(c) * n


def rect(x, y, w, h, c):
    x, y, w, h = int(x * SS), int(y * SS), int(w * SS), int(h * SS)
    for yy in range(y, y + h):
        span(yy, x, x + w - 1, c)


def ellipse(cx, cy, rx, ry, c):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, cx - dx, cx + dx, c)


def circle(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def rrect(x, y, w, h, r, c):
    rect(x + r, y, w - 2 * r, h, c)
    rect(x, y + r, w, h - 2 * r, c)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, c)


def poly(pts, c):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]
            x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], c)


def line(x1, y1, x2, y2, w, c):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / max(1.0, w / 3)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, c)


def arc_line(cx, cy, rx, ry, a0, a1, w, c):
    steps = 90
    px = py = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        if px is not None:
            line(px, py, x, y, w, c)
        px, py = x, y


def glow(cx, cy, r, c, strength=0.5):
    """Soft radial light, blended straight into the buffer."""
    x0, x1 = int((cx - r) * SS), int((cx + r) * SS)
    y0, y1 = int((cy - r) * SS), int((cy + r) * SS)
    for yy in range(max(0, y0), min(CH, y1), 4):
        dy = (yy / SS - cy) / r
        for xx in range(max(0, x0), min(CW, x1), 4):
            dx = (xx / SS - cx) / r
            d = dx * dx + dy * dy
            if d >= 1:
                continue
            t = strength * (1 - d) ** 2
            for oy in range(4):
                if yy + oy >= CH:
                    break
                base = ((yy + oy) * CW + xx) * 3
                for ox in range(4):
                    if xx + ox >= CW:
                        break
                    i = base + ox * 3
                    buf[i] = int(buf[i] + (c[0] - buf[i]) * t)
                    buf[i + 1] = int(buf[i + 1] + (c[1] - buf[i + 1]) * t)
                    buf[i + 2] = int(buf[i + 2] + (c[2] - buf[i + 2]) * t)


# tiny 5x7 bitmap font (only the glyphs the signs need) -------------------
FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'W': "10001 10001 10001 10101 10101 10101 01010",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
    '-': "00000 00000 00000 01110 00000 00000 00000",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    ':': "00000 00100 00100 00000 00100 00100 00000",
}


def text(s, cx, cy, scale, c):
    rows = {ch: FONT[ch].split() for ch in set(s)}
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        for ry, row in enumerate(rows[ch]):
            for rx, bit in enumerate(row):
                if bit == '1':
                    rect(x + rx * scale, cy + ry * scale, scale, scale, c)
        x += 6 * scale


def pawprint(cx, cy, s, c, flip=1):
    ellipse(cx, cy, 11 * s, 9 * s, c)
    for dx, dy in ((-13, -10), (-4.5, -15), (4.5, -15), (13, -10)):
        ellipse(cx + dx * s * flip, cy + dy * s, 4.6 * s, 6 * s, c)


def gingerbread(cx, cy, s, icing=WHITE):
    circle(cx, cy - 26 * s, 13 * s, GINGER)                 # head
    rrect(cx - 11 * s, cy - 14 * s, 22 * s, 34 * s, 9 * s, GINGER)
    line(cx - 10 * s, cy - 6 * s, cx - 26 * s, cy + 4 * s, 11 * s, GINGER)
    line(cx + 10 * s, cy - 6 * s, cx + 26 * s, cy + 4 * s, 11 * s, GINGER)
    line(cx - 6 * s, cy + 18 * s, cx - 12 * s, cy + 36 * s, 11 * s, GINGER)
    line(cx + 6 * s, cy + 18 * s, cx + 12 * s, cy + 36 * s, 11 * s, GINGER)
    circle(cx - 5 * s, cy - 29 * s, 2.2 * s, icing)
    circle(cx + 5 * s, cy - 29 * s, 2.2 * s, icing)
    arc_line(cx, cy - 27 * s, 6 * s, 5 * s, 25, 155, 2.4 * s, icing)
    for i, col in enumerate((RED, GREEN_L, GOLD)):
        circle(cx, cy - 6 * s + i * 10 * s, 3 * s, col)


def cupcake(cx, cy, s, frosting):
    poly([(cx - 20 * s, cy), (cx + 20 * s, cy),
          (cx + 14 * s, cy + 30 * s), (cx - 14 * s, cy + 30 * s)], RED)
    for dx in (-10, -3.5, 3.5, 10):
        line(cx + dx * s, cy + 3 * s, cx + dx * 0.75 * s, cy + 27 * s,
             2.6 * s, RED_D)
    ellipse(cx, cy - 4 * s, 22 * s, 11 * s, frosting)
    ellipse(cx, cy - 13 * s, 15 * s, 9 * s, frosting)
    ellipse(cx, cy - 21 * s, 8 * s, 6.5 * s, frosting)
    circle(cx, cy - 29 * s, 5.5 * s, RED)
    circle(cx - 2 * s, cy - 31 * s, 1.8 * s, (255, 190, 190))


def croissant(cx, cy, s):
    for dx, r in ((-26, 10), (-14, 15), (0, 18), (14, 15), (26, 10)):
        ellipse(cx + dx * s, cy - (4 - abs(dx) / 9) * s, r * s, r * 0.72 * s,
                BREAD)
    for dx in (-14, 0, 14):
        arc_line(cx + dx * s, cy - 6 * s, 8 * s, 10 * s, 200, 340,
                 3 * s, BREAD_D)


# scene --------------------------------------------------------------------
def background():
    for yy in range(H):
        t = yy / H
        c = mix(WALL_TOP, WALL_BOT, t)
        rect(0, yy, W, 1, c)
    # warm halo behind the cat
    glow(512, 430, 470, (255, 196, 110), 0.34)
    # floor boards
    rect(0, 896, W, 128, FLOOR)
    for x in range(-40, W + 80, 128):
        line(x, 896, x - 46, 1024, 4, shade(FLOOR, 0.72))
    line(0, 896, W, 896, 6, shade(FLOOR, 0.6))


def window():
    # arched snowy window, left
    rrect(52, 118, 236, 400, 110, WOOD_D)
    rrect(70, 136, 200, 364, 96, NIGHT)
    for yy in range(150, 496, 4):
        t = (yy - 136) / 364
        span_rect = mix(NIGHT_L, NIGHT, t)
        rect(76, yy, 188, 4, span_rect)
    circle(218, 196, 27, (246, 240, 210))          # moon
    circle(206, 188, 23, NIGHT_L)
    seed = 1234567
    for _ in range(90):                             # snow
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = 82 + seed % 176
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = 150 + seed % 330
        circle(x, y, 2.6, (235, 244, 255))
    ellipse(170, 500, 104, 22, (226, 238, 250))     # snow drift
    rect(164, 140, 12, 360, WOOD_D)                 # mullions
    rect(70, 308, 200, 12, WOOD_D)
    rect(40, 508, 260, 18, WOOD)                    # sill
    # wreath on the window
    for i in range(26):
        a = i / 26 * 2 * math.pi
        circle(170 + 46 * math.cos(a), 238 + 46 * math.sin(a), 15,
               GREEN if i % 2 else GREEN_D)
    for i in range(9):
        a = i / 9 * 2 * math.pi + 0.3
        circle(170 + 46 * math.cos(a), 238 + 46 * math.sin(a), 5.5, RED)
    poly([(170, 292), (146, 268), (146, 300)], RED)  # bow
    poly([(170, 292), (194, 268), (194, 300)], RED)
    circle(170, 292, 8, RED_D)


def oven():
    # brick oven, right, glowing
    rrect(716, 300, 262, 430, 26, BRICK_D)
    for row in range(14):
        y = 318 + row * 30
        off = 34 if row % 2 else 0
        for x in range(724 + off, 962, 68):
            rrect(x, y, 60, 22, 5, BRICK if (row + x) % 3 else shade(BRICK, 1.12))
    # arch mouth
    ellipse(847, 520, 96, 118, (52, 30, 24))
    rect(751, 520, 192, 120, (52, 30, 24))
    ellipse(847, 528, 82, 102, OVEN_GLOW)
    rect(765, 528, 164, 104, OVEN_GLOW)
    glow(847, 560, 210, OVEN_GLOW, 0.55)
    ellipse(847, 596, 66, 44, OVEN_HOT)
    # flames
    for dx, hgt, col in ((-48, 84, (255, 120, 40)), (-17, 118, OVEN_GLOW),
                         (15, 100, (255, 140, 44)), (46, 72, OVEN_HOT)):
        poly([(847 + dx - 19, 634), (847 + dx, 634 - hgt),
              (847 + dx + 19, 634)], col)
    # tray of cookies inside
    rect(778, 616, 138, 12, (70, 52, 48))
    for dx in (-46, -16, 16, 46):
        circle(847 + dx, 608, 15, BREAD)
        for ox, oy in ((-5, -3), (4, 2), (0, -7)):
            circle(847 + dx + ox, 608 + oy, 2.6, (92, 54, 30))
    # arch trim + mantel shelf with jars
    arc_line(847, 520, 102, 124, 180, 360, 14, WOOD_D)
    rect(700, 282, 294, 22, WOOD)
    for i, (jx, col) in enumerate(((742, RED), (800, GREEN_L), (858, GOLD),
                                   (916, (120, 180, 220)))):
        rrect(jx, 226, 44, 58, 9, (232, 238, 240))
        rrect(jx + 4, 244, 36, 36, 7, col)
        rect(jx - 2, 218, 48, 12, WOOD_D)
    # hanging sign under the mantel: the secret, spelled out
    line(812, 304, 800, 332, 4, DARK)
    line(922, 304, 934, 332, 4, DARK)
    rrect(776, 330, 182, 62, 10, (44, 58, 54))
    rrect(784, 338, 166, 46, 8, (56, 74, 68))
    text("CLOSED", 867, 346, 4.4, CREAM)


def shelves_and_lights():
    # left shelf with loaves, under the window
    rect(46, 612, 252, 16, WOOD)
    for i, lx in enumerate((96, 168, 240)):
        ellipse(lx, 592, 34, 21, BREAD if i != 1 else shade(BREAD, 1.1))
        for dx in (-16, 0, 16):
            line(lx + dx - 6, 578, lx + dx + 6, 590, 4, BREAD_D)
    # string lights across the top
    for swag, (x0, x1, sag) in enumerate(((0, 380, 66), (330, 700, 78),
                                          (650, 1024, 62))):
        cols = (RED, GOLD, GREEN_L, (120, 190, 255))
        for i in range(41):
            t = i / 40
            x = x0 + (x1 - x0) * t
            y = 26 + sag * 4 * t * (1 - t)
            if i:
                line(px, py, x, y, 3.4, (30, 30, 30))
            px, py = x, y
            if i % 4 == 2:
                col = cols[(i // 4 + swag) % 4]
                line(x, y, x, y + 12, 3.4, (30, 30, 30))
                glow(x, y + 24, 30, col, 0.5)
                circle(x, y + 24, 10, col)
                circle(x - 3, y + 20, 3.4, WHITE)
    # garland over the counter line
    for i in range(46):
        x = 24 + i * 21.5
        y = 128 + 26 * math.sin(i / 45 * math.pi * 3)
        circle(x, y, 13, GREEN if i % 2 else GREEN_D)
        if i % 5 == 2:
            circle(x, y + 6, 6, RED)
        if i % 7 == 4:
            circle(x, y + 8, 5, GOLD)


def cat():
    cx = 500
    # tail curling out to the left, flour-dipped tip
    arc_line(cx - 168, 668, 118, 128, 96, 318, 52, CAT)
    for a in (150, 196, 242):
        x = cx - 168 + 118 * math.cos(math.radians(a))
        y = 668 + 128 * math.sin(math.radians(a))
        circle(x, y, 27, CAT_D)
    tipx = cx - 168 + 118 * math.cos(math.radians(318))
    tipy = 668 + 128 * math.sin(math.radians(318))
    circle(tipx, tipy, 30, FLOUR)
    # body
    ellipse(cx, 640, 196, 238, CAT)
    ellipse(cx, 700, 138, 168, BELLY)
    # tabby stripes on the shoulders
    for dx, dy, ln in ((-168, 520, 54), (-178, 584, 48), (168, 520, 54),
                       (178, 584, 48)):
        line(cx + dx, dy, cx + dx * 0.78, dy + ln * 0.4, 17, CAT_D)
    # apron: the uniform of the secret baker
    poly([(cx - 118, 556), (cx + 118, 556), (cx + 152, 852),
          (cx - 152, 852)], FLOUR)
    line(cx - 118, 556, cx + 118, 556, 8, shade(FLOUR, 0.86))
    line(cx - 118, 556, cx - 74, 470, 15, FLOUR)
    line(cx + 118, 556, cx + 74, 470, 15, FLOUR)
    rect(cx - 130, 640, 260, 20, RED)
    rrect(cx - 62, 736, 124, 84, 14, shade(FLOUR, 0.93))
    line(cx - 62, 736, cx + 62, 736, 6, shade(FLOUR, 0.8))
    pawprint(cx, 786, 1.15, RED)
    # flour smears on the apron
    for dx, dy, r in ((-88, 700, 22), (96, 676, 17), (-40, 828, 25),
                      (70, 826, 20)):
        ellipse(cx + dx, dy, r, r * 0.5, (255, 255, 255))
        ellipse(cx + dx + r * 0.6, dy + 6, r * 0.55, r * 0.3, (255, 255, 255))
    # left arm out, holding the tray of gingerbread men at counter height
    line(cx - 158, 600, cx - 252, 566, 66, CAT)
    for t in (0.35, 0.65):
        circle(cx - 158 - 94 * t, 600 - 34 * t, 30, CAT_D)
    ellipse(cx - 266, 562, 44, 32, CAT_L)          # paw under tray
    ellipse(cx - 266, 556, 38, 24, FLOUR)          # floury paw
    # tray
    poly([(cx - 402, 540), (cx - 138, 540), (cx - 158, 568),
          (cx - 382, 568)], (96, 104, 112))
    rect(cx - 402, 532, 264, 12, (150, 160, 168))
    gingerbread(cx - 340, 500, 0.95)
    gingerbread(cx - 270, 492, 1.05)
    gingerbread(cx - 200, 500, 0.95)
    # right arm down to a rolling pin resting on the dough sheet
    line(cx + 158, 600, cx + 238, 712, 66, CAT)
    for t in (0.35, 0.65):
        circle(cx + 158 + 80 * t, 600 + 112 * t, 30, CAT_D)
    line(cx + 96, 758, cx + 300, 758, 36, BREAD)   # rolling pin body
    line(cx + 66, 758, cx + 100, 758, 18, WOOD_D)
    line(cx + 296, 758, cx + 330, 758, 18, WOOD_D)
    for t in (0.25, 0.5, 0.75):                    # flour on the pin
        ellipse(cx + 96 + 204 * t, 750, 20, 9, FLOUR)
    ellipse(cx + 252, 726, 42, 32, CAT_L)          # paw on the pin
    ellipse(cx + 244, 718, 26, 16, FLOUR)
    ellipse(cx + 268, 728, 16, 11, FLOUR)
    for dx in (-24, 0, 24):
        line(cx + 252 + dx, 744, cx + 252 + dx, 764, 6, CAT_D)
    # ears
    poly([(cx - 158, 300), (cx - 186, 142), (cx - 52, 216)], CAT)
    poly([(cx + 158, 300), (cx + 186, 142), (cx + 52, 216)], CAT)
    poly([(cx - 146, 272), (cx - 162, 182), (cx - 84, 226)], PINK)
    poly([(cx + 146, 272), (cx + 162, 182), (cx + 84, 226)], PINK)
    # head, huge: the subject fills the frame
    ellipse(cx, 372, 196, 176, CAT)
    ellipse(cx - 104, 470, 74, 52, CAT_L)          # cheeks
    ellipse(cx + 104, 470, 74, 52, CAT_L)
    ellipse(cx, 486, 96, 62, BELLY)                # muzzle
    # forehead stripes
    for dx in (-58, 0, 58):
        line(cx + dx, 216, cx + dx * 0.82, 282, 19, CAT_D)
    for dx, dy in ((-172, 380), (-178, 436), (172, 380), (178, 436)):
        line(cx + dx, dy, cx + dx * 0.8, dy + 14, 15, CAT_D)
    # chef hat, tilted: nobody wears it but the cat
    ellipse(cx + 26, 196, 150, 62, FLOUR)
    circle(cx - 66, 158, 66, FLOUR)
    circle(cx + 34, 128, 80, FLOUR)
    circle(cx + 128, 162, 60, FLOUR)
    ellipse(cx + 26, 196, 150, 62, FLOUR)
    rrect(cx - 104, 196, 262, 52, 20, WHITE)
    line(cx - 104, 244, cx + 158, 244, 7, shade(FLOUR, 0.82))
    circle(cx + 96, 150, 17, FLOUR)                # flour puff on the hat
    ellipse(cx - 30, 168, 30, 16, (255, 255, 255))
    # caught! wide eyes locked on the viewer
    for sgn in (-1, 1):
        ellipse(cx + sgn * 76, 386, 47, 54, WHITE)
        circle(cx + sgn * 76, 392, 27, (58, 128, 74))
        circle(cx + sgn * 76, 392, 15, DARK)
        circle(cx + sgn * 76 - 9, 380, 8, WHITE)
        circle(cx + sgn * 76 + 10, 404, 4.5, WHITE)
        arc_line(cx + sgn * 76, 372, 52, 58, 196, 344, 11, CAT_D)
        # raised guilty brows, inner ends up
        line(cx + sgn * 36, 302, cx + sgn * 114, 322, 13, CAT_D)
    # flour on the face: the evidence it cannot deny
    for dx, dy, r in ((-140, 452, 22), (-118, 464, 16), (-156, 466, 13),
                      (146, 428, 17), (128, 440, 12), (-34, 332, 19),
                      (-12, 340, 13), (118, 512, 11), (100, 522, 8)):
        ellipse(cx + dx, dy, r, r * 0.62, FLOUR)
    # nose + small guilty mouth
    poly([(cx - 21, 462), (cx + 21, 462), (cx, 486)], PINK)
    line(cx, 486, cx, 498, 6, CAT_D)
    arc_line(cx - 20, 496, 21, 15, 20, 160, 6.5, CAT_D)
    arc_line(cx + 20, 496, 21, 15, 20, 160, 6.5, CAT_D)
    ellipse(cx, 522, 17, 11, (150, 60, 60))        # tiny "o" of surprise
    # whiskers, flour-tipped
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -26), (2, -4), (20, 18)):
            line(cx + sgn * 66, 478 + dy, cx + sgn * 212, 478 + dy + tilt,
                 5, (255, 244, 224))
    # small red neckerchief triangle over the apron bib
    poly([(cx - 58, 552), (cx + 58, 552), (cx, 626)], RED)
    circle(cx, 560, 15, RED_D)
    pawprint(cx, 592, 0.55, WHITE)


def counter():
    # counter front
    rect(0, 824, W, 76, WOOD_D)
    rect(0, 812, W, 26, WOOD_L)
    rect(0, 812, W, 8, shade(WOOD_L, 1.18))
    for x in range(64, W, 128):
        rect(x, 846, 8, 44, shade(WOOD_D, 0.78))
    # flour dust + pawprints across the counter: the trail of the secret
    for dx, dy, r in ((120, 824, 40), (330, 828, 48), (560, 824, 44),
                      (780, 828, 50), (950, 824, 38)):
        ellipse(dx, dy, r, 7, mix(WOOD_L, FLOUR, 0.62))
        ellipse(dx + r * 0.5, dy + 3, r * 0.55, 5, mix(WOOD_L, FLOUR, 0.45))
    pawprint(238, 820, 0.85, (255, 255, 255))
    pawprint(452, 824, 0.85, (255, 255, 255), flip=-1)
    pawprint(676, 820, 0.85, (255, 255, 255))
    pawprint(884, 824, 0.85, (255, 255, 255), flip=-1)
    # goods on the counter
    croissant(330, 788, 1.05)
    cupcake(252, 758, 1.12, (248, 178, 196))
    cupcake(420, 770, 0.92, CREAM)
    # gingerbread house, left end of the counter
    hx, hy = 128, 812
    rect(hx - 62, hy - 84, 124, 84, GINGER)
    poly([(hx - 76, hy - 84), (hx, hy - 150), (hx + 76, hy - 84)], GINGER)
    poly([(hx - 76, hy - 84), (hx, hy - 150), (hx + 76, hy - 84)],
         shade(GINGER, 1.0))
    line(hx - 76, hy - 84, hx, hy - 150, 13, WHITE)
    line(hx, hy - 150, hx + 76, hy - 84, 13, WHITE)
    rrect(hx - 19, hy - 58, 38, 58, 16, (120, 70, 38))
    circle(hx + 11, hy - 30, 4, GOLD)
    for wx in (hx - 46, hx + 46):
        rrect(wx - 13, hy - 66, 26, 26, 6, GOLD)
        line(wx, hy - 66, wx, hy - 40, 4, GINGER)
        line(wx - 13, hy - 53, wx + 13, hy - 53, 4, GINGER)
    for i, col in enumerate((RED, GREEN_L, GOLD, RED, GREEN_L)):
        circle(hx - 48 + i * 24, hy - 92, 6.5, col)
    # one order ticket pinned to the oven bricks, signed with a paw
    rrect(714, 420, 54, 72, 5, CREAM)
    circle(741, 432, 6, RED)
    pawprint(741, 462, 0.62, CAT_D)
    rect(724, 480, 34, 5, (196, 178, 150))
    # stockings hanging from the counter edge
    for sx, col in ((348, RED), (512, GREEN), (700, RED)):
        rrect(sx - 26, 838, 52, 20, 8, WHITE)
        poly([(sx - 24, 854), (sx + 24, 854), (sx + 24, 910),
              (sx + 52, 936), (sx + 40, 968), (sx - 6, 952),
              (sx - 24, 928)], col)
        circle(sx + 40, 950, 17, col)
        pawprint(sx, 896, 0.8, WHITE)
    # chalkboard menu, bottom left: tonight's secret menu
    rrect(36, 884, 252, 116, 12, WOOD_D)
    rrect(48, 896, 228, 92, 9, (44, 58, 54))
    text("TONIGHT", 162, 906, 3.4, GOLD)
    text("GINGERBREAD", 162, 940, 3.0, CREAM)
    # flour sack, bottom right, spilled
    poly([(862, 1000), (874, 916), (942, 916), (958, 1000)],
         (214, 196, 162))
    rrect(868, 900, 82, 30, 12, (196, 176, 140))
    text("FLOUR", 910, 946, 3.0, (120, 92, 58))
    ellipse(852, 1006, 62, 15, FLOUR)
    pawprint(852, 1002, 0.8, WHITE)
    pawprint(790, 982, 0.8, (240, 232, 214), flip=-1)
    pawprint(724, 1006, 0.8, (240, 232, 214))
    # rolling dough sheet the cat was caught flattening, under the pin
    ellipse(698, 806, 128, 20, (246, 228, 188))
    ellipse(698, 802, 128, 18, (252, 238, 204))


def finish_light():
    glow(500, 430, 560, (255, 205, 130), 0.16)
    glow(847, 560, 300, OVEN_GLOW, 0.22)
    # vignette
    for yy in range(0, CH, 4):
        for xx in range(0, CW, 4):
            dx = (xx / SS - 512) / 760
            dy = (yy / SS - 512) / 760
            d = dx * dx + dy * dy
            if d > 0.62:
                t = min(0.42, (d - 0.62) * 0.55)
                f = 1 - t
                for oy in range(4):
                    base = ((yy + oy) * CW + xx) * 3
                    for ox in range(4):
                        i = base + ox * 3
                        buf[i] = int(buf[i] * f)
                        buf[i + 1] = int(buf[i + 1] * f)
                        buf[i + 2] = int(buf[i + 2] * f)


def render():
    background()
    window()
    oven()
    shelves_and_lights()
    cat()
    counter()
    finish_light()


def png_bytes():
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for oy in range(SS):
                base = ((y * SS + oy) * CW + x * SS) * 3
                for ox in range(SS):
                    i = base + ox * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    render()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png_bytes())
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
