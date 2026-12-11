"""Generate a hand-sketched line drawing of the Puerto Vallarta skyline as SVG.

Every outline is drawn twice with a little smooth wobble and a small overshoot,
so it reads as pen on paper rather than vector art. Landmarks: Los Arcos rocks,
sunset over the bay, a sailboat, the Los Muertos pier and its sail spire, the
blue chairs on the beach, the hillside town, the crown tower of Our Lady of
Guadalupe, the Malecon arches, El Caballito (the boy on the seahorse), palms,
pelicans, the Sierra Madre behind.
"""
import math
import random
import sys

W, H = 1600, 520
rng = random.Random(7)
fills = []    # occluding shapes (drawn first, background colour)
strokes = []  # (d, weight)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def bez(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def seg(a, b, n=None):
    d = math.dist(a, b)
    n = n or max(2, int(d / 14))
    return [lerp(a, b, i / n) for i in range(n + 1)]


def arc(cx, cy, r, a0, a1, n=20, ry=None):
    ry = ry or r
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def jitter(pts, amp, overshoot):
    if len(pts) < 2:
        return pts
    # overshoot the ends a touch, like a quick pen stroke
    (x0, y0), (x1, y1) = pts[0], pts[1]
    d = math.dist(pts[0], pts[1]) or 1
    start = (x0 - (x1 - x0) / d * overshoot, y0 - (y1 - y0) / d * overshoot)
    (xa, ya), (xb, yb) = pts[-2], pts[-1]
    d = math.dist(pts[-2], pts[-1]) or 1
    end = (xb + (xb - xa) / d * overshoot, yb + (yb - ya) / d * overshoot)
    pts = [start] + pts[1:-1] + [end] if len(pts) > 2 else [start, end]
    ph1, ph2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    f1, f2 = rng.uniform(0.08, 0.16), rng.uniform(0.25, 0.4)
    out = []
    for i, (x, y) in enumerate(pts):
        j = i - 1 if i else 1
        k = i + 1 if i < len(pts) - 1 else i - 1
        tx, ty = pts[k][0] - pts[j][0], pts[k][1] - pts[j][1]
        tl = math.hypot(tx, ty) or 1
        nx, ny = -ty / tl, tx / tl
        off = amp * (math.sin(i * f1 * 6 + ph1) * 0.7 + math.sin(i * f2 * 6 + ph2) * 0.3)
        out.append((x + nx * off, y + ny * off))
    return out


def to_d(pts):
    if len(pts) == 2:
        return f"M{pts[0][0]:.1f} {pts[0][1]:.1f}L{pts[1][0]:.1f} {pts[1][1]:.1f}"
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(1, len(pts) - 1):
        mx, my = (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2
        d += f"Q{pts[i][0]:.1f} {pts[i][1]:.1f} {mx:.1f} {my:.1f}"
    d += f"L{pts[-1][0]:.1f} {pts[-1][1]:.1f}"
    return d


def ink(pts, weight=1.0, passes=1, amp=0.9, overshoot=2.5):
    passes = 1  # one clean line per stroke: the doubled pass read as a doodle
    amp, overshoot = amp * 0.55, overshoot * 0.5
    for p in range(passes):
        strokes.append((to_d(jitter(pts, amp * (1 + 0.4 * p), overshoot * (1 + 0.5 * p))), weight * (1 - 0.35 * p)))


def poly(points, weight=1.0, passes=1, closed=False, amp=0.8):
    pts = list(points) + ([points[0]] if closed else [])
    for a, b in zip(pts, pts[1:]):
        ink(seg(a, b), weight, passes, amp)


def occlude(points):
    fills.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + "Z")


# ---------------- sky -----------------
SUN = (352, 360)
ink(arc(*SUN, 40, 180, 360, 30), 1.2)
for a in range(195, 350, 18):
    r0, r1 = 58, 58 + (14 if a % 36 else 22)
    ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
    ink(seg((SUN[0] + r0 * ca, SUN[1] + r0 * sa), (SUN[0] + r1 * ca, SUN[1] + r1 * sa), 2), 0.7, 1)
for i, (w, y) in enumerate([(70, 372), (52, 384), (36, 396), (20, 408)]):
    ink(seg((SUN[0] - w / 2 + rng.uniform(-4, 4), y), (SUN[0] + w / 2, y)), 0.6, 1)

for bx, by, s in [(470, 150, 1.0), (505, 136, 0.9), (540, 158, 0.85), (575, 128, 0.75), (1380, 110, 0.8), (1410, 124, 0.7)]:
    ink(bez((bx, by), (bx + 6 * s, by - 7 * s), (bx + 12 * s, by - 7 * s), (bx + 16 * s, by), 8), 0.8, 1)
    ink(bez((bx + 16 * s, by), (bx + 20 * s, by - 7 * s), (bx + 26 * s, by - 7 * s), (bx + 32 * s, by), 8), 0.8, 1)

# ---------------- mountains (Sierra Madre) -----------------
ridge1 = [(520, 300), (600, 250), (660, 228), (720, 236), (800, 190), (880, 168), (960, 150),
          (1040, 120), (1120, 132), (1200, 96), (1280, 112), (1360, 140), (1440, 128), (1520, 118), (1600, 138)]
ridge2 = [(600, 318), (700, 290), (780, 276), (860, 262), (960, 246), (1040, 250), (1140, 224),
          (1240, 236), (1340, 250), (1440, 232), (1540, 242), (1600, 250)]
for ridge, wgt in [(ridge1, 1.0), (ridge2, 0.8)]:
    pts = []
    for a, b in zip(ridge, ridge[1:]):
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - rng.uniform(4, 10))
        pts += bez(a, mid, mid, b, 8)[:-1]
    pts.append(ridge[-1])
    ink(pts, wgt, 2, 1.2, 0)
# jungle hatching under ridge 1
for x in range(560, 1600, 26):
    y = min(y for (rx, y) in ridge1 if abs(rx - x) < 80) + rng.uniform(14, 40)
    ink(seg((x, y), (x + 7, y + 9), 2), 0.5, 1, 0.4)

# ---------------- water, Los Arcos rocks -----------------
ink(seg((0, 360), (640, 360)), 1.0)
occlude([(46, 362), (54, 340), (76, 334), (90, 362)])
ink(bez((46, 362), (50, 344), (64, 334), (78, 338), 12) + bez((78, 338), (84, 342), (88, 352), (90, 362), 6)[1:], 1)
occlude([(98, 362), (104, 318), (128, 294), (160, 300), (184, 326), (192, 362)])
ink(bez((98, 362), (100, 330), (120, 296), (150, 298), 14) + bez((150, 298), (176, 302), (188, 332), (192, 362), 14)[1:], 1.1)
ink(bez((130, 362), (132, 340), (150, 338), (154, 362), 10), 0.9)
occlude([(204, 362), (214, 330), (246, 320), (270, 338), (278, 362)])
ink(bez((204, 362), (210, 334), (232, 318), (252, 324), 12) + bez((252, 324), (268, 330), (276, 346), (278, 362), 8)[1:], 1)
for x in range(112, 186, 9):
    ink(seg((x, 312 + abs(x - 150) * 0.45), (x - 4, 330 + abs(x - 150) * 0.3), 2), 0.45, 1, 0.3)

# ---------------- sailboat -----------------
ink(bez((440, 398), (470, 408), (500, 408), (524, 398), 12), 1.1)
ink(bez((448, 406), (470, 414), (500, 414), (518, 404), 12), 0.8)
ink(seg((482, 398), (482, 300)), 1.0)
ink(bez((484, 304), (514, 340), (516, 370), (510, 394), 14), 1.0)
ink(seg((510, 394), (484, 394)), 0.8)
ink(seg((480, 312), (450, 392)), 0.9)
ink(seg((450, 392), (478, 392)), 0.8)

# ---------------- Los Muertos pier + sail spire -----------------
ink(seg((532, 398), (662, 386)), 1.1)
ink(seg((532, 390), (662, 379)), 0.8)
for x in range(542, 662, 22):
    y = 398 - (x - 532) * 0.092
    ink(seg((x, y), (x, y + 18)), 0.7, 1)
ink(seg((550, 392), (550, 236)), 1.2)
ink(bez((552, 242), (600, 286), (606, 344), (574, 390), 18), 1.2)
ink(bez((552, 268), (582, 300), (588, 340), (568, 388), 14), 0.6, 1)

# ---------------- beach + blue chairs -----------------
ink(bez((662, 384), (680, 382), (705, 384), (734, 380), 10), 0.9)
for ux in (680, 708):
    ink(bez((ux - 13, 370), (ux - 6, 362), (ux + 6, 362), (ux + 13, 370), 8), 0.9)
    ink(seg((ux, 364), (ux, 383)), 0.8, 1)
    ink(seg((ux - 9, 383), (ux - 4, 377)), 0.6, 1)

# ---------------- town on the hill -----------------
def house(x, y, w, h, roof):
    peak = 9 if roof == "tile" else 0
    occlude([(x, y), (x, y - h), (x + w / 2, y - h - peak), (x + w, y - h), (x + w, y)])
    ink(seg((x, y), (x, y - h)), 0.8, 1)
    ink(seg((x + w, y), (x + w, y - h)), 0.8, 1)
    ink(seg((x - 6, y), (x + w + 8, y + rng.uniform(-1, 2))), 0.5, 1, 0.3)
    if roof == "tile":
        ink(seg((x - 4, y - h + 1), (x + w / 2, y - h - peak)), 0.9)
        ink(seg((x + w / 2, y - h - peak), (x + w + 4, y - h + 1)), 0.9)
        ink(seg((x + w * 0.3, y - h - peak * 0.55), (x + w * 0.42, y - h - peak * 0.8), 2), 0.4, 1, 0.1)
    elif roof == "palapa":
        ink(seg((x - 2, y - h), (x + w + 2, y - h)), 0.9)
        px = x + w * 0.65
        ink(bez((px - 10, y - h - 6), (px - 4, y - h - 13), (px + 4, y - h - 13), (px + 10, y - h - 6), 8), 0.7, 1)
        ink(seg((px, y - h - 6), (px, y - h)), 0.5, 1)
    elif roof == "dome":
        ink(seg((x - 2, y - h), (x + w + 2, y - h)), 0.9)
        ink(arc(x + w / 2, y - h, w * 0.28, 180, 360, 12), 0.8)
    else:
        ink(seg((x - 2, y - h), (x + w + 2, y - h)), 0.9)
    # no window marks: at this size they read as '#' doodles


rows = [(384, 760, 1600, 24), (356, 700, 1570, 20), (326, 760, 1540, 18), (298, 880, 1480, 16), (274, 960, 1420, 14)]
skip = [(756, 884), (980, 1130), (1150, 1215), (1236, 1320)]  # church, arches, caballito, palms
for base, x0, x1, hmin in rows:
    x = x0 + rng.uniform(0, 20)
    while x < x1:
        w = rng.uniform(26, 46)
        blocked = base > 330 and any(a - w < x < b for a, b in skip)
        blocked = blocked or (base <= 340 and 770 < x + w and x < 870)
        if not blocked and rng.random() < 0.93:
            house(x, base + rng.uniform(-3, 3), w, rng.uniform(hmin, hmin + 12), rng.choice(["tile", "tile", "tile", "flat", "palapa", "dome"]))
        x += w + rng.uniform(3, 15)

# ---------------- Our Lady of Guadalupe, crown tower -----------------
C = 820
occlude([(C - 52, 386), (C - 52, 300), (C + 52, 300), (C + 52, 386)])
poly([(C - 52, 386), (C - 52, 300), (C + 52, 300), (C + 52, 386)], 1.1)
ink(bez((C - 52, 300), (C - 30, 282), (C + 30, 282), (C + 52, 300), 14), 1.0)
ink(seg((C - 12, 386), (C - 12, 352)) + arc(C, 352, 12, 180, 360, 12)[1:] + seg((C + 12, 352), (C + 12, 386))[1:], 1.0)
ink(arc(C, 318, 8, 0, 360, 16), 0.8)
for (hw, top, bot) in [(17, 226, 300), (13, 190, 226), (9, 170, 190)]:
    occlude([(C - hw, bot), (C - hw, top), (C + hw, top), (C + hw, bot)])
    poly([(C - hw, bot), (C - hw, top), (C + hw, top), (C + hw, bot)], 1.0)
    ink(seg((C - hw - 3, top), (C + hw + 3, top)), 0.9)
ink(seg((C - 6, 222), (C - 6, 206)) + arc(C - 3, 206, 3, 180, 360, 6)[1:] + seg((C, 206), (C, 222))[1:], 0.7, 1)
ink(seg((C + 1, 222), (C + 1, 206)) + arc(C + 4, 206, 3, 180, 360, 6)[1:] + seg((C + 7, 206), (C + 7, 222))[1:], 0.7, 1)
ink(seg((C - 3, 186), (C - 3, 176)) + arc(C, 176, 3, 180, 360, 6)[1:] + seg((C + 3, 176), (C + 3, 186))[1:], 0.7, 1)
# the crown: open ribs over a band, finials, cross
ink(arc(C, 170, 22, 0, 360, 28, 4.5), 1.1)
ink(arc(C, 163, 20, 180, 360, 20, 3), 0.7, 1)
for rx, k in [(-22, 1.0), (-11, 0.8), (0, 0.8), (11, 0.8), (22, 1.0)]:
    if rx == 0:
        ink(seg((C, 166), (C, 132)), 0.8)
        continue
    ink(bez((C + rx, 168), (C + rx * 1.25, 150), (C + rx * 0.45, 136), (C, 132), 14), k)
for fx in (-22, -11, 0, 11, 22):
    ink(arc(C + fx, 163 if fx else 161, 1.8, 0, 360, 6), 0.6, 1, 0.1, 0)
ink(arc(C, 129, 3, 0, 360, 10), 0.8)
ink(seg((C, 126), (C, 110)), 1.0)
ink(seg((C - 6, 117), (C + 6, 117)), 1.0)

# ---------------- Malecon: promenade line + Los Arcos amphitheater -----------------
ink(seg((662, 392), (1600, 392)), 1.1)
ink(seg((662, 398), (1600, 398)), 0.6, 1)
for i in range(4):
    x0 = 990 + i * 36
    occlude([(x0, 390), (x0, 348), (x0 + 13, 336), (x0 + 26, 348), (x0 + 26, 390)])
    ink(seg((x0, 390), (x0, 350)) + arc(x0 + 13, 350, 13, 180, 360, 12)[1:] + seg((x0 + 26, 350), (x0 + 26, 390))[1:], 1.0)
    ink(seg((x0 - 4, 330), (x0 + 30, 330)), 0.8, 1)
ink(seg((986, 326), (1124, 326)), 0.9)

# ---------------- El Caballito, the boy on the seahorse -----------------
SX, SY = 1184, 430
occlude([(SX - 34, SY + 6), (SX - 18, SY - 8), (SX + 12, SY - 10), (SX + 32, SY + 6)])
ink(bez((SX - 34, SY + 6), (SX - 18, SY - 10), (SX + 14, SY - 12), (SX + 32, SY + 6), 16), 1.0)
for hx in range(SX - 22, SX + 24, 8):
    ink(seg((hx, SY - 2), (hx - 4, SY + 5), 2), 0.4, 1, 0.2)
# seahorse body: snout, head, belly, curled tail
ink(bez((SX - 22, SY - 74), (SX - 14, SY - 72), (SX - 8, SY - 76), (SX - 4, SY - 82), 8), 1.0)
ink(bez((SX - 4, SY - 82), (SX + 6, SY - 92), (SX + 16, SY - 80), (SX + 10, SY - 66), 12), 1.1)
ink(bez((SX + 10, SY - 66), (SX + 4, SY - 52), (SX + 16, SY - 36), (SX + 8, SY - 24), 12), 1.1)
ink(bez((SX + 8, SY - 24), (SX + 2, SY - 14), (SX - 10, SY - 14), (SX - 8, SY - 22), 10), 1.0)
ink(bez((SX - 8, SY - 22), (SX - 6, SY - 28), (SX + 2, SY - 26), (SX, SY - 20), 8), 0.8)
ink(bez((SX - 4, SY - 82), (SX - 12, SY - 70), (SX - 6, SY - 54), (SX - 4, SY - 40), 12), 1.0)
ink(bez((SX - 4, SY - 40), (SX - 3, SY - 32), (SX + 2, SY - 28), (SX + 8, SY - 24), 8), 1.0)
for fy in range(-62, -34, 6):
    ink(seg((SX + 11, SY + fy), (SX + 16, SY + fy + 3), 2), 0.5, 1, 0.2)
# the boy, arm raised
ink(arc(SX + 2, SY - 104, 5, 0, 360, 14), 1.0)
ink(seg((SX + 2, SY - 99), (SX + 4, SY - 80)), 1.0)
ink(seg((SX + 3, SY - 94), (SX + 16, SY - 116)), 1.0)
ink(seg((SX + 3, SY - 92), (SX - 8, SY - 86)), 0.9)
ink(seg((SX + 4, SY - 80), (SX - 4, SY - 66)), 0.9)

# ---------------- palms -----------------
def palm(x, y, h, lean):
    top = (x + lean, y - h)
    ink(bez((x, y), (x + lean * 0.2, y - h * 0.4), (x + lean * 0.7, y - h * 0.7), top, 16), 1.1)
    ink(bez((x + 5, y), (x + 5 + lean * 0.2, y - h * 0.4), (x + 4 + lean * 0.7, y - h * 0.7), (top[0] + 3, top[1] + 2), 16), 0.6, 1)
    for k in range(4, int(h) - 6, 9):
        t = k / h
        px, py = x + lean * t * t, y - k
        ink(seg((px - 1, py), (px + 5, py - 2), 2), 0.4, 1, 0.1)
    tx, ty = top
    for dx, dy, cx, cy in [(-42, 14, -20, -10), (44, 16, 22, -10), (-30, -14, -14, -20), (30, -16, 16, -22), (-6, -26, -2, -18), (-46, 30, -26, 4), (48, 30, 28, 4)]:
        ink(bez(top, (tx + cx, ty + cy), (tx + dx * 0.8, ty + dy - 8), (tx + dx, ty + dy), 12), 0.9)
    for cx2 in (-4, 3):
        ink(arc(tx + cx2, ty + 4, 2.5, 0, 360, 8), 0.6, 1)


palm(1262, 392, 128, 14)
palm(1300, 392, 104, -10)
palm(736, 388, 96, -12)
palm(1520, 392, 116, 8)

# ---------------- waves -----------------
for y in range(412, 512, 20):
    x = rng.uniform(-40, 20) + (y % 40) * 1.5
    while x < W:
        w = rng.uniform(18, 30)
        if not (SX - 40 < x < SX + 40 and y < 440):
            ink(bez((x, y), (x + w * 0.3, y - 5), (x + w * 0.6, y - 5), (x + w, y), 8), 0.55, 1, 0.3, 1)
        x += w + rng.uniform(60, 150)

svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax slice" '
       'class="pv-skyline" aria-hidden="true" focusable="false">',
       '<defs><radialGradient id="pvSun" cx="352" cy="360" r="380" gradientUnits="userSpaceOnUse">'
       '<stop offset="0" stop-color="#ff7a59" stop-opacity=".22"/>'
       '<stop offset=".45" stop-color="#ff1493" stop-opacity=".07"/>'
       '<stop offset="1" stop-color="#ff1493" stop-opacity="0"/></radialGradient></defs>',
       f'<rect x="0" y="0" width="{W}" height="{H}" fill="url(#pvSun)"/>',
       '<g class="occlude">' + "".join(f'<path d="{d}"/>' for d in fills) + "</g>",
       '<g class="ink" fill="none" stroke-linecap="round" stroke-linejoin="round">']
for d, wgt in strokes:
    svg.append(f'<path d="{d}" stroke-width="{wgt:.2f}"/>')
svg.append("</g></svg>")
out = sys.argv[1] if len(sys.argv) > 1 else "skyline.svg"
with open(out, "w", encoding="utf-8") as f:
    f.write("".join(svg))
print(out, len(strokes), "strokes", len(fills), "fills")
