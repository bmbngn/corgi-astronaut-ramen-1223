#!/usr/bin/env python3
"""ZERO-G RAMEN CHASE - the noodles escaped first.

A whole corgi astronaut, flipped upside down by zero gravity, paddles
after the ball of ramen that floated out of its cup, chopsticks ready,
tongue out, Earth filling the porthole behind it.  Pure standard
library: a tiny span rasteriser drawn at 2x and box-downsampled to
1024x1024, plus a hand-written PNG encoder (the grader sandbox has
no Pillow).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor for smooth edges
W = 1024               # final image is W x W
S = W * SS             # internal canvas side
buf = bytearray(S * S * 3)


def C(h):
    return bytes.fromhex(h)


CLIP = None            # optional (cx, cy, r) circular clip, canvas coords


def span(y, x0, x1, col):
    y = int(y)
    if y < 0 or y >= S:
        return
    x0 = max(0, int(x0))
    x1 = min(S - 1, int(x1))
    if CLIP is not None:
        ccx, ccy, cr = CLIP
        dy = (y + 0.5) / SS - ccy
        if abs(dy) >= cr:
            return
        dx = math.sqrt(cr * cr - dy * dy) * SS
        x0 = max(x0, int(ccx * SS - dx))
        x1 = min(x1, int(ccx * SS + dx))
    if x1 < x0:
        return
    i = (y * S + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, x * SS, (x + w) * SS - 1, col)


def poly(pts, col):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(max(0, int(min(ys))), min(S - 1, int(max(ys))) + 1):
        yc = yy + 0.5
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col)


def ell(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            span(yy, (cx - dx) * SS, (cx + dx) * SS, col)
    else:
        pts = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            x, y = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        poly(pts, col)


def circ(cx, cy, r, col):
    ell(cx, cy, r, r, col)


def line(x1, y1, x2, y2, w, col):
    d = math.hypot(x2 - x1, y2 - y1)
    n = max(2, int(d / (w * 0.35)))
    for i in range(n + 1):
        circ(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, w / 2, col)


def path(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def bez(p0, p1, p2, p3, w, col, n=42):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    path(pts, w, col)


def ring(cx, cy, rx, ry, w, col):
    pts = [(cx + rx * math.cos(2 * math.pi * i / 72),
            cy + ry * math.sin(2 * math.pi * i / 72)) for i in range(72)]
    pts.append(pts[0])
    path(pts, w, col)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 40),
            cy + ry * math.sin(a0 + (a1 - a0) * i / 40)) for i in range(41)]
    path(pts, w, col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circ(cx, cy, r, col)


def grad(y0, y1, c0, c1):
    a = [int(c0[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(c1[i:i + 2], 16) for i in (0, 2, 4)]
    for yy in range(int(y0 * SS), int(y1 * SS)):
        t = (yy / SS - y0) / (y1 - y0)
        span(yy, 0, S - 1,
             bytes(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))


def save(pathname):
    out = bytearray()
    for y in range(W):
        out.append(0)
        r0 = (2 * y) * S * 3
        r1 = (2 * y + 1) * S * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out += bytes((
                (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) // 4,
                (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) // 4,
                (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) // 4))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(out), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(pathname)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(pathname, "wb") as fh:
        fh.write(png)
    print("wrote", pathname, len(png), "bytes")


# ---------------------------------------------------------------- palette
INK = C("1d2440")        # deep outline navy
SPACE0, SPACE1 = "1a2160", "3a1c71"
STAR = C("fff3b0")
RIM = C("8fd8e8")
RIM_D = C("2e7fa8")
EARTH = C("1f8fe0")
EARTH_D = C("1463b8")
LAND = C("35c759")
LAND_D = C("1e9e4a")
CLOUD = C("ffffff")
SUIT = C("f7f9ff")
SUIT_SH = C("c9d6f2")
ORANGE = C("f28c28")
ORANGE_D = C("d96f10")
CREAM = C("fff1dc")
PINK = C("ff8fab")
RED = C("e63946")
NOODLE = C("ffd23f")
NOODLE_D = C("f0a832")
BROTH = C("ff9e45")
WOOD = C("b06a2c")


def sparkle(cx, cy, r, col):
    poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
          (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
          (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
          (cx - r * 0.28, cy - r * 0.28)], col)


def background_and_porthole():
    grad(0, 1024, SPACE0, SPACE1)
    # deterministic star field
    seed = 1234567
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 1024
        r = 2 + (seed >> 8) % 4
        circ(x, y, r, STAR if seed % 3 else CLOUD)
    for cx, cy, r in [(90, 120, 20), (950, 90, 16), (120, 940, 18),
                      (930, 930, 22), (540, 80, 14)]:
        sparkle(cx, cy, r, STAR)

    # big round porthole, upper right, Earth filling it
    cx, cy, r = 730, 315, 272
    circ(cx, cy, r + 26, INK)
    circ(cx, cy, r + 14, RIM_D)
    circ(cx, cy, r, C("0b1038"))
    global CLIP
    CLIP = (cx, cy, r - 4)
    ex, ey, er = 805, 425, 228
    circ(ex, ey, er, EARTH)
    ell(ex - 60, ey + 90, 200, 150, EARTH_D)
    circ(ex, ey, er - 60, EARTH)
    # continents: chunky saturated blobs
    for bx, by, brx, bry, rot in [(660, 360, 95, 60, -0.5), (800, 300, 80, 52, 0.4),
                                  (880, 470, 70, 95, 0.3), (700, 540, 85, 55, -0.3),
                                  (610, 470, 48, 70, 0.6)]:
        ell(bx, by, brx, bry, LAND, rot)
        ell(bx - 18, by - 14, brx * 0.55, bry * 0.55, LAND_D, rot)
    # cloud swirls
    for bx, by, brx in [(680, 300, 90), (850, 390, 75), (730, 600, 95),
                        (620, 560, 60)]:
        ell(bx, by, brx, 20, CLOUD)
        ell(bx + 30, by - 16, brx * 0.55, 17, CLOUD)
    CLIP = None
    # metal rim + rivets over the glass edge
    ring(cx, cy, r + 8, r + 8, 30, RIM)
    ring(cx, cy, r - 6, r - 6, 8, CLOUD)
    for i in range(12):
        a = 2 * math.pi * i / 12 + 0.26
        circ(cx + (r + 8) * math.cos(a), cy + (r + 8) * math.sin(a), 11, INK)
        circ(cx + (r + 8) * math.cos(a) - 3, cy + (r + 8) * math.sin(a) - 3,
             4, CLOUD)
    circ(618, 148, 36, CREAM)            # little moon in the glass
    circ(606, 138, 9, C("e8d9b8"))
    circ(632, 160, 7, C("e8d9b8"))
    # glass shine
    arc(cx, cy, r - 42, r - 42, math.radians(195), math.radians(255), 20,
        C("bfeaff"))


# ------------------------------------------------- corgi, drawn in local
# coords (head up, facing viewer) then tipped 38 degrees: zero gravity
# has rolled the whole dog sideways, head high-left, boots trailing low.
OX, OY, ANG = 470, 470, math.radians(-38)
CA, SA = math.cos(ANG), math.sin(ANG)


def T(x, y):
    return (OX + x * CA - y * SA, OY + x * SA + y * CA)


def lell(x, y, rx, ry, col):
    cx, cy = T(x, y)
    ell(cx, cy, rx, ry, col, ANG)


def lcirc(x, y, r, col):
    cx, cy = T(x, y)
    circ(cx, cy, r, col)


def lpoly(pts, col):
    poly([T(x, y) for x, y in pts], col)


def lline(x1, y1, x2, y2, w, col):
    a, b = T(x1, y1), T(x2, y2)
    line(a[0], a[1], b[0], b[1], w, col)


def lbez(p0, p1, p2, p3, w, col):
    bez(T(*p0), T(*p1), T(*p2), T(*p3), w, col)


def corgi():
    # backpack life-support box peeking behind the suit
    lpoly([(-185, -60), (-95, -95), (-80, 130), (-175, 165)], RIM_D)
    lpoly([(-185, -60), (-95, -95), (-90, -40), (-178, -5)], RIM)
    for i, col in enumerate([RED, NOODLE, LAND]):
        lcirc(-140, 20 + i * 48, 15, col)

    # stubby legs kicking up (local down = world up after the flip),
    # orange boots with white soles
    for sx in (-1, 1):
        lline(sx * 95, 175, sx * 150, 265, 78, SUIT)
        lline(sx * 95, 175, sx * 150, 265, 78, SUIT)
        lell(sx * 158, 285, 58, 40, ORANGE)
        lell(sx * 158, 312, 58, 18, INK)
        lline(sx * 120, 225, sx * 178, 240, 16, ORANGE)

    lcirc(158, 125, 36, ORANGE)          # tail nub behind the suit
    lcirc(172, 112, 21, CREAM)
    # round suit body with soft shading and a cream belly panel
    lell(0, 55, 168, 185, INK)
    lell(0, 55, 158, 175, SUIT)
    lell(-45, 95, 105, 125, SUIT_SH)
    lell(0, 70, 112, 140, CREAM)
    # chest control panel: coloured buttons, no lettering needed
    lpoly([(-72, -38), (72, -38), (82, 58), (-82, 58)], INK)
    lpoly([(-64, -30), (64, -30), (73, 50), (-73, 50)], C("27406e"))
    for i, col in enumerate([RED, NOODLE, LAND, RIM]):
        lcirc(-42 + i * 28, -6, 11, col)
    lline(-48, 28, 48, 28, 12, RIM)
    # suit stripes + tail nub poking out of the suit
    lline(-152, 120, -128, 185, 20, ORANGE)
    lline(152, 120, 128, 185, 20, ORANGE)

    # far arm paddling behind, near arm reaching for the noodles
    lline(140, 10, 235, 95, 72, SUIT_SH)
    lcirc(248, 108, 42, ORANGE)
    for dx, dy in [(-18, 22), (4, 30), (24, 18)]:
        lcirc(248 + dx, 108 + dy, 15, ORANGE_D)
    lline(-135, -5, -250, -70, 76, SUIT)
    lline(-190, -38, -225, -58, 80, ORANGE)      # cuff
    lcirc(-268, -82, 46, ORANGE)                  # reaching paw
    for dx, dy in [(-30, -18), (-36, 6), (-22, 28)]:
        lcirc(-268 + dx, -82 + dy, 16, ORANGE_D)

    # collar ring where helmet meets suit, under the chin
    lline(-108, -14, 108, -14, 28, RIM_D)
    lline(-108, -22, 108, -22, 10, RIM)
    # ears first (behind helmet glass), big upright corgi triangles
    for sx in (-1, 1):
        lpoly([(sx * 62, -235), (sx * 150, -345), (sx * 168, -180)], INK)
        lpoly([(sx * 70, -228), (sx * 142, -328), (sx * 158, -188)], ORANGE)
        lpoly([(sx * 92, -225), (sx * 136, -300), (sx * 146, -205)], PINK)
    # head
    lcirc(0, -155, 138, INK)
    lcirc(0, -155, 130, ORANGE)
    lell(0, -215, 78, 52, ORANGE_D)               # forehead shading
    lell(0, -155, 128, 118, ORANGE)
    # white blaze + muzzle
    lpoly([(-26, -275), (26, -275), (52, -120), (-52, -120)], CREAM)
    lell(0, -95, 82, 58, CREAM)
    lell(-72, -120, 34, 26, PINK)                 # blush
    lell(72, -120, 34, 26, PINK)
    # nose + open hungry mouth, tongue flopping toward the noodles
    lell(0, -128, 30, 21, INK)
    lcirc(-10, -136, 8, CLOUD)
    lell(-6, -72, 40, 30, C("7a2436"))
    lpoly([(-38, -88), (-72, -38), (-30, -22), (-2, -62)], PINK)
    lcirc(-52, -34, 17, PINK)
    # eyes locked sideways on the escaped noodle ball, brows up
    for sx in (-1, 1):
        lell(sx * 58, -185, 27, 33, CLOUD)
        lcirc(sx * 58 - 12, -174, 15, INK)
        lcirc(sx * 58 - 17, -182, 6, CLOUD)
        lbez((sx * 30, -232), (sx * 58, -248), (sx * 86, -244),
             (sx * 92, -228), 11, INK)
    # helmet bubble: glass ring + shine, ears inside it
    hx, hy = T(0, -170)
    ring(hx, hy, 196, 196, 15, RIM)
    arc(hx, hy, 178, 178, math.radians(120), math.radians(205), 22,
        C("dff6ff"))
    return T(-268, -82), T(-30, -60)   # paw tip, mouth, in world coords


def ramen_cup(cx, cy, tilt):
    """Tilted instant-ramen cup, noodles already escaping upward."""
    def R(x, y):
        return (cx + x * math.cos(tilt) - y * math.sin(tilt),
                cy + x * math.sin(tilt) + y * math.cos(tilt))
    poly([R(-95, -55), R(95, -55), R(68, 95), R(-68, 95)], INK)
    poly([R(-88, -55), R(88, -55), R(62, 88), R(-62, 88)], CLOUD)
    poly([R(-88, -55), R(88, -55), R(80, 8), R(-80, 8)], RED)
    poly([R(-80, 8), R(80, 8), R(74, 42), R(-74, 42)], NOODLE)
    circ(*R(0, 25), 17, RED)
    # broth surface + noodle mound in the mouth of the cup
    mx, my = R(0, -55)
    ell(mx, my, 92, 30, BROTH, tilt)
    ell(mx, my - 6, 74, 26, NOODLE, tilt)
    for i in range(5):
        arc(mx - 44 + i * 22, my - 12, 15, 11, 0, math.pi, 7, NOODLE_D)
    return R(40, -70)


def noodle_ball(cx, cy, r):
    """The escaped prize: a golden ball of noodles with broth orbs."""
    circ(cx, cy, r + 7, NOODLE_D)
    circ(cx, cy, r, NOODLE)
    for i in range(7):
        rr = r * (0.82 - i * 0.11)
        arc(cx, cy, rr, rr * 0.9, i * 0.9, i * 0.9 + 4.4, 9, NOODLE_D)
        arc(cx, cy, rr * 0.92, rr * 0.8, i * 0.9 + 2.2, i * 0.9 + 5.6, 6,
            C("ffe89a"))
    for i in range(5):   # loose strands escaping the ball
        a = 2.4 + i * 0.55
        bez((cx + 60 * math.cos(a), cy + 60 * math.sin(a)),
            (cx + 118 * math.cos(a + 0.5), cy + 105 * math.sin(a + 0.5)),
            (cx + 96 * math.cos(a + 1.1), cy + 128 * math.sin(a + 1.1)),
            (cx + 140 * math.cos(a + 1.5), cy + 118 * math.sin(a + 1.5)),
            9, NOODLE)
    # spring-onion bits stuck in the ball
    for dx, dy in [(-30, -38), (26, -20), (-8, 30), (38, 34), (-44, 8)]:
        circ(cx + dx, cy + dy, 10, LAND)
        circ(cx + dx, cy + dy, 5, C("b8f0c0"))


def broth_orb(cx, cy, r):
    circ(cx, cy, r, BROTH)
    circ(cx - r * 0.35, cy - r * 0.35, max(3, r * 0.32), C("ffd9a8"))


def scene():
    background_and_porthole()

    # paddle swooshes showing the flip / scramble
    for r, a0, a1 in [(345, 2.9, 3.7), (382, 3.05, 3.75)]:
        arc(470, 480, r, r * 0.92, a0, a1, 13, RIM)

    paw, mouth = corgi()

    # the cup it escaped from, top-left, tilted toward the chase
    cup_mouth = ramen_cup(185, 215, 0.5)

    # noodle ball low-left, just out of chopstick reach
    bx, by = 185, 800
    # long strand trailing from cup, past the corgi, to the ball
    bez(cup_mouth, (330, 330), (120, 560), (bx + 30, by - 70), 13, NOODLE)
    bez(cup_mouth, (300, 360), (90, 600), (bx - 20, by - 62), 8, NOODLE_D)
    # one hopeful strand from the ball almost to the open mouth
    bez((bx + 55, by - 45), (255, 615), (320, 520),
        (mouth[0] - 18, mouth[1] + 30), 11, NOODLE)
    noodle_ball(bx, by, 82)

    # chopsticks in the reaching paw, aimed at the ball, tips apart;
    # paw redrawn over the strands so the grip stays readable
    px, py = paw
    circ(px, py, 47, INK)
    circ(px, py, 42, ORANGE)
    for dx, dy in [(-30, 18), (-12, 34), (12, 36)]:
        circ(px + dx, py + dy, 15, ORANGE_D)
    line(px, py, bx + 62, by - 88, 13, WOOD)
    line(px + 18, py + 16, bx + 105, by - 52, 13, C("8a4f1d"))
    line(px, py, px + 42, py - 58, 13, WOOD)
    line(px + 18, py + 16, px + 66, py - 38, 13, C("8a4f1d"))

    # floating broth orbs + garnish drifting between cup and ball
    for cx, cy, r in [(300, 300, 26), (235, 430, 19), (330, 520, 15),
                      (140, 600, 22), (420, 820, 17), (90, 690, 13),
                      (520, 900, 21), (700, 830, 14)]:
        broth_orb(cx, cy, r)
    # halved egg, yolk up, drifting right of the corgi
    ell(790, 760, 62, 46, CLOUD, -0.4)
    circ(790, 755, 30, NOODLE)
    circ(780, 744, 10, C("ffe89a"))
    # narutomaki slice with its pink swirl
    circ(655, 905, 44, CLOUD)
    ring(655, 905, 30, 30, 9, PINK)
    ring(655, 905, 15, 15, 8, PINK)
    sparkle(120, 420, 17, STAR)
    sparkle(905, 660, 19, STAR)
    sparkle(585, 150, 15, STAR)


if __name__ == "__main__":
    scene()
    save(os.environ.get("ENTRY_OUT", "/output/entry.png"))
