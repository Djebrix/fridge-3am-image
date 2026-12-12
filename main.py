#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

Procedurally draws a single 1024x1024 PNG with the Python standard
library only: the fridge door has just opened at 3 a.m. (check the
clock) and caught everyone -- the milk carton stands guard with a cap
and a flashlight, the leftovers freeze around their card table, and the
pink cake, a bite already missing and a fork hidden behind its back,
looks extremely guilty.  The eggs sleep through it upstairs.

Rendering: shapes are rasterised into a 2048x2048 pixel buffer
(scanline fills with bytes-row slices) and box-downsampled 2x for
anti-aliasing, then encoded as PNG via zlib/struct.  No image data is
embedded; every pixel is computed.  Output is byte-identical per run:
$MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""
import math
import os
import struct
import zlib

W = 1024            # output size
SS = 2              # supersampling factor
S = W * SS          # internal buffer size

# palette: (r, g, b)
NAVY = (16, 32, 58)
INK = (24, 34, 56)
WALL = (196, 230, 242)
WALL2 = (170, 216, 236)
GLOW = (255, 244, 190)
SHELF = (248, 252, 255)
SHELF_SH = (140, 185, 205)
WHITE = (255, 255, 255)
CREAM = (255, 248, 230)
BLUE = (38, 102, 200)
DBLUE = (24, 62, 140)
LBLUE = (120, 190, 245)
RED = (222, 48, 52)
DRED = (170, 30, 38)
PINK = (250, 140, 180)
DPINK = (230, 92, 145)
LPINK = (255, 196, 218)
YELLOW = (255, 205, 55)
BEAM = (255, 236, 150)
ORANGE = (245, 140, 45)
GREEN = (52, 170, 92)
DGREEN = (28, 120, 66)
FELT = (36, 150, 96)
BROWN = (140, 88, 50)
GRAY = (170, 182, 196)
DGRAY = (96, 110, 130)
SILVER = (205, 216, 228)
MINT = (196, 240, 220)
PURPLE = (138, 92, 200)
SKIN = (255, 214, 170)


class Canvas:
    """RGB pixel buffer at supersampled resolution, 1024-space coords."""

    def __init__(self, color):
        self.buf = bytearray(bytes(color) * (S * S))

    def _row(self, y, x0, x1, cb):
        """Fill pixels [x0, x1) on buffer row y with colour bytes cb."""
        if y < 0 or y >= S:
            return
        x0 = max(0, x0)
        x1 = min(S, x1)
        if x1 <= x0:
            return
        i = (y * S + x0) * 3
        self.buf[i:i + (x1 - x0) * 3] = cb * (x1 - x0)

    def rect(self, x, y, w, h, color):
        cb = bytes(color)
        x0, x1 = int(x * SS), int((x + w) * SS)
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._row(yy, x0, x1, cb)

    def ellipse(self, cx, cy, rx, ry, color):
        cb = bytes(color)
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._row(yy, int((cx - dx) * SS), int((cx + dx) * SS), cb)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def polygon(self, pts, color):
        cb = bytes(color)
        ys = [p[1] for p in pts]
        n = len(pts)
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._row(yy, int(xs[i] * SS), int(xs[i + 1] * SS), cb)

    def line(self, x1, y1, x2, y2, width, color):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + px, y1 + py), (x2 + px, y2 + py),
                      (x2 - px, y2 - py), (x1 - px, y1 - py)], color)
        self.circle(x1, y1, width / 2, color)
        self.circle(x2, y2, width / 2, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0],
                      pts[i + 1][1], width, color)

    def arc(self, cx, cy, r, a0, a1, width, color):
        """Thick arc; angles in degrees, 0 = east, growing clockwise."""
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, color)

    def outline_ellipse(self, cx, cy, rx, ry, width, color):
        steps = 72
        pts = [(cx + rx * math.cos(2 * math.pi * i / steps),
                cy + ry * math.sin(2 * math.pi * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, color)

    def downsample(self):
        """Box-average 2x2 blocks -> list of RGB rows (bytes)."""
        buf, rows = self.buf, []
        stride = S * 3
        for y in range(W):
            top = (2 * y) * stride
            bot = top + stride
            row = bytearray(W * 3)
            for x in range(W):
                i = top + x * 6
                j = bot + x * 6
                o = x * 3
                row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
                row[o + 1] = (buf[i + 1] + buf[i + 4] +
                              buf[j + 1] + buf[j + 4]) >> 2
                row[o + 2] = (buf[i + 2] + buf[i + 5] +
                              buf[j + 2] + buf[j + 5]) >> 2
            rows.append(bytes(row))
        return rows


def png_bytes(rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- helpers

def eyes(c, cx, cy, gap, r, look_x=0, look_y=0, wide=True):
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        c.ellipse(ex, cy, r, r * (1.25 if wide else 1.0), WHITE)
        c.outline_ellipse(ex, cy, r, r * (1.25 if wide else 1.0), 3, INK)
        c.circle(ex + look_x, cy + look_y, r * 0.45, INK)
        c.circle(ex + look_x + r * 0.16, cy + look_y - r * 0.18,
                 r * 0.15, WHITE)


def brows(c, cx, cy, gap, w, raise_=0, angry=False):
    for sgn in (-1, 1):
        x = cx + sgn * gap
        tilt = (10 if angry else -4) * sgn
        c.line(x - w / 2, cy + tilt - raise_, x + w / 2,
               cy - tilt - raise_, 7, INK)


def mouth_o(c, cx, cy, r):
    c.ellipse(cx, cy, r * 0.75, r, DRED)
    c.outline_ellipse(cx, cy, r * 0.75, r, 3, INK)


def exclaim(c, x, y, size, color=YELLOW):
    """A bold '!' with a dark outline."""
    for col, grow in ((INK, 5), (color, 0)):
        w = size * 0.30 + grow * 2
        c.polygon([(x - w / 2, y - size / 2 - grow),
                   (x + w / 2, y - size / 2 - grow),
                   (x + w * 0.32, y + size * 0.18),
                   (x - w * 0.32, y + size * 0.18)], col)
        c.circle(x, y + size * 0.38, size * 0.17 + grow, col)


def shelf(c, x, y, w):
    c.rrect(x, y, w, 20, 8, SHELF)
    c.rect(x + 6, y + 16, w - 12, 7, SHELF_SH)


def card(c, cx, cy, ang, pip):
    """A playing card: rotated white rect with a coloured pip."""
    ca, sa = math.cos(ang), math.sin(ang)
    pts = []
    for dx, dy in ((-20, -30), (20, -30), (20, 30), (-20, 30)):
        pts.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    c.polygon([(x, y + 4) for x, y in pts], INK)
    c.polygon(pts, WHITE)
    c.circle(cx, cy, 11, pip)
    c.circle(cx - 14 * ca + 24 * sa, cy - 14 * sa - 24 * ca, 5, pip)


def chip_stack(c, cx, cy, colors):
    for i, col in enumerate(colors):
        c.ellipse(cx, cy - i * 11, 30, 11, INK)
        c.ellipse(cx, cy - i * 11 - 3, 30, 11, col)
        c.ellipse(cx, cy - i * 11 - 3, 15, 5, WHITE)


# ---------------------------------------------------------------- scene

def draw():
    c = Canvas(NAVY)

    # fridge cabinet + interior wall
    c.rrect(38, 26, 948, 972, 42, (52, 84, 120))
    c.rrect(64, 50, 896, 924, 30, WALL)
    for i in range(6):
        if i % 2:
            c.rect(80, 50 + i * 154, 864, 74, WALL2)
    # interior light + glow
    c.ellipse(512, 118, 300, 92, GLOW)
    c.ellipse(512, 104, 190, 58, (255, 250, 220))
    c.rrect(452, 62, 120, 38, 16, INK)
    c.rrect(458, 68, 108, 26, 12, YELLOW)
    c.rrect(478, 74, 68, 14, 7, WHITE)

    # ---- clock: 3:00 sharp, top right
    c.circle(838, 176, 86, INK)
    c.circle(838, 176, 78, RED)
    c.circle(838, 176, 66, WHITE)
    for k in range(12):
        a = math.radians(k * 30)
        r1 = 52 if k % 3 else 46
        c.line(838 + r1 * math.cos(a), 176 + r1 * math.sin(a),
               838 + 60 * math.cos(a), 176 + 60 * math.sin(a),
               7 if k % 3 == 0 else 4, INK)
    c.line(838, 176, 838, 122, 11, INK)     # minute hand: straight up
    c.line(838, 176, 886, 176, 13, INK)     # hour hand: on the 3
    c.circle(838, 176, 10, RED)

    # ---- top shelf: sleeping eggs, jam, pickle jar
    shelf(c, 92, 302, 840)
    # egg carton
    c.polygon([(128, 302), (150, 248), (356, 248), (378, 302)], INK)
    c.polygon([(136, 298), (156, 256), (350, 256), (370, 298)],
              (214, 190, 160))
    for ex in (190, 253, 316):
        c.ellipse(ex, 228, 34, 44, INK)
        c.ellipse(ex, 226, 30, 40, CREAM)
        c.arc(ex - 13, 224, 9, 15, 165, 5, INK)    # closed eyes
        c.arc(ex + 13, 224, 9, 15, 165, 5, INK)
        c.arc(ex, 240, 8, 20, 160, 4, DPINK)       # tiny sleepy smile
    # Zzz drifting up
    for x, y, s in ((392, 210, 20), (424, 172, 27), (464, 126, 36)):
        c.polyline([(x - s / 2, y - s / 2), (x + s / 2, y - s / 2),
                    (x - s / 2, y + s / 2), (x + s / 2, y + s / 2)],
                   8, DBLUE)
    # jam jar
    c.rrect(520, 214, 84, 88, 14, INK)
    c.rrect(526, 220, 72, 76, 11, (198, 40, 90))
    c.rrect(516, 196, 92, 26, 9, RED)
    c.circle(562, 258, 20, WHITE)
    c.circle(562, 258, 13, PINK)
    # pickle jar with one awake pickle
    c.rrect(640, 196, 92, 106, 14, INK)
    c.rrect(646, 202, 80, 94, 11, (190, 232, 200))
    c.ellipse(672, 252, 17, 42, GREEN)
    c.ellipse(704, 258, 15, 36, DGREEN)
    eyes(c, 672, 238, 8, 7, look_x=3)
    c.rrect(636, 178, 100, 26, 9, DGREEN)

    # ---- flashlight beam (behind the table crowd, over the wall)
    c.polygon([(402, 520), (742, 408), (768, 668), (402, 572)], BEAM)
    c.polygon([(402, 534), (726, 452), (744, 628), (402, 560)],
              (255, 246, 200))

    # ---- main shelf the action stands on
    shelf(c, 92, 738, 840)

    draw_milk(c)
    draw_table_crowd(c)
    draw_flashlight(c)      # in front, so the beam has a visible source
    draw_cake(c)

    # ---- crisper drawer with wide-awake vegetables
    c.rrect(104, 786, 816, 168, 22, INK)
    c.rrect(112, 794, 800, 152, 18, MINT)
    c.rrect(112, 794, 800, 52, 18, (226, 250, 236))
    # lettuce
    for dx, dy, r in ((-52, 6, 44), (0, -16, 52), (52, 6, 44), (0, 18, 48)):
        c.circle(250 + dx, 896 + dy, r, GREEN if dx else DGREEN)
    eyes(c, 250, 884, 22, 13, look_y=-5)
    mouth_o(c, 250, 920, 11)
    # carrots
    for cx, tilt in ((452, -14), (516, 10)):
        c.polygon([(cx - 30, 866), (cx + 30, 866), (cx + tilt, 950)], INK)
        c.polygon([(cx - 24, 870), (cx + 24, 870), (cx + tilt, 942)],
                  ORANGE)
        c.line(cx, 866, cx - 18, 834, 10, GREEN)
        c.line(cx, 866, cx + 4, 830, 10, DGREEN)
        c.line(cx, 866, cx + 24, 838, 10, GREEN)
        eyes(c, cx, 896, 11, 8, look_y=-4)
    # tomato
    c.circle(672, 898, 52, INK)
    c.circle(672, 898, 47, RED)
    c.polygon([(640, 858), (672, 834), (704, 858), (688, 866),
               (672, 852), (656, 866)], DGREEN)
    eyes(c, 672, 892, 19, 12, look_y=-5)
    mouth_o(c, 672, 926, 10)
    # broccoli
    c.rrect(788, 890, 30, 56, 10, (150, 210, 140))
    for dx, dy, r in ((-34, -6, 34), (0, -26, 40), (34, -6, 34)):
        c.circle(803 + dx, 884 + dy, r, DGREEN)
    eyes(c, 803, 866, 16, 10, look_y=-4)
    # drawer handle
    c.rrect(442, 802, 140, 20, 10, DGRAY)
    return c


def draw_milk(c):
    """Milk-carton guard, left foreground, flashlight in hand."""
    # feet / legs
    c.line(196, 700, 186, 738, 20, DBLUE)
    c.line(272, 700, 286, 738, 20, DBLUE)
    c.ellipse(176, 740, 34, 14, INK)
    c.ellipse(298, 740, 34, 14, INK)
    # raised stop arm (left)
    c.line(150, 540, 104, 448, 24, WHITE)
    c.circle(100, 428, 30, INK)
    c.circle(100, 428, 25, SKIN)
    for dx in (-18, -6, 6, 18):            # fingers
        c.line(100 + dx, 414, 100 + dx, 384, 13, INK)
        c.line(100 + dx, 414, 100 + dx, 386, 9, SKIN)
    # carton body
    c.rrect(138, 452, 196, 262, 16, INK)
    c.rrect(146, 460, 180, 246, 12, WHITE)
    c.rect(146, 620, 180, 86, LBLUE)        # blue lower band
    c.rrect(146, 620, 180, 86, 12, LBLUE)
    c.rect(146, 620, 180, 14, BLUE)
    c.circle(236, 668, 26, WHITE)           # badge-ish label
    c.circle(236, 668, 19, BLUE)
    c.polygon([(236, 654), (242, 666), (255, 667), (245, 675),
               (248, 688), (236, 680), (224, 688), (227, 675),
               (217, 667), (230, 666)], YELLOW)   # star
    # gable top
    c.polygon([(138, 462), (180, 392), (292, 392), (334, 462)], INK)
    c.polygon([(148, 458), (186, 402), (286, 402), (324, 458)], WHITE)
    c.rrect(180, 384, 112, 20, 8, DGRAY)
    # guard cap on the gable
    c.ellipse(236, 392, 86, 34, DBLUE)
    c.polygon([(158, 396), (176, 348), (296, 348), (314, 396)], DBLUE)
    c.rrect(150, 388, 172, 20, 10, NAVY)    # brim band
    c.ellipse(236, 412, 96, 16, NAVY)       # brim
    c.circle(236, 368, 17, YELLOW)          # cap badge
    c.circle(236, 368, 10, ORANGE)
    # face: wide eyes staring right, small O mouth
    brows(c, 236, 492, 40, 44, raise_=8)
    eyes(c, 236, 528, 40, 24, look_x=10)
    mouth_o(c, 248, 584, 15)
    c.ellipse(182, 574, 16, 10, LPINK)
    c.ellipse(300, 574, 16, 10, LPINK)
    exclaim(c, 104, 344, 58, RED)


def draw_flashlight(c):
    """Milk's torch arm, drawn over the tub so the beam reads."""
    c.line(326, 568, 356, 556, 26, INK)
    c.line(326, 568, 356, 556, 18, WHITE)
    # torch body in the gap between milk and tub, aimed at the table
    c.polygon([(338, 522), (392, 514), (398, 578), (344, 574)], INK)
    c.polygon([(345, 529), (388, 522), (393, 570), (350, 567)], DGRAY)
    c.rect(350, 540, 36, 11, RED)           # grip band
    c.ellipse(396, 546, 12, 33, INK)
    c.ellipse(396, 546, 9, 28, YELLOW)      # lit lens
    c.ellipse(396, 546, 5, 19, WHITE)
    c.circle(354, 562, 16, INK)             # hand gripping it
    c.circle(354, 562, 12, SKIN)


def draw_table_crowd(c):
    """Leftover tub + ketchup frozen at their card table."""
    # table
    c.line(452, 664, 438, 740, 18, BROWN)
    c.line(640, 664, 654, 740, 18, BROWN)
    c.ellipse(546, 652, 168, 52, INK)
    c.ellipse(546, 644, 168, 52, FELT)
    c.ellipse(546, 644, 132, 38, (52, 176, 112))
    # cards + chips on the felt
    card(c, 500, 636, -0.35, RED)
    card(c, 566, 650, 0.30, INK)
    card(c, 612, 624, -0.12, RED)
    chip_stack(c, 452, 656, [RED, BLUE, YELLOW])
    chip_stack(c, 648, 664, [BLUE, RED])
    c.circle(536, 614, 13, YELLOW)
    c.outline_ellipse(536, 614, 13, 13, 3, ORANGE)

    # leftover tub (left of table): clear tub, noodle hair
    c.line(424, 560, 470, 606, 20, GRAY)     # arm to its cards
    c.rrect(376, 462, 128, 150, 18, INK)
    c.rrect(384, 470, 112, 134, 14, (214, 232, 240))
    c.rect(384, 548, 112, 56, (244, 196, 120))   # leftovers inside
    c.rrect(384, 548, 112, 56, 14, (244, 196, 120))
    c.rrect(368, 440, 144, 34, 12, INK)     # lid
    c.rrect(376, 446, 128, 22, 9, GRAY)
    for i in range(5):                      # noodle strands on lid
        x = 398 + i * 22
        c.arc(x, 448, 13, 180, 360, 8, (250, 214, 120))
    brows(c, 440, 500, 26, 32, raise_=6)
    eyes(c, 440, 530, 26, 17, look_x=-7)
    mouth_o(c, 440, 574, 12)
    card(c, 484, 618, 0.5, INK)
    exclaim(c, 402, 392, 66)

    # ketchup bottle (right of table)
    c.line(624, 548, 584, 600, 20, RED)     # arm to its cards
    c.rrect(592, 452, 96, 176, 26, INK)
    c.rrect(600, 460, 80, 160, 22, RED)
    c.polygon([(612, 462), (626, 412), (654, 412), (668, 462)], RED)
    c.rrect(622, 376, 36, 42, 8, INK)       # cap
    c.rrect(628, 382, 24, 30, 6, WHITE)
    c.ellipse(640, 578, 33, 40, WHITE)      # label, below the face
    c.rect(624, 556, 32, 8, RED)            # label stripes
    c.rect(628, 606, 24, 7, RED)
    brows(c, 640, 482, 22, 28, raise_=6)
    eyes(c, 640, 508, 22, 15, look_x=-6)
    mouth_o(c, 640, 600, 10)
    card(c, 572, 606, -0.45, RED)
    exclaim(c, 690, 372, 66)


def draw_cake(c):
    """Pink cake, bite missing, fork behind its back, very guilty."""
    # fork peeking out behind the right side (dark outline, silver core)
    c.line(916, 646, 944, 542, 21, INK)
    c.line(916, 646, 944, 542, 12, SILVER)
    for dx in (-17, 0, 17):
        c.line(944 + dx, 550, 948 + dx, 494, 15, INK)
        c.line(944 + dx, 550, 948 + dx, 496, 8, SILVER)
    c.line(926, 552, 962, 552, 16, INK)
    c.line(926, 552, 962, 552, 9, SILVER)
    # plate + feet
    c.ellipse(812, 736, 132, 24, INK)
    c.ellipse(812, 730, 132, 24, SILVER)
    c.ellipse(812, 728, 96, 16, WHITE)
    c.ellipse(752, 744, 30, 12, INK)
    c.ellipse(874, 744, 30, 12, INK)
    # body: two pink layers
    c.rrect(700, 560, 224, 162, 20, INK)
    c.rrect(708, 568, 208, 146, 16, PINK)
    c.rect(708, 636, 208, 16, LPINK)        # cream stripe
    c.rrect(724, 470, 176, 108, 18, INK)
    c.rrect(732, 478, 160, 92, 14, DPINK)
    # frosting cap with drips
    c.rrect(716, 446, 192, 52, 24, INK)
    c.rrect(724, 454, 176, 38, 18, LPINK)
    for x, ln in ((748, 34), (792, 48), (836, 30), (876, 42)):
        c.rrect(x, 478, 26, ln, 12, LPINK)
    # cherries
    for x in (762, 812):
        c.circle(x, 448, 21, INK)
        c.circle(x, 448, 17, RED)
        c.circle(x - 6, 441, 6, WHITE)
        c.arc(x + 8, 436, 12, 200, 320, 5, DGREEN)
    # THE BITE: scallops carved from the top-right corner.  Sponge
    # first (kept inside the silhouette), then wall-coloured cuts,
    # then an ink arc so the bitten edge reads at thumbnail size.
    for bx, by, br in ((872, 474, 30), (862, 514, 24)):
        c.circle(bx, by, br, (255, 205, 140))   # exposed sponge
    for bx, by, br in ((906, 458, 40), (892, 504, 34), (914, 536, 26)):
        c.circle(bx, by, br, WALL)
    c.arc(906, 458, 40, 118, 198, 6, INK)
    c.arc(892, 504, 34, 105, 205, 6, INK)
    # crumbs on the shelf
    for x, y, r in ((724, 752, 8), (756, 760, 6), (906, 756, 7),
                    (700, 744, 5)):
        c.circle(x, y, r, DPINK)
    # guilty face: eyes slid sideways, wavy mouth, sweat
    brows(c, 800, 566, 38, 42, raise_=2)
    eyes(c, 800, 600, 38, 22, look_x=-13, look_y=4)
    pts = [(776 + i * 12, 652 + (7 if i % 2 else -7)) for i in range(5)]
    c.polyline(pts, 7, INK)                 # wavy guilty mouth
    c.ellipse(736, 638, 17, 11, RED)
    c.ellipse(866, 638, 17, 11, RED)
    for x, y in ((718, 536), (896, 576)):   # sweat drops
        c.polygon([(x, y - 24), (x + 13, y + 8), (x - 13, y + 8)],
                  LBLUE)
        c.circle(x, y + 8, 13, LBLUE)
    # little arm tucked behind its back (toward the fork)
    c.line(908, 646, 934, 616, 20, DPINK)
    c.circle(936, 612, 14, SKIN)
    exclaim(c, 812, 372, 78, RED)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    data = png_bytes(draw().downsample())
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(data)


if __name__ == "__main__":
    main()
