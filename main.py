#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure-stdlib procedural illustration. Draws at 2x and box-downsamples for
anti-aliasing, then writes a 1024x1024 PNG with a hand-rolled encoder.
Deterministic: same bytes on every run.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


_tables = {}


def _blend_tables(col, alpha):
    key = (col, round(alpha, 3))
    t = _tables.get(key)
    if t is None:
        ia = 1.0 - alpha
        t = tuple(bytes(int(c * alpha + v * ia) for v in range(256)) for c in col)
        _tables[key] = t
    return t


def span(y, x0, x1, col, alpha=1.0):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0)); x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 0.999:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        tr, tg, tb = _blend_tables(col, alpha)
        end = i + n * 3
        buf[i:end:3] = bytes(buf[i:end:3]).translate(tr)
        buf[i + 1:end:3] = bytes(buf[i + 1:end:3]).translate(tg)
        buf[i + 2:end:3] = bytes(buf[i + 2:end:3]).translate(tb)


def rect(x, y, w, h, col, alpha=1.0):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, x * SS, (x + w) * SS - 1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=1.0):
    for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
        t = ((yy / SS) - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)


def poly(pts, col, alpha=1.0):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(yy, nodes[i], nodes[i + 1], col, alpha)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=72, a0=0.0, a1=2 * math.pi):
    pts = []
    for i in range(n + 1):
        t = a0 + (a1 - a0) * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                    cy + x * math.sin(rot) + y * math.cos(rot)))
    return pts


def rellipse(cx, cy, rx, ry, rot, col, alpha=1.0):
    poly(ellipse_pts(cx, cy, rx, ry, rot), col, alpha)


def rrect(x, y, w, h, r, col, alpha=1.0):
    for yy in range(int(y * SS), int((y + h) * SS) + 1):
        py = yy / SS
        dy = min(py - y, y + h - py)
        inset = 0.0
        if dy < r:
            inset = r - math.sqrt(max(0.0, r * r - (r - dy) ** 2))
        span(yy, (x + inset) * SS, (x + w - inset) * SS, col, alpha)


def capsule(p1, p2, width, col, alpha=1.0):
    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * width / 2, dx / L * width / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
    ellipse(x1, y1, width / 2, width / 2, col, alpha)
    ellipse(x2, y2, width / 2, width / 2, col, alpha)


def stroke(pts, width, col, alpha=1.0):
    for a, b in zip(pts, pts[1:]):
        capsule(a, b, width, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, col, alpha=1.0, n=40):
    stroke(ellipse_pts(cx, cy, rx, ry, 0.0, n, a0, a1), width, col, alpha)


class Rng:
    """Tiny deterministic LCG so speckles never change between runs."""
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def rr(self, lo, hi):
        return lo + (hi - lo) * self.next()


# ---------------------------------------------------------------- palette
CREAM, PEACH, WALL_D = C("fbe3bb"), C("f6cf9c"), C("e8b57e")
WOOD, WOOD_D, WOOD_L = C("b07a45"), C("8a5a30"), C("c9955c")
TEAL, TEAL_D, TEAL_L = C("3f9a94"), C("2c6f6e"), C("6fc2b8")
ENAMEL, ENAMEL_D = C("fdf3e0"), C("ecd9b8")
FACE, FACE_L = C("274b4f"), C("35666b")
GLOW, GLOW_L = C("ffb63e"), C("ffe08a")
CRUST, CRUST_D, CRUST_L = C("d98e3f"), C("a86424"), C("f0b968")
CRUMB, FLOUR, PINK = C("f7ddae"), C("fffaf0"), C("f49a8a")
RED, RED_D, INK = C("d9574a"), C("b23e34"), C("4a3226")


def background():
    top, bot = C("fce8c4"), C("f2c184")
    for yy in range(SH):
        t = yy / SH
        span(yy, 0, SW - 1, mix(top, bot, t))
    # warm radial glow behind the robot
    for i in range(26, 0, -1):
        ellipse(490, 470, i * 26, i * 24, C("fff0cf"), 0.055)
    # backsplash tiles
    for x in range(0, 1025, 128):
        rect(x, 548, 3, 216, C("e0aa72"), 0.5)
    rect(0, 548, 1024, 3, C("e0aa72"), 0.5)
    rect(0, 656, 1024, 3, C("e0aa72"), 0.45)

    # arched window, morning light (left)
    poly(ellipse_pts(168, 210, 118, 130, 0, 48, math.pi, 2 * math.pi) +
         [(286, 452), (50, 452)], C("9c6a3e"))
    poly(ellipse_pts(168, 210, 102, 114, 0, 48, math.pi, 2 * math.pi) +
         [(270, 436), (66, 436)], C("ffe9b8"))
    ellipse(205, 185, 44, 44, C("ffd76e"))
    ellipse(205, 185, 60, 60, C("ffd76e"), 0.35)
    ellipse(128, 428, 66, 40, C("a8c686"))           # hills, inside frame
    ellipse(228, 436, 52, 34, C("8fb56f"))
    poly(ellipse_pts(168, 210, 102, 114, 0, 48, math.pi, 2 * math.pi) +
         [(270, 436), (66, 436)], C("ffe9b8"), 0.0)  # no-op keeps order clear
    rect(163, 96, 10, 340, C("9c6a3e"))
    rect(66, 262, 204, 10, C("9c6a3e"))
    poly([(50, 452), (286, 452), (300, 472), (36, 472)], C("8a5a30"))
    # little plant on the sill
    poly([(238, 452), (282, 452), (274, 414), (246, 414)], RED)
    for dx, dy, r in [(-14, -46, 17), (4, -58, 20), (20, -42, 15)]:
        ellipse(260 + dx, 414 + dy, r, r * 0.8, C("6da35c"))

    # shelf with jars (right)
    rect(716, 452, 252, 16, WOOD_D)
    rect(716, 468, 252, 6, C("6f4525"), 0.6)
    for jx, jw, jh, jc in [(724, 52, 74, C("e8a13c")), (792, 44, 58, C("c96f4a")),
                           (852, 58, 86, C("a8c686")), (924, 40, 52, RED)]:
        rrect(jx, 452 - jh, jw, jh, 10, jc)
        rrect(jx + 4, 452 - jh - 12, jw - 8, 14, 5, WOOD_D)
        rect(jx + 8, 452 - jh + 12, 9, jh - 26, FLOUR, 0.35)
    # hanging lamp
    rect(862, 0, 6, 92, INK)
    poly([(812, 150), (918, 150), (886, 92), (844, 92)], RED)
    poly([(812, 150), (918, 150), (908, 164), (822, 164)], RED_D)
    ellipse(865, 168, 26, 15, GLOW_L)
    for i in range(10, 0, -1):
        ellipse(865, 190, i * 17, i * 13, GLOW, 0.045)

    # counter
    for yy in range(int(764 * SS), SH):
        t = (yy / SS - 764) / 260
        span(yy, 0, SW - 1, mix(WOOD_L, WOOD_D, t))
    rect(0, 764, 1024, 10, C("dcb07c"))
    for y in (838, 912, 978):
        rect(0, y, 1024, 4, WOOD_D, 0.55)
    rng = Rng(7)
    for _ in range(46):                              # wood grain
        gy = rng.rr(786, 1010); gx = rng.rr(0, 900)
        capsule((gx, gy), (gx + rng.rr(50, 130), gy + rng.rr(-3, 3)),
                3, WOOD_D, 0.28)


def flour_puff(cx, cy, s, alpha=0.85):
    for dx, dy, r in [(0, 0, 1.0), (-0.8, 0.25, 0.66), (0.8, 0.3, 0.72),
                      (-0.35, -0.45, 0.6), (0.45, -0.4, 0.55)]:
        ellipse(cx + dx * s, cy + dy * s, r * s, r * s * 0.78, FLOUR, alpha)


def speckles(rng, cx, cy, rx, ry, n, rmax=5.0, alpha=0.9):
    for _ in range(n):
        a = rng.next() * 2 * math.pi
        d = math.sqrt(rng.next())
        x, y = cx + math.cos(a) * rx * d, cy + math.sin(a) * ry * d
        r = rng.rr(1.6, rmax)
        ellipse(x, y, r, r * 0.8, FLOUR, alpha * rng.rr(0.5, 1.0))


def robot():
    rng = Rng(42)
    # ground shadow
    for i in range(8, 0, -1):
        ellipse(478, 912, 215 + i * 9, 30 + i * 3, C("6f4525"), 0.10)

    # ---- arms first (behind board, in front of body sides) drawn later
    # ---- legs and shoes
    capsule((420, 838), (414, 892), 44, TEAL_D)
    capsule((540, 838), (548, 892), 44, TEAL_D)
    rellipse(402, 906, 60, 20, -0.04, RED_D)
    rellipse(562, 906, 60, 20, 0.04, RED_D)
    rellipse(402, 892, 56, 28, -0.04, RED)
    rellipse(562, 892, 56, 28, 0.04, RED)
    rellipse(384, 880, 30, 13, -0.15, C("ef7a68"), 0.9)
    rellipse(544, 880, 30, 13, 0.15, C("ef7a68"), 0.9)
    ellipse(378, 892, 16, 8, FLOUR, 0.8)             # floury shoes
    ellipse(586, 894, 13, 7, FLOUR, 0.8)

    # ---- body: teal enamel, pear shaped
    rellipse(480, 728, 138, 142, 0, TEAL_D)
    rellipse(480, 720, 134, 140, 0, TEAL)
    rellipse(432, 668, 66, 92, -0.35, TEAL_L, 0.55)  # sheen
    ellipse(480, 846, 118, 30, TEAL_D, 0.5)

    rrect(438, 596, 84, 52, 16, TEAL_D)              # neck
    ellipse(480, 640, 74, 24, RED)                   # neckerchief collar
    poly([(448, 648), (512, 648), (480, 700)], RED)
    ellipse(480, 652, 15, 13, RED_D)
    # ---- apron: white, flour-dusted, tied at the neck
    poly([(404, 672), (556, 672), (586, 824), (374, 824)], FLOUR)
    rellipse(480, 824, 106, 26, 0, FLOUR)
    poly([(404, 672), (556, 672), (586, 824), (374, 824)], C("e9dcc4"), 0.30)
    rrect(416, 652, 128, 44, 16, FLOUR)              # bib top
    capsule((434, 660), (458, 618), 13, FLOUR)       # neck straps
    capsule((526, 660), (502, 618), 13, FLOUR)
    rect(378, 706, 204, 9, C("e3d2b2"))              # waist tie line
    rellipse(362, 712, 26, 14, -0.5, FLOUR)          # tie bows
    rellipse(598, 712, 26, 14, 0.5, FLOUR)
    # pocket with a tiny wheat sprig
    rrect(432, 748, 96, 74, 12, C("f3e8d2"))
    rrect(432, 748, 96, 74, 12, FLOUR, 0.4)
    stroke([(480, 812), (480, 766)], 5, C("c99a4a"))
    for s in (-1, 1):
        for k in range(3):
            rellipse(480 + s * 11, 772 + k * 13, 13, 6, s * -0.7, C("dcb25e"))
    # flour smears + a handprint on the apron
    speckles(rng, 480, 730, 92, 96, 90, 6)
    ellipse(408, 724, 17, 20, C("efe0c6"), 0.6)
    for dx in (-15, -5, 5, 15):
        capsule((408 + dx, 712), (408 + dx * 1.25, 690), 8, C("efe0c6"), 0.6)
    ellipse(556, 796, 26, 15, FLOUR, 0.9)
    ellipse(420, 818, 34, 13, FLOUR, 0.85)

    # ---- head
    ellipse(272, 500, 30, 44, TEAL_D)                # ear knobs
    ellipse(688, 500, 30, 44, TEAL_D)
    ellipse(272, 500, 15, 26, TEAL_L)
    ellipse(688, 500, 15, 26, TEAL_L)
    rrect(282, 348, 396, 292, 118, ENAMEL_D)
    rrect(282, 340, 396, 292, 118, ENAMEL)
    rellipse(372, 404, 105, 52, -0.4, FLOUR, 0.75)   # flour cap on head
    speckles(rng, 480, 372, 175, 34, 70, 6)
    # face panel
    rrect(322, 398, 316, 196, 88, FACE)
    rellipse(404, 438, 92, 40, -0.35, FACE_L, 0.8)
    # flour dusted across the face
    speckles(rng, 372, 560, 58, 30, 46, 6)
    speckles(rng, 592, 428, 44, 26, 34, 5)
    ellipse(348, 548, 34, 20, FLOUR, 0.75)
    # left eye: glowing, squinting with pride (happy crescent)
    for i in range(6, 0, -1):
        arc(420, 486, 40, 34, math.pi * 1.08, math.pi * 1.92, 15 + i * 4,
            GLOW, 0.10)
    arc(420, 486, 40, 34, math.pi * 1.08, math.pi * 1.92, 17, GLOW)
    arc(420, 486, 40, 34, math.pi * 1.15, math.pi * 1.85, 7, GLOW_L)
    # right eye: wide, hopeful, glowing
    for i in range(6, 0, -1):
        ellipse(548, 472, 26 + i * 4, 32 + i * 4, GLOW, 0.09)
    ellipse(548, 472, 25, 31, GLOW)
    ellipse(548, 472, 15, 20, C("7a4a12"))
    ellipse(556, 460, 7, 9, FLOUR)
    # raised proud brows
    arc(420, 448, 42, 26, math.pi * 1.15, math.pi * 1.8, 9, GLOW_L, 0.9)
    arc(548, 428, 34, 20, math.pi * 1.15, math.pi * 1.85, 9, GLOW_L, 0.9)
    # blush + proud little smile, chin up
    ellipse(372, 530, 30, 16, PINK, 0.75)
    ellipse(592, 530, 30, 16, PINK, 0.75)
    arc(484, 512, 38, 30, math.pi * 0.12, math.pi * 0.88, 11, GLOW_L)
    ellipse(484, 546, 13, 8, PINK, 0.9)              # tongue-tip of effort


def arms_and_board():
    rng = Rng(99)
    tilt = 0.115
    # arms in a wide straining V, elbows out clear of the face
    for (sx, sy), (mx, my), (ex, ey) in [
            ((362, 692), (262, 522), (240, 300)),
            ((598, 692), (694, 548), (722, 356))]:
        capsule((sx, sy), (mx, my), 42, TEAL_D)
        capsule((mx, my), (ex, ey), 38, TEAL_D)
        capsule((sx, sy), (mx, my), 31, TEAL)
        capsule((mx, my), (ex, ey), 27, TEAL)
        ellipse(sx, sy, 30, 30, TEAL)                # shoulder ball
        ellipse(mx, my, 25, 25, TEAL_L)              # elbow joint
        ellipse(mx, my, 11, 11, TEAL_D)
        speckles(rng, (sx + ex) / 2, (sy + ey) / 2, 60, 150, 30, 5)
    # board tilted down to the right; loaf slides that way
    bcx, bcy = 484, 302
    board = [(bcx + dx * math.cos(tilt) - dy * math.sin(tilt),
              bcy + dx * math.sin(tilt) + dy * math.cos(tilt))
             for dx, dy in [(-318, -17), (318, -17), (318, 17), (-318, 17)]]
    poly([(x, y + 14) for x, y in board], C("7c4f28"))
    poly(board, C("c08a4e"))
    poly([board[0], board[1],
          (board[1][0], board[1][1] + 9), (board[0][0], board[0][1] + 9)],
         C("dcb07c"))
    for k in (-0.55, 0.0, 0.55):                     # grain lines
        capsule((bcx - 296 * math.cos(tilt), bcy - 296 * math.sin(tilt) + k * 18),
                (bcx + 296 * math.cos(tilt), bcy + 296 * math.sin(tilt) + k * 18),
                3, WOOD_D, 0.4)
    speckles(rng, bcx, bcy - 8, 290, 13, 60, 4.5)    # flour on the board


def hands():
    """Mitten hands gripping the board's front edge, fingers over the top.
    Drawn after the loaf so the grip reads in front of the crust."""
    for hx, hy in [(240, 282), (722, 338)]:
        ellipse(hx, hy + 22, 31, 25, TEAL_D)
        ellipse(hx, hy + 18, 30, 24, TEAL)
        rellipse(hx - 8, hy + 8, 17, 11, -0.4, TEAL_L, 0.8)
        for f in (-21, -7, 7, 21):
            capsule((hx + f, hy + 10), (hx + f * 1.08, hy - 22), 13, TEAL)
            ellipse(hx + f * 1.08, hy - 23, 6, 6, FLOUR, 0.8)
        speckles(Rng(hx), hx, hy + 16, 24, 16, 14, 4)


def loaf():
    rng = Rng(5)
    tilt = 0.115
    # main dome, leaning right, sitting on the tilted board
    rellipse(458, 212, 240, 112, tilt, CRUST_D)
    rellipse(458, 202, 238, 110, tilt, CRUST)
    rellipse(414, 172, 170, 72, tilt - 0.06, CRUST_L, 0.85)
    rellipse(378, 154, 100, 42, -0.18, C("f7cd8d"), 0.8)
    # the sagging right end, drooping over the board edge like it might slide off
    rellipse(688, 266, 92, 104, 0.28, CRUST_D)
    rellipse(684, 256, 90, 102, 0.28, CRUST)
    rellipse(652, 220, 55, 62, 0.28, CRUST_L, 0.8)
    ellipse(718, 346, 33, 42, CRUST)                 # drip of dough
    ellipse(718, 378, 19, 23, CRUST_L)
    # squashed left end
    rellipse(244, 248, 54, 56, tilt, CRUST)
    rellipse(238, 236, 38, 36, tilt, CRUST_L, 0.8)
    rellipse(300, 222, 74, 62, tilt, CRUST, 0.85)    # blend left end in
    rellipse(292, 206, 52, 40, tilt, CRUST_L, 0.55)
    # score slashes opening to pale crumb
    for sx, sy, ln in [(336, 146, 118), (458, 126, 132), (572, 148, 112)]:
        rellipse(sx, sy, ln / 2, 13, 0.42, CRUMB)
        rellipse(sx, sy - 3, ln / 2 - 10, 7, 0.42, C("fdf0d2"), 0.8)
        arc(sx, sy + 5, ln / 2, 13, math.pi * 0.08, math.pi * 0.92, 6, CRUST_D, 0.7)
    # flour dusting over the crust
    speckles(rng, 458, 172, 210, 56, 68, 5.5, 0.7)
    speckles(rng, 684, 238, 66, 66, 30, 5, 0.7)
    # steam curls of fresh bread
    for sx, ph in [(330, 0.0), (470, 1.6), (600, 3.1)]:
        pts = [(sx + 17 * math.sin(ph + t * 2.6), 104 - t * 54)
               for t in [i / 22 for i in range(23)]]
        stroke(pts, 8, FLOUR, 0.38)
        stroke(pts, 4, FLOUR, 0.42)


def foreground():
    rng = Rng(1234)
    # flour sack with folded cuff, spilling from the top
    poly([(98, 890), (212, 890), (200, 792), (110, 792)], C("e6d3ae"))
    poly([(98, 890), (212, 890), (206, 842), (104, 842)], C("d9c193"))
    rellipse(155, 890, 57, 13, 0, C("cbb183"))
    rrect(104, 760, 102, 40, 15, C("efe0c0"))
    rrect(104, 760, 102, 16, 8, C("f7ecd2"))
    ellipse(155, 764, 42, 13, FLOUR)
    stroke([(155, 876), (155, 824)], 5, C("b98d4f"))
    for sd in (-1, 1):
        for k in range(3):
            rellipse(155 + sd * 12, 830 + k * 14, 14, 6, sd * -0.7, C("c99a4a"))
    speckles(rng, 155, 812, 44, 30, 26, 4)
    flour_puff(238, 884, 34, 0.95)
    ellipse(268, 898, 62, 15, FLOUR, 0.95)
    speckles(rng, 250, 892, 90, 16, 40, 4)
    # mixing bowl, right, with a spoon
    poly([(742, 830), (902, 830), (868, 904), (776, 904)], RED)
    poly([(742, 830), (902, 830), (892, 856), (752, 856)], RED_D, 0.6)
    ellipse(822, 830, 80, 17, C("f3e8d2"))
    ellipse(822, 826, 62, 12, FLOUR)
    capsule((856, 824), (906, 756), 13, WOOD_D)
    rellipse(912, 744, 17, 24, 0.6, WOOD_L)
    speckles(rng, 822, 872, 66, 26, 36, 4.5)
    # rolling pin resting in front
    capsule((700, 946), (884, 928), 34, C("dcb07c"))
    capsule((700, 946), (884, 928), 34, FLOUR, 0.35)
    capsule((664, 950), (702, 946), 17, WOOD_D)
    capsule((882, 928), (920, 924), 17, WOOD_D)
    # flour footprints / spill trail on the counter
    speckles(rng, 480, 922, 300, 26, 90, 4.5, 0.8)
    ellipse(330, 928, 44, 11, FLOUR, 0.85)
    ellipse(640, 934, 52, 12, FLOUR, 0.85)

    # flour cloud puffs drifting around the triumph
    flour_puff(196, 380, 40, 0.55)
    flour_puff(822, 552, 38, 0.45)
    flour_puff(742, 640, 34, 0.45)
    flour_puff(228, 620, 36, 0.45)
    speckles(rng, 480, 420, 430, 330, 150, 3.6, 0.55)

    # pride sparkles around the loaf
    for sx, sy, s in [(176, 150, 20), (806, 196, 24), (716, 96, 16),
                      (262, 66, 15), (856, 330, 15)]:
        poly([(sx, sy - s), (sx + s * 0.28, sy - s * 0.28), (sx + s, sy),
              (sx + s * 0.28, sy + s * 0.28), (sx, sy + s),
              (sx - s * 0.28, sy + s * 0.28), (sx - s, sy),
              (sx - s * 0.28, sy - s * 0.28)], GLOW)
        ellipse(sx, sy, s * 0.22, s * 0.22, GLOW_L)

    # gentle vignette
    for i in range(30):
        a = 0.028
        rect(0, i * 3, 1024, 3, C("7c4a20"), a * (1 - i / 30))
        rect(0, 1024 - (i + 1) * 3, 1024, 3, C("5e3a18"), a * (1 - i / 30))
        rect(i * 3, 0, 3, 1024, C("7c4a20"), a * (1 - i / 30))
        rect(1024 - (i + 1) * 3, 0, 3, 1024, C("7c4a20"), a * (1 - i / 30))


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, px):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    robot()
    arms_and_board()
    loaf()
    hands()
    foreground()
    px = downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        size = write_png(path, px)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        size = write_png(path, px)
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
