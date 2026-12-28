#!/usr/bin/env python3
"""The Penguin on the Night Shift at the Tiny Lighthouse.

Pure-stdlib procedural illustration: a sleepy penguin in a nightcap and
scarf keeps a too-small lighthouse lamp turning by flipper-crank, cocoa in
the other flipper, while two drowsy little boats follow the beam home.
Rendered at 2x and box-downsampled to 1024x1024, written as PNG.
"""
import math, os, random, struct, zlib

S = 2                      # supersample factor
W = H = 1024 * S


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(H)]

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        row = self.rows[y]
        if alpha >= 0.999:
            row[x0 * 3:(x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
        else:
            ia = 1.0 - alpha
            r, g, b = col
            for x in range(x0, x1 + 1):
                i = x * 3
                row[i] = int(row[i] * ia + r * alpha)
                row[i + 1] = int(row[i + 1] * ia + g * alpha)
                row[i + 2] = int(row[i + 2] * ia + b * alpha)

    def vgrad(self, y0, y1, top, bottom):
        y0, y1 = int(y0 * S), int(y1 * S)
        for y in range(max(0, y0), min(H, y1)):
            t = (y - y0) / max(1, y1 - y0)
            self.span(y, 0, W - 1, mix(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                d = (y - cy) / ry
                if abs(d) > 1:
                    continue
                dx = rx * math.sqrt(1 - d * d)
                self.span(y, cx - dx, cx + dx, col, alpha)
            return
        c, s = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
        ey = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        # solve rotated-ellipse quadratic per scanline
        A = (c / rx) ** 2 + (s / ry) ** 2
        for y in range(int(cy - ey), int(cy + ey) + 1):
            dy = y - cy
            B = 2 * dy * c * s * (1 / rx ** 2 - 1 / ry ** 2)
            C = dy * dy * ((s / rx) ** 2 + (c / ry) ** 2) - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            self.span(y, cx + (-B - sq) / (2 * A), cx + (-B + sq) / (2 * A), col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, rx, ry, thick, col, alpha=1.0):
        for y in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            yy = y / S
            d = (yy - cy) / ry
            if abs(d) > 1:
                continue
            dx = rx * math.sqrt(1 - d * d)
            di = (yy - cy) / max(1.0, ry - thick)
            if abs(di) < 1:
                dxi = (rx - thick) * math.sqrt(1 - di * di)
                self.span(y, (cx - dx) * S, (cx - dxi) * S, col, alpha)
                self.span(y, (cx + dxi) * S, (cx + dx) * S, col, alpha)
            else:
                self.span(y, (cx - dx) * S, (cx + dx) * S, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col, alpha)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        for y in range(int(y0 * S), int(y1 * S) + 1):
            self.span(y, x0 * S, x1 * S, col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, col, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, col, alpha)

    def capsule(self, p1, p2, r, col, alpha=1.0):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln * r, dx / ln * r
        self.poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                   (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], col, alpha)
        self.circle(p1[0], p1[1], r, col, alpha)
        self.circle(p2[0], p2[1], r, col, alpha)

    def arc(self, cx, cy, r, a0, a1, thick, col, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * r / 3))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pt = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.capsule(prev, pt, thick / 2, col, alpha)
            prev = pt

    def glow(self, cx, cy, r, col, peak=0.5):
        for i in range(14, 0, -1):
            self.circle(cx, cy, r * i / 14, col, peak / 14)

    def save(self, path):
        raw = bytearray()
        for y in range(1024):
            raw.append(0)
            r0, r1 = self.rows[2 * y], self.rows[2 * y + 1]
            for x in range(1024):
                i = 6 * x
                raw += bytes(((r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) >> 2,
                              (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4]) >> 2,
                              (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5]) >> 2))
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


# palette
INK = (24, 30, 52); NAVY = (16, 24, 58); SKY2 = (38, 62, 110)
SEA = (18, 58, 92); SEA2 = (12, 40, 72)
CREAM = (255, 243, 214); WARM = (255, 196, 86); GLOW = (255, 214, 120)
RED = (214, 62, 58); RED_D = (168, 42, 44); WHITE = (250, 248, 240)
ROCK = (74, 82, 104); ROCK_D = (52, 60, 82); SNOW = (232, 240, 250)
ORANGE = (245, 146, 44); PINK = (248, 150, 140)


def star(cv, x, y, r, col, alpha=0.9):
    cv.poly([(x, y - r), (x + r * .22, y - r * .22), (x + r, y), (x + r * .22, y + r * .22),
             (x, y + r), (x - r * .22, y + r * .22), (x - r, y), (x - r * .22, y - r * .22)], col, alpha)


def boat(cv, x, y, scale, hull, sail, flip=1):
    # sleepy little boat: droopy sail, closed eye on the hull, tiny lantern
    cv.ellipse(x, y + 46 * scale, 86 * scale, 12 * scale, (8, 30, 56), 0.55)
    cv.capsule((x, y - 108 * scale), (x, y + 6 * scale), 5 * scale, (90, 58, 40))
    # drooping sail (sags like a sleepy eyelid)
    cv.poly([(x + 6 * flip * scale, y - 104 * scale),
             (x + 74 * flip * scale, y - 30 * scale),
             (x + 58 * flip * scale, y - 2 * scale),
             (x + 8 * flip * scale, y - 8 * scale)], sail)
    cv.poly([(x + 6 * flip * scale, y - 104 * scale),
             (x + 74 * flip * scale, y - 30 * scale),
             (x + 40 * flip * scale, y - 44 * scale)], mix(sail, (0, 0, 0), 0.13))
    cv.poly([(x - 6 * flip * scale, y - 88 * scale),
             (x - 46 * flip * scale, y - 16 * scale),
             (x - 6 * flip * scale, y - 10 * scale)], mix(sail, WARM, 0.25))
    # hull
    cv.poly([(x - 82 * scale, y), (x + 82 * scale, y), (x + 58 * scale, y + 40 * scale),
             (x - 52 * scale, y + 40 * scale)], hull)
    cv.rect(x - 82 * scale, y - 4 * scale, x + 82 * scale, y + 7 * scale, mix(hull, WHITE, 0.35))
    # closed sleepy eye + tiny smile on hull
    cv.arc(x + 26 * flip * scale, y + 16 * scale, 13 * scale, 0.15 * math.pi, 0.85 * math.pi, 4.5 * scale, INK)
    cv.arc(x - 30 * flip * scale, y + 14 * scale, 9 * scale, 0.2 * math.pi, 0.8 * math.pi, 4 * scale, INK)
    # lantern at the bow
    lx = x - 74 * flip * scale
    cv.glow(lx, y - 26 * scale, 30 * scale, GLOW, 0.55)
    cv.circle(lx, y - 26 * scale, 8 * scale, WARM)
    cv.circle(lx, y - 26 * scale, 4 * scale, CREAM)


def main():
    cv = Canvas()
    rng = random.Random(2812)

    # ---- sky, stars, moon ----
    cv.vgrad(0, 700, NAVY, mix(SKY2, (70, 110, 140), 0.45))
    for _ in range(150):
        x, y = rng.uniform(0, 1024), rng.uniform(0, 620)
        r = rng.uniform(1.2, 3.2)
        cv.circle(x, y, r, CREAM, rng.uniform(0.35, 0.95))
    for x, y, r in [(120, 110, 13), (330, 70, 10), (905, 300, 11), (660, 120, 9), (70, 330, 9)]:
        star(cv, x, y, r, (255, 236, 180))
    cv.glow(872, 128, 120, (200, 214, 255), 0.35)
    cv.circle(872, 128, 58, (244, 238, 214))
    cv.circle(840, 106, 50, (21, 32, 70))                    # crescent bite
    cv.circle(892, 150, 7, (226, 216, 188), 0.8)
    # soft clouds
    for cx, cy, s in [(180, 210, 1.0), (740, 250, 0.8), (480, 110, 0.7)]:
        for dx, dy, rx, ry in [(-70, 8, 78, 26), (0, -12, 92, 34), (76, 10, 72, 24)]:
            cv.ellipse(cx + dx * s, cy + dy * s, rx * s, ry * s, (52, 74, 122), 0.55)

    # ---- sea ----
    cv.vgrad(690, 1024, SEA, SEA2)
    for _ in range(90):
        x, y = rng.uniform(0, 1024), rng.uniform(706, 1006)
        w = rng.uniform(14, 52) * (0.5 + (y - 690) / 500)
        cv.capsule((x - w / 2, y), (x + w / 2, y), rng.uniform(2, 4),
                   mix(SEA, (150, 200, 230), rng.uniform(0.25, 0.6)), 0.5)

    # ---- rocky snowy island ----
    cv.ellipse(400, 884, 330, 66, (8, 30, 56), 0.5)
    cv.poly([(120, 880), (210, 768), (330, 724), (520, 730), (640, 790), (690, 880),
             (600, 918), (240, 918)], ROCK)
    cv.poly([(210, 768), (330, 724), (420, 728), (360, 820), (250, 860)], ROCK_D, 0.7)
    cv.poly([(520, 730), (640, 790), (690, 880), (560, 880), (520, 800)], mix(ROCK, WHITE, 0.12), 0.8)
    # rock mound the tiny lighthouse actually stands on
    cv.poly([(165, 885), (235, 655), (352, 548), (478, 655), (565, 885)], ROCK)
    cv.poly([(235, 655), (352, 548), (410, 600), (330, 760), (245, 850)], ROCK_D, 0.65)
    cv.ellipse(352, 558, 88, 18, SNOW)
    cv.ellipse(500, 762, 205, 38, SNOW)
    cv.ellipse(300, 756, 150, 30, mix(SNOW, (180, 200, 230), 0.35))
    for x, y in [(240, 800), (590, 830), (470, 856), (300, 862)]:
        cv.ellipse(x, y, 34, 12, SNOW, 0.85)

    # ---- light beams (behind lamp glass, over sea) ----
    lamp = (352, 300)
    cv.poly([lamp, (1024, 470), (1024, 760)], GLOW, 0.20)
    cv.poly([lamp, (1024, 540), (1024, 700)], GLOW, 0.22)
    cv.poly([lamp, (0, 420), (0, 610)], GLOW, 0.13)
    # sparkle path where beam meets water
    for _ in range(46):
        x = rng.uniform(640, 1010); y = rng.uniform(720, 950)
        cv.capsule((x - rng.uniform(8, 26), y), (x + rng.uniform(8, 26), y), 3, GLOW, rng.uniform(0.25, 0.6))

    # ---- tiny lighthouse (penguin dwarfs it: the gag) ----
    lx = 352
    # tapered tower with red/white bands, drawn as stacked trapezoids
    bands = [(WHITE, 470, 540), (RED, 408, 472), (WHITE, 348, 410)]
    for col, y0, y1 in bands:
        w0 = 52 - (540 - y0) * 0.055
        w1 = 52 - (540 - y1) * 0.055
        cv.poly([(lx - w0, y1), (lx + w0, y1), (lx + w1, y0), (lx - w1, y0)], col)
        cv.poly([(lx + w0 * 0.45, y1), (lx + w0, y1), (lx + w1, y0), (lx + w1 * 0.45, y0)],
                mix(col, INK, 0.16))
    cv.rrect(lx - 62, 528, lx + 62, 556, 10, ROCK_D)          # plinth
    # door + warm window
    cv.rrect(lx - 17, 478, lx + 17, 540, 16, (96, 58, 40))
    cv.circle(lx + 9, 512, 4, WARM)
    cv.glow(lx, 438, 44, GLOW, 0.5)
    cv.rrect(lx - 14, 420, lx + 14, 456, 7, WARM)
    cv.rect(lx - 2, 420, lx + 2, 456, (96, 58, 40))
    # gallery + lamp room
    cv.rrect(lx - 56, 330, lx + 56, 348, 8, INK)
    for i in range(-4, 5):
        cv.rect(lx + i * 12 - 2, 312, lx + i * 12 + 2, 334, INK)
    cv.glow(lamp[0], lamp[1], 150, GLOW, 0.85)
    cv.rrect(lx - 38, 262, lx + 38, 332, 10, (255, 226, 150))
    cv.rrect(lx - 38, 262, lx + 38, 332, 10, WARM, 0.35)
    cv.circle(lx, 297, 21, (255, 250, 225))
    cv.circle(lx, 297, 12, WHITE)
    for dx in (-38, -13, 13, 38):
        cv.rect(lx + dx - 3, 262, lx + dx + 3, 332, INK)
    cv.rect(lx - 41, 258, lx + 41, 268, INK)
    cv.poly([(lx - 52, 262), (lx + 52, 262), (lx, 208)], RED)
    cv.poly([(lx, 208), (lx + 52, 262), (lx + 8, 262)], RED_D)
    cv.circle(lx, 204, 8, WARM)
    # crank handle on the lamp room side, penguin turns it
    cv.circle(lx + 52, 300, 17, INK)
    cv.circle(lx + 52, 300, 11, (120, 130, 155))
    cv.capsule((lx + 52, 300), (lx + 76, 276), 6, INK)
    cv.circle(lx + 78, 274, 10, RED)

    # ---- penguin: big, sleepy, on tiptoe duty ----
    px, py = 545, 560
    cv.ellipse(px + 6, 792, 128, 26, (90, 110, 150), 0.55)   # shadow on snow
    # feet (tiptoe: one heel up)
    cv.ellipse(px - 52, 778, 46, 16, ORANGE)
    cv.ellipse(px + 62, 766, 44, 15, ORANGE, rot=-0.35)
    for dx in (-78, -52, -26):
        cv.capsule((px + dx, 772), (px + dx - 4, 786), 3, mix(ORANGE, INK, 0.25))
    # body
    cv.ellipse(px, py + 60, 118, 168, INK)
    cv.ellipse(px - 34, py + 20, 78, 140, mix(INK, (90, 110, 160), 0.35), 0.8, rot=0.18)
    cv.ellipse(px + 4, py + 96, 80, 122, WHITE)              # belly
    cv.ellipse(px + 4, py + 130, 62, 88, mix(WHITE, WARM, 0.18))
    # far flipper holding cocoa down by his side
    cv.ellipse(px + 122, py + 96, 30, 84, INK, rot=0.5)
    # head
    cv.circle(px - 6, py - 128, 88, INK)
    cv.ellipse(px - 40, py - 160, 52, 58, mix(INK, (90, 110, 160), 0.4), 0.8, rot=0.3)
    cv.ellipse(px + 2, py - 104, 62, 56, WHITE)              # face mask
    # nightcap: droopy striped cone + brim + pompom
    cv.poly([(px - 84, py - 178), (px + 66, py - 196), (px + 128, py - 128),
             (px + 96, py - 104), (px + 30, py - 150)], RED)
    cv.poly([(px - 30, py - 188), (px + 18, py - 194), (px + 74, py - 140), (px + 34, py - 132)], WHITE, 0.9)
    cv.poly([(px + 52, py - 176), (px + 84, py - 162), (px + 116, py - 122), (px + 88, py - 112)], WHITE, 0.9)
    for i in range(7):  # fluffy white nightcap brim
        cv.circle(px - 72 + i * 22, py - 178 + abs(i - 3) * 3, 17, WHITE)
    cv.ellipse(px - 8, py - 186, 76, 15, mix(WHITE, (190, 205, 235), 0.35))
    cv.circle(px + 104, py - 108, 24, WHITE)
    cv.circle(px + 96, py - 118, 9, mix(WHITE, (170, 190, 220), 0.5))
    # sleepy face: heavy lids, looking toward the lamp, small yawn beak
    for ex in (px - 30, px + 34):
        cv.circle(ex, py - 122, 13, INK)
        cv.circle(ex - 4, py - 127, 4.5, WHITE)
        cv.ellipse(ex, py - 136, 16, 10, INK)                # droopy lid
        cv.arc(ex, py - 130, 15, 0.1 * math.pi, 0.9 * math.pi, 4, INK)
    cv.ellipse(px - 52, py - 88, 16, 10, PINK, 0.75)
    cv.ellipse(px + 56, py - 88, 16, 10, PINK, 0.75)
    cv.poly([(px - 16, py - 100), (px + 22, py - 100), (px + 4, py - 78)], ORANGE)   # beak
    cv.ellipse(px + 4, py - 82, 10, 8, (120, 50, 50))        # yawn
    cv.ellipse(px + 4, py - 77, 6, 4, PINK)
    # scarf with trailing tail in the wind
    cv.rrect(px - 72, py - 62, px + 68, py - 26, 17, RED)
    cv.rect(px - 40, py - 62, px - 18, py - 26, WHITE, 0.85)
    cv.rect(px + 14, py - 62, px + 36, py - 26, WHITE, 0.85)
    cv.poly([(px + 52, py - 34), (px + 150, py - 64), (px + 168, py - 34),
             (px + 66, py - 2)], RED)
    cv.poly([(px + 104, py - 50), (px + 128, py - 56), (px + 138, py - 32), (px + 112, py - 24)], WHITE, 0.85)
    for i in range(4):
        cv.capsule((px + 160, py - 40 + i * 9), (px + 182, py - 44 + i * 9), 3.5, RED)
    # near flipper stretched UP to the crank (he is the motor), bent at elbow
    cv.capsule((px - 100, py + 44), (426, 472), 20, INK)
    cv.capsule((426, 472), (lx + 82, 284), 17, INK)
    cv.ellipse(lx + 80, 278, 27, 15, INK, rot=-0.6)
    # cocoa mug in far flipper, steam curls
    mx, my = px + 148, py + 158
    cv.rrect(mx - 30, my - 26, mx + 30, my + 30, 9, (64, 140, 160))
    cv.rrect(mx - 30, my - 26, mx + 30, my - 12, 7, (96, 76, 52))
    cv.arc(mx + 42, my + 2, 17, -0.45 * math.pi, 0.45 * math.pi, 9, (64, 140, 160))
    cv.circle(mx, my + 8, 8, CREAM)                          # marshmallow dot
    for dx in (-14, 12):
        pts = [(mx + dx + 7 * math.sin(t / 9.0), my - 40 - t) for t in range(0, 58, 8)]
        for a, b in zip(pts, pts[1:]):
            cv.capsule(a, b, 3.5, WHITE, 0.55)

    # ---- props on the snow: alarm clock, thermos, footprints ----
    ax, ay = 238, 742
    cv.circle(ax, ay, 34, RED); cv.circle(ax, ay, 27, WHITE)
    cv.capsule((ax, ay), (ax + 3, ay - 18), 4.5, INK)
    cv.capsule((ax, ay), (ax + 15, ay + 7), 4.5, INK)
    cv.circle(ax, ay, 4, RED)
    cv.circle(ax - 26, ay - 32, 11, WARM); cv.circle(ax + 26, ay - 32, 11, WARM)
    cv.capsule((ax - 18, ay + 30), (ax - 26, ay + 46), 5, INK)
    cv.capsule((ax + 18, ay + 30), (ax + 26, ay + 46), 5, INK)
    cv.rrect(132, 706, 168, 772, 12, (64, 140, 160))
    cv.rrect(136, 690, 164, 712, 7, RED)
    cv.rect(132, 730, 168, 742, CREAM, 0.8)
    for i in range(5):
        cv.ellipse(700 + i * 34, 800 + (i % 2) * 22, 13, 7, mix(SNOW, (150, 175, 215), 0.55), rot=0.5)

    # ---- sleepy boats following the beam ----
    boat(cv, 828, 800, 1.0, (176, 74, 60), CREAM, flip=1)
    boat(cv, 700, 916, 0.72, (52, 110, 140), (255, 224, 170), flip=-1)
    # gentle wake curls
    for x, y, r in [(742, 852, 26), (916, 856, 20), (640, 952, 18)]:
        cv.arc(x, y, r, 0.05 * math.pi, 0.75 * math.pi, 5, (150, 200, 230), 0.55)

    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    try:
        n = cv.save(out)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entry.png")
        n = cv.save(out)
    print(f"wrote {out} 1024x1024 {n} bytes")


if __name__ == "__main__":
    main()
