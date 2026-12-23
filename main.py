#!/usr/bin/env python3
"""One original picture: a cheerful corgi astronaut slurping ramen.

Pure standard library. A small supersampled scanline rasteriser draws the
scene (big helmeted corgi face, floating ramen cup, chopsticks, a noodle
strand escaping in zero gravity, round window over Earth) into an RGB
framebuffer, then a hand-rolled PNG encoder writes /output/entry.png at
1024x1024. No Pillow, no assets, no network, deterministic output.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor, box-downsampled at the end
FW, FH = W * SS, H * SS
FB = bytearray(FW * FH * 3)


def _put(x, y, rgb):
    i = (y * FW + x) * 3
    FB[i], FB[i + 1], FB[i + 2] = rgb


def _blend(x, y, rgb, a):
    i = (y * FW + x) * 3
    FB[i] = int(FB[i] * (1 - a) + rgb[0] * a)
    FB[i + 1] = int(FB[i + 1] * (1 - a) + rgb[1] * a)
    FB[i + 2] = int(FB[i + 2] * (1 - a) + rgb[2] * a)


def span(y, x0, x1, rgb, alpha=1.0):
    """Fill one supersampled scanline span (coords already scaled)."""
    if y < 0 or y >= FH:
        return
    x0 = max(0, int(x0))
    x1 = min(FW - 1, int(x1))
    if x1 < x0:
        return
    if alpha >= 1.0:
        row = bytes(rgb) * (x1 - x0 + 1)
        i = (y * FW + x0) * 3
        FB[i:i + len(row)] = row
    else:
        for x in range(x0, x1 + 1):
            _blend(x, y, rgb, alpha)


def rect(x0, y0, x1, y1, rgb, alpha=1.0):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        span(y, x0 * SS, x1 * SS, rgb, alpha)


def vgrad(x0, y0, x1, y1, top, bottom):
    """Vertical gradient rectangle, one colour per output row."""
    steps = max(1, int(y1 - y0))
    for k in range(steps + 1):
        t = k / steps
        rgb = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        rect(x0, y0 + k, x1, y0 + k + 1, rgb)


def ellipse(cx, cy, rx, ry, rgb, alpha=1.0, clip=None):
    """Filled axis-aligned ellipse; clip=(cx, cy, r) keeps it in a disc."""
    y_lo, y_hi = int((cy - ry) * SS), int((cy + ry) * SS)
    for y in range(y_lo, y_hi + 1):
        fy = (y + 0.5) / SS
        t = (fy - cy) / ry
        if abs(t) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        x0, x1 = (cx - dx) * SS, (cx + dx) * SS
        if clip is not None:
            ccx, ccy, cr = clip
            ct = (fy - ccy) / cr
            if abs(ct) >= 1.0:
                continue
            cdx = cr * math.sqrt(1.0 - ct * ct)
            x0 = max(x0, (ccx - cdx) * SS)
            x1 = min(x1, (ccx + cdx) * SS)
        span(y, x0, x1, rgb, alpha)


def disc(cx, cy, r, rgb, alpha=1.0, clip=None):
    ellipse(cx, cy, r, r, rgb, alpha, clip)


def ring(cx, cy, r_out, r_in, rgb, alpha=1.0):
    y_lo, y_hi = int((cy - r_out) * SS), int((cy + r_out) * SS)
    for y in range(y_lo, y_hi + 1):
        fy = (y + 0.5) / SS
        t = (fy - cy) / r_out
        if abs(t) >= 1.0:
            continue
        dx = r_out * math.sqrt(1.0 - t * t)
        ti = (fy - cy) / r_in
        if abs(ti) < 1.0:
            dxi = r_in * math.sqrt(1.0 - ti * ti)
            span(y, (cx - dx) * SS, (cx - dxi) * SS, rgb, alpha)
            span(y, (cx + dxi) * SS, (cx + dx) * SS, rgb, alpha)
        else:
            span(y, (cx - dx) * SS, (cx + dx) * SS, rgb, alpha)


def polygon(points, rgb, alpha=1.0):
    """Scanline polygon fill (even-odd), points in output coords."""
    ys = [p[1] for p in points]
    y_lo, y_hi = int(min(ys) * SS), int(max(ys) * SS)
    n = len(points)
    for y in range(y_lo, y_hi + 1):
        fy = (y + 0.5) / SS
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= fy < y2) or (y2 <= fy < y1):
                nodes.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i] * SS, nodes[i + 1] * SS, rgb, alpha)


def capsule(x1, y1, x2, y2, width, rgb, alpha=1.0):
    """Thick line segment with round caps."""
    r = width / 2.0
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
    for k in range(steps + 1):
        t = k / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, rgb, alpha)


def polyline(points, width, rgb, alpha=1.0):
    for i in range(len(points) - 1):
        capsule(points[i][0], points[i][1],
                points[i + 1][0], points[i + 1][1], width, rgb, alpha)


def bezier(p0, p1, p2, p3, width, rgb, alpha=1.0):
    pts = []
    for k in range(41):
        t = k / 40.0
        u = 1.0 - t
        x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
             + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
        y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
             + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
        pts.append((x, y))
    polyline(pts, width, rgb, alpha)
    return pts


def arc(cx, cy, r, a0, a1, width, rgb, alpha=1.0):
    pts = []
    steps = max(4, int(abs(a1 - a0) * r / 6))
    for k in range(steps + 1):
        a = a0 + (a1 - a0) * k / steps
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polyline(pts, width, rgb, alpha)


def outlined_ellipse(cx, cy, rx, ry, fill, line, lw=7):
    ellipse(cx, cy, rx + lw, ry + lw, line)
    ellipse(cx, cy, rx, ry, fill)


def outlined_polygon(points, fill, line, lw=7):
    polygon(points, fill)
    polyline(points + [points[0]], lw, line)


# ---------------------------------------------------------------- palette
INK = (38, 32, 66)          # deep navy outline
WALL_TOP = (16, 92, 110)    # saturated teal cabin wall
WALL_BOT = (10, 54, 84)
SPACE_TOP = (24, 30, 92)
SPACE_BOT = (8, 12, 48)
RIM = (244, 114, 32)        # porthole orange
RIM_DARK = (178, 62, 18)
EARTH = (34, 128, 224)
EARTH_DEEP = (22, 92, 190)
LAND = (52, 196, 104)
LAND_DARK = (34, 158, 84)
CLOUD = (245, 250, 255)
FUR = (242, 150, 52)        # corgi orange
FUR_DARK = (214, 112, 30)
FUR_LIGHT = (252, 190, 96)
CREAM = (255, 244, 222)
PINK = (250, 140, 150)
SUIT = (248, 250, 252)
SUIT_SHADE = (196, 214, 230)
RED = (226, 48, 56)
TEAL = (20, 176, 176)
NOODLE = (255, 206, 84)
NOODLE_DARK = (224, 158, 40)
BROTH = (250, 164, 60)
CUP = (226, 48, 56)
CUP_DARK = (172, 30, 44)
YOLK = (255, 176, 32)
GLASS = (168, 226, 255)


def star(cx, cy, r, rgb=(255, 246, 200)):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
             (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
             (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
             (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], rgb)


def draw_cabin_and_window():
    """Teal cabin wall, one huge round window, Earth filling its base."""
    vgrad(0, 0, W, H, WALL_TOP, WALL_BOT)
    # wall panel seams + hazard stripes in the corners, kept at the edges
    for x in (64, 960):
        rect(x, 0, x + 6, H, (8, 44, 66))
    for k in range(6):
        polygon([(k * 44, 0), (k * 44 + 24, 0), (k * 44 + 24 - 60, 60),
                 (k * 44 - 60, 60)], (250, 190, 40) if k % 2 else INK)
        polygon([(W - k * 44, H), (W - k * 44 - 24, H),
                 (W - k * 44 - 24 + 60, H - 60), (W - k * 44 + 60, H - 60)],
                (250, 190, 40) if k % 2 else INK)

    cx, cy, r_out, r_in = 512, 462, 442, 392
    disc(cx, cy, r_out + 10, INK)
    disc(cx, cy, r_out, RIM)
    disc(cx, cy, r_in + 14, RIM_DARK)
    # space inside the glass: gradient clipped to the inner disc
    for row in range(int(cy - r_in), int(cy + r_in) + 1):
        t = (row - (cy - r_in)) / (2 * r_in)
        rgb = tuple(int(SPACE_TOP[i] + (SPACE_BOT[i] - SPACE_TOP[i]) * t)
                    for i in range(3))
        dy = row - cy
        dx = math.sqrt(max(0.0, r_in * r_in - dy * dy))
        rect(cx - dx, row, cx + dx, row + 1, rgb)
    clip = (cx, cy, r_in)
    # stars, denser away from where the corgi will sit
    seed = 1234567
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = cx - r_in + (seed % (2 * r_in))
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = cy - r_in + (seed % (2 * r_in))
        if math.hypot(sx - cx, sy - cy) < r_in - 14:
            disc(sx, sy, 2 + (seed % 3), (255, 250, 220))
    for sx, sy, sr in ((196, 196, 17), (842, 168, 14), (884, 420, 12),
                       (150, 470, 11), (760, 250, 10)):
        star(sx, sy, sr)
    # a small ringed planet, top right, for the space read
    disc(806, 238, 30, INK, clip=clip)
    disc(806, 238, 26, (250, 170, 90), clip=clip)
    ellipse(806, 246, 26, 9, (226, 120, 70), clip=clip)
    disc(794, 226, 8, (252, 210, 150), clip=clip)

    # Earth: a huge arc across the bottom of the window
    disc(512, 928, 560, EARTH_DEEP, clip=clip)
    disc(512, 908, 560, EARTH, clip=clip)
    for bx, by, brx, bry, col in (
            (300, 712, 120, 52, LAND), (430, 762, 96, 44, LAND_DARK),
            (640, 728, 132, 56, LAND), (770, 780, 92, 40, LAND_DARK),
            (520, 686, 70, 30, LAND), (196, 776, 74, 34, LAND_DARK)):
        ellipse(bx, by, brx, bry, col, clip=clip)
    for bx, by, brx, bry in ((340, 676, 110, 24), (600, 668, 130, 26),
                             (760, 726, 96, 20), (250, 748, 84, 18),
                             (500, 748, 120, 22)):
        ellipse(bx, by, brx, bry, CLOUD, alpha=0.92, clip=clip)
    # atmosphere glow along Earth's limb
    for k in range(61):
        a = math.radians(205 + 130 * k / 60)
        px, py = 512 + 556 * math.cos(a), 908 + 556 * math.sin(a)
        if math.hypot(px - cx, py - cy) < r_in - 6:
            disc(px, py, 6, (150, 220, 255), alpha=0.85)

    # porthole bolts around the rim
    for k in range(12):
        a = k * math.pi / 6 + 0.13
        bx, by = cx + 417 * math.cos(a), cy + 417 * math.sin(a)
        disc(bx, by, 13, INK)
        disc(bx, by, 9, (255, 214, 120))
        disc(bx - 3, by - 3, 3, (255, 244, 200))


FONT = {
    "R": ("11110", "10001", "11110", "10100", "10010"),
    "A": ("01110", "10001", "11111", "10001", "10001"),
    "M": ("10001", "11011", "10101", "10001", "10001"),
    "E": ("11111", "10000", "11110", "10000", "11111"),
    "N": ("10001", "11001", "10101", "10011", "10001"),
    "H": ("10001", "10001", "11111", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "01110"),
    "T": ("11111", "00100", "00100", "00100", "00100"),
    "!": ("00100", "00100", "00100", "00000", "00100"),
}


def draw_text(text, x, y, scale, rgb):
    cx = x
    for ch in text:
        glyph = FONT.get(ch)
        if glyph:
            for row_i, row in enumerate(glyph):
                for col_i, bit in enumerate(row):
                    if bit == "1":
                        rect(cx + col_i * scale, y + row_i * scale,
                             cx + (col_i + 1) * scale - 1,
                             y + (row_i + 1) * scale - 1, rgb)
        cx += 6 * scale


def draw_suit_and_paws():
    """Tiny white spacesuit under the huge head, short legs kicking free."""
    # backpack peeking behind the left shoulder
    outlined_polygon([(238, 640), (318, 612), (336, 820), (252, 848)],
                     TEAL, INK, 7)
    rect(262, 660, 306, 700, (16, 130, 140))
    disc(284, 742, 17, RED)
    disc(284, 742, 8, (255, 190, 190))
    # torso: a rounded trapezoid, deliberately small under the head
    outlined_polygon([(318, 622), (548, 622), (596, 856), (272, 856)],
                     SUIT, INK, 8)
    polygon([(318, 622), (548, 622), (566, 716), (302, 716)], SUIT_SHADE)
    # chest control panel with chunky buttons
    outlined_polygon([(372, 688), (496, 688), (504, 786), (364, 786)],
                     (24, 64, 96), INK, 6)
    for bx, by, col in ((398, 716, RED), (434, 716, (255, 196, 40)),
                        (470, 716, (64, 220, 130)), (398, 752, TEAL),
                        (434, 752, (250, 140, 200)), (470, 752, (120, 170, 255))):
        disc(bx, by, 13, INK)
        disc(bx, by, 10, col)
        disc(bx - 3, by - 3, 3, (255, 255, 255))
    # belt + red suit stripes
    rect(286, 812, 582, 840, RED)
    rect(404, 812, 464, 840, (255, 196, 40))
    capsule(322, 640, 300, 800, 13, RED)
    capsule(546, 640, 568, 800, 13, RED)
    # short legs and orange boots, kicked apart in zero gravity
    capsule(356, 850, 306, 922, 52, SUIT)
    capsule(356, 850, 306, 922, 52, SUIT)
    polyline([(356, 850), (306, 922)], 58, INK)
    polyline([(356, 850), (306, 922)], 46, SUIT)
    polyline([(516, 850), (574, 916)], 58, INK)
    polyline([(516, 850), (574, 916)], 46, SUIT)
    outlined_ellipse(288, 938, 58, 34, RIM, INK, 7)
    outlined_ellipse(596, 932, 58, 34, RIM, INK, 7)
    rect(240, 952, 336, 966, INK)
    rect(548, 946, 644, 960, INK)
    # left arm waving, paw open toward the viewer
    polyline([(322, 660), (196, 560)], 62, INK)
    polyline([(322, 660), (196, 560)], 50, SUIT)
    capsule(232, 596, 208, 572, 16, RED)
    outlined_ellipse(168, 524, 52, 58, FUR, INK, 7)
    for tx, ty in ((130, 486), (162, 468), (196, 482)):
        outlined_ellipse(tx, ty, 17, 24, FUR, INK, 5)
    ellipse(168, 538, 26, 22, PINK)
    for tx, ty in ((138, 502), (168, 494), (196, 504)):
        ellipse(tx, ty, 9, 11, PINK)


def draw_head():
    """The big cheerful face: ears up, eyes on the noodle, slurping."""
    # ears first, tall and unmistakably corgi
    outlined_polygon([(232, 336), (176, 104), (362, 188), (374, 318)],
                     FUR, INK, 8)
    outlined_polygon([(634, 336), (692, 104), (504, 188), (492, 318)],
                     FUR, INK, 8)
    polygon([(248, 302), (214, 158), (332, 218), (342, 302)], PINK)
    polygon([(618, 302), (654, 158), (534, 218), (524, 302)], PINK)
    # head
    outlined_ellipse(433, 428, 238, 208, FUR, INK, 9)
    ellipse(433, 356, 196, 128, FUR_LIGHT)
    ellipse(433, 428, 238, 208, FUR, alpha=0.0)
    # cream forehead blaze and muzzle
    polygon([(398, 232), (468, 232), (452, 420), (414, 420)], CREAM)
    outlined_ellipse(433, 524, 156, 112, CREAM, INK, 6)
    ellipse(322, 500, 62, 48, (252, 176, 120))
    ellipse(544, 500, 62, 48, (252, 176, 120))
    ellipse(300, 512, 34, 24, PINK, alpha=0.75)
    ellipse(566, 512, 34, 24, PINK, alpha=0.75)
    # raised happy brows
    arc(348, 356, 52, math.radians(205), math.radians(325), 13, INK)
    arc(518, 356, 52, math.radians(215), math.radians(335), 13, INK)
    # big eyes, both pupils slid right-down toward the escaping noodle
    for ex in (348, 518):
        outlined_ellipse(ex, 416, 47, 56, (255, 255, 255), INK, 6)
        disc(ex + 20, 436, 27, (52, 34, 24))
        disc(ex + 20, 436, 15, (16, 12, 10))
        disc(ex + 29, 426, 9, (255, 255, 255))
        disc(ex + 10, 448, 5, (255, 255, 255))
    # nose
    outlined_ellipse(433, 496, 44, 32, (64, 36, 44), INK, 6)
    ellipse(418, 486, 15, 9, (150, 110, 120))
    capsule(433, 526, 433, 544, 7, INK)
    # open slurping mouth, tongue out, noodle lands here later
    outlined_ellipse(433, 588, 62, 48, (120, 34, 44), INK, 7)
    ellipse(433, 606, 42, 28, (196, 64, 84))
    outlined_ellipse(452, 634, 34, 20, PINK, INK, 5)
    # happy cheek creases
    arc(330, 552, 44, math.radians(20), math.radians(110), 8, FUR_DARK)
    arc(536, 552, 44, math.radians(70), math.radians(160), 8, FUR_DARK)
    # a few freckle dots on the muzzle
    for fx, fy in ((372, 536), (392, 552), (474, 552), (494, 536)):
        disc(fx, fy, 5, FUR_DARK)


def draw_helmet():
    """Glass bubble over the head, drawn after the face so it reads as glass."""
    disc(433, 420, 304, GLASS, alpha=0.10)
    ring(433, 420, 308, 292, (210, 244, 255))
    ring(433, 420, 292, 286, (120, 196, 235))
    arc(433, 420, 262, math.radians(196), math.radians(262), 20,
        (255, 255, 255), alpha=0.75)
    arc(433, 420, 262, math.radians(24), math.radians(58), 13,
        (255, 255, 255), alpha=0.5)
    # collar ring where helmet meets suit
    outlined_ellipse(433, 682, 152, 26, (255, 196, 40), INK, 7)
    ellipse(433, 675, 152, 20, (255, 220, 110))
    for bx in (336, 392, 433, 474, 530):
        disc(bx, 682, 8, INK)
        disc(bx, 682, 5, (255, 240, 200))
    # little antenna with a blinking ball, noodle will loop near it
    capsule(640, 250, 706, 158, 11, INK)
    disc(714, 148, 24, INK)
    disc(714, 148, 19, RED)
    disc(706, 140, 7, (255, 200, 200))


def draw_ramen_cup():
    """Big instant-ramen cup floating lower right, tilted, label readable."""
    # cup body, slightly tapered, with a cream label band
    outlined_polygon([(646, 690), (916, 690), (872, 928), (690, 928)],
                     CUP, INK, 8)
    polygon([(660, 756), (902, 756), (888, 856), (674, 856)], CREAM)
    polygon([(646, 690), (916, 690), (908, 736), (654, 736)], CUP_DARK)
    draw_text("RAMEN", 676, 784, 8, CUP)
    draw_text("HOT!", 712, 874, 6, (255, 220, 120))
    # steam curls rising and drifting sideways in zero gravity
    for sx, sway in ((706, -26), (782, 30), (852, -18)):
        bezier((sx, 648), (sx + sway, 606), (sx - sway, 574),
               (sx + sway // 2, 540), 10, (255, 255, 255), alpha=0.4)
    # broth surface and the noodle mound
    outlined_ellipse(781, 688, 142, 46, BROTH, INK, 7)
    ellipse(781, 680, 126, 36, (255, 196, 96))
    for k in range(9):
        a = k * 0.9
        nx = 781 + 92 * math.cos(a)
        ny = 676 + 22 * math.sin(a * 1.7)
        arc(nx, ny, 30, math.radians(180), math.radians(360), 11,
            NOODLE_DARK)
        arc(nx, ny - 3, 30, math.radians(180), math.radians(360), 7,
            NOODLE)
    # halved egg and narutomaki riding the broth
    outlined_ellipse(690, 676, 40, 27, (255, 252, 240), INK, 5)
    disc(690, 674, 16, YOLK)
    disc(684, 668, 5, (255, 224, 150))
    outlined_ellipse(884, 682, 34, 24, (255, 252, 240), INK, 5)
    arc(884, 682, 15, 0, math.radians(300), 8, PINK)
    # spring-onion flecks
    for gx, gy in ((736, 662), (806, 656), (842, 694), (724, 700),
                   (790, 702)):
        disc(gx, gy, 8, (52, 196, 104))
        disc(gx, gy, 4, (190, 245, 200))


def draw_chopsticks_and_noodles():
    """Right paw grips chopsticks; one strand escapes all the way to the mouth."""
    # the lifted noodle bundle above the cup
    for k, off in enumerate((-44, -26, -9, 9, 26, 44)):
        bezier((781 + off, 566), (766 + off, 616), (796 + off, 640),
               (778 + off, 684), 15, NOODLE_DARK)
        bezier((781 + off, 566), (766 + off, 616), (796 + off, 640),
               (778 + off, 684), 10, NOODLE)
    ellipse(781, 562, 62, 30, NOODLE)
    arc(781, 560, 44, math.radians(180), math.radians(360), 10,
        NOODLE_DARK)
    # chopsticks from the paw to the bundle, tips pinching it
    capsule(612, 618, 792, 540, 17, INK)
    capsule(612, 618, 792, 540, 11, (150, 92, 44))
    capsule(624, 656, 800, 574, 17, INK)
    capsule(624, 656, 800, 574, 11, (176, 112, 56))
    # right arm + paw wrapped over the sticks
    polyline([(548, 668), (618, 636)], 62, INK)
    polyline([(548, 668), (618, 636)], 50, SUIT)
    capsule(584, 650, 604, 640, 16, RED)
    outlined_ellipse(626, 632, 46, 42, FUR, INK, 7)
    for tx, ty in ((604, 606), (634, 600), (660, 612)):
        outlined_ellipse(tx, ty, 15, 20, FUR, INK, 5)
    ellipse(626, 646, 20, 16, PINK)
    # THE strand: from the bundle, looping in zero gravity into the mouth
    bezier((742, 556), (640, 470), (560, 640), (486, 584), 21, NOODLE_DARK)
    bezier((742, 556), (640, 470), (560, 640), (486, 584), 14, NOODLE)
    bezier((742, 556), (676, 512), (612, 560), (540, 566), 8,
           (255, 232, 160))
    # a second runaway strand orbiting the helmet like a satellite
    arc(714, 148, 44, math.radians(200), math.radians(520), 14,
        NOODLE_DARK)
    arc(714, 148, 44, math.radians(200), math.radians(520), 9, NOODLE)
    # loose noodle curls drifting free
    for cx, cy, r in ((150, 760, 34), (918, 330, 30), (120, 300, 26)):
        arc(cx, cy, r, math.radians(20), math.radians(330), 13,
            NOODLE_DARK)
        arc(cx, cy, r, math.radians(20), math.radians(330), 8, NOODLE)
        arc(cx, cy, r - 14, math.radians(140), math.radians(430), 8,
            NOODLE)


def draw_floating_bits():
    """Broth droplets, a spare egg half, fish cake and seasoning packet."""
    for dx, dy, dr in ((712, 420, 16), (724, 512, 12), (664, 300, 11),
                       (880, 540, 14), (210, 880, 13), (930, 800, 11),
                       (300, 150, 10)):
        disc(dx, dy, dr + 4, INK)
        disc(dx, dy, dr, (255, 176, 72))
        disc(dx - dr // 3, dy - dr // 3, max(3, dr // 3),
             (255, 236, 190))
    # spare egg half tumbling top-left of the cup
    outlined_ellipse(918, 452, 46, 36, (255, 252, 240), INK, 6)
    disc(918, 450, 20, YOLK)
    disc(910, 442, 6, (255, 224, 150))
    # narutomaki slice near the waving paw
    outlined_ellipse(128, 660, 40, 40, (255, 252, 240), INK, 6)
    arc(128, 660, 22, math.radians(10), math.radians(330), 11, PINK)
    disc(128, 660, 8, PINK)
    # seasoning packet, tilted, bottom-left
    outlined_polygon([(96, 812), (196, 776), (226, 862), (126, 898)],
                     (255, 196, 40), INK, 6)
    polygon([(104, 826), (192, 794), (200, 820), (112, 852)], RED)
    draw_text("HOT!", 116, 834, 4, (255, 255, 255))
    # sparkle accents
    for sx, sy, sr in ((96, 150, 16), (950, 120, 15), (956, 640, 13),
                       (84, 500, 12)):
        star(sx, sy, sr, (255, 226, 130))


def downsample():
    """Box-downsample the supersampled framebuffer to 1024x1024 RGB rows."""
    rows = []
    for y in range(H):
        row = bytearray(W * 3)
        base0 = (2 * y) * FW * 3
        base1 = (2 * y + 1) * FW * 3
        for x in range(W):
            i0 = base0 + 6 * x
            i1 = base1 + 6 * x
            o = 3 * x
            row[o] = (FB[i0] + FB[i0 + 3] + FB[i1] + FB[i1 + 3] + 2) >> 2
            row[o + 1] = (FB[i0 + 1] + FB[i0 + 4] + FB[i1 + 1]
                          + FB[i1 + 4] + 2) >> 2
            row[o + 2] = (FB[i0 + 2] + FB[i0 + 5] + FB[i1 + 2]
                          + FB[i1 + 5] + 2) >> 2
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw_cabin_and_window()
    draw_suit_and_paws()
    draw_head()
    draw_helmet()
    draw_ramen_cup()
    draw_chopsticks_and_noodles()
    draw_floating_bits()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", downsample())
    print(f"wrote /output/entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
