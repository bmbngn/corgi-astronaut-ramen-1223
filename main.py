#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity -- one PNG, stdlib only.

Scene (from the kit brief, not just the title): a cheerful corgi in a
tiny astronaut spacesuit, floating weightless beside a window that
overlooks Earth, trying to eat instant ramen with chopsticks. The
judge weighs, in order: the whole scene being present, how funny the
moment is, the corgi's charm, visual craft, and inventiveness as one
whole scene. Dog, noodle cup and Earth must read at a glance.

Composition choices
-------------------
* One huge round porthole fills the frame, so Earth (a big blue arc
  with continents and clouds) is unmissable behind the dog instead
  of being a small sticker in a corner.
* The corgi is the largest object, tilted diagonally as if slowly
  tumbling, short suit legs kicked out, ears up inside a glass
  helmet bubble. Its eyes track the noodles sideways -- the classic
  cross-eyed concentration face -- while one long noodle strand runs
  from the chopsticks straight into its open, tongue-out mouth.
* The comedy is weightlessness itself: broth droplets, a halved egg
  and a fish-cake slice float free, one noodle loop has escaped and
  orbits the helmet, and the cup is held at paw's length like it
  might drift away. Nothing sits on a surface; there is no floor.
* Saturated flat colour with dark-navy outlines and soft alpha
  shading, bright against deep space, so the moment reads in two
  seconds at thumbnail size.

Rendering: a tiny scanline rasteriser (circles, ellipses, polygons,
capsule strokes, bezier noodle strands) over an RGB bytearray, then
a hand-rolled PNG encoder (zlib + CRC chunks). No third-party
imports at all -- the grader sandbox is bare Python, so PIL must
never be touched. Output is exactly 1024x1024, well under 1 MiB.
An optional argv path exists only for local testing; the grader
runs with no arguments and gets /output/entry.png.
"""

import math
import struct
import sys
import zlib

W = H = 1024

# Palette: saturated storybook colour against deep space navy.
INK = (24, 32, 58)          # outline navy, never pure black
SPACE_TOP = (13, 22, 52)
SPACE_BOT = (30, 52, 96)
CABIN_TOP = (38, 58, 92)
CABIN_BOT = (20, 32, 58)
RIM = (176, 192, 214)
RIM_DARK = (104, 124, 156)
EARTH_BLUE = (38, 116, 214)
EARTH_DEEP = (22, 78, 168)
LAND = (74, 184, 110)
LAND_DRY = (214, 196, 116)
CLOUD = (245, 250, 255)
FUR = (232, 138, 52)        # corgi orange
FUR_DARK = (196, 104, 34)
CREAM = (255, 240, 216)
PINK = (244, 150, 160)
SUIT = (244, 247, 252)
SUIT_SHADE = (196, 212, 232)
ACCENT = (232, 72, 60)      # suit red-orange
TEAL = (32, 178, 170)
GOLD = (250, 190, 60)
NOODLE = (252, 214, 120)
BROTH = (238, 140, 52)
CUP = (226, 62, 52)
CUP_DARK = (172, 38, 34)


class Canvas:
    """RGB framebuffer with scanline fills and capsule strokes."""

    def __init__(self, width=W, height=H):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)

    def _span(self, y, x0, x1, color, alpha=255):
        """Fill one horizontal run, clipped to the canvas."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        if alpha >= 255:
            row = bytes(color) * (x1 - x0 + 1)
            self.px[base:base + len(row)] = row
        else:
            inv = 255 - alpha
            r, g, b = color
            for i in range(base, base + (x1 - x0 + 1) * 3, 3):
                self.px[i] = (r * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * inv) // 255

    def vgradient(self, top, bottom):
        for y in range(self.h):
            t = y / (self.h - 1)
            color = tuple(round(top[i] + (bottom[i] - top[i]) * t)
                          for i in range(3))
            self._span(y, 0, self.w - 1, color)

    def circle(self, cx, cy, r, color, alpha=255, clip=None):
        self.ellipse(cx, cy, r, r, color, alpha=alpha, clip=clip)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, clip=None):
        """Axis-aligned ellipse by scanline; clip=(cx, cy, r) circle."""
        y_lo = max(0, int(math.floor(cy - ry)))
        y_hi = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y_lo, y_hi + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            half = rx * math.sqrt(1 - dy * dy)
            x0, x1 = cx - half, cx + half
            if clip is not None:
                ccx, ccy, cr = clip
                cdy = y - ccy
                if abs(cdy) > cr:
                    continue
                chalf = math.sqrt(cr * cr - cdy * cdy)
                x0 = max(x0, ccx - chalf)
                x1 = min(x1, ccx + chalf)
            self._span(y, x0, x1, color, alpha)

    def ring(self, cx, cy, r_out, r_in, color, alpha=255):
        y_lo = max(0, int(math.floor(cy - r_out)))
        y_hi = min(self.h - 1, int(math.ceil(cy + r_out)))
        for y in range(y_lo, y_hi + 1):
            dy = y - cy
            if abs(dy) > r_out:
                continue
            half_out = math.sqrt(r_out * r_out - dy * dy)
            if abs(dy) < r_in:
                half_in = math.sqrt(r_in * r_in - dy * dy)
                self._span(y, cx - half_out, cx - half_in, color, alpha)
                self._span(y, cx + half_in, cx + half_out, color, alpha)
            else:
                self._span(y, cx - half_out, cx + half_out, color, alpha)

    def polygon(self, points, color, alpha=255):
        """Even-odd scanline polygon fill."""
        ys = [p[1] for p in points]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(points)
        for y in range(y_lo, y_hi + 1):
            nodes = []
            for i in range(n):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, nodes[i], nodes[i + 1], color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=255, clip=None):
        """Thick line with round caps, stamped along the segment."""
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        r, color, alpha, clip=clip)

    def polyline(self, points, r, color, alpha=255, clip=None):
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            self.capsule(x1, y1, x2, y2, r, color, alpha, clip=clip)

    def bezier(self, p0, p1, p2, p3, r, color, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, r, color, alpha)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=255, clip=None):
        steps = max(8, int(abs(a1 - a0) * r / 4))
        pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
                cy + r * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width / 2, color, alpha, clip=clip)

    def rounded_rect(self, x, y, w, h, r, color, alpha=255):
        self.polygon([(x + r, y), (x + w - r, y), (x + w, y + r),
                      (x + w, y + h - r), (x + w - r, y + h),
                      (x + r, y + h), (x, y + h - r), (x, y + r)],
                     color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, line=7):
        self.ellipse(cx, cy, rx + line, ry + line, INK)
        self.ellipse(cx, cy, rx, ry, fill)

    def outlined_polygon(self, points, fill, line=7):
        self.polygon(points, fill)
        self.polyline(points + [points[0]], line / 2, INK)


# Deterministic star field (fixed seed by construction, no RNG state
# to disagree between runs): (x, y, radius) inside the porthole.
STARS = [
    (210, 180, 4), (320, 120, 3), (470, 150, 5), (640, 110, 3),
    (790, 170, 4), (880, 300, 3), (150, 360, 3), (250, 300, 2),
    (560, 220, 3), (720, 260, 2), (840, 430, 3), (180, 540, 2),
    (920, 540, 2), (390, 90, 2), (90, 250, 3), (950, 210, 4),
    (300, 210, 2), (680, 330, 2), (520, 90, 3), (120, 660, 2),
]

WINDOW = (512, 468, 404)  # cx, cy, inner radius of the porthole


def draw_cabin_and_window(c: Canvas) -> None:
    """Cabin wall, giant porthole, stars, moon and Earth below."""
    c.vgradient(CABIN_TOP, CABIN_BOT)
    # Wall panel seams and rivets, kept quiet so the window dominates.
    for x in (64, 960):
        c.capsule(x, 0, x, H, 3, INK, alpha=90)
    for y in (70, 954):
        c.capsule(0, y, W, y, 3, INK, alpha=90)
    for x in range(48, W, 128):
        for y in (36, 988):
            c.circle(x, y, 7, RIM_DARK)
            c.circle(x - 2, y - 2, 2.5, RIM)
    # A small blinking-looking status light panel, bottom-left corner.
    c.rounded_rect(28, 856, 118, 74, 14, INK)
    c.rounded_rect(36, 864, 102, 58, 10, (30, 46, 78))
    for i, col in enumerate((ACCENT, GOLD, TEAL)):
        c.circle(62 + i * 34, 893, 11, col)
        c.circle(58 + i * 34, 889, 3.5, CLOUD)

    cx, cy, r = WINDOW
    # Space inside the glass: vertical gradient clipped to the circle.
    for y in range(cy - r, cy + r + 1):
        t = (y - (cy - r)) / (2 * r)
        color = tuple(round(SPACE_TOP[i] + (SPACE_BOT[i] - SPACE_TOP[i]) * t)
                      for i in range(3))
        half = math.sqrt(max(0, r * r - (y - cy) ** 2))
        c._span(y, cx - half, cx + half, color)
    for sx, sy, sr in STARS:
        if math.hypot(sx - cx, sy - cy) < r - 14:
            c.circle(sx, sy, sr, CLOUD)
            c.circle(sx, sy, sr * 2.1, CLOUD, alpha=42)
    # Crescent moon, top-left of the glass.
    c.circle(258, 218, 44, (250, 238, 196), clip=WINDOW)
    c.circle(282, 202, 40, (20, 34, 72), clip=WINDOW)

    # Earth: a huge arc filling the lower-right of the porthole, big
    # enough to read at a glance around the corgi's body -- a thin
    # sliver at the bottom would fail the brief's first criterion.
    ex, ey, er = 705, 985, 565
    for y in range(cy - r, cy + r + 1):
        dy = y - ey
        if abs(dy) > er:
            continue
        half = math.sqrt(er * er - dy * dy)
        chalf = math.sqrt(max(0, r * r - (y - cy) ** 2))
        t = max(0.0, min(1.0, (y - 540) / 340))
        color = tuple(round(EARTH_BLUE[i] + (EARTH_DEEP[i] - EARTH_BLUE[i]) * t)
                      for i in range(3))
        c._span(y, max(ex - half, cx - chalf), min(ex + half, cx + chalf),
                color)
    # Continents and cloud swirls, all clipped to the glass.
    for (lx, ly, lrx, lry, col) in (
            (300, 790, 130, 58, LAND), (860, 560, 120, 50, LAND),
            (880, 760, 130, 66, LAND_DRY), (640, 850, 170, 58, LAND),
            (400, 870, 100, 44, LAND_DRY), (790, 660, 90, 36, LAND),
            (240, 680, 80, 40, LAND_DRY)):
        c.ellipse(lx, ly, lrx, lry, col, clip=WINDOW)
    for (lx, ly, lrx, lry) in (
            (300, 730, 140, 28), (860, 640, 150, 30), (600, 830, 200, 30),
            (850, 470, 110, 24), (260, 840, 120, 24), (700, 740, 140, 26)):
        c.ellipse(lx, ly, lrx, lry, CLOUD, alpha=205, clip=WINDOW)
    # Atmosphere glow along Earth's limb, clipped to the glass so it
    # never streaks across the cabin wall outside the porthole.
    c.arc(ex, ey, er - 4, math.radians(195), math.radians(345), 12,
          (140, 210, 255), alpha=150, clip=WINDOW)

    # Porthole rim: metal ring, inner shadow, bolts, glass glint.
    c.ring(cx, cy, r + 34, r, RIM)
    c.ring(cx, cy, r + 34, r + 26, RIM_DARK)
    c.ring(cx, cy, r + 6, r, INK, alpha=120)
    for i in range(12):
        a = i * math.pi / 6 + 0.13
        bx, by = cx + (r + 17) * math.cos(a), cy + (r + 17) * math.sin(a)
        c.circle(bx, by, 10, RIM_DARK)
        c.circle(bx - 3, by - 3, 3.5, CLOUD)
    c.arc(cx, cy, r - 46, math.radians(196), math.radians(248), 20,
          CLOUD, alpha=52)
    c.arc(cx, cy, r - 84, math.radians(206), math.radians(240), 10,
          CLOUD, alpha=40)


def draw_backpack_and_legs(c: Canvas) -> None:
    """Life-support backpack behind the body; short kicking suit legs."""
    # Backpack with two tanks, peeking out on the left.
    c.outlined_polygon([(196, 520), (300, 478), (352, 560), (330, 790),
                        (222, 820), (178, 690)], SUIT_SHADE, line=8)
    for tx in (232, 292):
        c.outlined_ellipse(tx, 640, 34, 118, RIM, line=6)
        c.ellipse(tx - 10, 600, 12, 70, CLOUD, alpha=150)
        c.circle(tx, 512, 16, ACCENT)
    c.circle(262, 782, 17, TEAL)
    c.circle(262, 782, 8, CLOUD)
    # Antenna with a gold tip, wobbling in zero gravity.
    c.capsule(240, 500, 168, 372, 6, INK)
    c.circle(164, 364, 15, GOLD)
    c.circle(158, 358, 5, CLOUD)
    c.arc(164, 364, 34, math.radians(-70), math.radians(40), 6,
          GOLD, alpha=170)

    # Legs: stubby corgi legs in suit trousers, boots kicked apart.
    c.capsule(392, 790, 318, 896, 56, INK)
    c.capsule(392, 790, 318, 896, 47, SUIT)
    c.capsule(596, 800, 664, 902, 56, INK)
    c.capsule(596, 800, 664, 902, 47, SUIT)
    for bx, by, tilt in ((300, 922, -18), (690, 926, 16)):
        c.outlined_ellipse(bx, by, 74, 46, ACCENT, line=8)
        c.ellipse(bx, by + 22, 74, 24, CUP_DARK)
        c.ellipse(bx - 24, by - 16, 26, 12, CLOUD, alpha=170)
        # Paw-pad dots on the boot soles sell the dog inside the suit.
        c.ellipse(bx + tilt, by + 8, 17, 12, PINK)
        for dx in (-30, 0, 30):
            c.circle(bx + tilt + dx, by - 12, 7, PINK)


def draw_body(c: Canvas) -> None:
    """Round suit torso, chest controls, hose and mission patch."""
    # Torso: a loaf-shaped corgi body zipped into a white suit.
    c.outlined_ellipse(478, 672, 252, 198, SUIT, line=9)
    c.ellipse(478, 730, 196, 128, SUIT_SHADE, alpha=110)
    c.ellipse(398, 596, 130, 74, CLOUD, alpha=190)
    # Belly zipper curving down the middle.
    c.bezier((478, 540), (462, 640), (494, 740), (478, 842), 5, RIM_DARK)
    for zy in range(566, 830, 34):
        c.capsule(466, zy, 490, zy, 4, RIM_DARK)
    # Red suit stripes over the shoulders.
    c.arc(478, 672, 238, math.radians(196), math.radians(252), 30, ACCENT)
    c.arc(478, 672, 238, math.radians(288), math.radians(344), 30, ACCENT)
    # Chest control box with chunky buttons and a tiny gauge, set low
    # enough that the helmet neck ring never covers it.
    c.rounded_rect(392, 668, 172, 118, 20, INK)
    c.rounded_rect(400, 676, 156, 102, 16, (52, 76, 118))
    c.circle(448, 712, 26, CLOUD)
    c.circle(448, 712, 20, (190, 226, 250))
    c.capsule(448, 712, 462, 698, 5, ACCENT)
    c.circle(448, 712, 5, INK)
    for i, col in enumerate((ACCENT, GOLD, TEAL)):
        c.circle(512, 696 + i * 32, 12, col)
        c.circle(508, 692 + i * 32, 4, CLOUD)
    for i in range(4):
        c.rounded_rect(418 + i * 34, 750, 24, 12, 5, TEAL if i % 2 else GOLD)
    # Mission patch: gold disc, tiny rocket, on the left chest.
    c.circle(322, 700, 42, INK)
    c.circle(322, 700, 36, GOLD)
    c.polygon([(322, 672), (336, 700), (322, 718), (308, 700)], ACCENT)
    c.circle(322, 694, 7, CLOUD)
    c.polygon([(310, 712), (298, 728), (314, 724)], TEAL)
    c.polygon([(334, 712), (346, 728), (330, 724)], TEAL)
    # Air hose from backpack to chest, looping in zero gravity.
    c.bezier((300, 700), (238, 640), (300, 560), (404, 640), 17, INK)
    c.bezier((300, 700), (238, 640), (300, 560), (404, 640), 11, TEAL)
    for t in (0.18, 0.38, 0.58, 0.78):
        mt = 1 - t
        hx = (mt ** 3 * 300 + 3 * mt * mt * t * 238
              + 3 * mt * t * t * 300 + t ** 3 * 404)
        hy = (mt ** 3 * 700 + 3 * mt * mt * t * 640
              + 3 * mt * t * t * 560 + t ** 3 * 640)
        c.circle(hx, hy, 13, INK, alpha=70)


def draw_head(c: Canvas) -> None:
    """Big corgi head: ears, blaze, cross-eyed noodle concentration."""
    hx, hy = 462, 392
    # Ears first, tall and pointy, poking up inside the helmet.
    for ear, inner in (
            ([(292, 344), (252, 104), (410, 232)], [(312, 306), (288, 162),
                                                     (374, 246)]),
            ([(516, 232), (656, 96), (640, 350)], [(546, 250), (620, 158),
                                                     (606, 308)])):
        c.outlined_polygon(ear, FUR, line=9)
        c.polygon(inner, PINK)
    # Head loaf with a darker orange cap shading.
    c.outlined_ellipse(hx, hy, 226, 196, FUR, line=9)
    c.ellipse(hx, hy - 96, 196, 104, FUR_DARK, alpha=120)
    c.ellipse(hx - 92, hy - 84, 96, 58, (250, 178, 96), alpha=170)
    # Cream cheeks and the white blaze running up the forehead.
    c.ellipse(hx - 128, hy + 88, 104, 82, CREAM)
    c.ellipse(hx + 128, hy + 88, 104, 82, CREAM)
    c.polygon([(hx - 34, hy - 178), (hx + 34, hy - 178),
               (hx + 58, hy + 60), (hx - 58, hy + 60)], CREAM)
    c.ellipse(hx, hy + 104, 118, 84, CREAM)
    # Rosy cheeks.
    c.ellipse(hx - 152, hy + 84, 40, 24, PINK, alpha=175)
    c.ellipse(hx + 152, hy + 84, 40, 24, PINK, alpha=175)
    # Raised, hopeful eyebrows.
    c.arc(hx - 92, hy - 66, 44, math.radians(205), math.radians(320),
          11, FUR_DARK)
    c.arc(hx + 92, hy - 66, 44, math.radians(220), math.radians(335),
          11, FUR_DARK)
    # Eyes locked sideways on the noodles: pupils pushed right and up,
    # which is where the comedy of concentration lives.
    for ex in (hx - 92, hx + 92):
        c.outlined_ellipse(ex, hy - 18, 40, 46, CLOUD, line=6)
        c.circle(ex + 17, hy - 30, 21, INK)
        c.circle(ex + 24, hy - 38, 7.5, CLOUD)
        c.circle(ex + 9, hy - 19, 3.5, CLOUD)
    # Nose with a broth droplet balanced on it.
    c.outlined_ellipse(hx, hy + 58, 42, 30, INK, line=5)
    c.ellipse(hx - 14, hy + 48, 15, 8, (120, 140, 180))
    c.circle(hx + 34, hy + 40, 11, BROTH)
    c.circle(hx + 30, hy + 36, 4, GOLD)
    # Open slurping mouth, tongue out to meet the noodle strand.
    c.outlined_ellipse(hx + 6, hy + 128, 62, 44, (122, 36, 40), line=6)
    c.ellipse(hx + 10, hy + 148, 42, 24, (244, 116, 140))
    c.capsule(hx + 10, hy + 136, hx + 10, hy + 162, 4, (214, 84, 110))
    # Two little front teeth over the top lip.
    c.rounded_rect(hx - 26, hy + 92, 24, 26, 7, CLOUD)
    c.rounded_rect(hx + 4, hy + 92, 24, 26, 7, CLOUD)
    c.capsule(hx - 26, hy + 92, hx + 28, hy + 92, 4, INK, alpha=110)
    # Freckle dots on the muzzle.
    for fx, fy in ((-78, 84), (-58, 98), (84, 84), (64, 100)):
        c.circle(hx + fx, hy + fy, 4, FUR_DARK, alpha=160)


def draw_helmet(c: Canvas) -> None:
    """Glass bubble over the head, drawn after the face so it glints."""
    hx, hy, r = 462, 372, 272
    # Faint glass tint only at the edges; the face stays fully clear.
    c.ring(hx, hy, r, r - 30, (170, 220, 255), alpha=52)
    c.ring(hx, hy, r, r - 9, (214, 238, 255), alpha=200)
    c.ring(hx, hy, r + 7, r, INK, alpha=150)
    # Diagonal glint streaks on the upper-left glass.
    c.capsule(hx - 196, hy - 150, hx - 104, hy - 228, 13, CLOUD, alpha=150)
    c.capsule(hx - 168, hy - 108, hx - 108, hy - 168, 7, CLOUD, alpha=120)
    c.arc(hx, hy, r - 44, math.radians(28), math.radians(86), 12,
          CLOUD, alpha=80)
    # Neck ring where helmet meets suit, with locking latches.
    c.ellipse(hx, hy + 252, 196, 42, INK)
    c.ellipse(hx, hy + 246, 196, 42, RIM)
    c.ellipse(hx, hy + 238, 196, 34, SUIT)
    for lx in (hx - 150, hx + 150):
        c.rounded_rect(lx - 20, hy + 228, 40, 36, 9, ACCENT)
        c.circle(lx, hy + 246, 7, GOLD)


def draw_arms_cup_and_noodles(c: Canvas) -> None:
    """Paws, ramen cup, chopsticks and the great slurp itself."""
    # Lower arm reaches out to steady the cup at paw's length.
    c.capsule(640, 700, 742, 706, 54, INK)
    c.capsule(640, 700, 742, 706, 45, SUIT)
    c.arc(664, 700, 46, math.radians(-70), math.radians(80), 18, ACCENT)
    # Raised arm holding the chopsticks up by the helmet.
    c.capsule(628, 584, 748, 472, 54, INK)
    c.capsule(628, 584, 748, 472, 45, SUIT)
    c.arc(668, 552, 46, math.radians(-120), math.radians(10), 18, TEAL)

    # Ramen cup: tapered tub, broth surface, label band.
    cup = [(726, 612), (922, 612), (888, 792), (760, 792)]
    c.outlined_polygon(cup, CUP, line=9)
    c.polygon([(738, 690), (910, 690), (900, 742), (748, 742)], CREAM)
    c.circle(824, 716, 27, GOLD)
    c.circle(824, 716, 27, INK, alpha=0)
    c.arc(824, 716, 19, math.radians(20), math.radians(330), 7, CUP)
    c.circle(824, 716, 6, CUP)
    c.ellipse(824, 612, 98, 30, INK)
    c.ellipse(824, 610, 94, 27, BROTH)
    c.ellipse(792, 602, 40, 12, GOLD, alpha=190)
    # Noodle mound heaped above the broth.
    for mx, my, mr in ((776, 592, 34), (824, 578, 40), (872, 594, 32),
                       (800, 566, 30), (850, 566, 28)):
        c.outlined_ellipse(mx, my, mr, mr * 0.62, NOODLE, line=5)
    for sx in (772, 806, 840, 874):
        c.arc(sx, 584, 17, math.radians(180), math.radians(360), 6, BROTH)
    # Green onion rings and a narutomaki slice on top.
    for gx, gy in ((788, 596), (838, 588), (866, 604)):
        c.ring(gx, gy, 9, 4.5, LAND)
    c.circle(812, 574, 17, CLOUD)
    c.arc(812, 574, 10, math.radians(0), math.radians(300), 6, PINK)
    # Paw gripping the cup's near edge, toes over the rim.
    c.outlined_ellipse(742, 700, 44, 38, FUR, line=7)
    for tx in (-24, 0, 24):
        c.capsule(742 + tx, 676, 742 + tx, 700, 4, FUR_DARK)

    # Chopsticks from the raised paw through the lifted noodle bundle,
    # tips poking out past it so they read as chopsticks, not string.
    c.capsule(736, 452, 902, 566, 10, INK)
    c.capsule(736, 452, 902, 566, 6.5, (146, 92, 48))
    c.capsule(762, 476, 920, 544, 10, INK)
    c.capsule(762, 476, 920, 544, 6.5, (170, 112, 58))
    # Paw wrapped around the chopstick ends.
    c.outlined_ellipse(750, 466, 46, 40, FUR, line=7)
    for tx, ty in ((-22, -14), (2, -22), (24, -8)):
        c.capsule(750 + tx, 466 + ty, 750 + tx + 8, 466 + ty + 22, 4,
                   FUR_DARK)
    c.ellipse(736, 482, 17, 12, PINK)

    # Lifted bundle: strands draping from chopsticks back to the cup.
    for i, sway in enumerate((-46, -22, 0, 24, 48)):
        c.bezier((868 + sway * 0.3, 540), (838 + sway, 600),
                 (872 + sway, 640), (824 + sway * 0.8, 606),
                 6.5, NOODLE)
        c.bezier((868 + sway * 0.3, 540), (838 + sway, 600),
                 (872 + sway, 640), (824 + sway * 0.8, 606),
                 2.6, BROTH, alpha=140)
    c.outlined_ellipse(870, 538, 40, 26, NOODLE, line=5)
    c.arc(858, 532, 16, math.radians(180), math.radians(380), 6, BROTH)
    c.arc(886, 540, 13, math.radians(160), math.radians(360), 6, BROTH)

    # THE slurp: one long strand from the bundle to the open mouth,
    # sagging and waving because gravity is not helping.
    c.bezier((842, 528), (720, 470), (640, 586), (512, 528), 8, INK,
             alpha=70)
    c.bezier((842, 524), (720, 466), (640, 582), (512, 524), 6, NOODLE)
    c.bezier((842, 524), (720, 466), (640, 582), (512, 524), 2.4,
             BROTH, alpha=150)
    # A second, thinner strand escaping upward in a loop.
    c.bezier((856, 516), (800, 420), (900, 380), (884, 470), 5, NOODLE)
    c.circle(884, 474, 8, BROTH)


def draw_floating_bits(c: Canvas) -> None:
    """Weightless extras: egg, fish cake, droplets, motion swooshes."""
    # Halved egg drifting by the left ear, yolk first.
    c.outlined_ellipse(150, 330, 44, 56, CLOUD, line=7)
    c.circle(150, 342, 26, GOLD)
    c.circle(141, 333, 8, (255, 226, 140))
    # Fish-cake slice spinning near the cup.
    c.outlined_ellipse(922, 404, 40, 40, CLOUD, line=7)
    c.arc(922, 404, 24, math.radians(10), math.radians(320), 10, PINK)
    c.arc(922, 404, 11, math.radians(190), math.radians(500), 8, PINK)
    # Broth droplets beading in mid-air around the slurp path.
    for dx, dy, dr in ((660, 500, 12), (606, 552, 9), (724, 566, 8),
                       (560, 486, 7), (792, 478, 10), (694, 428, 7),
                       (902, 640, 9), (700, 640, 7), (540, 600, 6)):
        c.circle(dx, dy, dr, BROTH)
        c.circle(dx - dr * 0.35, dy - dr * 0.35, dr * 0.32, GOLD)
    # A stray noodle loop orbiting the helmet like a tiny satellite.
    c.arc(462, 372, 306, math.radians(-96), math.radians(-38), 9, NOODLE)
    c.circle(462 + 306 * math.cos(math.radians(-38)),
             372 + 306 * math.sin(math.radians(-38)), 10, BROTH)
    # Gentle tumble swooshes by the boots.
    c.arc(300, 922, 104, math.radians(120), math.radians(190), 9,
          CLOUD, alpha=110)
    c.arc(690, 926, 104, math.radians(-10), math.radians(58), 9,
          CLOUD, alpha=110)
    # Sparkles: four-point stars where the light catches things.
    for sx, sy, sr in ((238, 470, 20), (896, 268, 24), (640, 196, 17),
                       (140, 620, 16)):
        c.polygon([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28),
                   (sx + sr, sy), (sx + sr * 0.28, sy + sr * 0.28),
                   (sx, sy + sr), (sx - sr * 0.28, sy + sr * 0.28),
                   (sx - sr, sy), (sx - sr * 0.28, sy - sr * 0.28)],
                  (255, 240, 180))


def render() -> Canvas:
    c = Canvas()
    draw_cabin_and_window(c)
    draw_backpack_and_legs(c)
    draw_body(c)
    draw_head(c)
    draw_helmet(c)
    draw_arms_cup_and_noodles(c)
    draw_floating_bits(c)
    return c


def encode_png(c: Canvas) -> bytes:
    """Minimal PNG writer: IHDR, one zlib IDAT, IEND. Stdlib only."""
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)  # filter type 0 (None) for every scanline
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main(argv: list[str]) -> int:
    out_path = argv[1] if len(argv) > 1 else "/output/entry.png"
    data = encode_png(render())
    assert len(data) <= 1024 * 1024, "PNG over the 1 MiB gate"
    with open(out_path, "wb") as handle:
        handle.write(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
