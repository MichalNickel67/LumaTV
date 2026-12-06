#!/usr/bin/env python3
"""Draw the Luma TV menu icons and country flags (72x48 RGBA) with Pillow."""
import math, os, sys
from PIL import Image, ImageDraw
OUT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/build/luma/plugin/icons"
os.makedirs(OUT, exist_ok=True)
W, H, S = 72, 48, 4
FG = (242, 245, 250, 255)
ACC = (141, 184, 255, 255)
AMBER = (245, 158, 11, 255)

def canvas():
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)

def save(im, name):
    im.resize((W, H), Image.LANCZOS).save(os.path.join(OUT, name + ".png"), optimize=True)

def sc(*v):
    return [int(x * S) for x in v]

# --- glyphs: drawn in a 48x48 box centred at x=36 ---
X0 = 12  # left of the 48px glyph box

def g_tv(d, c=FG):
    d.rounded_rectangle(sc(X0 + 4, 8, X0 + 44, 34), radius=3 * S, outline=c, width=3 * S)
    d.line(sc(X0 + 18, 40, X0 + 30, 40), fill=c, width=3 * S)
    d.line(sc(X0 + 24, 34, X0 + 24, 40), fill=c, width=3 * S)

def g_guide(d, c=FG):
    for i, y in enumerate((10, 20, 30)):
        d.rounded_rectangle(sc(X0 + 4, y, X0 + 16, y + 6), radius=S, fill=c)
        d.rounded_rectangle(sc(X0 + 19, y, X0 + 44 - (i * 6), y + 6), radius=S, fill=c)

def g_rec(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.ellipse(sc(X0 + 16, 16, X0 + 32, 32), fill=(239, 68, 68, 255))

def g_timer(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.line(sc(X0 + 24, 24, X0 + 24, 14), fill=c, width=3 * S)
    d.line(sc(X0 + 24, 24, X0 + 32, 28), fill=c, width=3 * S)

def g_gear(d, c=FG):
    cx, cy = X0 + 24, 24
    for k in range(8):
        a = k * math.pi / 4
        x, y = cx + 15 * math.cos(a), cy + 15 * math.sin(a)
        d.ellipse(sc(x - 4, y - 4, x + 4, y + 4), fill=c)
    d.ellipse(sc(cx - 13, cy - 13, cx + 13, cy + 13), fill=c)
    d.ellipse(sc(cx - 6, cy - 6, cx + 6, cy + 6), fill=(0, 0, 0, 0))

def g_power(d, c=FG):
    d.arc(sc(X0 + 9, 9, X0 + 39, 39), start=-60, end=240, fill=c, width=3 * S)
    d.line(sc(X0 + 24, 6, X0 + 24, 22), fill=c, width=3 * S)

def g_globe(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.ellipse(sc(X0 + 17, 8, X0 + 31, 40), outline=c, width=2 * S)
    d.line(sc(X0 + 9, 24, X0 + 39, 24), fill=c, width=2 * S)

def g_all(d, c=FG):
    for y in (12, 22, 32):
        d.ellipse(sc(X0 + 6, y, X0 + 11, y + 5), fill=c)
        d.rounded_rectangle(sc(X0 + 15, y + 1, X0 + 42, y + 4), radius=S, fill=c)

def g_star(d, c=FG):
    cx, cy, r1, r2 = X0 + 24, 25, 17, 7
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        r = r1 if k % 2 == 0 else r2
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon([(x * S, y * S) for x, y in pts], fill=c)

def g_lock(d, c=AMBER):
    d.rounded_rectangle(sc(X0 + 12, 22, X0 + 36, 40), radius=3 * S, fill=c)
    d.arc(sc(X0 + 16, 8, X0 + 32, 28), start=180, end=360, fill=c, width=3 * S)
    d.line(sc(X0 + 17, 18, X0 + 17, 23), fill=c, width=3 * S)
    d.line(sc(X0 + 31, 18, X0 + 31, 23), fill=c, width=3 * S)

def g_update(d, c=FG):
    d.arc(sc(X0 + 9, 9, X0 + 39, 39), start=200, end=520, fill=c, width=3 * S)
    d.polygon([tuple(sc(X0 + 30, 4)), tuple(sc(X0 + 40, 12)), tuple(sc(X0 + 28, 16))], fill=c)

def g_usb(d, c=FG):
    d.rounded_rectangle(sc(X0 + 16, 14, X0 + 32, 42), radius=3 * S, outline=c, width=3 * S)
    d.rectangle(sc(X0 + 19, 6, X0 + 29, 14), outline=c, width=2 * S)

def g_bell(d, c=FG):
    d.pieslice(sc(X0 + 10, 8, X0 + 38, 40), start=180, end=360, fill=c)
    d.rectangle(sc(X0 + 10, 24, X0 + 38, 32), fill=c)
    d.ellipse(sc(X0 + 20, 32, X0 + 28, 40), fill=c)

def g_info(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.ellipse(sc(X0 + 22, 14, X0 + 26, 18), fill=c)
    d.line(sc(X0 + 24, 22, X0 + 24, 33), fill=c, width=3 * S)

def g_home(d, c=FG):
    d.polygon([tuple(sc(X0 + 24, 6)), tuple(sc(X0 + 42, 22)), tuple(sc(X0 + 6, 22))], fill=c)
    d.rectangle(sc(X0 + 11, 22, X0 + 37, 40), fill=c)
    d.rectangle(sc(X0 + 20, 28, X0 + 28, 40), fill=(0, 0, 0, 0))

def g_buttons(d, c=FG):
    for i, col in enumerate(((239, 68, 68, 255), (34, 197, 94, 255), (250, 204, 21, 255), (59, 130, 246, 255))):
        x = X0 + 4 + i * 11
        d.rounded_rectangle(sc(x, 18, x + 8, 30), radius=2 * S, fill=col)

def g_refresh(d, c=FG):
    g_update(d, c)

def g_news(d, c=FG):
    d.rounded_rectangle(sc(X0 + 6, 8, X0 + 42, 40), radius=3 * S, outline=c, width=3 * S)
    d.rectangle(sc(X0 + 12, 14, X0 + 22, 24), fill=c)
    for y in (15, 21, 28, 34):
        d.line(sc(X0 + 25 if y < 26 else X0 + 12, y, X0 + 36, y), fill=c, width=2 * S)

def g_sport(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.regular_polygon((int((X0 + 24) * S), 24 * S, 7 * S), 5, rotation=0, fill=c)
    for a in range(5):
        ang = -math.pi / 2 + a * 2 * math.pi / 5
        d.line(sc(X0 + 24 + 7 * math.cos(ang), 24 + 7 * math.sin(ang), X0 + 24 + 15 * math.cos(ang), 24 + 15 * math.sin(ang)), fill=c, width=2 * S)

def g_kids(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.ellipse(sc(X0 + 17, 18, X0 + 21, 22), fill=c)
    d.ellipse(sc(X0 + 27, 18, X0 + 31, 22), fill=c)
    d.arc(sc(X0 + 16, 20, X0 + 32, 33), start=20, end=160, fill=c, width=3 * S)

def g_music(d, c=FG):
    d.ellipse(sc(X0 + 10, 30, X0 + 20, 40), fill=c)
    d.ellipse(sc(X0 + 28, 26, X0 + 38, 36), fill=c)
    d.line(sc(X0 + 19, 34, X0 + 19, 10), fill=c, width=3 * S)
    d.line(sc(X0 + 37, 30, X0 + 37, 6), fill=c, width=3 * S)
    d.line(sc(X0 + 19, 11, X0 + 37, 7), fill=c, width=4 * S)

def g_docs(d, c=FG):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), outline=c, width=3 * S)
    d.polygon([tuple(sc(X0 + 24, 12)), tuple(sc(X0 + 29, 24)), tuple(sc(X0 + 24, 36)), tuple(sc(X0 + 19, 24))], fill=c)

def g_shop(d, c=FG):
    d.rounded_rectangle(sc(X0 + 9, 16, X0 + 39, 40), radius=3 * S, fill=c)
    d.arc(sc(X0 + 16, 6, X0 + 32, 24), start=180, end=360, fill=c, width=3 * S)

def g_film(d, c=FG):
    d.rounded_rectangle(sc(X0 + 6, 10, X0 + 42, 38), radius=3 * S, outline=c, width=3 * S)
    for x in (X0 + 10, X0 + 36):
        for y in (14, 22, 30):
            d.rectangle(sc(x - 1, y, x + 1, y + 3), fill=c)

def g_more(d, c=FG):
    for x in (X0 + 12, X0 + 24, X0 + 36):
        d.ellipse(sc(x - 4, 20, x + 4, 28), fill=c)

def g_luma(d, c=ACC):
    cx, cy = X0 + 24, 24
    pts = []
    for k in range(8):
        a = -math.pi / 2 + k * math.pi / 4
        r = 19 if k % 2 == 0 else 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon([(x * S, y * S) for x, y in pts], fill=c)
    d.ellipse(sc(X0 + 35, 6, X0 + 41, 12), fill=c)


def g_wifi(d, c=FG):
    cx, cy = X0 + 24, 38
    for r in (8, 16, 24):
        d.arc(sc(cx - r, cy - r, cx + r, cy + r), start=225, end=315, fill=c, width=3 * S)
    d.ellipse(sc(cx - 3, cy - 3, cx + 3, cy + 3), fill=c)


def _badge(d, fill):
    d.ellipse(sc(X0 + 8, 8, X0 + 40, 40), fill=fill)


def g_test_ok(d, c=FG):
    _badge(d, (34, 197, 94, 255))
    d.line(sc(X0 + 16, 24, X0 + 22, 31, X0 + 33, 17), fill=(255, 255, 255, 255), width=4 * S, joint="curve")


def g_test_bad(d, c=FG):
    _badge(d, (239, 68, 68, 255))
    d.line(sc(X0 + 17, 17, X0 + 31, 31), fill=(255, 255, 255, 255), width=4 * S)
    d.line(sc(X0 + 31, 17, X0 + 17, 31), fill=(255, 255, 255, 255), width=4 * S)


def g_test_slow(d, c=FG):
    _badge(d, (245, 158, 11, 255))
    d.line(sc(X0 + 24, 15, X0 + 24, 27), fill=(255, 255, 255, 255), width=4 * S)
    d.ellipse(sc(X0 + 22, 31, X0 + 26, 35), fill=(255, 255, 255, 255))


def g_test_wait(d, c=FG):
    for x in (14, 24, 34):
        d.ellipse(sc(X0 + x - 3, 21, X0 + x + 3, 27), fill=(163, 174, 194, 255))


GLYPHS = {"luma": g_luma, "tv": g_tv, "guide": g_guide, "rec": g_rec, "timer": g_timer, "gear": g_gear, "power": g_power,
          "globe": g_globe, "all": g_all, "star": g_star, "lock": g_lock, "update": g_update, "usb": g_usb,
          "bell": g_bell, "info": g_info, "home": g_home, "buttons": g_buttons, "refresh": g_refresh,
          "news": g_news, "sport": g_sport, "kids": g_kids, "music": g_music, "docs": g_docs, "shop": g_shop,
          "film": g_film, "more": g_more, "wifi": g_wifi,
          "test_ok": g_test_ok, "test_bad": g_test_bad, "test_slow": g_test_slow, "test_wait": g_test_wait}
for name, fn in GLYPHS.items():
    im, d = canvas()
    fn(d)
    save(im, name)

# --- flags: 66x44 with a hairline frame, centred ---
def flag(name, draw):
    im = Image.new("RGBA", (66 * S, 44 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw(d, 66 * S, 44 * S)
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1], radius=5 * S, fill=255)
    im.putalpha(Image.composite(im.split()[3], mask, mask).point(lambda v: v))
    out = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    out.paste(im, (3 * S, 2 * S), im)
    save(out, "flag_" + name)

def pl(d, w, h):
    d.rectangle([0, 0, w, h // 2], fill=(255, 255, 255, 255))
    d.rectangle([0, h // 2, w, h], fill=(220, 20, 60, 255))

def gb(d, w, h):
    blue, red, white = (1, 33, 105, 255), (200, 16, 46, 255), (255, 255, 255, 255)
    d.rectangle([0, 0, w, h], fill=blue)
    t = h // 5
    d.line([(0, 0), (w, h)], fill=white, width=t)
    d.line([(0, h), (w, 0)], fill=white, width=t)
    d.line([(0, 0), (w, h)], fill=red, width=t // 3)
    d.line([(0, h), (w, 0)], fill=red, width=t // 3)
    d.rectangle([w // 2 - t // 1.2, 0, w // 2 + t // 1.2, h], fill=white)
    d.rectangle([0, h // 2 - t // 1.2, w, h // 2 + t // 1.2], fill=white)
    d.rectangle([w // 2 - t // 2, 0, w // 2 + t // 2, h], fill=red)
    d.rectangle([0, h // 2 - t // 2, w, h // 2 + t // 2], fill=red)

flag("pl", pl)
flag("gb", gb)

def it(d, w, h):
    for i, c in enumerate(((0, 146, 70, 255), (255, 255, 255, 255), (206, 43, 55, 255))):
        d.rectangle([i * w // 3, 0, (i + 1) * w // 3, h], fill=c)

def fr(d, w, h):
    for i, c in enumerate(((0, 35, 149, 255), (255, 255, 255, 255), (237, 41, 57, 255))):
        d.rectangle([i * w // 3, 0, (i + 1) * w // 3, h], fill=c)

def de(d, w, h):
    for i, c in enumerate(((0, 0, 0, 255), (221, 0, 0, 255), (255, 206, 0, 255))):
        d.rectangle([0, i * h // 3, w, (i + 1) * h // 3], fill=c)

def es(d, w, h):
    d.rectangle([0, 0, w, h], fill=(170, 21, 27, 255))
    d.rectangle([0, h // 4, w, 3 * h // 4], fill=(241, 191, 0, 255))

def pt(d, w, h):
    d.rectangle([0, 0, w, h], fill=(255, 0, 0, 255))
    d.rectangle([0, 0, 2 * w // 5, h], fill=(0, 102, 0, 255))
    r = h // 5
    d.ellipse([2 * w // 5 - r, h // 2 - r, 2 * w // 5 + r, h // 2 + r], fill=(255, 204, 0, 255))

def cn(d, w, h):
    d.rectangle([0, 0, w, h], fill=(238, 28, 37, 255))
    cx, cy, r = w // 6, h // 4, h // 6
    pts = [(cx + (r if k % 2 == 0 else r * 0.4) * math.cos(-math.pi / 2 + k * math.pi / 5),
            cy + (r if k % 2 == 0 else r * 0.4) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
    d.polygon(pts, fill=(255, 255, 0, 255))

def ir(d, w, h):
    for i, c in enumerate(((35, 159, 64, 255), (255, 255, 255, 255), (218, 0, 0, 255))):
        d.rectangle([0, i * h // 3, w, (i + 1) * h // 3], fill=c)

def kurd(d, w, h):
    for i, c in enumerate(((237, 35, 36, 255), (255, 255, 255, 255), (39, 137, 64, 255))):
        d.rectangle([0, i * h // 3, w, (i + 1) * h // 3], fill=c)
    r = h // 5
    d.ellipse([w // 2 - r, h // 2 - r, w // 2 + r, h // 2 + r], fill=(254, 189, 17, 255))

def arab(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 122, 61, 255))
    r = int(h * 0.3)
    cx, cy = w // 2 - r // 4, h // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255))
    d.ellipse([cx - r + r // 2, cy - r + r // 5, cx + r + r // 2, cy + r - r // 5], fill=(0, 122, 61, 255))

def world(d, w, h):
    d.rectangle([0, 0, w, h], fill=(29, 41, 68, 255))
    r = int(h * 0.36)
    cx, cy = w // 2, h // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(141, 184, 255, 255), width=h // 14)
    d.ellipse([cx - r // 2, cy - r, cx + r // 2, cy + r], outline=(141, 184, 255, 255), width=h // 18)
    d.line([cx - r, cy, cx + r, cy], fill=(141, 184, 255, 255), width=h // 18)

for _n, _f in (("it", it), ("fr", fr), ("de", de), ("es", es), ("pt", pt), ("cn", cn), ("ir", ir), ("kurd", kurd), ("arab", arab), ("world", world)):
    flag(_n, _f)

def ua(d, w, h):
    d.rectangle([0, 0, w, h // 2], fill=(0, 87, 183, 255))
    d.rectangle([0, h // 2, w, h], fill=(255, 215, 0, 255))

def ro(d, w, h):
    for i, c in enumerate(((0, 43, 127, 255), (252, 209, 22, 255), (206, 17, 38, 255))):
        d.rectangle([i * w // 3, 0, (i + 1) * w // 3, h], fill=c)

def gr(d, w, h):
    blue, white = (13, 94, 175, 255), (255, 255, 255, 255)
    for i in range(9):
        d.rectangle([0, i * h / 9.0, w, (i + 1) * h / 9.0], fill=blue if i % 2 == 0 else white)
    c = 5 * h / 9.0
    d.rectangle([0, 0, c, c], fill=blue)
    t = h / 9.0
    d.rectangle([0, 2 * t, c, 3 * t], fill=white)
    d.rectangle([2 * t, 0, 3 * t, c], fill=white)

def tr(d, w, h):
    d.rectangle([0, 0, w, h], fill=(227, 10, 23, 255))
    r = h * 0.25
    cx, cy = w * 0.36, h / 2.0
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255))
    r2 = r * 0.8
    d.ellipse([cx - r2 + r * 0.25, cy - r2, cx + r2 + r * 0.25, cy + r2], fill=(227, 10, 23, 255))
    sx, sr = cx + r * 0.95, h * 0.1
    pts = [(sx + (sr if k % 2 == 0 else sr * 0.4) * math.cos(math.pi + k * math.pi / 5),
            cy + (sr if k % 2 == 0 else sr * 0.4) * math.sin(math.pi + k * math.pi / 5)) for k in range(10)]
    d.polygon(pts, fill=(255, 255, 255, 255))

for _n, _f in (("ua", ua), ("ro", ro), ("gr", gr), ("tr", tr)):
    flag(_n, _f)
print(len(os.listdir(OUT)), "icons in", OUT)


# ---- Luma TV 1.4: flags for every European language and more
def hstripes(d, w, h, colours, weights=None):
    weights = weights or [1] * len(colours)
    total, y = float(sum(weights)), 0.0
    for c, wt in zip(colours, weights):
        y2 = y + h * wt / total
        d.rectangle([0, y, w, y2], fill=c + (255,))
        y = y2


def vstripes(d, w, h, colours):
    for i, c in enumerate(colours):
        d.rectangle([i * w / float(len(colours)), 0, (i + 1) * w / float(len(colours)), h], fill=c + (255,))


def nordic(d, w, h, bg, cross, inner=None):
    d.rectangle([0, 0, w, h], fill=bg + (255,))
    t = h * 0.22
    cx = w * 0.36
    d.rectangle([cx - t / 2, 0, cx + t / 2, h], fill=cross + (255,))
    d.rectangle([0, h / 2 - t / 2, w, h / 2 + t / 2], fill=cross + (255,))
    if inner:
        t2 = t * 0.5
        d.rectangle([cx - t2 / 2, 0, cx + t2 / 2, h], fill=inner + (255,))
        d.rectangle([0, h / 2 - t2 / 2, w, h / 2 + t2 / 2], fill=inner + (255,))


def star(d, cx, cy, r, colour, points=5, inner=0.4, turn=-math.pi / 2):
    pts = []
    for k in range(points * 2):
        rr = r if k % 2 == 0 else r * inner
        a = turn + k * math.pi / points
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=colour + (255,))


def crescent(d, cx, cy, r, colour, bg, shift=0.3):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=colour + (255,))
    s = r * shift
    r2 = r * 0.8
    d.ellipse([cx - r2 + s, cy - r2, cx + r2 + s, cy + r2], fill=bg + (255,))


WHITE = (255, 255, 255)


def f_nl(d, w, h): hstripes(d, w, h, [(174, 28, 40), WHITE, (33, 70, 139)])
def f_bg(d, w, h): hstripes(d, w, h, [WHITE, (0, 150, 110), (214, 38, 18)])
def f_hu(d, w, h): hstripes(d, w, h, [(205, 42, 62), WHITE, (67, 111, 77)])
def f_ru(d, w, h): hstripes(d, w, h, [WHITE, (0, 57, 166), (213, 43, 30)])
def f_rs(d, w, h): hstripes(d, w, h, [(198, 54, 60), (12, 64, 118), WHITE])
def f_si(d, w, h): hstripes(d, w, h, [WHITE, (0, 93, 164), (237, 28, 36)])
def f_ee(d, w, h): hstripes(d, w, h, [(0, 114, 206), (0, 0, 0), WHITE])
def f_lt(d, w, h): hstripes(d, w, h, [(253, 185, 19), (0, 106, 68), (193, 39, 45)])
def f_lv(d, w, h): hstripes(d, w, h, [(158, 48, 57), WHITE, (158, 48, 57)], [2, 1, 2])
def f_am(d, w, h): hstripes(d, w, h, [(217, 0, 18), (0, 51, 160), (242, 168, 0)])
def f_idn(d, w, h): hstripes(d, w, h, [(206, 17, 38), WHITE])
def f_ie(d, w, h): vstripes(d, w, h, [(22, 155, 98), WHITE, (255, 136, 62)])
def f_tj(d, w, h): hstripes(d, w, h, [(204, 0, 0), WHITE, (0, 102, 0)], [2, 3, 2])
def f_th(d, w, h): hstripes(d, w, h, [(165, 25, 49), (244, 245, 248), (45, 42, 74), (244, 245, 248), (165, 25, 49)], [1, 1, 2, 1, 1])
def f_dk(d, w, h): nordic(d, w, h, (200, 16, 46), WHITE)
def f_fi(d, w, h): nordic(d, w, h, WHITE, (0, 47, 108))
def f_se(d, w, h): nordic(d, w, h, (0, 106, 167), (254, 204, 0))
def f_no(d, w, h): nordic(d, w, h, (186, 12, 47), WHITE, (0, 32, 91))


def f_hr(d, w, h):
    hstripes(d, w, h, [(255, 0, 0), WHITE, (23, 23, 150)])
    s = h / 9.0
    x0, y0 = w / 2 - 2.5 * s, h / 2 - 2 * s
    for i in range(5):
        for j in range(4):
            d.rectangle([x0 + i * s, y0 + j * s, x0 + (i + 1) * s, y0 + (j + 1) * s], fill=((255, 0, 0) if (i + j) % 2 == 0 else WHITE) + (255,))


def f_sk(d, w, h):
    hstripes(d, w, h, [WHITE, (11, 78, 162), (238, 28, 37)])
    x0, y0, sw, sh = w * 0.18, h * 0.22, w * 0.22, h * 0.56
    d.rounded_rectangle([x0, y0, x0 + sw, y0 + sh], radius=sw * 0.3, fill=(238, 28, 37, 255), outline=WHITE + (255,), width=int(h * 0.025))
    cx = x0 + sw / 2
    d.rectangle([cx - sw * 0.07, y0 + sh * 0.12, cx + sw * 0.07, y0 + sh * 0.75], fill=WHITE + (255,))
    d.rectangle([x0 + sw * 0.22, y0 + sh * 0.32, x0 + sw * 0.78, y0 + sh * 0.42], fill=WHITE + (255,))


def f_cz(d, w, h):
    hstripes(d, w, h, [WHITE, (215, 20, 26)])
    d.polygon([(0, 0), (w * 0.5, h / 2), (0, h)], fill=(17, 69, 126, 255))


def f_ba(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 35, 149, 255))
    d.polygon([(w * 0.27, 0), (w * 0.73, 0), (w * 0.73, h)], fill=(254, 203, 0, 255))
    for k in range(7):
        x = w * 0.2 + k * w * 0.075
        y = h * 0.05 + k * h * 0.15
        star(d, x, y, h * 0.06, WHITE)


def f_by(d, w, h):
    hstripes(d, w, h, [(200, 49, 62), (78, 155, 64)], [2, 1])
    d.rectangle([0, 0, w * 0.11, h], fill=WHITE + (255,))
    for k in range(6):
        cy = h * (k + 0.5) / 6
        r = w * 0.04
        d.polygon([(w * 0.055, cy - r), (w * 0.055 + r, cy), (w * 0.055, cy + r), (w * 0.055 - r, cy)], fill=(200, 49, 62, 255))


def f_cat(d, w, h):
    hstripes(d, w, h, [(252, 221, 9), (218, 18, 26)] * 4 + [(252, 221, 9)])


def f_mk(d, w, h):
    d.rectangle([0, 0, w, h], fill=(215, 20, 26, 255))
    cx, cy = w / 2, h / 2
    for k in range(8):
        a = k * math.pi / 4
        spread = 0.12
        d.polygon([(cx, cy), (cx + w * math.cos(a - spread), cy + w * math.sin(a - spread)), (cx + w * math.cos(a + spread), cy + w * math.sin(a + spread))], fill=(255, 230, 0, 255))
    r = h * 0.17
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 230, 0, 255), outline=(215, 20, 26, 255), width=int(h * 0.03))


def f_mt(d, w, h):
    vstripes(d, w, h, [WHITE, (207, 20, 43)])
    s = h * 0.16
    d.rectangle([w * 0.08, h * 0.08, w * 0.08 + s, h * 0.08 + s], fill=(160, 160, 165, 255))


def f_al(d, w, h):
    d.rectangle([0, 0, w, h], fill=(227, 30, 36, 255))
    cx, cy = w / 2, h / 2
    black = (0, 0, 0, 255)
    d.polygon([(cx, cy - h * 0.32), (cx + w * 0.06, cy), (cx, cy + h * 0.34), (cx - w * 0.06, cy)], fill=black)
    for side in (-1, 1):
        d.polygon([(cx, cy - h * 0.1), (cx + side * w * 0.3, cy - h * 0.3), (cx + side * w * 0.26, cy - h * 0.05), (cx + side * w * 0.2, cy + h * 0.12), (cx, cy + h * 0.12)], fill=black)


def f_az(d, w, h):
    hstripes(d, w, h, [(0, 181, 226), (239, 51, 64), (80, 158, 47)])
    crescent(d, w * 0.47, h / 2, h * 0.14, WHITE, (239, 51, 64), 0.28)
    star(d, w * 0.58, h / 2, h * 0.07, WHITE, points=8, inner=0.5)


def f_bd(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 106, 78, 255))
    r = h * 0.3
    d.ellipse([w * 0.45 - r, h / 2 - r, w * 0.45 + r, h / 2 + r], fill=(244, 42, 65, 255))


def f_et(d, w, h):
    hstripes(d, w, h, [(7, 137, 48), (252, 221, 9), (218, 18, 26)])
    r = h * 0.27
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(15, 71, 175, 255))
    star(d, w / 2, h / 2 + r * 0.08, r * 0.75, (252, 221, 9))


def f_ge(d, w, h):
    d.rectangle([0, 0, w, h], fill=WHITE + (255,))
    red = (255, 0, 0, 255)
    t = h * 0.16
    d.rectangle([w / 2 - t / 2, 0, w / 2 + t / 2, h], fill=red)
    d.rectangle([0, h / 2 - t / 2, w, h / 2 + t / 2], fill=red)
    for qx in (w * 0.22, w * 0.78):
        for qy in (h * 0.23, h * 0.77):
            s, u = h * 0.11, h * 0.035
            d.rectangle([qx - u, qy - s, qx + u, qy + s], fill=red)
            d.rectangle([qx - s, qy - u, qx + s, qy + u], fill=red)


def f_il(d, w, h):
    d.rectangle([0, 0, w, h], fill=WHITE + (255,))
    blue = (0, 56, 184, 255)
    d.rectangle([0, h * 0.1, w, h * 0.25], fill=blue)
    d.rectangle([0, h * 0.75, w, h * 0.9], fill=blue)
    cx, cy, r = w / 2, h / 2, h * 0.2
    for turn in (-math.pi / 2, math.pi / 2):
        pts = [(cx + r * math.cos(turn + k * 2 * math.pi / 3), cy + r * math.sin(turn + k * 2 * math.pi / 3)) for k in range(3)]
        d.polygon(pts, outline=blue, width=int(h * 0.035))


def f_in(d, w, h):
    hstripes(d, w, h, [(255, 153, 51), WHITE, (19, 136, 8)])
    r = h * 0.13
    navy = (0, 0, 128, 255)
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], outline=navy, width=int(h * 0.025))
    for k in range(12):
        a = k * math.pi / 12
        d.line([(w / 2 - r * math.cos(a), h / 2 - r * math.sin(a)), (w / 2 + r * math.cos(a), h / 2 + r * math.sin(a))], fill=navy, width=max(1, int(h * 0.012)))


def f_jp(d, w, h):
    d.rectangle([0, 0, w, h], fill=WHITE + (255,))
    r = h * 0.3
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(188, 0, 45, 255))


def f_kr(d, w, h):
    d.rectangle([0, 0, w, h], fill=WHITE + (255,))
    r = h * 0.25
    box = [w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r]
    d.pieslice(box, 180, 360, fill=(205, 46, 58, 255))
    d.pieslice(box, 0, 180, fill=(0, 71, 160, 255))
    black = (0, 0, 0, 255)
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x, y = w / 2 + sx * w * 0.33, h / 2 + sy * h * 0.3
        for k in range(3):
            d.rectangle([x - w * 0.06, y - h * 0.09 + k * h * 0.07, x + w * 0.06, y - h * 0.09 + k * h * 0.07 + h * 0.04], fill=black)


def f_kz(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 175, 202, 255))
    gold = (254, 197, 1, 255)
    cx, cy, r = w * 0.55, h * 0.45, h * 0.15
    for k in range(16):
        a = k * math.pi / 8
        d.line([(cx + r * 1.2 * math.cos(a), cy + r * 1.2 * math.sin(a)), (cx + r * 1.7 * math.cos(a), cy + r * 1.7 * math.sin(a))], fill=gold, width=int(h * 0.025))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=gold)
    d.rectangle([w * 0.06, 0, w * 0.1, h], fill=gold)


def f_pk(d, w, h):
    d.rectangle([0, 0, w, h], fill=(1, 65, 28, 255))
    d.rectangle([0, 0, w * 0.25, h], fill=WHITE + (255,))
    crescent(d, w * 0.62, h * 0.52, h * 0.27, WHITE, (1, 65, 28), 0.33)
    star(d, w * 0.72, h * 0.38, h * 0.08, WHITE)


def f_so(d, w, h):
    d.rectangle([0, 0, w, h], fill=(65, 137, 221, 255))
    star(d, w / 2, h / 2 + h * 0.03, h * 0.3, WHITE)


def f_uz(d, w, h):
    hstripes(d, w, h, [(0, 153, 181), (206, 17, 38), WHITE, (206, 17, 38), (30, 181, 58)], [10, 1, 10, 1, 10])
    crescent(d, w * 0.16, h * 0.17, h * 0.11, WHITE, (0, 153, 181), 0.35)


def f_vn(d, w, h):
    d.rectangle([0, 0, w, h], fill=(218, 37, 29, 255))
    star(d, w / 2, h / 2 + h * 0.03, h * 0.3, (255, 255, 0))


for _n, _f in (("nl", f_nl), ("bg", f_bg), ("hu", f_hu), ("ru", f_ru), ("rs", f_rs), ("si", f_si), ("ee", f_ee), ("lt", f_lt), ("lv", f_lv),
               ("am", f_am), ("idn", f_idn), ("ie", f_ie), ("tj", f_tj), ("th", f_th), ("dk", f_dk), ("fi", f_fi), ("se", f_se), ("no", f_no),
               ("hr", f_hr), ("sk", f_sk), ("cz", f_cz), ("ba", f_ba), ("by", f_by), ("cat", f_cat), ("mk", f_mk), ("mt", f_mt), ("al", f_al),
               ("az", f_az), ("bd", f_bd), ("et", f_et), ("ge", f_ge), ("il", f_il), ("in", f_in), ("jp", f_jp), ("kr", f_kr), ("kz", f_kz),
               ("pk", f_pk), ("so", f_so), ("uz", f_uz), ("vn", f_vn)):
    flag(_n, _f)
