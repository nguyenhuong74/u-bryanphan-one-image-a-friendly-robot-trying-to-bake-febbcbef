#!/usr/bin/env python3
"""The Summit Loaf -- a tiny flour-dusted kitchen robot proudly holding up a
hilariously lopsided sourdough loaf, with a little victory flag planted in it.

Pure Python 3 standard library (math, os, struct, zlib). No image libraries,
no network, no randomness: every shape is a fixed constant, so two runs
produce byte-identical PNGs. The scene is drawn at twice the final size on
an RGB buffer with hand-written scanline primitives (ellipses, spline
polygons, thick strokes), then box-downsampled to 1024x1024 for smooth
edges and written as a PNG to /output/entry.png.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing

# ---------------------------------------------------------------- palette ---
INK = (91, 58, 41)           # warm brown outline
WALL_TOP = (255, 233, 199)   # cream wall
WALL_BOT = (255, 214, 168)   # peach wall
ARCH = (255, 247, 228)       # pale arch behind the robot
ARCH_LINE = (238, 183, 130)
FLOOR = (222, 128, 84)       # terracotta floor
FLOOR_TILE = (236, 155, 104)
FLOOR_LINE = (196, 102, 62)
CORAL = (232, 93, 74)
CORAL_DK = (198, 66, 52)
TEAL = (94, 178, 168)        # robot enamel
TEAL_DK = (62, 140, 132)
TEAL_LT = (150, 214, 202)
CREAM = (255, 248, 234)      # face / apron
MUSTARD = (240, 178, 80)
CRUST = (217, 142, 59)       # loaf crust
CRUST_LT = (240, 182, 96)
CRUST_DK = (176, 103, 40)
CRUMB = (252, 231, 190)      # scored slash interior
FLOUR = (255, 255, 252)
BLUSH = (247, 158, 148)
WHITE = (255, 255, 255)
SHADOW = (150, 82, 48)
WOOD = (196, 138, 84)
WOOD_DK = (158, 102, 56)


# ------------------------------------------------------------------- PNG ----
def _chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))


def write_png(path, width, height, pixels):
    """pixels: bytearray of width*height*3 RGB bytes, row-major."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type 0 (none)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + _chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ----------------------------------------------------------------- canvas ---
class Canvas:
    """RGB buffer drawn in design coordinates (1024 space), scaled by SS."""

    def __init__(self):
        self.w = self.h = SIZE * SS
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            ia = 1.0 - alpha
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(r * alpha + px[i] * ia)
                px[i + 1] = int(g * alpha + px[i + 1] * ia)
                px[i + 2] = int(b * alpha + px[i + 2] * ia)

    def gradient(self, top, bottom):
        for y in range(self.h):
            t = y / (self.h - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(y, 0, self.w - 1, c)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self._span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color, alpha)

    def disc(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    nodes.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color, alpha)

    def rounded_rect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.disc(cx, cy, r, color, alpha)

    def stroke(self, points, width, color, alpha=1.0):
        """Thick round-capped polyline through design-space points."""
        r = width / 2.0
        for i in range(len(points) - 1):
            (x0, y0), (x1, y1) = points[i], points[i + 1]
            steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.5)))
            for s in range(steps + 1):
                t = s / steps
                self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        pts = []
        steps = 40
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stroke(pts, width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40.0
            mt = 1.0 - t
            pts.append((
                mt**3 * p0[0] + 3 * mt * mt * t * p1[0]
                + 3 * mt * t * t * p2[0] + t**3 * p3[0],
                mt**3 * p0[1] + 3 * mt * mt * t * p1[1]
                + 3 * mt * t * t * p2[1] + t**3 * p3[1]))
        self.stroke(pts, width, color, alpha)

    def blob(self, cx, cy, rx, ry, wobbles, color, alpha=1.0, rot=0.0):
        """Organic closed blob; wobbles = [(harmonic, amplitude, phase)]."""
        pts = []
        for i in range(72):
            t = 2.0 * math.pi * i / 72
            f = 1.0 + sum(a * math.sin(k * t + p) for k, a, p in wobbles)
            x, y = rx * f * math.cos(t), ry * f * math.sin(t)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        self.polygon(pts, color, alpha)
        return pts

    def star4(self, cx, cy, r, color, alpha=1.0):
        pts = []
        for i in range(8):
            a = math.pi / 2 + i * math.pi / 4
            rad = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rad * math.cos(a), cy - rad * math.sin(a)))
        self.polygon(pts, color, alpha)

    def heart(self, cx, cy, s, color, alpha=1.0):
        pts = []
        for i in range(48):
            t = 2.0 * math.pi * i / 48
            x = 16 * math.sin(t) ** 3
            y = (13 * math.cos(t) - 5 * math.cos(2 * t)
                 - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * s / 16.0, cy - y * s / 16.0))
        self.polygon(pts, color, alpha)

    def downsample(self):
        """Box-average SSxSS blocks down to SIZE x SIZE."""
        out = bytearray(SIZE * SIZE * 3)
        w = self.w
        px = self.px
        for y in range(SIZE):
            for x in range(SIZE):
                acc0 = acc1 = acc2 = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * w + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        acc0 += px[i]
                        acc1 += px[i + 1]
                        acc2 += px[i + 2]
                o = (y * SIZE + x) * 3
                n = SS * SS
                out[o] = acc0 // n
                out[o + 1] = acc1 // n
                out[o + 2] = acc2 // n
        return out


def spline(points, samples=14):
    """Closed Catmull-Rom spline through control points -> polygon points."""
    out = []
    n = len(points)
    for i in range(n):
        p0, p1 = points[(i - 1) % n], points[i]
        p2, p3 = points[(i + 1) % n], points[(i + 2) % n]
        for s in range(samples):
            t = s / samples
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    return out


def scaled(points, cx, cy, f):
    return [(cx + (x - cx) * f, cy + (y - cy) * f) for x, y in points]


# ------------------------------------------------------------------ scene ---
def draw_room(cv):
    cv.gradient(WALL_TOP, WALL_BOT)
    # Pale arch framing the hero, with a soft inner line.
    cv.rounded_rect(158, 58, 866, 872, 330, ARCH)
    cv.arc(512, 388, 330, 330, 180, 360, 5, ARCH_LINE, 0.8)
    cv.stroke([(182, 388), (182, 866)], 5, ARCH_LINE, 0.8)
    cv.stroke([(842, 388), (842, 866)], 5, ARCH_LINE, 0.8)
    # Faint bokeh dots on the wall.
    for cx, cy, r in ((96, 210, 26), (930, 180, 32), (88, 520, 18),
                      (942, 470, 20), (120, 730, 14), (905, 700, 15)):
        cv.disc(cx, cy, r, WHITE, 0.35)
    # Bunting in the top corners.
    for sign in (-1, 1):
        x0 = 512 + sign * 512
        pts = [(512 + sign * (512 - 46 * i), 26 + 34 * math.sin(i / 5.0 * math.pi / 2))
               for i in range(6)]
        cv.stroke(pts, 4, INK, 0.55)
        cols = (CORAL, MUSTARD, TEAL, CORAL, MUSTARD)
        for i in range(5):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            cv.polygon([(ax, ay + 2), (bx, by + 2), (mx, my + 52)], cols[i])
    # Terracotta checker floor in perspective.
    cv.rect(0, 836, 1024, 1024, FLOOR)
    for i in range(-4, 5):
        top_x = 512 + i * 118
        bot_x = 512 + i * 230
        if i % 2 == 0:
            cv.polygon([(top_x, 836), (top_x + 118, 836),
                        (bot_x + 230, 1024), (bot_x, 1024)], FLOOR_TILE)
    for y, wdt in ((836, 5), (884, 5), (946, 6)):
        cv.stroke([(0, y), (1024, y)], wdt, FLOOR_LINE, 0.7)
    for i in range(-4, 6):
        cv.stroke([(512 + i * 118, 836), (512 + i * 230, 1024)], 4, FLOOR_LINE, 0.55)
    # Ground shadow under the robot.
    cv.ellipse(512, 908, 292, 40, SHADOW, 0.35)


def draw_props(cv):
    """Small kitchen props at the edges: rolling pin left, flour sack right."""
    # Rolling pin, diagonal, bottom left.
    cv.stroke([(96, 918), (252, 862)], 40, INK)
    cv.stroke([(96, 918), (252, 862)], 30, WOOD)
    cv.stroke([(70, 928), (102, 916)], 16, WOOD_DK)
    cv.stroke([(246, 864), (278, 852)], 16, WOOD_DK)
    cv.ellipse(150, 898, 42, 10, FLOUR, 0.5)
    # Flour sack, bottom right, slumped open with flour mounded on top.
    sack = spline([(796, 912), (788, 842), (816, 796), (862, 782),
                    (906, 800), (924, 850), (918, 912)])
    cv.polygon(scaled(sack, 856, 852, 1.045), INK)
    cv.polygon(sack, (238, 220, 192))
    cv.ellipse(858, 796, 52, 20, FLOUR)
    cv.ellipse(858, 796, 52, 20, FLOUR)
    cv.arc(858, 800, 54, 22, 0, 180, 6, INK, 0.65)
    # Wheat emblem on the sack: angled grains along a stem.
    cv.stroke([(858, 888), (858, 832)], 5, WOOD_DK)
    for dy in (0, 15, 30):
        cv.blob(845, 846 + dy, 8, 15, [], MUSTARD, rot=0.65)
        cv.blob(871, 846 + dy, 8, 15, [], MUSTARD, rot=-0.65)
    cv.blob(858, 828, 8, 16, [], MUSTARD)
    # Spilled flour trail from sack toward the robot.
    for cx, cy, rx in ((782, 922, 34), (724, 934, 24), (676, 926, 15)):
        cv.ellipse(cx, cy, rx, rx * 0.32, FLOUR, 0.75)


def draw_arms_behind(cv):
    """Raised arms reaching up to the loaf (hands drawn later, over it)."""
    for pts in ([(420, 762), (338, 648), (302, 512)],
                [(604, 762), (692, 656), (724, 520)]):
        cv.stroke(pts, 46, INK)
        cv.stroke(pts, 34, TEAL)
        cv.stroke(pts, 12, TEAL_LT, 0.7)
    # Elbow rivets.
    for cx, cy in ((338, 648), (692, 656)):
        cv.disc(cx, cy, 10, MUSTARD)
        cv.disc(cx, cy, 4, INK)


def draw_loaf(cv):
    """The hero: a huge, hilariously lopsided sourdough loaf.

    One enormous domed shoulder on the left, a long sagging droop on the
    right that flops down like it is melting, held high overhead.
    """
    ctrl = [(246, 452), (204, 356), (244, 252), (356, 182), (486, 176),
            (596, 222), (716, 292), (812, 372), (818, 452), (736, 492),
            (612, 478), (486, 506), (356, 492), (278, 484)]
    loaf = spline(ctrl)
    cv.polygon(scaled(loaf, 512, 345, 1.038), INK)
    cv.polygon(loaf, CRUST)
    # Baked shading: dark belly, golden mid, pale floury crown.
    belly = spline([(262, 452), (340, 500), (490, 510), (622, 486),
                    (736, 478), (690, 428), (512, 452), (360, 442)])
    cv.polygon(belly, CRUST_DK, 0.55)
    crown = spline([(262, 302), (322, 216), (446, 184), (570, 212),
                    (656, 272), (548, 304), (404, 318), (306, 334)])
    cv.polygon(crown, CRUST_LT, 0.7)
    # The droopy right tip flops down past the belly line, creased where
    # it folds, a shade darker than the rest.
    droop = spline([(656, 272), (756, 322), (814, 392), (812, 452),
                    (738, 490), (700, 434), (700, 348)])
    cv.polygon(droop, CRUST_DK, 0.45)
    cv.bezier((696, 306), (724, 366), (720, 420), (694, 452), 7, INK, 0.45)
    cv.bezier((742, 352), (772, 398), (776, 434), (752, 462), 6, INK, 0.35)
    # Three proud scoring slashes: pale almond lenses with a dark lip,
    # angled across the big shoulder like a real sourdough ear.
    for (cx, cy, ln, ang) in ((338, 282, 150, -0.42), (428, 242, 164, -0.38),
                               (522, 238, 138, -0.3)):
        for f, col, al in ((1.14, CRUST_DK, 0.85), (1.0, CRUMB, 1.0)):
            pts = []
            for i in range(25):
                t = i / 24.0
                lx = (t - 0.5) * ln * f
                ly = -math.sin(t * math.pi) * 17 * f
                pts.append((cx + lx * math.cos(ang) - ly * math.sin(ang),
                            cy + lx * math.sin(ang) + ly * math.cos(ang)))
            for i in range(24, -1, -1):
                t = i / 24.0
                lx = (t - 0.5) * ln * f
                ly = math.sin(t * math.pi) * 8 * f
                pts.append((cx + lx * math.cos(ang) - ly * math.sin(ang),
                            cy + lx * math.sin(ang) + ly * math.cos(ang)))
            cv.polygon(pts, col, al)
    # Matte flour dusting over the crown and a few baked speckles.
    for cx, cy, rx, ry in ((384, 202, 104, 24), (548, 222, 78, 18)):
        cv.blob(cx, cy, rx, ry, [(3, 0.22, cx), (5, 0.12, cy)], FLOUR, 0.4)
    # Crackled crust: short baked fissures across the belly.
    for (x, y, ln) in ((300, 404, 54), (428, 436, 66), (566, 420, 58),
                       (648, 376, 44), (356, 356, 40)):
        cv.bezier((x, y), (x + ln * 0.4, y - 12), (x + ln * 0.7, y + 8),
                  (x + ln, y - 4), 5, CRUST_DK, 0.55)
    for cx, cy in ((300, 392), (420, 420), (560, 398), (650, 428),
                   (262, 330), (604, 320), (480, 350)):
        cv.disc(cx, cy, 5, CRUST_DK, 0.6)
    # Steam curls and sparkles: fresh out of the oven.
    for x, y in ((300, 168), (560, 150), (716, 232)):
        cv.bezier((x, y), (x - 22, y - 34), (x + 22, y - 58), (x, y - 92),
                  11, WHITE, 0.75)
    for cx, cy, r in ((196, 210, 22), (856, 268, 26), (820, 140, 17),
                       (150, 420, 16)):
        cv.star4(cx, cy, r, MUSTARD)
    # Victory flag planted in the summit of the loaf.
    cv.stroke([(404, 196), (404, 92)], 8, WOOD_DK)
    cv.disc(404, 88, 9, MUSTARD)
    cv.disc(404, 88, 9, MUSTARD)
    flag = spline([(406, 94), (472, 104), (500, 122), (462, 138), (406, 140)])
    cv.polygon(scaled(flag, 450, 118, 1.09), INK)
    cv.polygon(flag, CORAL)
    cv.star4(442, 118, 13, CREAM)


def draw_hat(cv):
    """Tilted chef hat squashed between the loaf and the robot's head."""
    cv.blob(392, 500, 82, 50, [(3, 0.18, 0.6), (5, 0.09, 2.0)], INK, rot=-0.38)
    cv.blob(392, 500, 74, 43, [(3, 0.18, 0.6), (5, 0.09, 2.0)], FLOUR, rot=-0.38)
    cv.blob(368, 484, 34, 20, [(3, 0.2, 1.2)], WHITE, 0.9, rot=-0.38)
    cv.stroke([(330, 542), (448, 500)], 30, INK)
    cv.stroke([(330, 542), (448, 500)], 21, CREAM)
    cv.stroke([(330, 542), (448, 500)], 6, CORAL)


def draw_hands(cv):
    """Mitten hands gripping the underside of the loaf, fingers curled over."""
    for cx, cy, flip in ((302, 496, -1), (724, 504, 1)):
        cv.disc(cx, cy, 40, INK)
        cv.disc(cx, cy, 33, TEAL)
        for k in (-1, 0, 1):  # three stubby fingers over the crust
            fx = cx + flip * k * 20
            cv.stroke([(fx, cy - 8), (fx + flip * 6, cy - 42)], 19, INK)
            cv.stroke([(fx, cy - 8), (fx + flip * 6, cy - 42)], 12, TEAL_LT)
        cv.disc(cx - flip * 12, cy + 8, 9, FLOUR, 0.85)  # floury thumbprint


def draw_robot(cv):
    # --- legs and big proud shoes (one toe pointed out) ---
    cv.stroke([(462, 852), (452, 892)], 34, INK)
    cv.stroke([(462, 852), (452, 892)], 24, TEAL_DK)
    cv.stroke([(562, 852), (596, 888)], 34, INK)
    cv.stroke([(562, 852), (596, 888)], 24, TEAL_DK)
    for cx, cy, rx in ((438, 902, 58), (622, 898, 62)):
        cv.ellipse(cx, cy, rx + 6, 30, INK)
        cv.ellipse(cx, cy - 3, rx, 26, CORAL)
        cv.ellipse(cx - rx * 0.35, cy - 14, rx * 0.42, 10, CORAL_DK, 0.0)
        cv.ellipse(cx - rx * 0.3, cy - 15, rx * 0.4, 9, WHITE, 0.35)
        cv.rect(cx - rx, cy + 14, cx + rx, cy + 20, CREAM, 0.9)

    # --- small round body in a baker's apron ---
    body = spline([(408, 756), (420, 700), (604, 700), (616, 756),
                   (606, 852), (512, 874), (418, 852)])
    cv.polygon(scaled(body, 512, 786, 1.045), INK)
    cv.polygon(body, TEAL)
    cv.ellipse(452, 748, 34, 58, TEAL_LT, 0.55)          # enamel sheen
    apron = spline([(446, 726), (578, 726), (592, 820), (560, 862),
                    (464, 862), (432, 820)])
    cv.polygon(scaled(apron, 512, 794, 1.05), INK)
    cv.polygon(apron, CREAM)
    cv.stroke([(446, 726), (578, 726)], 7, CORAL)         # apron trim
    # Pocket with a heart and a wheat stalk poking out.
    cv.rounded_rect(472, 800, 552, 852, 14, INK)
    cv.rounded_rect(477, 805, 547, 847, 11, (255, 238, 214))
    cv.heart(512, 828, 17, CORAL)
    # Flour handprint smudged on the apron.
    cv.disc(462, 776, 13, FLOUR, 0.9)
    for dx, dy in ((-14, -14), (-5, -19), (5, -19), (14, -13)):
        cv.disc(462 + dx, 776 + dy, 5.5, FLOUR, 0.9)
    # Neckerchief knot at the throat.
    cv.polygon([(470, 706), (554, 706), (512, 756)], INK)
    cv.polygon([(478, 708), (546, 708), (512, 748)], CORAL)
    cv.disc(512, 710, 13, CORAL_DK)
    cv.disc(512, 710, 13, CORAL_DK)

    # --- head: big, earnest, gazing up at the loaf ---
    # Side ear-knobs.
    for cx in (342, 682):
        cv.disc(cx, 628, 34, INK)
        cv.disc(cx, 628, 27, MUSTARD)
        cv.disc(cx, 628, 12, CORAL)
    head = spline([(512, 486), (632, 500), (676, 596), (648, 694),
                   (560, 740), (464, 740), (376, 694), (348, 596), (392, 500)])
    cv.polygon(scaled(head, 512, 614, 1.04), INK)
    cv.polygon(head, TEAL)
    cv.ellipse(428, 560, 40, 74, TEAL_LT, 0.5)
    # Cream face screen.
    face = spline([(512, 522), (606, 534), (640, 610), (616, 688),
                   (540, 718), (484, 718), (408, 688), (384, 610), (418, 534)])
    cv.polygon(scaled(face, 512, 620, 1.035), TEAL_DK)
    cv.polygon(face, CREAM)
    # (The tilted chef hat is drawn after the loaf, squashed in front of it.)
    # Eyes: huge, glossy, pupils rolled up toward the loaf in pride.
    for cx in (456, 568):
        cv.ellipse(cx, 606, 37, 46, INK)
        cv.ellipse(cx, 606, 32, 41, WHITE)
        cv.ellipse(cx, 592, 21, 27, INK)               # pupil, looking up
        cv.disc(cx - 8, 580, 8, WHITE)                 # sparkle
        cv.disc(cx + 9, 600, 4, WHITE)
    # Raised, earnest eyebrows (one higher than the other).
    cv.arc(456, 556, 34, 20, 195, 335, 10, INK)
    cv.arc(568, 548, 34, 20, 205, 345, 10, INK)
    # Open, delighted smile with a little tongue.
    cv.polygon(spline([(472, 658), (552, 658), (540, 700), (512, 712),
                       (484, 700)]), INK)
    cv.ellipse(512, 694, 24, 13, CORAL)
    cv.stroke([(472, 658), (552, 658)], 9, INK)
    cv.rect(486, 654, 538, 668, WHITE)                 # front teeth
    # Rosy cheeks, one dusted with flour.
    cv.ellipse(420, 656, 30, 19, BLUSH, 0.85)
    cv.ellipse(604, 656, 30, 19, BLUSH, 0.85)
    cv.blob(604, 648, 26, 15, [(3, 0.25, 1.0), (4, 0.15, 0.0)], FLOUR, 0.9)
    # Flour splat across the forehead and nose bridge.
    cv.blob(540, 540, 40, 17, [(3, 0.3, 0.4), (5, 0.15, 1.7)], FLOUR, 0.95)
    for cx, cy, r in ((486, 548, 6), (596, 556, 5), (512, 640, 7),
                      (438, 700, 6), (586, 702, 5)):
        cv.disc(cx, cy, r, FLOUR, 0.9)
    # Flour puffs drifting around the robot.
    for cx, cy, r in ((300, 700, 20), (728, 716, 24), (262, 806, 15),
                      (766, 820, 16)):
        cv.blob(cx, cy, r, r * 0.72, [(3, 0.2, cx)], FLOUR, 0.55)


# Stroke letters for the ribbon, in a 0..1 box (y down).
LETTERS = {
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.24, 0.62), (0.76, 0.62)]],
    "-": [[(0.1, 0.5), (0.9, 0.5)]],
    "D": [[(0.08, 0), (0.08, 1)],
          [(0.08, 0), (0.45, 0), (0.85, 0.22), (0.95, 0.5),
           (0.85, 0.78), (0.45, 1), (0.08, 1)]],
    "!": [[(0.5, 0), (0.5, 0.68)]],
}


def draw_ribbon(cv):
    """A little poster ribbon along the bottom: TA-DA!"""
    # Ribbon tails.
    cv.polygon([(300, 946), (238, 930), (262, 964), (238, 998), (300, 984)], CORAL_DK)
    cv.polygon([(724, 946), (786, 930), (762, 964), (786, 998), (724, 984)], CORAL_DK)
    cv.rounded_rect(292, 928, 732, 1000, 22, INK)
    cv.rounded_rect(299, 935, 725, 993, 17, CREAM)
    word = "TA-DA!"
    lw, lh, gap = 46, 44, 16
    total = len(word) * lw + (len(word) - 1) * gap
    x = 512 - total / 2
    y = 964 - lh / 2
    for ch in word:
        for seg in LETTERS[ch]:
            cv.stroke([(x + px * lw, y + py * lh) for px, py in seg], 10, CORAL)
        if ch == "!":
            cv.disc(x + lw / 2, y + lh * 0.92, 6, CORAL)
        x += lw + gap


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas()
    draw_room(cv)
    draw_props(cv)
    draw_arms_behind(cv)
    draw_robot(cv)
    draw_loaf(cv)
    draw_hat(cv)
    draw_hands(cv)
    draw_ribbon(cv)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, SIZE, SIZE, cv.downsample())
    print("wrote %s (%d bytes, %dx%d)" % (path, size, SIZE, SIZE))


if __name__ == "__main__":
    main()
