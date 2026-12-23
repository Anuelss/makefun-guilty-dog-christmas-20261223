"""Caught Red-Pawed: a guilty dog beside a ruined Christmas dinner.

Pure Python 3.13 standard library only. The scene is drawn with a small
supersampled rasterizer and written as a 1024 by 1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS
H = SIZE * SS

INK = (58, 32, 24)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def set_px(self, x, y, color):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            self.px[i:i + 3] = bytes(color)

    def fill_rect(self, x0, y0, x1, y1, color):
        x0, y0, x1, y1 = [int(v * SS) for v in (x0, y0, x1, y1)]
        row = bytes(color) * max(0, x1 - x0)
        for y in range(max(0, y0), min(H, y1)):
            i = (y * W + max(0, x0)) * 3
            self.px[i:i + len(row)] = row

    def v_gradient(self, y0, y1, top, bottom):
        for y in range(int(y0), int(y1)):
            t = (y - y0) / max(1.0, y1 - y0)
            self.fill_rect(0, y, SIZE, y + 1, mix(top, bottom, t))

    def hline(self, y, x0, x1, color):
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0 or y < 0 or y >= H:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def ellipse_span(self, cx, cy, rx, ry, rot, y):
        # X interval of the ellipse on one scan row, or None.
        dy = y - cy
        cr, sr = math.cos(rot), math.sin(rot)
        a = (cr / rx) ** 2 + (sr / ry) ** 2
        b = 2 * dy * cr * sr * (1 / rx ** 2 - 1 / ry ** 2)
        c = dy * dy * ((sr / rx) ** 2 + (cr / ry) ** 2) - 1
        disc = b * b - 4 * a * c
        if disc < 0:
            return None
        root = math.sqrt(disc)
        return (cx + (-b - root) / (2 * a), cx + (-b + root) / (2 * a))

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, outline=0):
        if outline:
            self.ellipse(cx, cy, rx + outline, ry + outline, INK, rot)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        reach = int(max(rx, ry)) + 2
        for y in range(max(0, int(cy - reach)), min(H, int(cy + reach + 1))):
            span = self.ellipse_span(cx, cy, rx, ry, rot, y)
            if span:
                self.hline(y, span[0], span[1], color)

    def ring(self, cx, cy, rx, ry, width, color, rot=0.0,
             start=0.0, end=math.tau):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        half = width * SS / 2
        reach = int(max(rx, ry) + half) + 2
        full = (end - start) >= math.tau - 0.01
        for y in range(max(0, int(cy - reach)), min(H, int(cy + reach + 1))):
            outer = self.ellipse_span(cx, cy, rx + half, ry + half, rot, y)
            if not outer:
                continue
            inner = self.ellipse_span(cx, cy, max(1, rx - half),
                                      max(1, ry - half), rot, y)
            if inner:
                segments = [(outer[0], inner[0]), (inner[1], outer[1])]
            else:
                segments = [outer]
            for x0, x1 in segments:
                if full:
                    self.hline(y, x0, x1, color)
                    continue
                step = 6
                x = x0
                while x <= x1:
                    chunk_end = min(x1, x + step)
                    mid = (x + chunk_end) / 2
                    ang = math.atan2((y - cy) / ry, (mid - cx) / rx)
                    if ang < 0:
                        ang += math.tau
                    inside = (start <= ang <= end if end >= start
                              else (ang >= start or ang <= end))
                    if inside:
                        self.hline(y, x, chunk_end, color)
                    x = chunk_end + 1

    def poly(self, points, color, outline=0):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.hline(y, nodes[i], nodes[i + 1], color)
        if outline:
            for i in range(len(points)):
                a = points[i]
                b = points[(i + 1) % len(points)]
                self.capsule(a[0], a[1], b[0], b[1], outline, INK)

    def capsule(self, x1, y1, x2, y2, width, color, outline=0):
        if outline:
            self.capsule(x1, y1, x2, y2, width + outline * 2, INK)
        x1, y1, x2, y2, width = [v * SS for v in (x1, y1, x2, y2, width)]
        r = width / 2
        vx, vy = x2 - x1, y2 - y1
        length = math.hypot(vx, vy) or 1.0
        for y in range(max(0, int(min(y1, y2) - r - 1)),
                       min(H, int(max(y1, y2) + r + 2))):
            intervals = []
            for ex, ey in ((x1, y1), (x2, y2)):
                dy = y - ey
                if abs(dy) <= r:
                    half = math.sqrt(r * r - dy * dy)
                    intervals.append((ex - half, ex + half))
            # The strip between the endpoints, clipped to the segment.
            lo, hi = -1e18, 1e18
            ok = True
            # Distance to the line: |(x-x1)*vy - (y-y1)*vx| <= r*length
            base = -(y - y1) * vx
            bound = r * length
            if abs(vy) > 1e-9:
                a = x1 + (-bound - base) / vy
                b = x1 + (bound - base) / vy
                lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
            elif abs(base) > bound:
                ok = False
            # Projection along the segment: 0 <= dot <= length^2
            dot_base = (y - y1) * vy
            if abs(vx) > 1e-9:
                a = x1 + (0 - dot_base) / vx
                b = x1 + (length * length - dot_base) / vx
                lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
            elif not (0 <= dot_base <= length * length):
                ok = False
            if ok and hi >= lo:
                intervals.append((lo, hi))
            intervals.sort()
            merged = []
            for a, b in intervals:
                if merged and a <= merged[-1][1] + 1:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], b))
                else:
                    merged.append((a, b))
            for a, b in merged:
                self.hline(y, a, b, color)

    def star(self, cx, cy, r_out, r_in, color, rot=-math.pi / 2):
        pts = []
        for i in range(10):
            r = r_out if i % 2 == 0 else r_in
            a = rot + i * math.pi / 5
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, color, outline=3)

    def splat(self, cx, cy, r, color, seed=1):
        self.ellipse(cx, cy, r, r * 0.62, color)
        for i in range(7):
            a = seed * 1.7 + i * 0.9
            d = r * (0.75 + 0.18 * math.sin(seed * 3 + i * 2.1))
            self.ellipse(cx + d * math.cos(a), cy + d * 0.55 * math.sin(a),
                         r * 0.34, r * 0.24, color, rot=a)

    def paw_print(self, cx, cy, scale, color, rot=0.0):
        cr, sr = math.cos(rot), math.sin(rot)

        def place(dx, dy, rx, ry):
            self.ellipse(cx + dx * cr - dy * sr, cy + dx * sr + dy * cr,
                         rx, ry, color, rot=rot)

        place(0, 8 * scale, 17 * scale, 13 * scale)
        for dx, dy in ((-20, -8), (-7, -15), (7, -15), (20, -8)):
            place(dx * scale, dy * scale, 6.5 * scale, 9 * scale)


def draw_room(c):
    c.v_gradient(0, 690, (88, 34, 48), (128, 52, 58))
    c.fill_rect(0, 690, SIZE, SIZE, (112, 70, 42))
    for i in range(9):
        y = 706 + i * 38
        c.capsule(0, y, SIZE, y + 10, 4, (84, 50, 30))
    for x in range(-200, 1200, 170):
        c.capsule(x, 690, x - 90, SIZE, 4, (90, 55, 33))
    # Warm pool of light behind the star of the show.
    for r in range(430, 60, -26):
        c.ellipse(500, 470, r, r * 0.86, mix((128, 52, 58), (196, 116, 78),
                                            1 - r / 430))
    # Rug.
    c.ellipse(510, 918, 440, 104, (146, 32, 42), outline=5)
    c.ellipse(510, 918, 392, 84, (172, 44, 50))
    c.ring(510, 918, 330, 64, 7, (232, 190, 110))
    # Garland with lights across the top.
    for i in range(25):
        x = 16 + i * 42
        y = 34 + 26 * math.sin(i * 0.62)
        c.ellipse(x, y, 24, 15, (30, 96, 58), rot=0.4 * math.sin(i))
    bulb_colors = [(255, 205, 70), (255, 90, 90), (110, 220, 255),
                   (150, 255, 150), (255, 150, 220)]
    for i in range(21):
        x = 36 + i * 48
        y = 52 + 26 * math.sin(i * 0.72 + 0.4)
        c.ellipse(x, y, 17, 17, mix(bulb_colors[i % 5], (255, 255, 255), 0.55))
        c.ellipse(x, y, 9, 12, bulb_colors[i % 5], outline=2)


def draw_tree(c):
    c.fill_rect(150, 700, 196, 772, (96, 58, 34))
    tiers = [(172, 92, 70, 210), (172, 218, 118, 360),
             (172, 352, 158, 520), (172, 492, 196, 700)]
    for cx, top, half, bottom in tiers:
        c.poly([(cx, top), (cx + half, bottom), (cx - half, bottom)],
               (28, 104, 60), outline=5)
        c.poly([(cx, top + 16), (cx + half * 0.62, bottom - 26),
                (cx - half * 0.2, bottom - 26)], (40, 132, 74))
    c.star(172, 78, 42, 18, (255, 205, 70))
    ornaments = [(150, 250, (230, 50, 60)), (205, 320, (255, 205, 70)),
                 (112, 405, (90, 180, 255)), (225, 455, (230, 50, 60)),
                 (140, 540, (255, 150, 220)), (255, 590, (255, 205, 70)),
                 (88, 625, (230, 50, 60)), (180, 650, (90, 180, 255))]
    for x, y, col in ornaments:
        c.ellipse(x, y, 19, 19, mix(col, (255, 255, 255), 0.45))
        c.ellipse(x, y, 13, 13, col, outline=3)
        c.ellipse(x - 4, y - 5, 4, 4, (255, 255, 255))
    # Presents, one already chewed open.
    c.fill_rect(28, 748, 132, 830, (34, 128, 128))
    c.fill_rect(72, 748, 90, 830, (196, 40, 54))
    c.fill_rect(28, 780, 132, 794, (196, 40, 54))
    for a, b in (((28, 748), (132, 748)), ((132, 748), (132, 830)),
                 ((132, 830), (28, 830)), ((28, 830), (28, 748))):
        c.capsule(a[0], a[1], b[0], b[1], 6, INK)
    c.fill_rect(206, 772, 316, 848, (176, 40, 54))
    c.fill_rect(252, 772, 270, 848, (250, 240, 220))
    c.poly([(206, 772), (268, 738), (316, 772)], (214, 70, 82), outline=4)
    c.ellipse(150, 856, 46, 16, (250, 240, 220), outline=3)


def draw_table(c):
    # A dinner table shoved askew, cloth dragged halfway off.
    c.capsule(700, 520, 688, 760, 20, (92, 56, 34), outline=4)
    c.capsule(966, 500, 982, 748, 20, (92, 56, 34), outline=4)
    c.poly([(646, 438), (1010, 392), (1024, 528), (896, 578),
            (788, 510), (678, 584), (624, 500)], (246, 238, 222), outline=6)
    c.poly([(646, 438), (1010, 392), (1020, 462), (736, 500), (636, 482)],
           (255, 250, 238))
    for x, y in ((740, 524), (852, 486), (952, 464)):
        c.capsule(x, y, x - 26, y + 58, 7, (214, 200, 178))
    # Red runner sliding toward the dog.
    c.poly([(736, 428), (992, 398), (1002, 444), (758, 476)],
           (176, 40, 54), outline=4)
    # The ruined turkey, tipped on its platter, one leg missing.
    c.ellipse(862, 432, 132, 34, (198, 206, 214), outline=5)
    c.ellipse(854, 392, 108, 68, (176, 102, 48), rot=-0.16, outline=6)
    c.ellipse(822, 368, 64, 35, (206, 134, 66), rot=-0.25)
    c.ellipse(910, 410, 47, 31, (142, 76, 36), rot=0.4)
    c.capsule(938, 376, 984, 344, 30, (166, 92, 42), outline=5)
    c.ellipse(992, 338, 17, 14, (250, 244, 228), outline=4)
    c.ellipse(978, 326, 12, 11, (250, 244, 228), outline=4)
    # Bites taken out of the turkey: pale scoops on the near edge.
    for x, y, r in ((764, 414, 25), (792, 434, 21), (746, 390, 19)):
        c.ellipse(x, y, r, r * 0.8, (238, 205, 170))
    # Gravy boat overturned, spilling down the cloth.
    c.ellipse(700, 466, 44, 26, (240, 244, 248), rot=0.7, outline=5)
    c.splat(676, 510, 30, (122, 72, 34), seed=4)
    c.ellipse(668, 552, 11, 30, (122, 72, 34))
    # Fallen candle, tipped glass, scattered peas and cranberry sauce.
    c.capsule(806, 478, 878, 462, 17, (250, 244, 228), outline=4)
    c.ellipse(888, 460, 15, 15, (255, 170, 60))
    c.ellipse(888, 460, 7, 10, (255, 226, 130))
    c.poly([(956, 446), (992, 464), (972, 506), (940, 486)],
           (170, 220, 235), outline=4)
    c.splat(962, 520, 34, (168, 26, 48), seed=3)
    for x, y in ((720, 500), (760, 516), (916, 516), (976, 552), (690, 536)):
        c.ellipse(x, y, 10, 10, (86, 168, 72), outline=3)
    # A plate sliding off the edge, about to join the floor.
    c.ellipse(640, 486, 54, 21, (240, 244, 248), rot=0.5, outline=5)
    c.ellipse(640, 486, 31, 12, (206, 216, 226), rot=0.5)


def draw_mess(c):
    gravy = (122, 72, 34)
    cranberry = (176, 30, 52)
    # Gravy and cranberry paw prints: the trail of evidence.
    prints = [(700, 700, 1.0, 0.5, gravy), (640, 756, 1.05, 0.9, cranberry),
              (742, 790, 0.95, 0.2, gravy), (596, 824, 1.1, 1.2, gravy),
              (330, 872, 1.0, -0.7, cranberry), (238, 812, 0.9, -1.1, gravy),
              (876, 724, 0.9, 0.7, cranberry)]
    for x, y, s, rot, col in prints:
        c.paw_print(x, y, s, col, rot=rot)
    c.splat(806, 884, 58, gravy, seed=5)
    c.splat(272, 922, 44, cranberry, seed=8)
    # Broken plate shards and runaway vegetables.
    for pts in ([(150, 900), (222, 884), (206, 924), (158, 930)],
                [(880, 936), (946, 920), (934, 958), (884, 960)],
                [(96, 842), (150, 856), (118, 884)]):
        c.poly(pts, (240, 244, 248), outline=4)
    for x, y in ((430, 946), (486, 962), (560, 940), (640, 956), (176, 962)):
        c.ellipse(x, y, 11, 11, (86, 168, 72), outline=3)
    c.poly([(356, 930), (430, 912), (438, 928), (368, 950)],
           (240, 128, 44), outline=4)
    c.capsule(360, 936, 330, 918, 9, (66, 150, 70))
    c.capsule(364, 942, 338, 946, 9, (66, 150, 70))
    # A chair knocked flat on the right, legs in the air.
    c.capsule(852, 700, 966, 664, 20, (110, 66, 38), outline=4)
    c.capsule(866, 736, 980, 706, 20, (110, 66, 38), outline=4)
    c.capsule(858, 682, 872, 740, 20, (128, 78, 44), outline=4)
    c.capsule(962, 648, 978, 712, 20, (128, 78, 44), outline=4)
    c.poly([(884, 676), (946, 660), (958, 706), (894, 724)],
           (150, 96, 54), outline=4)
    # The Christmas pudding, face down on the rug, holly and all.
    c.ellipse(196, 952, 62, 34, (92, 52, 34), outline=5)
    c.ellipse(196, 932, 48, 24, (250, 244, 232), outline=4)
    c.ellipse(182, 920, 13, 9, (52, 140, 74), rot=-0.6, outline=3)
    c.ellipse(212, 920, 13, 9, (52, 140, 74), rot=0.6, outline=3)
    c.ellipse(197, 916, 9, 9, (214, 40, 56), outline=3)


def draw_dog(c):
    fur = (214, 152, 84)
    fur_dark = (172, 110, 58)
    cream = (250, 228, 196)
    ear = (116, 68, 40)

    # Tail thumping behind, mid wag.
    c.capsule(300, 812, 168, 742, 52, fur, outline=6)
    c.ellipse(162, 740, 34, 25, fur_dark, rot=-0.6, outline=5)
    for r in (58, 84):
        c.ring(150, 720, r, r * 0.72, 7, (255, 230, 190),
               start=2.6, end=4.2)

    # Body, sitting squarely in front of the evidence.
    c.ellipse(468, 792, 196, 168, fur, outline=7)
    c.ellipse(468, 828, 124, 118, cream)
    # Hind paws splayed out.
    c.ellipse(316, 930, 76, 40, fur, rot=0.25, outline=6)
    c.ellipse(628, 930, 76, 40, fur, rot=-0.25, outline=6)
    for x in (286, 322, 358, 592, 628, 664):
        c.capsule(x, 912, x, 940, 6, INK)

    # Left foreleg raised in a shrug: who, me?
    c.capsule(330, 724, 188, 600, 64, fur, outline=6)
    c.ellipse(172, 578, 54, 48, cream, rot=-0.5, outline=6)
    for dx, dy in ((-32, -36), (-6, -47), (22, -40)):
        c.ellipse(172 + dx, 578 + dy, 16, 21, cream, outline=4)
    c.ellipse(172, 592, 25, 18, (226, 130, 140), outline=3)

    # Right foreleg stretched out, paw still planted on the drumstick.
    c.capsule(586, 738, 742, 842, 66, fur, outline=6)

    # Ears first, flopped flat in surrender.
    c.ellipse(272, 468, 74, 158, ear, rot=0.28, outline=7)
    c.ellipse(668, 462, 74, 158, ear, rot=-0.28, outline=7)
    c.ellipse(284, 492, 38, 104, (140, 88, 52), rot=0.28)
    c.ellipse(656, 486, 38, 104, (140, 88, 52), rot=-0.28)

    # The huge guilty head.
    c.ellipse(470, 452, 212, 196, fur, outline=8)
    c.ellipse(470, 372, 150, 92, (228, 172, 104))
    # A patch over one eye for extra character.
    c.ellipse(586, 398, 84, 96, fur_dark, rot=-0.2)
    # Cheek fluff.
    for x, y in ((292, 540), (648, 540), (316, 596), (624, 596)):
        c.ellipse(x, y, 52, 42, fur)

    # Santa hat, knocked sideways in the struggle.
    c.poly([(336, 278), (466, 138), (552, 262), (636, 178),
            (606, 306), (470, 246)], (196, 40, 54), outline=6)
    c.ellipse(644, 170, 40, 40, (255, 250, 240), outline=5)
    c.capsule(330, 282, 612, 294, 46, (255, 250, 240), outline=6)

    # Muzzle.
    c.ellipse(470, 556, 128, 88, cream, outline=6)
    c.ellipse(470, 512, 54, 38, (52, 34, 34), outline=5)
    c.ellipse(452, 500, 17, 11, (255, 255, 255))
    c.capsule(470, 546, 470, 574, 8, INK)

    # The mouth: a tight, wobbly, totally innocent line.
    pts = []
    for i in range(25):
        t = i / 24
        x = 398 + t * 150
        y = 592 + 9 * math.sin(t * math.pi * 4) + 14 * abs(t - 0.5)
        pts.append((x, y))
    for a, b in zip(pts, pts[1:]):
        c.capsule(a[0], a[1], b[0], b[1], 9, INK)
    # One snaggle tooth and gravy all over the chin.
    c.poly([(512, 600), (536, 602), (524, 634)], (255, 255, 255), outline=4)
    c.splat(424, 618, 22, (122, 72, 34), seed=2)
    c.ellipse(448, 652, 11, 22, (122, 72, 34), outline=3)
    c.ellipse(512, 648, 10, 19, (176, 30, 52), outline=3)
    c.ellipse(392, 560, 20, 13, (122, 72, 34), rot=0.5)

    # Enormous side-eye, pupils slid hard toward the turkey.
    for cx in (382, 562):
        c.ellipse(cx, 428, 62, 70, (255, 255, 255), outline=7)
    for cx in (382, 562):
        c.ellipse(cx + 34, 442, 25, 30, (40, 26, 24))
        c.ellipse(cx + 42, 430, 9, 11, (255, 255, 255))
        c.ellipse(cx + 24, 456, 5, 6, (255, 255, 255))
    # Heavy lids pressing down, brows doing the pleading.
    c.ring(382, 428, 62, 70, 16, fur_dark, start=3.5, end=5.9)
    c.ring(562, 428, 62, 70, 16, fur_dark, start=3.5, end=5.9)
    c.capsule(318, 352, 430, 322, 18, INK)
    c.capsule(512, 318, 626, 354, 18, INK)
    # Sweat drops of pure innocence.
    for x, y, s in ((238, 356, 1.0), (706, 340, 0.85), (736, 430, 0.7)):
        c.poly([(x, y - 34 * s), (x + 20 * s, y + 14 * s),
                (x - 20 * s, y + 14 * s)], (140, 214, 245), outline=4)
        c.ellipse(x, y + 16 * s, 20 * s, 16 * s, (140, 214, 245), outline=4)

    # Collar and bell.
    c.ring(470, 640, 150, 74, 30, (196, 40, 54), start=0.25, end=2.9)
    c.ellipse(470, 716, 27, 27, (255, 205, 70), outline=5)
    c.capsule(448, 724, 492, 724, 7, INK)
    c.ellipse(470, 736, 6, 6, INK)

    # The stolen drumstick under the right paw, bone and all.
    c.ellipse(806, 884, 86, 58, (176, 102, 48), rot=-0.35, outline=6)
    c.ellipse(778, 862, 44, 26, (206, 134, 66), rot=-0.4)
    for x, y, r in ((742, 902, 20), (764, 922, 16)):
        c.ellipse(x, y, r, r * 0.8, (122, 72, 34))
    c.capsule(872, 848, 934, 812, 24, (250, 244, 228), outline=5)
    c.ellipse(946, 806, 20, 17, (250, 244, 228), outline=4)
    c.ellipse(930, 788, 16, 14, (250, 244, 228), outline=4)
    # Paw planted right on top, cranberry red.
    c.ellipse(756, 856, 58, 46, cream, rot=-0.3, outline=6)
    for dx, dy in ((-38, -22), (-12, -34), (16, -32), (40, -16)):
        c.ellipse(756 + dx, 856 + dy, 16, 20, cream, outline=4)
    c.splat(756, 862, 30, (176, 30, 52), seed=6)
    c.ellipse(756, 862, 22, 15, (150, 24, 44))


def finish(c):
    # Soft vignette so the dog pops like a caught-in-the-act snapshot.
    tables = {}
    for y in range(SIZE):
        dy = (y - 480) / 640
        for x in range(0, SIZE, 16):
            dx = (x + 8 - 500) / 640
            d = dx * dx + dy * dy
            if d <= 0.72:
                continue
            f = max(0.62, 1 - (d - 0.72) * 0.55)
            key = round(f, 3)
            if key not in tables:
                tables[key] = bytes(int(v * key) for v in range(256))
            table = tables[key]
            for sy in range(SS):
                i = ((y * SS + sy) * W + x * SS) * 3
                span = 16 * SS * 3
                c.px[i:i + span] = bytes(c.px[i:i + span]).translate(table)


HALF = bytes(v // 2 for v in range(256))


def downscale(c):
    # Average each 2 by 2 block. Halving first keeps every byte sum
    # below 256, so whole rows can be added as big integers in C.
    stride = W * 3
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        rows = []
        for sy in range(SS):
            i = (y * SS + sy) * stride
            halved = bytes(c.px[i:i + stride]).translate(HALF)
            shifted = b"\x00\x00\x00" + halved[:-3]
            summed = (int.from_bytes(halved, "big")
                      + int.from_bytes(shifted, "big"))
            wide = summed.to_bytes(stride, "big")
            row = bytearray(SIZE * 3)
            row[0::3] = wide[0::6]
            row[1::3] = wide[1::6]
            row[2::3] = wide[2::6]
            rows.append(bytes(row).translate(HALF))
        total = (int.from_bytes(rows[0], "big")
                 + int.from_bytes(rows[1], "big"))
        out[y * SIZE * 3:(y + 1) * SIZE * 3] = total.to_bytes(SIZE * 3, "big")
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    canvas = Canvas()
    draw_room(canvas)
    draw_tree(canvas)
    draw_table(canvas)
    draw_mess(canvas)
    draw_dog(canvas)
    finish(canvas)
    rgb = downscale(canvas)
    if os.path.isdir("/output"):
        path = "/output/entry.png"
    else:
        path = os.path.join(os.getcwd(), "entry.png")
    size = write_png(path, rgb)
    # Read the file back and hold it to the gate: a whole PNG,
    # at most 1024 by 1024 pixels and at most 1 MiB.
    with open(path, "rb") as fh:
        head = fh.read(33)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "missing PNG signature"
    width, height = struct.unpack(">II", head[16:24])
    assert (width, height) == (SIZE, SIZE), f"bad size {width}x{height}"
    assert size <= 1024 * 1024, f"file too large: {size} bytes"
    print(f"wrote {path} {SIZE}x{SIZE} {size} bytes, gate check passed")


if __name__ == "__main__":
    main()
