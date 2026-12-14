# Loaf Achieved: A Flour-Dusted Robot's First Sourdough
# Standard-library only. Draws one deterministic 1024x1024 PNG at 2x and
# downsamples it for smooth edges. No clock, randomness, network, or models.
import math
import os
import struct
import zlib

S = 2
W = 1024
H = 1024
CW = W * S
CH = H * S
buf = bytearray(CW * CH * 3)
_LUT = {}


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def span(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= CH:
        return
    x0 = max(0, int(math.floor(x0)))
    x1 = min(CW - 1, int(math.ceil(x1)))
    if x1 < x0:
        return
    base = (y * CW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 0.999:
        buf[base:base + n * 3] = bytes(color) * n
        return
    # Alpha blend through per-channel lookup tables: bytes.translate and
    # strided slices run in C, so big soft shapes stay fast.
    key = (color, round(alpha, 4))
    tables = _LUT.get(key)
    if tables is None:
        ia = 1.0 - alpha
        tables = tuple(bytes(clamp(v * ia + c * alpha) for v in range(256))
                       for c in color)
        _LUT[key] = tables
    seg = buf[base:base + n * 3]
    seg[0::3] = seg[0::3].translate(tables[0])
    seg[1::3] = seg[1::3].translate(tables[1])
    seg[2::3] = seg[2::3].translate(tables[2])
    buf[base:base + n * 3] = seg


def gradient(top, bottom):
    for y in range(CH):
        c = mix(top, bottom, y / (CH - 1))
        base = y * CW * 3
        buf[base:base + CW * 3] = bytes(c) * CW


def polygon(points, color, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(CH - 1, int(math.ceil(max(ys))))
    edges = []
    for i in range(len(pts)):
        x1, yy1 = pts[i]
        x2, yy2 = pts[(i + 1) % len(pts)]
        if yy1 != yy2:
            edges.append((x1, yy1, x2, yy2))
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for x1, yy1, x2, yy2 in edges:
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], color, alpha)


def smooth(points, closed=True, steps=10):
    # Catmull-Rom through the control points, for organic blobs.
    pts = list(points)
    if closed:
        ext = [pts[-1]] + pts + [pts[0], pts[1]]
    else:
        ext = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for j in range(steps):
            t = j / steps
            t2 = t * t
            t3 = t2 * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                       (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                       (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    if closed:
        out.append(out[0])
    else:
        out.append(pts[-1])
    return out


def blob(points, color, alpha=1.0):
    polygon(smooth(points), color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(72):
        a = 2 * math.pi * i / 72
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    polygon(pts, color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def rrect(x, y, w, h, r, color, alpha=1.0):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polygon(pts, color, alpha)


def line(p1, p2, width, color, alpha=1.0):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d * width / 2, dx / d * width / 2
    polygon([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
             (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], color, alpha)
    circle(p1[0], p1[1], width / 2, color, alpha)
    circle(p2[0], p2[1], width / 2, color, alpha)


def polyline(points, width, color, alpha=1.0):
    for a, b in zip(points, points[1:]):
        line(a, b, width, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
    pts = []
    for i in range(41):
        a = math.radians(a0 + (a1 - a0) * i / 40)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(pts, width, color, alpha)


def soft_ellipse(cx, cy, rx, ry, color, alpha=0.25, layers=7):
    for i in range(layers, 0, -1):
        t = i / layers
        ellipse(cx, cy, rx * (0.55 + 0.45 * t), ry * (0.55 + 0.45 * t),
                color, alpha / layers * 1.7)


def sparkle(cx, cy, r, color, alpha=0.9):
    polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], color, alpha)


CREAM = (255, 243, 214)
WARM = (250, 205, 145)
PEACH = (244, 164, 104)
WOOD = (154, 92, 52)
WOOD_D = (110, 62, 34)
MINT = (126, 199, 178)
MINT_D = (62, 139, 124)
TEAL = (24, 62, 66)
AMBER = (255, 190, 64)
RED = (190, 58, 48)
PINK = (244, 138, 128)
WHITE = (255, 252, 244)
FLOUR = (255, 250, 238)
CRUST = (196, 116, 44)
CRUST_L = (232, 164, 82)
CRUST_D = (145, 76, 30)


def background():
    gradient((255, 226, 170), (238, 151, 92))
    # Big arched window glow behind the hero.
    soft_ellipse(512, 430, 430, 430, (255, 240, 190), 0.35, 9)
    blob([(150, 850), (150, 330), (250, 120), (512, 45), (774, 120),
          (874, 330), (874, 850)], (255, 232, 181), 0.72)
    blob([(190, 850), (190, 350), (285, 165), (512, 95), (739, 165),
          (834, 350), (834, 850)], (255, 241, 205), 0.8)
    # Window mullions, kept pale so the robot stays the subject.
    for x in (512,):
        line((x, 105), (x, 850), 12, (238, 183, 116), 0.45)
    line((205, 430), (819, 430), 12, (238, 183, 116), 0.35)
    # Bunting across the top corners.
    cols = [RED, AMBER, MINT_D, PINK, (240, 120, 70)]
    for side in (-1, 1):
        pts = []
        for i in range(21):
            t = i / 20
            x = 512 + side * (90 + 400 * t)
            y = 38 + 95 * math.sin(t * math.pi * 0.72)
            pts.append((x, y))
        polyline(pts, 5, (146, 84, 48), 0.75)
        for i in range(5):
            t = 0.12 + i * 0.19
            x = 512 + side * (90 + 400 * t)
            y = 38 + 95 * math.sin(t * math.pi * 0.72)
            polygon([(x - 24, y), (x + 24, y + 7), (x + side * 2, y + 52)],
                    cols[i % len(cols)], 0.92)
    # Side shelves with quiet jars.
    for sx in (58, 842):
        rrect(sx, 470, 124, 16, 7, WOOD, 0.9)
        rrect(sx, 612, 124, 16, 7, WOOD, 0.9)
        for j, (jx, jh, jc) in enumerate(((8, 72, (214, 96, 70)),
                                          (48, 92, (240, 196, 110)),
                                          (88, 62, (126, 178, 150)))):
            rrect(sx + jx, 470 - jh, 30, jh, 9, jc, 0.88)
            rrect(sx + jx + 4, 470 - jh - 12, 22, 14, 5, WOOD_D, 0.9)
        for jx, jh, jc in ((14, 58, (150, 190, 205)), (58, 78, (232, 150, 120)),
                           (94, 50, (250, 220, 150))):
            rrect(sx + jx, 612 - jh, 28, jh, 8, jc, 0.88)
    # Hanging lamps.
    for lx in (128, 896):
        line((lx, 0), (lx, 150), 6, WOOD_D, 0.8)
        soft_ellipse(lx, 205, 92, 70, (255, 214, 120), 0.4, 7)
        polygon([(lx - 58, 218), (lx + 58, 218), (lx + 28, 150),
                 (lx - 28, 150)], (176, 72, 52), 0.96)
        ellipse(lx, 224, 34, 16, (255, 224, 150))
    # Counter.
    polygon([(0, 838), (1024, 838), (1024, 1024), (0, 1024)], WOOD)
    polygon([(0, 838), (1024, 838), (1024, 878), (0, 878)], (190, 122, 70))
    for y in (910, 952, 994):
        line((0, y), (1024, y), 5, WOOD_D, 0.35)
    for x, y, ln in ((90, 928, 210), (700, 930, 250), (180, 976, 300),
                     (620, 982, 330)):
        line((x, y), (x + ln, y), 4, (205, 145, 88), 0.4)
    soft_ellipse(512, 900, 360, 58, (70, 35, 18), 0.32, 8)


def loaf_and_board():
    # Steam curls and proud sparkles.
    for x, ph in ((350, 0.0), (512, 1.4), (672, 2.6)):
        pts = [(x + 20 * math.sin(ph + i * 0.5), 122 - i * 9)
               for i in range(9)]
        polyline(pts, 15, WHITE, 0.3)
    for x, y, r in ((205, 205, 30), (825, 180, 36), (760, 330, 22),
                    (255, 345, 20)):
        sparkle(x, y, r, (255, 220, 120), 0.95)
    # Tilted board: high on the left, sagging toward the right.
    soft_ellipse(525, 382, 345, 42, (120, 62, 30), 0.28, 7)
    polygon([(168, 330), (862, 392), (850, 430), (182, 368)], WOOD_D)
    polygon([(168, 318), (862, 380), (862, 394), (168, 332)], (196, 132, 76))
    line((205, 330), (825, 388), 5, (222, 166, 104), 0.65)
    circle(842, 402, 13, (84, 46, 26))
    # The loaf itself: a tall proud dome on the left, a heavy lobe
    # drooping off the right end like it is about to slide away.
    blob([(238, 330), (252, 238), (340, 162), (482, 128), (612, 150),
          (724, 205), (806, 282), (812, 356), (758, 408), (688, 386),
          (612, 360), (470, 348), (340, 352), (262, 356)], CRUST_D)
    blob([(244, 322), (262, 232), (350, 158), (484, 126), (610, 148),
          (718, 202), (798, 278), (806, 362), (758, 424), (688, 398),
          (608, 356), (468, 338), (342, 342), (268, 346)], CRUST)
    # Golden top light and the pale sagging belly.
    blob([(300, 250), (370, 178), (500, 150), (620, 178), (700, 232),
          (620, 258), (470, 246), (360, 282)], CRUST_L, 0.82)
    blob([(640, 300), (740, 282), (798, 330), (764, 390), (696, 368),
          (648, 344)], (238, 178, 96), 0.75)
    ellipse(430, 196, 150, 42, (255, 205, 128), 0.55, -0.12)
    # Sourdough scoring: three pale slashes, the last one sliding downhill.
    for pts in ([(338, 238), (410, 205), (486, 196)],
                [(452, 282), (536, 250), (618, 246)],
                [(590, 322), (672, 300), (744, 312)]):
        polyline(smooth(pts, closed=False, steps=8), 25, (122, 64, 28), 0.55)
        polyline(smooth([(x, y - 6) for x, y in pts], closed=False, steps=8),
                 19, (255, 226, 168), 0.96)
    # Flour dusting on the crust.
    for cx, cy, rx, ry, a in ((360, 180, 86, 30, 0.5), (560, 168, 110, 34, 0.42),
                              (700, 250, 70, 26, 0.38), (300, 300, 64, 24, 0.34),
                              (520, 300, 92, 28, 0.3)):
        soft_ellipse(cx, cy, rx, ry, FLOUR, a, 5)
    # Crumbs escaping over the drooping edge.
    for cx, cy, r in ((824, 420, 13), (798, 462, 9), (848, 486, 7),
                      (210, 392, 9), (186, 438, 6), (760, 438, 6)):
        circle(cx, cy, r, CRUST_L)
        circle(cx - r * 0.3, cy - r * 0.3, r * 0.42, (255, 224, 160))


def robot():
    # Arms first, reaching up to hoist the board from underneath.
    for side in (-1, 1):
        shoulder = (512 + side * 168, 648)
        elbow = (512 + side * 292, 540)
        hand = (512 + side * 318, 392 if side < 0 else 424)
        line(shoulder, elbow, 62, MINT_D)
        line(elbow, hand, 54, MINT_D)
        line(shoulder, elbow, 44, MINT)
        line(elbow, hand, 38, MINT)
        circle(elbow[0], elbow[1], 34, (238, 170, 84))
        circle(elbow[0], elbow[1], 20, (255, 205, 120))
        # Three-finger mitt gripping the board edge.
        ellipse(hand[0], hand[1], 46, 34, (250, 240, 222), 1.0, side * 0.18)
        for f in (-1, 0, 1):
            fx = hand[0] + f * 27
            line((fx, hand[1] + 8), (fx + side * 4, hand[1] - 34), 19,
                 (250, 240, 222))
        soft_ellipse(hand[0], hand[1] - 12, 42, 24, FLOUR, 0.65, 4)
    # Feet peeking below the apron.
    for side in (-1, 1):
        ellipse(512 + side * 112, 892, 78, 30, (70, 96, 104))
        ellipse(512 + side * 112, 884, 72, 24, (96, 128, 136))
    # Round little body.
    blob([(360, 880), (338, 720), (372, 604), (512, 566), (652, 604),
          (686, 720), (664, 880)], MINT_D)
    blob([(374, 872), (354, 722), (386, 616), (512, 582), (638, 616),
          (670, 722), (650, 872)], MINT)
    ellipse(452, 680, 96, 130, (178, 232, 210), 0.5, 0.25)
    # Apron with red trim, a pocket, and a wooden spoon.
    blob([(424, 640), (600, 640), (636, 872), (388, 872)], (255, 246, 226))
    blob([(424, 640), (600, 640), (612, 716), (412, 716)], (255, 238, 210))
    line((424, 644), (388, 868), 13, RED)
    line((600, 644), (636, 868), 13, RED)
    line((392, 866), (632, 866), 13, RED)
    line((446, 640), (430, 586), 17, RED)
    line((578, 640), (594, 586), 17, RED)
    # Gingham checks on the apron skirt.
    for x in range(420, 620, 40):
        line((x, 724), (x - 8, 862), 8, PINK, 0.34)
    for y in (756, 796, 836):
        line((402, y), (622, y), 8, PINK, 0.34)
    rrect(462, 772, 100, 76, 16, (255, 232, 198))
    line((462, 786), (562, 786), 9, RED, 0.8)
    line((548, 786), (584, 706), 17, (190, 128, 70))
    ellipse(590, 692, 25, 34, (214, 156, 92), 1.0, 0.35)
    ellipse(586, 688, 15, 23, (238, 190, 124), 1.0, 0.35)
    # Flour handprints and dust all over the apron.
    for cx, cy, rx, ry, a in ((452, 706, 58, 34, 0.8), (574, 742, 66, 38, 0.7),
                              (492, 824, 84, 34, 0.62), (420, 800, 40, 56, 0.5)):
        soft_ellipse(cx, cy, rx, ry, FLOUR, a, 5)
    for cx, cy in ((448, 700), (472, 716), (428, 722), (578, 736), (602, 752)):
        circle(cx, cy, 11, FLOUR, 0.85)
    # Neck and head.
    rrect(474, 548, 76, 58, 18, (96, 128, 136))
    for side in (-1, 1):
        ellipse(512 + side * 196, 486, 34, 58, (238, 170, 84))
        ellipse(512 + side * 196, 486, 19, 38, (255, 205, 120))
    blob([(330, 560), (318, 442), (372, 356), (512, 332), (652, 356),
          (706, 442), (694, 560), (600, 596), (424, 596)], MINT_D)
    blob([(344, 552), (334, 446), (384, 368), (512, 346), (640, 368),
          (690, 446), (680, 552), (596, 584), (428, 584)], MINT)
    ellipse(430, 420, 110, 78, (190, 238, 218), 0.55, -0.3)
    # Antenna with a flour puff on top.
    line((512, 348), (512, 292), 13, (96, 128, 136))
    for cx, cy, r in ((512, 278, 30), (484, 292, 22), (540, 292, 22),
                      (512, 300, 24)):
        circle(cx, cy, r, FLOUR)
    circle(512, 272, 11, (255, 255, 250))
    # Face screen.
    blob([(386, 548), (374, 452), (416, 388), (512, 374), (608, 388),
          (650, 452), (638, 548), (570, 570), (454, 570)], TEAL)
    blob([(398, 540), (388, 456), (424, 400), (512, 388), (600, 400),
          (636, 456), (626, 540), (566, 558), (458, 558)], (34, 84, 88))
    ellipse(452, 430, 82, 42, (120, 190, 180), 0.28, -0.35)
    # One eye squinting with pride, the other wide and glowing.
    arc(452, 478, 42, 30, 195, 345, 17, AMBER)
    soft_ellipse(574, 468, 52, 52, AMBER, 0.5, 6)
    ellipse(574, 468, 34, 40, AMBER)
    ellipse(574, 468, 19, 25, (255, 226, 150))
    circle(562, 452, 10, WHITE)
    arc(574, 414, 40, 18, 205, 330, 11, AMBER)
    arc(452, 424, 38, 16, 215, 330, 11, AMBER)
    # Rosy cheeks and a small, very proud open smile.
    soft_ellipse(424, 522, 34, 20, PINK, 0.75, 5)
    soft_ellipse(606, 522, 34, 20, PINK, 0.75, 5)
    blob([(484, 512), (540, 512), (532, 548), (512, 558), (492, 548)],
         (122, 44, 40))
    ellipse(512, 546, 17, 9, (240, 128, 118))
    arc(512, 506, 34, 26, 18, 162, 10, (255, 226, 170))
    # Flour dusted across the face and head: the fight it lost.
    for cx, cy, rx, ry, a in ((402, 416, 44, 22, 0.55), (632, 452, 34, 48, 0.5),
                              (470, 562, 66, 18, 0.55), (372, 516, 24, 44, 0.55),
                              (560, 366, 88, 24, 0.7), (404, 368, 52, 22, 0.6)):
        soft_ellipse(cx, cy, rx, ry, FLOUR, a, 5)
    for cx, cy, r in ((430, 398, 13), (606, 500, 10), (392, 470, 9),
                      (646, 392, 12), (512, 580, 10)):
        circle(cx, cy, r, FLOUR, 0.9)


def props():
    # Mitts gripping the front edge of the board, flour and all.
    for hx, hy, side in ((194, 356, -1), (830, 420, 1)):
        ellipse(hx, hy, 48, 36, (250, 240, 222), 1.0, side * 0.16)
        for f in (-1, 0, 1):
            fx = hx + f * 28
            line((fx, hy + 10), (fx + side * 5, hy - 36), 20,
                 (250, 240, 222))
            circle(fx + side * 5, hy - 38, 10, FLOUR, 0.9)
        soft_ellipse(hx, hy - 8, 42, 24, FLOUR, 0.6, 4)
    # Tipped flour sack, left, still spilling its evidence.
    soft_ellipse(150, 884, 130, 30, (70, 35, 18), 0.3, 6)
    blob([(72, 884), (84, 742), (140, 700), (218, 716), (244, 800),
          (228, 884)], (238, 214, 172))
    blob([(84, 884), (94, 754), (146, 718), (210, 730), (232, 802),
          (218, 884)], (250, 230, 192))
    polygon([(96, 748), (226, 736), (232, 776), (100, 788)], RED, 0.9)
    ellipse(162, 822, 42, 34, (255, 244, 218))
    arc(162, 838, 27, 24, 180, 360, 8, CRUST)
    line((138, 838), (186, 838), 8, CRUST)
    soft_ellipse(268, 888, 96, 24, FLOUR, 0.9, 6)
    soft_ellipse(214, 872, 70, 30, FLOUR, 0.75, 5)
    for cx, cy, r in ((300, 862, 9), (332, 884, 7), (120, 706, 10),
                      (176, 692, 8)):
        circle(cx, cy, r, FLOUR, 0.9)
    # Mixing bowl with dough, right, and a rolling pin.
    soft_ellipse(866, 890, 126, 28, (70, 35, 18), 0.3, 6)
    blob([(772, 812), (960, 812), (936, 884), (796, 884)], (84, 150, 160))
    blob([(786, 820), (946, 820), (928, 876), (804, 876)], (110, 180, 188))
    ellipse(866, 812, 96, 25, (62, 120, 130))
    ellipse(866, 806, 82, 30, (250, 226, 178))
    ellipse(838, 794, 42, 20, (255, 240, 204))
    soft_ellipse(866, 800, 70, 20, FLOUR, 0.55, 4)
    line((716, 908), (884, 946), 34, (222, 172, 112))
    line((700, 904), (730, 912), 18, WOOD_D)
    line((874, 943), (906, 950), 18, WOOD_D)
    # Scattered flour footprints of a very busy little baker.
    for cx, cy, a in ((330, 928, 0.5), (386, 950, 0.4), (660, 934, 0.45),
                      (716, 956, 0.35)):
        soft_ellipse(cx, cy, 30, 13, FLOUR, a, 4)


FONT = {
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    " ": (".....",) * 7,
}


def caption():
    # Red ribbon banner naming the triumph.
    polygon([(176, 946), (242, 962), (242, 1006), (176, 1022), (208, 984)],
            (150, 40, 36))
    polygon([(848, 946), (782, 962), (782, 1006), (848, 1022), (816, 984)],
            (150, 40, 36))
    rrect(230, 940, 564, 72, 18, RED)
    rrect(230, 940, 564, 30, 15, (214, 84, 66), 0.85)
    text = "LOAF ACHIEVED!"
    cell = 6
    tw = len(text) * 6 * cell - cell
    x0 = 512 - tw / 2
    y0 = 976 - 7 * cell / 2
    for ci, ch in enumerate(text):
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, px in enumerate(row):
                if px == "#":
                    rrect(x0 + (ci * 6 + gx) * cell, y0 + gy * cell,
                          cell, cell, 2, (255, 240, 205))


def downsample():
    out = bytearray(W * H * 3)
    row = CW * 3
    for y in range(H):
        src = y * 2 * row
        dst = y * W * 3
        for x in range(W):
            i = src + x * 6
            j = dst + x * 3
            out[j] = (buf[i] + buf[i + 3] + buf[i + row] +
                      buf[i + row + 3] + 2) >> 2
            out[j + 1] = (buf[i + 1] + buf[i + 4] + buf[i + row + 1] +
                          buf[i + row + 4] + 2) >> 2
            out[j + 2] = (buf[i + 2] + buf[i + 5] + buf[i + row + 2] +
                          buf[i + row + 5] + 2) >> 2
    return bytes(out)


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(pixels[y * stride:(y + 1) * stride])

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    background()
    robot()
    loaf_and_board()
    props()
    caption()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    size = write_png(os.path.join(out_dir, "entry.png"), downsample())
    print(f"wrote entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
