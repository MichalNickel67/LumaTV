#!/usr/bin/env python3
"""Build the NovaFHD enigma2 skin: a modern re-theme of OpenPLi's PLi-FullNightHD.

Keeps every screen layout of the proven base skin (so nothing breaks), and changes:
  - colour palette (deep navy + electric blue accent)
  - fonts (Roboto Regular/Medium/Bold, full Polish character support)
  - all chrome graphics (window frames, infobar panel, progress bars, badges, keys, EPG cells)
  - a soft gradient backdrop behind full-screen menus
  - medium-weight type for titles, clock, channel name and current programme
"""
import os, re, shutil, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = "/home/claude/src/skin-PLiHD/usr/share/enigma2/PLi-FullNightHD"
OUT = "/home/claude/build/NovaFHD"
FONTS_SRC = "/home/claude/build/fonts_cache"
VERSION = "2.0"

# ---------------------------------------------------------------- palette (RGB)
BG0 = (10, 15, 28)
BG1 = (14, 21, 38)
BG2 = (21, 30, 51)
BG3 = (29, 41, 68)
LINE = (38, 50, 78)
LINE2 = (56, 73, 110)
ACC = (61, 123, 255)
ACC_D = (43, 95, 214)
ACC2 = (34, 195, 238)
TXT = (242, 245, 250)
TXT2 = (163, 174, 194)
RED = (239, 68, 68)
GREEN = (34, 197, 94)
YELLOW = (250, 204, 21)
BLUE = (59, 130, 246)
AMBER = (245, 158, 11)
VIOLET = (124, 58, 237)

# enigma2 colours are #AARRGGBB where AA=00 is opaque
COLORS = {
    "toptemplatecolor": "#000A0F1C",
    "basictemplatecolor": "#000A0F1C",
    "selectorcolor": "#002B5FD6",
    "transponderinfo": "#00A3AEC2",
    "background": "#000E1526",
    "blue": "#004F8CFF",
    "bluetransparent": "#0A16306E",
    "dark": "#00151E33",
    "darkgrey": "#00344464",
    "fallback": "#00A3AEC2",
    "foreground": "#00F2F5FA",
    "green": "#0022C55E",
    "greentransparent": "#0A0E3B22",
    "grey": "#00A3AEC2",
    "infobarBG": "#300A0F1C",
    "listbox": "#002B5FD6",
    "noTransBG": "#000E1526",
    "notavailable": "#005A6478",
    "orange": "#00F59E0B",
    "red": "#00EF4444",
    "redtransparent": "#0A4A1111",
    "secondBG": "#180E1526",
    "secondFG": "#008DB8FF",
    "selectedFGEvent": "#00BFD7FF",
    "selectedBG": "#002B5FD6",
    "selectedFG": "#00FFFFFF",
    "transpBlack": "#2A0A0F1C",
    "transpDark": "#50151E33",
    "un33333a": "#00243049",
    "uncccccc": "#00CBD3DF",
    "white": "#00F8FAFF",
    "yellow": "#00FACC15",
    "yellowsoft": "#00E2C275",
}
NEW_COLORS = {
    "accent": "#003D7BFF",
    "accent2": "#0022C3EE",
    "accentsoft": "#008DB8FF",
    "line": "#0026324E",
    "panel": "#00151E33",
    "text2": "#00A3AEC2",
}

FONT_DIR = os.path.join(OUT, "fonts")


def font(weight, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, "Roboto-%s.ttf" % weight), size)


# ---------------------------------------------------------------- drawing helpers
SS = 4


def mask_from(size, draw_fn):
    w, h = size
    m = Image.new("L", (w * SS, h * SS), 0)
    draw_fn(ImageDraw.Draw(m), SS)
    return m.resize((w, h), Image.LANCZOS)


def layer(size, color, mask):
    im = Image.new("RGBA", size, color + (255,))
    im.putalpha(mask)
    return im


def binary_alpha(im, threshold=128):
    r, g, b, a = im.split()
    a = a.point(lambda v: 255 if v >= threshold else 0)
    return Image.merge("RGBA", (r, g, b, a))


def hgrad(size, c1, c2, mid=None):
    w, h = size
    t = np.linspace(0, 1, w)[None, :, None]
    c1 = np.array(c1, float)[None, None, :]
    c2 = np.array(c2, float)[None, None, :]
    if mid is None:
        arr = c1 * (1 - t) + c2 * t
    else:
        cm = np.array(mid, float)[None, None, :]
        arr = np.where(t < 0.5, c1 * (1 - t * 2) + cm * (t * 2), cm * (1 - (t - 0.5) * 2) + c2 * ((t - 0.5) * 2))
    arr = np.repeat(arr, h, axis=0)
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def vgrad(size, c_top, c_bottom):
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    arr = np.array(c_top, float)[None, None, :] * (1 - t) + np.array(c_bottom, float)[None, None, :] * t
    arr = np.repeat(arr, w, axis=1)
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def solid(size, color):
    return Image.new("RGB", size, color)


def save(img, rel):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)


def text_center(d, box, txt, fnt, fill):
    x0, y0, x1, y1 = box
    bb = d.textbbox((0, 0), txt, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((x0 + x1 - tw) / 2 - bb[0], (y0 + y1 - th) / 2 - bb[1]), txt, font=fnt, fill=fill)


def fit_font(txt, weight, max_w, max_h, start):
    s = start
    while s > 6:
        f = font(weight, s)
        bb = f.getbbox(txt)
        if bb[2] - bb[0] <= max_w and bb[3] - bb[1] <= max_h:
            return f
        s -= 1
    return font(weight, 6)


# ---------------------------------------------------------------- graphics
def make_window_frame():
    # Title bar (40px) and thin hairline frame; opaque so it works with any blit mode.
    top = solid((100, 40), BG2)
    d = ImageDraw.Draw(top)
    d.line([(0, 0), (99, 0)], fill=LINE)
    d.line([(0, 39), (99, 39)], fill=LINE)
    save(top, "window/top_edge.png")
    for name, x in (("top_left_corner", 0), ("top_right_corner", 14)):
        c = solid((15, 40), BG2)
        d = ImageDraw.Draw(c)
        d.line([(0, 0), (14, 0)], fill=LINE)
        d.line([(0, 39), (14, 39)], fill=LINE)
        d.line([(x, 0), (x, 39)], fill=LINE)
        save(c, "window/%s.png" % name)
    for name, x in (("left_edge", 0), ("right_edge", 9)):
        e = solid((10, 100), BG1)
        ImageDraw.Draw(e).line([(x, 0), (x, 99)], fill=LINE)
        save(e, "window/%s.png" % name)
    b = solid((100, 10), BG1)
    ImageDraw.Draw(b).line([(0, 9), (99, 9)], fill=LINE)
    save(b, "window/bottom_edge.png")
    for name, x in (("bottom_left_corner", 0), ("bottom_right_corner", 9)):
        c = solid((10, 10), BG1)
        d = ImageDraw.Draw(c)
        d.line([(0, 9), (9, 9)], fill=LINE)
        d.line([(x, 0), (x, 9)], fill=LINE)
        save(c, "window/%s.png" % name)
    s = solid((41, 10), BG1)
    ImageDraw.Draw(s).rectangle([0, 4, 40, 5], fill=LINE)
    save(s, "window/separator.png")


def make_progress():
    for rel, size in [("infobar/pbar.png", (1380, 12)), ("infobar/pbargmepg.png", (1110, 12)),
                      ("window/progress.png", (600, 15)), ("window/sprogress.png", (129, 18)),
                      ("progress_big.png", (840, 24)), ("progress_medium.png", (840, 18)),
                      ("progress_small.png", (840, 12)), ("infobar/pbar_grey.png", (300, 30))]:
        save(hgrad(size, ACC_D, ACC2), rel)
    save(solid((126, 11), LINE), "progress_bg.png")
    save(hgrad((1860, 78), RED, GREEN, mid=AMBER), "infobar/bar_big.png")
    # volume: revealed bottom-to-top
    save(vgrad((30, 300), ACC2, ACC_D), "infobar/volumeslider.png")


def speaker(d, ox, oy, s, fill):
    # simple speaker glyph in a box of size s (scaled coordinates)
    d.rectangle([ox + s * 0.10, oy + s * 0.36, ox + s * 0.32, oy + s * 0.64], fill=fill)
    d.polygon([(ox + s * 0.30, oy + s * 0.36), (ox + s * 0.56, oy + s * 0.14),
               (ox + s * 0.56, oy + s * 0.86), (ox + s * 0.30, oy + s * 0.64)], fill=fill)


def make_volume_icons():
    # vol_box: speaker under the volume bar
    im = Image.new("RGBA", (30 * SS, 24 * SS), BG2 + (255,))
    d = ImageDraw.Draw(im)
    speaker(d, 4 * SS, 0, 24 * SS, TXT)
    d.arc([15 * SS, 6 * SS, 24 * SS, 18 * SS], -60, 60, fill=TXT, width=int(1.6 * SS))
    save(im.resize((30, 24), Image.LANCZOS).convert("RGB"), "infobar/vol_box.png")
    # mute: rounded tile, speaker + red cross (binary alpha: shown with alphatest=on)
    big = Image.new("RGBA", (45 * SS, 45 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, 45 * SS - 1, 45 * SS - 1], radius=11 * SS, fill=BG2 + (255,), outline=LINE2 + (255,), width=SS)
    speaker(d, 4 * SS, 6 * SS, 33 * SS, TXT + (255,))
    d.line([(27 * SS, 16 * SS), (38 * SS, 29 * SS)], fill=RED + (255,), width=int(3.2 * SS))
    d.line([(38 * SS, 16 * SS), (27 * SS, 29 * SS)], fill=RED + (255,), width=int(3.2 * SS))
    save(big.resize((45, 45), Image.LANCZOS), "infobar/mute.png")


def badge(size, label, fill, fg=TXT, weight="Bold", radius=7, outline=None):
    w, h = size
    m = mask_from(size, lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=radius * s, fill=255))
    im = layer(size, fill, m)
    d = ImageDraw.Draw(im)
    if outline:
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=outline, width=1)
    f = fit_font(label, weight, w - 10, h - 12, 22)
    text_center(d, (0, 0, w, h), label, f, fg)
    return im


def make_badges():
    save(badge((60, 32), "HD", ACC_D), "infobar/ico_format_hd.png")
    save(badge((60, 32), "4K", VIOLET), "infobar/ico_format_4k.png")
    save(badge((60, 32), "16:9", BG3, outline=LINE2), "infobar/ico_format_16_9.png")
    save(badge((60, 32), "4:3", BG3, outline=LINE2), "infobar/ico_format_4_3.png")
    save(badge((50, 32), "TXT", BG3, outline=LINE2), "infobar/ico_txt_on.png")
    save(badge((50, 32), "5.1", BG3, outline=LINE2), "infobar/ico_dolby_on.png")
    save(badge((50, 32), "SUB", BG3, outline=LINE2), "infobar/ico_sub_on.png")
    save(badge((58, 32), "PDC", BG3, outline=LINE2), "infobar/ico_pdc.png")
    save(badge((70, 32), "HbbTV", BG3, outline=LINE2, weight="Medium"), "infobar/ico_hbbtv_on.png")
    # padlock (encrypted channel)
    w, h = 24, 32

    def lock(d, s):
        d.rounded_rectangle([3 * s, 14 * s, 21 * s, 28 * s], radius=3 * s, fill=255)
        d.arc([7 * s, 5 * s, 17 * s, 17 * s], 180, 360, fill=255, width=int(2.2 * s))
        d.rectangle([7 * s, 11 * s, int(9.2 * s), 15 * s], fill=255)
        d.rectangle([int(14.8 * s), 11 * s, 17 * s, 15 * s], fill=255)
    save(layer((w, h), AMBER, mask_from((w, h), lock)), "infobar/ico_crypt_on.png")


def make_infobar_panels():
    w, h = 1920, 330
    a = np.zeros((h, 1), float)
    ramp = 64
    for y in range(h):
        if y < ramp:
            t = y / ramp
            a[y] = (t * t * (3 - 2 * t)) * 225
        else:
            a[y] = 225 + (y - ramp) / (h - ramp) * 12
    rgb = np.zeros((h, w, 3), float)
    rgb[:] = BG0
    alpha = np.repeat(a, w, axis=1)
    # soft accent hairline at the top of the panel, fading towards the sides
    x = np.linspace(-1, 1, w)
    glow = np.clip(1 - np.abs(x), 0, 1) ** 0.7
    for yy, strength in ((56, 0.85), (57, 0.85), (58, 0.25)):
        k = strength * glow
        rgb[yy] = rgb[yy] * (1 - k[:, None]) + np.array(ACC) * k[:, None]
        alpha[yy] = np.maximum(alpha[yy], 255 * k)
    img = np.dstack([rgb, alpha])
    save(Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGBA"), "infobar/hd.png")
    save(solid((1920, 330), BG0), "infobar/bl80.png")


def make_epg():
    for name, col, size in [("CurrentEvent", (27, 42, 74), (8, 100)), ("CurrentService", (22, 33, 58), (8, 100)),
                            ("DisabledEvent", (12, 17, 29), (8, 100)), ("OtherEvent", (18, 26, 44), (5, 98)),
                            ("RecordingEvent", (112, 26, 38), (8, 100)), ("SelectedEvent", ACC_D, (8, 100))]:
        save(solid(size, col), "epg/%s.png" % name)
    # now/next/more tabs (alphatest=blend so soft edges are fine)
    w, h = 225, 50

    def pill(fill, outline=None):
        m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=25 * s, fill=255))
        im = layer((w, h), fill, m)
        if outline:
            om = mask_from((w, h), lambda d, s: d.rounded_rectangle([s, s, w * s - 1 - s, h * s - 1 - s], radius=24 * s, outline=255, width=2 * s))
            im.alpha_composite(layer((w, h), outline, om))
        return im

    def chevron(im, cx, direction):
        def draw(d, s):
            dx = 7 * direction
            d.line([(cx * s - dx * s, 17 * s), (cx * s + dx * s, 25 * s), (cx * s - dx * s, 33 * s)], fill=255, width=3 * s, joint="curve")
        im.alpha_composite(layer((w, h), TXT, mask_from((w, h), draw)))

    off = pill(BG2, outline=LINE2)
    save(off, "border/epg_off.png")
    now = Image.alpha_composite(pill(ACC_D), Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    chevron(now, 200, 1)
    save(now, "border/epg_now_on.png")
    nxt = pill(ACC_D)
    chevron(nxt, 25, -1)
    chevron(nxt, 200, 1)
    save(nxt, "border/epg_next_on.png")
    save(solid((300, 1), LINE), "border/line.png")
    save(solid((1, 300), LINE), "border/vline.png")
    save(solid((1920, 3), (30, 40, 64)), "border/smallshadowline.png")
    # EPG timeline markers
    save(solid((8, 826), (42, 55, 86)), "window/timeline.png")
    tl = Image.new("RGBA", (28, 826), (0, 0, 0, 0))
    d = ImageDraw.Draw(tl)
    d.rectangle([13, 0, 14, 825], fill=ACC2 + (255,))
    d.rectangle([7, 0, 20, 2], fill=ACC2 + (255,))
    save(tl, "window/timeline-now.png")


KEY_LABELS = {
    "key_0": "0", "key_1": "1", "key_2": "2", "key_3": "3", "key_4": "4", "key_5": "5", "key_6": "6",
    "key_7": "7", "key_8": "8", "key_9": "9", "key_audio": "AUDIO", "key_channel": "CH", "key_exit": "EXIT",
    "key_f1": "F1", "key_f2": "F2", "key_f3": "F3", "key_help": "HELP", "key_info": "INFO", "key_menu": "MENU",
    "key_ok": "OK", "key_radio": "RADIO", "key_text": "TEXT", "key_tv": "TV", "key_video": "VIDEO",
}
KEY_COLORS = {"key_red": RED, "key_green": GREEN, "key_yellow": YELLOW, "key_blue": BLUE}


def make_keys():
    w, h = 53, 38

    def base(fill, outline=True):
        m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=9 * s, fill=255))
        im = layer((w, h), fill, m)
        if outline:
            om = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=9 * s, outline=255, width=s))
            im.alpha_composite(layer((w, h), LINE2, om))
        return im

    for name, label in KEY_LABELS.items():
        im = base(BG3)
        f = fit_font(label, "Medium", w - 12, h - 14, 20 if len(label) <= 2 else 15)
        text_center(ImageDraw.Draw(im), (0, 0, w, h), label, f, TXT)
        save(im, "buttons/%s.png" % name)
    for name, col in KEY_COLORS.items():
        save(base(col, outline=False), "buttons/%s.png" % name)

    def arrows(name, parts):
        im = base(BG3)
        def draw(d, s):
            for kind, cx in parts:
                if kind == ">":
                    d.polygon([((cx - 5) * s, 12 * s), ((cx + 5) * s, 19 * s), ((cx - 5) * s, 26 * s)], fill=255)
                elif kind == "<":
                    d.polygon([((cx + 5) * s, 12 * s), ((cx - 5) * s, 19 * s), ((cx + 5) * s, 26 * s)], fill=255)
                elif kind == "|":
                    d.rectangle([(cx - 1) * s, 12 * s, (cx + 1) * s, 26 * s], fill=255)
        im.alpha_composite(layer((w, h), TXT, mask_from((w, h), draw)))
        save(im, "buttons/%s.png" % name)

    arrows("key_left", [("<", 26)])
    arrows("key_right", [(">", 27)])
    arrows("key_next", [(">", 24), ("|", 32)])
    arrows("key_prev", [("|", 21), ("<", 29)])
    arrows("key_prevnext", [("|", 10), ("<", 18), (">", 35), ("|", 43)])

    # colour buttons used in button bars (shown with alphatest=on -> binary edges)
    for col_name, col in (("red", RED), ("green", GREEN), ("yellow", YELLOW), ("blue", BLUE)):
        for size, rad, suffix in ((34, 8, ""), (30, 7, "30")):
            m = mask_from((size, size), lambda d, s, size=size, rad=rad: d.rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=rad * s, fill=255))
            save(layer((size, size), col, m), "buttons/%s%s.png" % (col_name, suffix))
    m = mask_from((34, 34), lambda d, s: d.rounded_rectangle([0, 0, 34 * s - 1, 34 * s - 1], radius=8 * s, fill=255))
    save(layer((34, 34), (100, 116, 139), m), "buttons/grey.png")


def make_backdrop():
    w, h = 1920, 1080
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.zeros((h, w, 3), np.float32)
    img[:] = BG0

    def glow(cx, cy, r, color, strength):
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (r * r)
        k = np.clip(1 - d2, 0, 1) ** 2 * strength
        return k[..., None], np.array(color, np.float32)

    for cx, cy, r, color, st in ((260, 120, 1250, ACC, 0.20), (1800, 1060, 1000, ACC2, 0.09), (1250, -200, 900, VIOLET, 0.08)):
        k, c = glow(cx, cy, r, color, st)
        img = img * (1 - k) + c * k
    # ordered dither to hide 8-bit banding on large TVs
    bayer = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0) - 0.5
    img += np.tile(bayer, (h // 4, w // 4))[..., None]
    save(Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGB"), "backgrounds/bg_main.png")


def make_picon_default():
    w, h = 220, 132
    m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=16 * s, fill=255))
    im = layer((w, h), BG3, m)

    def tv(d, s):
        d.rounded_rectangle([78 * s, 36 * s, 142 * s, 82 * s], radius=6 * s, outline=255, width=4 * s)
        d.line([(100 * s, 94 * s), (120 * s, 94 * s)], fill=255, width=4 * s)
        d.line([(110 * s, 82 * s), (110 * s, 94 * s)], fill=255, width=4 * s)
    im.alpha_composite(layer((w, h), TXT2, mask_from((w, h), tv)))
    save(im, "picon_default.png")


def make_preview():
    """Skin selector preview (280x210): a miniature of the new look."""
    W, H = 280 * 3, 210 * 3
    bg = Image.open(os.path.join(OUT, "backgrounds/bg_main.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(bg)
    s = W / 1920
    d.rectangle([0, 0, W, int(87 * s)], fill=BG0)
    d.text((int(30 * s), int(18 * s)), "NovaFHD", font=font("Medium", int(40 * s)), fill=TXT)
    d.text((W - int(170 * s), int(18 * s)), "21:37", font=font("Medium", int(40 * s)), fill=TXT)
    d.rectangle([int(30 * s), int(120 * s), int(750 * s), int(525 * s)], fill=(30, 45, 80))
    names = ["TVP INFO HD", "Polonia 1", "TELE 5", "STARS.TV", "4Fun.TV", "4Fun Kids", "TV Okazje", "Zero"]
    for i, n in enumerate(names):
        y = int((120 + i * 75) * s)
        if i == 1:
            d.rectangle([int(780 * s), y, int(1890 * s), y + int(70 * s)], fill=ACC_D)
        d.text((int(800 * s), y + int(14 * s)), "%d  %s" % (i + 1, n), font=font("Regular", int(36 * s)), fill=TXT)
    d.rectangle([0, int(1022 * s), W, H], fill=BG0)
    for i, col in enumerate((RED, GREEN, YELLOW, BLUE)):
        x = int((30 + i * 470) * s)
        d.rounded_rectangle([x, int(1035 * s), x + int(34 * s), int(1069 * s)], radius=int(8 * s), fill=col)
    bg.resize((280, 210), Image.LANCZOS).save(os.path.join(OUT, "prev.png"), optimize=True)


# ---------------------------------------------------------------- XML patches
def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        sys.exit("Patch '%s' expected 1 match, found %d" % (label, n))
    return text.replace(old, new)


def patch_skin_xml():
    p = os.path.join(OUT, "skin.xml")
    t = open(p, encoding="utf-8").read()
    t = replace_once(t, "\t<!-- Head -->",
                     "\t<!-- NovaFHD %s: modern re-theme of PLi-FullNightHD (palette, Roboto fonts, flat graphics). Layouts and credits above belong to the original authors. -->\n\t<!-- Head -->" % VERSION,
                     "credit")
    t = replace_once(t, '<font name="Regular" filename="LiberationSans-Regular.ttf" scale="100"/>',
                     '<font name="Regular" filename="Roboto-Regular.ttf" scale="100"/>\n'
                     '\t\t<font name="Medium" filename="Roboto-Medium.ttf" scale="100"/>\n'
                     '\t\t<font name="Bold" filename="Roboto-Bold.ttf" scale="100"/>', "fonts")
    for name, value in COLORS.items():
        pat = re.compile(r'(<color name="%s" value=")[^"]*("/>)' % re.escape(name))
        t, n = pat.subn(r"\g<1>%s\g<2>" % value, t)
        if n != 1:
            sys.exit("Colour %s matched %d times" % (name, n))
    extra = "".join('\t\t<color name="%s" value="%s"/>\n' % kv for kv in NEW_COLORS.items())
    t = replace_once(t, "\t</colors>", extra + "\t</colors>", "new colours")
    t = replace_once(t, '<title offset="40,5" font="Regular;32"/>', '<title offset="40,5" font="Medium;32"/>', "window title")
    open(p, "w", encoding="utf-8").write(t)


def patch_templates_xml():
    p = os.path.join(OUT, "skin_templates.xml")
    t = open(p, encoding="utf-8").read()
    # Backdrop behind every full-screen page
    t = replace_once(t, '\t<screen name="BasicTemplate">\n\t\t<panel name="TopTemplate"/>',
                     '\t<screen name="BasicTemplate">\n\t\t<ePixmap pixmap="backgrounds/bg_main.png" position="0,0" size="1920,1080" zPosition="-10"/>\n\t\t<panel name="TopTemplate"/>',
                     "backdrop")
    # Top bar typography
    t = replace_once(t, 'size="1860,75" backgroundColor="secondBG" transparent="1" zPosition="1" font="Regular;36"',
                     'size="1860,75" backgroundColor="secondBG" transparent="1" zPosition="1" font="Medium;36"', "title font")
    t = replace_once(t, 'position="1665,22" size="225,37" backgroundColor="secondBG" transparent="1" zPosition="1" font="Regular;36"',
                     'position="1665,22" size="225,37" backgroundColor="secondBG" transparent="1" zPosition="1" font="Medium;36"', "top clock font")
    # InfoBar typography
    t = replace_once(t, 'position="387,880" size="774,75" backgroundColor="secondBG" transparent="1" zPosition="1" foregroundColor="foreground" font="Regular;40"',
                     'position="387,880" size="774,75" backgroundColor="secondBG" transparent="1" zPosition="1" foregroundColor="foreground" font="Medium;40"', "channel name font")
    t = replace_once(t, 'position="30,880" size="210,75" backgroundColor="secondBG" noWrap="1" transparent="1" zPosition="1" foregroundColor="foreground" font="Regular;39"',
                     'position="30,880" size="210,75" backgroundColor="secondBG" noWrap="1" transparent="1" zPosition="1" foregroundColor="foreground" font="Medium;39"', "infobar clock font")
    t = replace_once(t, 'position="387,978" size="1072,45" backgroundColor="secondBG" transparent="1" zPosition="1" foregroundColor="foreground" noWrap="1" font="Regular;36"',
                     'position="387,978" size="1072,45" backgroundColor="secondBG" transparent="1" zPosition="1" foregroundColor="foreground" noWrap="1" font="Medium;36"', "now event font")
    # Channel list: programme titles in soft accent, dimmer unavailable channels
    t = replace_once(t, 'colorServiceDescription="yellowsoft" progressbarBorderWidth="0"',
                     'colorServiceDescription="accentsoft" progressbarBorderWidth="0"', "channel list description colour")
    t = replace_once(t, 'foregroundColorServiceNotAvail="#656565"', 'foregroundColorServiceNotAvail="#5A6478"', "not available colour")
    open(p, "w", encoding="utf-8").write(t)


def main():
    if os.path.isdir(OUT):
        keep_fonts = os.path.join("/home/claude/build", "_fonts_keep")
        shutil.rmtree(keep_fonts, ignore_errors=True)
        shutil.copytree(FONT_DIR, keep_fonts)
        shutil.rmtree(OUT)
    else:
        keep_fonts = None
    shutil.copytree(BASE, OUT)
    if keep_fonts:
        shutil.copytree(keep_fonts, FONT_DIR)
    # the base repo ships an empty placeholder; we generate a real one below
    make_window_frame()
    make_progress()
    make_volume_icons()
    make_badges()
    make_infobar_panels()
    make_epg()
    make_keys()
    make_backdrop()
    make_picon_default()
    make_preview()
    patch_skin_xml()
    patch_templates_xml()
    print("built", OUT)


if __name__ == "__main__":
    main()


# =====================================================================================
# v2: Sky Q-style screens (channel banner, left menu over live TV, guide-style list)
# =====================================================================================
SKY_INFOBAR = r'''	<screen name="InfoBarTemplate">
		<!-- NovaFHD 2: Sky-style channel banner -->
		<widget source="session.CurrentService" render="Picon" position="70,868" size="220,132" alphatest="blend" transparent="1" zPosition="2">
			<convert type="ServiceName">Reference</convert>
		</widget>
		<widget source="session.CurrentService" render="ChannelNumber" position="340,826" size="90,40" font="Medium;30" foregroundColor="accentsoft" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2"/>
		<widget source="session.CurrentService" render="Label" position="430,826" size="1000,40" font="Medium;30" foregroundColor="grey" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center" zPosition="2">
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="session.Event_Now" render="Label" position="340,868" size="1200,66" font="Medium;52" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center" zPosition="2">
			<convert type="EventName">Name</convert>
		</widget>
		<widget source="session.Event_Now" render="Label" position="340,940" size="100,40" font="Regular;30" foregroundColor="grey" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2">
			<convert type="EventTime">StartTime</convert>
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<widget source="session.Event_Now" render="Label" position="430,940" size="130,40" font="Regular;30" foregroundColor="grey" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2">
			<convert type="EventTime">EndTime</convert>
			<convert type="ClockToText">Format:- %H:%M</convert>
		</widget>
		<widget source="session.Event_Now" render="Label" position="580,940" size="300,40" font="Regular;30" foregroundColor="accentsoft" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2">
			<convert type="EventTime">Remaining</convert>
			<convert type="RemainingToText"/>
		</widget>
		<widget source="session.Event_Now" render="Progress" position="340,992" size="1200,6" pixmap="infobar/pbar_slim.png" backgroundColor="un33333a" transparent="0" borderWidth="0" zPosition="2">
			<convert type="EventTime">Progress</convert>
		</widget>
		<eLabel text="Next" position="340,1012" size="110,40" font="Medium;28" foregroundColor="accentsoft" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2"/>
		<widget source="session.Event_Next" render="Label" position="450,1012" size="100,40" font="Regular;28" foregroundColor="grey" backgroundColor="secondBG" transparent="1" halign="left" valign="center" zPosition="2">
			<convert type="EventTime">StartTime</convert>
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<widget source="session.Event_Next" render="Label" position="550,1012" size="990,40" font="Regular;28" foregroundColor="grey" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center" zPosition="2">
			<convert type="EventName">Name</convert>
		</widget>
		<widget source="global.CurrentTime" render="Label" position="1560,836" size="300,70" font="Medium;56" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" halign="right" valign="center" zPosition="2">
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<widget source="global.CurrentTime" render="Label" position="1360,906" size="500,36" font="Regular;26" foregroundColor="grey" backgroundColor="secondBG" transparent="1" noWrap="1" halign="right" valign="center" zPosition="2">
			<convert type="ClockToText">Date</convert>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_format_4_3.png" position="1800,962" size="60,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">IsSDAndNotWidescreen</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_format_16_9.png" position="1800,962" size="60,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">IsSDAndWidescreen</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_format_hd.png" position="1800,962" size="60,32" zPosition="4" alphatest="blend">
			<convert type="ServiceInfo">IsHD</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_format_4k.png" position="1800,962" size="60,32" zPosition="5" alphatest="blend">
			<convert type="ServiceInfo">Is4K</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_txt_on.png" position="1742,962" size="50,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">HasTelext</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_dolby_on.png" position="1684,962" size="50,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">IsMultichannel</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_crypt_on.png" position="1652,962" size="24,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">IsCrypted</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.CurrentService" render="Pixmap" pixmap="infobar/ico_hbbtv_on.png" position="1574,962" size="70,32" zPosition="3" alphatest="blend">
			<convert type="ServiceInfo">HasHBBTV</convert>
			<convert type="ConditionalShowHide"/>
		</widget>
		<widget source="session.RecordState" render="Pixmap" pixmap="buttons/rec.png" position="1536,963" size="30,30" zPosition="3" alphatest="on">
			<convert type="ConditionalShowHide"/>
		</widget>
	</screen>
'''

SKY_MENU = r'''	<screen name="MenuTemplate">
		<!-- NovaFHD 2: Sky-style menu down the left, live TV behind -->
		<ePixmap pixmap="menu/shade_bottom.png" position="0,940" size="1920,140" alphatest="off" zPosition="-2"/>
		<ePixmap pixmap="menu/panel_left.png" position="0,0" size="1100,1080" alphatest="off" zPosition="-1"/>
		<widget source="Title" render="Label" position="90,60" size="960,70" font="Medium;48" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center" zPosition="1"/>
		<widget source="global.CurrentTime" render="Label" position="1560,46" size="300,70" font="Medium;56" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" borderWidth="2" borderColor="black" halign="right" valign="center" zPosition="1">
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<widget source="global.CurrentTime" render="Label" position="1360,116" size="500,36" font="Regular;26" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" borderWidth="2" borderColor="black" halign="right" valign="center" zPosition="1">
			<convert type="ClockToText">Date</convert>
		</widget>
		<widget source="menu" render="Listbox" position="90,170" size="720,800" transparent="1" scrollbarMode="showNever" selectionPixmap="menu/sel_item.png" zPosition="1">
			<convert type="TemplatedMultiContent">
				{"template": [ MultiContentEntryText(pos = (34,0), size = (660,80), flags = RT_HALIGN_LEFT|RT_VALIGN_CENTER, text = 0) ],
				"fonts": [gFont("Medium",38)],
				"itemHeight": 80
				}
			</convert>
		</widget>
		<panel name="ButtonTemplate"/>
	</screen>
'''

SKY_CHANNELS = r'''	<screen name="ChannelSelectionTemplate" title="Channel Selection" position="fill" flags="wfNoBorder">
		<!-- NovaFHD 2: guide-style channel list with live preview -->
		<ePixmap pixmap="backgrounds/bg_main.png" position="0,0" size="1920,1080" zPosition="-10"/>
		<widget source="Title" render="Label" position="80,30" size="1100,56" font="Medium;36" foregroundColor="accentsoft" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center"/>
		<widget source="global.CurrentTime" render="Label" position="1540,30" size="300,56" font="Medium;44" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" halign="right" valign="center">
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<eLabel position="1238,108" size="604,342" backgroundColor="line" zPosition="0"/>
		<widget source="session.VideoPicture" render="Pig" position="1240,110" size="600,338" backgroundColor="transparent" zPosition="1"/>
		<widget source="ServiceEvent" render="Label" position="80,110" size="1110,44" font="Medium;32" foregroundColor="grey" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center">
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="ServiceEvent" render="Label" position="80,156" size="1110,68" font="Medium;52" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" noWrap="1" halign="left" valign="center">
			<convert type="EventName">Name</convert>
		</widget>
		<widget source="ServiceEvent" render="Label" position="80,228" size="100,40" font="Regular;30" foregroundColor="grey" backgroundColor="secondBG" transparent="1" halign="left" valign="center">
			<convert type="EventTime">StartTime</convert>
			<convert type="ClockToText">Format:%H:%M</convert>
		</widget>
		<widget source="ServiceEvent" render="Label" position="170,228" size="130,40" font="Regular;30" foregroundColor="grey" backgroundColor="secondBG" transparent="1" halign="left" valign="center">
			<convert type="EventTime">EndTime</convert>
			<convert type="ClockToText">Format:- %H:%M</convert>
		</widget>
		<widget source="ServiceEvent" render="Progress" position="320,245" size="320,6" pixmap="infobar/pbar_slim.png" backgroundColor="un33333a" transparent="0" borderWidth="0">
			<convert type="EventTime">Progress</convert>
		</widget>
		<widget source="ServiceEvent" render="Label" position="80,282" size="1110,170" font="Regular;28" foregroundColor="foreground" backgroundColor="secondBG" transparent="1" halign="left" valign="top">
			<convert type="EventName">FullDescription</convert>
		</widget>
		<eLabel position="60,472" size="1800,1" backgroundColor="line"/>
		<widget name="list" position="60,486" size="1800,522" itemHeight="58" itemHeightTwoLine="104" transparent="1" scrollbarMode="showOnDemand"
			serviceNumberFont="Regular;32" serviceNameFont="Medium;34" serviceInfoFont="Regular;30" serviceRemainingInfoFont="Regular;28"
			picServiceEventProgressbar="window/progress.png" progressbarHeight="10" progressBarWidth="120" progressPercentWidth="90" progressbarBorderWidth="0"
			fieldMargins="20" nonplayableMargins="15" sidesMargin="20"
			colorServiceDescription="accentsoft" colorServiceDescriptionSelected="white" foregroundColorServiceNotAvail="#5A6478"
			colorEventProgressbarBorder="un33333a" colorEventProgressbarBorderSelected="darkgrey" backgroundColorMarked="#656565"
			colorFallbackItem="#aaaaaa" colorServiceSelectedFallback="yellowsoft" colorServiceDescriptionFallback="yellowsoft" colorServiceDescriptionSelectedFallback="yellowsoft"/>
		<eLabel position="0,1022" size="1920,58" backgroundColor="basictemplatecolor"/>
		<ePixmap pixmap="border/smallshadowline.png" position="0,1020" size="1920,3"/>
		<panel name="ButtonTemplate"/>
	</screen>
'''

MENU_SCREENS = ["Menu", "menu_mainmenu", "MenuSort", "menu_setup", "menu_system", "menu_information", "menu_scan"]


def make_sky_graphics():
    # channel banner backdrop: soft 100px fade into a near-solid panel
    w, h = 1920, 330
    a = np.zeros((h,), float)
    ramp = 100
    for y in range(h):
        if y < ramp:
            t = y / ramp
            a[y] = (t * t * (3 - 2 * t)) * 232
        else:
            a[y] = 232 + (y - ramp) / (h - ramp) * 10
    img = np.zeros((h, w, 4), float)
    img[..., :3] = BG0
    img[..., 3] = a[:, None]
    save(Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGBA"), "infobar/hd.png")
    save(hgrad((1280, 8), ACC, ACC2), "infobar/pbar_slim.png")
    # left menu panel: solid on the left, fading into live TV on the right
    w, h = 1100, 1080
    x = np.arange(w, dtype=float)
    alpha = np.where(x < 640, 236, np.clip(236 * (1 - (x - 640) / (w - 640)) ** 1.6, 0, 236))
    img = np.zeros((h, w, 4), float)
    img[..., :3] = BG0
    img[..., 3] = alpha[None, :]
    save(Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGBA"), "menu/panel_left.png")
    # bottom shade so the colour-button hints stay readable over TV
    w, h = 1920, 140
    t = np.linspace(0, 1, h)
    alpha = (t * t * (3 - 2 * t)) * 210
    img = np.zeros((h, w, 4), float)
    img[..., :3] = BG0
    img[..., 3] = alpha[:, None]
    save(Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGBA"), "menu/shade_bottom.png")
    # selected menu item: rounded accent pill
    w, h = 720, 80
    m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 4 * s, w * s - 1, (h - 4) * s - 1], radius=16 * s, fill=255))
    pill = hgrad((w, h), ACC_D, ACC).convert("RGBA")
    pill.putalpha(m)
    save(pill, "menu/sel_item.png")
    w = 900
    m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 4 * s, w * s - 1, (h - 4) * s - 1], radius=16 * s, fill=255))
    pill = hgrad((w, h), ACC_D, ACC).convert("RGBA")
    pill.putalpha(m)
    save(pill, "menu/sel_item_wide.png")
    # Luma TV 1.3.0: volume and mute pills, drawn inside the TV's safe area by the overlay skin
    def pill(w, h, alpha):
        m = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=(h // 2) * s, fill=255))
        im = Image.new("RGBA", (w, h), BG1 + (0,))
        im.putalpha(m.point(lambda v: v * alpha // 255))
        return im
    save(pill(560, 76, 230), "menu/vol_panel.png")
    save(pill(76, 76, 230), "menu/mute_panel.png")
    w, h = 380, 10
    track = Image.new("RGBA", (w, h), LINE2 + (0,))
    track.putalpha(mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=5 * s, fill=255)))
    save(track, "menu/vol_track.png")
    fill = hgrad((w, h), ACC, ACC2).convert("RGBA")
    fill.putalpha(mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=5 * s, fill=255)))
    save(fill, "menu/vol_fill.png")
    w, h = 40, 40
    def speaker_shape(d, s):
        d.rectangle([4 * s, 14 * s, 13 * s, 26 * s], fill=255)
        d.polygon([(13 * s, 14 * s), (24 * s, 5 * s), (24 * s, 35 * s), (13 * s, 26 * s)], fill=255)
    def speaker_on(d, s):
        speaker_shape(d, s)
        d.arc([20 * s, 10 * s, 34 * s, 30 * s], -50, 50, fill=255, width=int(2.6 * s))
        d.arc([22 * s, 4 * s, 40 * s, 36 * s], -50, 50, fill=255, width=int(2.6 * s))
    def speaker_off(d, s):
        speaker_shape(d, s)
        d.line([(28 * s, 13 * s), (38 * s, 27 * s)], fill=255, width=int(3 * s))
        d.line([(38 * s, 13 * s), (28 * s, 27 * s)], fill=255, width=int(3 * s))
    save(layer((w, h), TXT, mask_from((w, h), speaker_on)), "menu/vol_icon.png")
    save(layer((w, h), AMBER, mask_from((w, h), speaker_off)), "menu/mute_icon.png")
    # Luma TV 1.3.1: channel check progress bar (thick track + fill)
    w, h = 1200, 24
    rounded = mask_from((w, h), lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=12 * s, fill=255))
    track = Image.new("RGBA", (w, h), LINE + (0,))
    track.putalpha(rounded)
    save(track, "menu/check_track.png")
    bar = hgrad((w, h), ACC, ACC2).convert("RGBA")
    bar.putalpha(rounded)
    save(bar, "menu/check_fill.png")
    # Luma TV 1.4: selection bars for the TV guide and the full-width info lists
    for (w, h), name in (((1060, 96), "menu/sel_guide.png"), ((1720, 80), "menu/sel_item_full.png"), ((1060, 64), "menu/sel_config.png")):
        m = mask_from((w, h), lambda d, s, w=w, h=h: d.rounded_rectangle([0, 4 * s, w * s - 1, (h - 4) * s - 1], radius=16 * s, fill=255))
        pill = hgrad((w, h), ACC_D, ACC).convert("RGBA")
        pill.putalpha(m)
        save(pill, name)


def replace_screen(text, name, block):
    pat = re.compile(r'\t<screen name="%s"[^>]*>.*?\n\t</screen>\n' % re.escape(name), re.S)
    new, n = pat.subn(lambda m: block, text)
    if n != 1:
        sys.exit("screen %s replaced %d times" % (name, n))
    return new


def apply_skyq():
    make_sky_graphics()
    p = os.path.join(OUT, "skin_templates.xml")
    t = open(p, encoding="utf-8").read()
    t = replace_screen(t, "InfoBarTemplate", SKY_INFOBAR)
    t = replace_screen(t, "MenuTemplate", SKY_MENU)
    t = replace_screen(t, "ChannelSelectionTemplate", SKY_CHANNELS)
    open(p, "w", encoding="utf-8").write(t)
    p = os.path.join(OUT, "skin.xml")
    t = open(p, encoding="utf-8").read()
    t = replace_once(t, '<ePixmap alphatest="off" pixmap="infobar/hd.png" position="0,780" size="1920,300" zPosition="-1"/>',
                     '<ePixmap alphatest="off" pixmap="infobar/hd.png" position="0,760" size="1920,320" zPosition="-1"/>', "infobar backdrop")
    for name in MENU_SCREENS:
        pat = re.compile(r'(<screen\s+flags="wfNoBorder"\s+name="%s"\s+position="fill")>' % re.escape(name))
        t, n = pat.subn(r'\1 backgroundColor="transparent">', t)
        if n != 1:
            sys.exit("menu screen %s patched %d times" % (name, n))
    t = t.replace("<!-- NovaFHD %s:" % VERSION, "<!-- NovaFHD %s (Sky-style banner, menu and channel list):" % VERSION, 1)
    open(p, "w", encoding="utf-8").write(t)


if __name__ == "__main__" and "--skyq" in sys.argv:
    apply_skyq()
    print("applied Sky-style screens")
