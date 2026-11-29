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


GLYPHS = {"luma": g_luma, "tv": g_tv, "guide": g_guide, "rec": g_rec, "timer": g_timer, "gear": g_gear, "power": g_power,
          "globe": g_globe, "all": g_all, "star": g_star, "lock": g_lock, "update": g_update, "usb": g_usb,
          "bell": g_bell, "info": g_info, "home": g_home, "buttons": g_buttons, "refresh": g_refresh,
          "news": g_news, "sport": g_sport, "kids": g_kids, "music": g_music, "docs": g_docs, "shop": g_shop,
          "film": g_film, "more": g_more}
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
print(len(os.listdir(OUT)), "icons in", OUT)
