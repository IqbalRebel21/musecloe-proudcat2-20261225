#!/usr/bin/env python3
"""Proud Cat, Obvious Crime Scene -- a wordless illustration in pure stdlib.

A huge smug orange cat sits chest-out, chin high, half-lidded eyes glancing
away, beside an overturned terracotta flowerpot. Soil has poured across the
floor, the plant lies sprawled, paw prints in the dirt lead straight to the
cat's dirty paw, and one green leaf sits on its head like a hat.
It has clearly done nothing wrong. No text anywhere.

Rendered with a tiny scanline rasteriser into a byte buffer at 2x size,
box-downsampled for anti-aliasing, and encoded as PNG with zlib/struct.
No third-party imports: only math, os, struct, zlib.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

INK = (43, 32, 38)
TEAL_T = (24, 112, 120)
TEAL_B = (15, 86, 96)
FLOOR_T = (248, 218, 168)
FLOOR_B = (236, 194, 138)
FLOOR_LINE = (222, 176, 122)
HALO = (255, 203, 88)
HALO_IN = (255, 221, 134)
RUG = (190, 70, 80)
RUG_IN = (210, 94, 100)
ORANGE = (244, 141, 52)
ORANGE_D = (212, 102, 30)
ORANGE_L = (255, 180, 96)
BELLY = (255, 239, 207)
PINK = (244, 130, 145)
BLUSH = (250, 158, 138, 150)
WHITE = (255, 251, 240)
IRIS = (52, 128, 82)
TERRA = (206, 96, 58)
TERRA_D = (168, 68, 40)
TERRA_L = (228, 132, 84)
SOIL = (84, 52, 32)
SOIL_D = (62, 36, 22)
SOIL_L = (122, 82, 50)
PRINT = (226, 182, 124)
LEAF = (62, 158, 76)
LEAF_D = (40, 118, 56)
LEAF_L = (104, 190, 104)
STEM = (48, 128, 64)


# --------------------------------------------------------------- raster core
def _blend(i, color):
    if len(color) == 4:
        a = color[3] / 255.0
        buf[i] = int(buf[i] * (1 - a) + color[0] * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + color[1] * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + color[2] * a)
    else:
        buf[i], buf[i + 1], buf[i + 2] = color


def _span(y, x0, x1, color):
    """Fill one horizontal run on supersampled row y, x in canvas units."""
    if y < 0 or y >= SH:
        return
    xa = max(0, int(round(x0 * SS)))
    xb = min(SW - 1, int(round(x1 * SS)))
    if xb < xa:
        return
    base = (y * SW + xa) * 3
    if len(color) == 3:
        row = bytes(color) * (xb - xa + 1)
        buf[base:base + len(row)] = row
    else:
        for x in range(xa, xb + 1):
            _blend((y * SW + x) * 3, color)


def rect(x0, y0, x1, y1, color):
    for y in range(max(0, int(y0 * SS)), min(SH, int(y1 * SS))):
        _span(y, x0, x1, color)


def vgrad(y0, y1, top, bottom):
    """Vertical gradient band across the full width."""
    rows = int((y1 - y0) * SS)
    for j in range(rows):
        t = j / max(1, rows - 1)
        color = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        _span(int(y0 * SS) + j, 0, W, color)


def polygon(pts, color):
    """Even-odd scanline polygon fill, pts in canvas units."""
    ys = [p[1] for p in pts]
    y_lo = max(0, int(math.floor(min(ys) * SS)))
    y_hi = min(SH - 1, int(math.ceil(max(ys) * SS)))
    n = len(pts)
    edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
    for y in range(y_lo, y_hi + 1):
        cy = (y + 0.5) / SS
        xs = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= cy < by) or (by <= cy < ay):
                xs.append(ax + (cy - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], color)


def ellipse(cx, cy, rx, ry, color):
    y_lo = max(0, int(math.floor((cy - ry) * SS)))
    y_hi = min(SH - 1, int(math.ceil((cy + ry) * SS)))
    for y in range(y_lo, y_hi + 1):
        t = ((y + 0.5) / SS - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(y, cx - dx, cx + dx, color)


def _capsule(ax, ay, bx, by, r, color):
    """Thick segment with round caps: distance test inside its bbox."""
    x_lo = max(0, int(math.floor((min(ax, bx) - r) * SS)))
    x_hi = min(SW - 1, int(math.ceil((max(ax, bx) + r) * SS)))
    y_lo = max(0, int(math.floor((min(ay, by) - r) * SS)))
    y_hi = min(SH - 1, int(math.ceil((max(ay, by) + r) * SS)))
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy or 1.0
    r2 = r * r
    for y in range(y_lo, y_hi + 1):
        cy = (y + 0.5) / SS
        run_start = None
        for x in range(x_lo, x_hi + 2):
            inside = False
            if x <= x_hi:
                cx = (x + 0.5) / SS
                t = ((cx - ax) * dx + (cy - ay) * dy) / length2
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                px, py = ax + t * dx - cx, ay + t * dy - cy
                inside = px * px + py * py <= r2
            if inside and run_start is None:
                run_start = x
            elif not inside and run_start is not None:
                _span(y, run_start / SS, (x - 1) / SS, color)
                run_start = None


def polyline(pts, color, width, closed=False):
    seq = list(pts) + ([pts[0]] if closed else [])
    for i in range(len(seq) - 1):
        _capsule(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1],
                 width / 2.0, color)
    if len(seq) == 1:
        ellipse(seq[0][0], seq[0][1], width / 2, width / 2, color)


def smooth(pts, closed=True, n=12):
    """Catmull-Rom spline through pts."""
    pts = list(pts)
    ext = ([pts[-1]] + pts + [pts[0], pts[1]]) if closed \
        else ([pts[0]] + pts + [pts[-1]])
    out = []
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i:i + 4]
        for j in range(n):
            t = j / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    out.append(out[0] if closed else pts[-1])
    return out


def blob(pts, fill, outline=INK, ow=9):
    sp = smooth(pts)
    polygon(sp, fill)
    if outline:
        polyline(sp, outline, ow, closed=True)


def ell(cx, cy, rx, ry, fill, outline=INK, ow=9):
    ellipse(cx, cy, rx, ry, fill)
    if outline:
        pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a))
               for a in [i * math.pi / 40 for i in range(80)]]
        polyline(pts, outline, ow, closed=True)


def line(pts, color=INK, w=8):
    polyline(smooth(pts, closed=False), color, w)


def rot_ellipse_pts(cx, cy, rx, ry, ang, n=48):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + rx * math.cos(a) * ca - ry * math.sin(a) * sa,
             cy + rx * math.cos(a) * sa + ry * math.sin(a) * ca)
            for a in [i * 2 * math.pi / n for i in range(n)]]


def leaf(cx, cy, length, width, ang, fill=LEAF):
    """Pointed leaf: two quadratic-ish arcs meeting at both tips."""
    ca, sa = math.cos(ang), math.sin(ang)

    def place(u, v):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca)

    pts = []
    for i in range(21):
        t = i / 20
        pts.append(place(-length / 2 + length * t,
                         -width * math.sin(math.pi * t) ** 0.8))
    for i in range(20, -1, -1):
        t = i / 20
        pts.append(place(-length / 2 + length * t,
                         width * math.sin(math.pi * t) ** 0.8))
    polygon(pts, fill)
    polyline(pts, INK, 7, closed=True)
    line([place(-length / 2 + 6, 0), place(0, 0), place(length / 2 - 8, 0)],
         LEAF_D, w=5)


def pawprint(cx, cy, s, ang):
    """Light print pressed into dark soil: pad plus four toes."""
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(x, y):
        return (cx + (x * ca - y * sa) * s, cy + (x * sa + y * ca) * s)

    polygon(rot_ellipse_pts(*rot(0, 6), 17 * s, 13 * s, ang), PRINT)
    for tx, ty in ((-24, -12), (-8, -20), (8, -20), (24, -12)):
        px, py = rot(tx, ty)
        polygon(rot_ellipse_pts(px, py, 7.5 * s, 10 * s, ang), PRINT)


def sparkle(cx, cy, r):
    pts = []
    for i in range(8):
        a = i * math.pi / 4 - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.3
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    polygon(pts, WHITE)
    polyline(pts, INK, 5, closed=True)


# ---------------------------------------------------------------------- room
vgrad(0, 692, TEAL_T, TEAL_B)
vgrad(692, H, FLOOR_T, FLOOR_B)
rect(0, 686, W, 698, INK)
for y, x0 in ((772, -30), (862, 40), (952, -20)):
    line([(x0, y), (W + 20, y - 18)], FLOOR_LINE, w=6)

# halo behind the hero: the silhouette pops at thumbnail size
ell(420, 362, 306, 306, HALO, ow=10)
ellipse(420, 362, 260, 260, HALO_IN)

# rug under the cat
ell(425, 908, 362, 90, RUG, ow=9)
ellipse(425, 908, 294, 64, RUG_IN)

# ------------------------------------------------------------- soil disaster
# poured soil: a wide dark river from the pot mouth, spilling into the
# foreground so the evidence trail stays visible in front of the cat
blob([(748, 706), (668, 736), (610, 800), (628, 872), (548, 936),
      (612, 986), (772, 996), (916, 974), (978, 902), (940, 812),
      (858, 766), (792, 790), (760, 744)], SOIL, ow=9)
blob([(706, 806), (798, 788), (880, 830), (852, 896), (744, 912),
      (682, 862)], SOIL_D, outline=None)
for cx, cy, rx, ry in ((826, 846, 34, 15), (700, 912, 40, 16),
                       (910, 922, 28, 12), (650, 826, 24, 11)):
    ellipse(cx, cy, rx, ry, SOIL_L)
# stray clods flung onto the clean floor
for cx, cy, r in ((566, 742, 13), (512, 796, 10), (612, 700, 11),
                  (486, 884, 9)):
    ell(cx, cy, r, r * 0.8, SOIL, ow=5)

# the plant behind the pot: one stem still rears up, already wilting
line([(776, 712), (736, 640), (764, 572)], STEM, w=10)
leaf(778, 548, 148, 46, -1.2)
leaf(664, 692, 124, 40, -0.95, LEAF_L)
line([(756, 730), (690, 706), (640, 716)], STEM, w=10)

# paw prints pressed into the foreground soil, toes pointing back toward
# the cat, marching in a clear line from the pot to its dirty paw
pawprint(856, 930, 1.1, -1.72)
pawprint(748, 954, 1.2, -1.84)
pawprint(642, 962, 1.3, -1.96)

# ------------------------------------------------------- overturned pot
ellipse(852, 884, 158, 26, (0, 0, 0, 44))          # ground shadow
# body lying on its side, mouth facing the cat: big enough to read at once
blob([(756, 628), (896, 644), (942, 714), (930, 828), (862, 864),
      (756, 858)], TERRA, ow=10)
# base disc at the far end
ell(928, 754, 32, 88, TERRA_D, ow=9)
ellipse(928, 754, 16, 60, TERRA)
# rim band + open mouth
blob([(742, 612), (802, 620), (806, 866), (744, 872)], TERRA_L, ow=10)
ell(748, 742, 42, 118, TERRA_D, ow=10)
ellipse(748, 742, 25, 92, SOIL_D)
ellipse(741, 690, 12, 38, SOIL_L)
# highlight + one clean crack: it did not survive the fall gracefully
line([(840, 668), (874, 752), (858, 838)], TERRA_L, w=17)
line([(818, 700), (850, 742), (832, 788)], INK, w=6)
# broken shards on the floor: jagged terracotta fragments
for pts in ([(682, 902), (716, 886), (738, 906), (712, 928), (686, 924)],
            [(918, 884), (956, 896), (944, 928), (908, 920)]):
    polygon(pts, TERRA)
    polyline(pts, INK, 7, closed=True)

# -------------------------------------------------------------------- cat
# tail first: one neat curl hugging the base, tip tucked proudly
tail_pts = smooth([(612, 856), (560, 916), (420, 940), (272, 930),
                   (176, 892), (150, 820), (188, 772)], closed=False)
polyline(tail_pts, INK, 74)
polyline(tail_pts, ORANGE, 58)
for pts in ([(196, 806), (238, 836)], [(238, 886), (282, 912)],
            [(360, 922), (404, 938)], [(508, 904), (548, 928)],
            [(292, 934), (322, 958)], [(524, 934), (552, 956)]):
    line(pts, ORANGE_D, w=16)
ellipse(188, 772, 29, 29, ORANGE_L)
polyline([(162, 750), (188, 738), (214, 752)], INK, 7)

# pear body, chest out
blob([(420, 462), (556, 504), (634, 634), (642, 798), (562, 902),
      (420, 928), (278, 902), (200, 798), (206, 634), (284, 504)],
     ORANGE, ow=11)
for pts in ([(232, 640), (298, 656)], [(226, 718), (294, 728)],
            [(608, 640), (544, 656)], [(614, 718), (548, 728)]):
    line(pts, ORANGE_D, w=18)
# cream chest and belly
blob([(420, 552), (504, 602), (526, 744), (472, 874), (420, 892),
      (368, 874), (316, 744), (338, 602)], BELLY, outline=None)

# hind feet splayed at the base
for cx in (240, 604):
    ell(cx, 900, 70, 36, ORANGE_L, ow=10)
    for k in (-1, 0, 1):
        line([(cx + k * 30, 880), (cx + k * 34, 902)], INK, w=7)

# front legs planted straight and prim, paws together
for cx in (362, 478):
    blob([(cx - 34, 686), (cx + 34, 686), (cx + 38, 862), (cx + 30, 902),
          (cx - 30, 902), (cx - 38, 862)], ORANGE, ow=10)
    ell(cx, 906, 52, 32, ORANGE_L, ow=9)
    for k in (-1, 1):
        line([(cx + k * 19, 890), (cx + k * 19, 912)], INK, w=7)
# the right paw is caked in soil along its underside. It means nothing.
blob([(438, 922), (478, 912), (518, 922), (510, 936), (478, 940),
      (446, 936)], SOIL, outline=None)
for k in (-1, 1):
    line([(478 + k * 19, 890), (478 + k * 19, 916)], INK, w=7)
for cx, cy, r in ((448, 902, 8), (506, 900, 7)):
    ellipse(cx, cy, r, r * 0.8, SOIL)

# ears tall and innocent
blob([(278, 302), (234, 108), (258, 78), (392, 176), (376, 288)],
     ORANGE, ow=11)
blob([(562, 302), (606, 108), (582, 78), (448, 176), (464, 288)],
     ORANGE, ow=11)
blob([(284, 266), (262, 142), (354, 198), (346, 270)], PINK, outline=None)
blob([(556, 266), (578, 142), (486, 198), (494, 270)], PINK, outline=None)

# huge head, chin high
blob([(420, 146), (556, 182), (628, 312), (602, 462), (506, 548),
      (420, 562), (334, 548), (238, 462), (212, 312), (284, 182)],
     ORANGE, ow=11)
for x, tilt in ((340, -14), (420, 0), (500, 14)):
    line([(x + tilt, 178), (x, 240)], ORANGE_D, w=19)
# cream muzzle
blob([(420, 398), (504, 416), (526, 488), (466, 548), (420, 556),
      (374, 548), (314, 488), (336, 416)], BELLY, outline=None)
# soil freckles on the cheek nearest the crime
for cx, cy, r in ((548, 452, 11), (566, 482, 8), (528, 486, 7)):
    ellipse(cx, cy, r, r * 0.85, SOIL)

# smug half-lidded eyes, pupils glancing away from the mess
for cx in (322, 518):
    ell(cx, 352, 60, 46, WHITE, ow=9)
    ellipse(cx - 16, 366, 27, 24, IRIS)
    ellipse(cx - 20, 368, 12, 16, INK)
    ellipse(cx - 27, 358, 7, 7, WHITE)
    lid = [(cx + 62 * math.cos(a), 352 + 50 * math.sin(a))
           for a in [math.pi + i * math.pi / 24 for i in range(25)]]
    polygon(lid + [(cx + 62, 354), (cx, 366), (cx - 62, 354)], ORANGE)
    line([(cx - 60, 352), (cx, 366), (cx + 60, 352)], INK, w=11)
    # brows lifted high and level: serene, not angry
    line([(cx - 54, 284), (cx + 2, 272), (cx + 56, 282)], INK, w=9)

# nose and the asymmetric smirk of the entirely innocent
blob([(392, 446), (448, 446), (436, 478), (420, 488), (404, 478)],
     PINK, ow=8)
line([(420, 486), (420, 504)], INK, w=8)
line([(420, 504), (384, 520), (350, 512)], INK, w=10)
line([(420, 504), (464, 522), (506, 506), (522, 480)], INK, w=10)
ellipse(524, 478, 8, 8, INK)
blob([(472, 518), (494, 514), (484, 542)], WHITE, ow=6)   # tiny fang

# whiskers long and proud
for sgn, dy in ((-1, -26), (-1, 2), (-1, 30), (1, -26), (1, 2), (1, 30)):
    line([(420 + sgn * 98, 468 + dy), (420 + sgn * 192, 452 + dy * 1.5),
          (420 + sgn * 250, 448 + dy * 1.9)], INK, w=7)

ellipse(272, 444, 34, 19, BLUSH)

# one leaf on the head, worn like a hat. Never seen it before.
leaf(592, 118, 164, 50, -0.42)
line([(520, 148), (494, 174), (480, 200)], STEM, w=8)

sparkle(122, 196, 32)
sparkle(118, 478, 22)

# foreground sprig: the rest of the plant sprawls out of the pot mouth,
# across the soil, and comes to rest pointing at the cat
line([(744, 824), (698, 866), (652, 890), (618, 880)], STEM, w=11)
leaf(684, 868, 132, 40, 0.5)
leaf(610, 896, 112, 36, 0.9, LEAF_L)

# ------------------------------------------------------------ PNG encoding
def downsample():
    """Box-average the supersampled buffer down to W x H RGB rows."""
    rows = []
    for y in range(H):
        row = bytearray(W * 3)
        for x in range(W):
            i00 = ((2 * y) * SW + 2 * x) * 3
            i01 = i00 + 3
            i10 = i00 + SW * 3
            i11 = i10 + 3
            o = x * 3
            for k in range(3):
                row[o + k] = (buf[i00 + k] + buf[i01 + k]
                              + buf[i10 + k] + buf[i11 + k] + 2) // 4
        rows.append(bytes(row))
    return rows


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path):
    raw = b"".join(b"\x00" + row for row in downsample())
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if out.endswith(".png"):
        path = out
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    else:
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, "entry.png")
    size = write_png(path)
    print("saved", path, W, "x", H, size, "bytes")


if __name__ == "__main__":
    main()
