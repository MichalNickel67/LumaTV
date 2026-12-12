#!/usr/bin/env python3
"""LumaTV's start-up screen: the logo, a progress bar and what the box is doing.

Usage: tools/make_bootlogo.py VERSION [plugin folder]

Two kinds of picture. OpenPLi itself shows the first two through the video decoder with showiframe
(single MPEG-2 frames, 1920x1080, 25 fps, like its own bootlogo.mvi). Everything after that is drawn on
the on-screen display layer by boot/progress.py: on the Zgemma boxes every new picture through the
decoder blanks the screen for about a second, and the decoder mustn't be touched while enigma2 sets
up the picture, but the display layer can change as often as it likes.

  bootlogo.mvi        the logo, 10%, "Starting the box..."   OpenPLi's bootlogo.sh, at power-on
  boot/backdrop.mvi   the logo alone                          OpenPLi's enigma2.sh, as enigma2 starts
  boot/bar.pack       10% ... 100%                            boot/progress.py, on the display layer
                      the bar, its percentage and what the box is doing, on a transparent strip of
                      rows 620-719 the full 1920 pixels wide, as raw 32-bit BGRA (zlib), the way
                      enigma2 itself would draw them into /dev/fb0: over the backdrop they make the
                      whole screen
  background.mvi      the plain background (no logo) for when no channel is playing
  boot/wait1.png      one see-through dot that stands in for OpenPLi's spinning wheel (its busy
                      sign, which would sit on top of the progress bar during start-up)

The pictures have the version in the bottom right corner.
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zlib

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "NovaFHD", "fonts")
W, H = 1920, 1080

INK = (242, 245, 250)        # the white of "Luma"
CYAN = (34, 195, 238)        # "TV", the moon's top, the bar's start
BLUE = (59, 130, 246)        # the moon's bottom, the bar's end
GREY = (163, 174, 194)       # status text and version
SOFT = (214, 222, 235)       # the percentage

LOGO_Y = 455                 # centre line of the moon and the name
BAR_X0, BAR_X1, BAR_Y, BAR_H = 660, 1260, 640, 10
TEXT_BASELINE = 704

STRIP_Y, STRIP_H = 620, 100  # the rows boot/progress.py writes (the bar, its glow and the text under it)


def status_for(percent):
    """What the box is doing at this point of the bar (boot/progress.py carries on from the bootlogo's
    10% up to 90% by time, then to 100% once Luma TV says the plugins are loaded)."""
    if percent < 30:
        return u"Starting the box…"
    if percent < 65:
        return u"Loading settings and channels…"
    if percent < 90:
        return u"Loading plugins…"
    if percent < 100:
        return u"Starting the TV…"
    return u"Ready"


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def background(noise=True):
    """Deep navy, lighter behind the logo, with a faint blue glow."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / 1150.0) ** 2 + ((y - LOGO_Y - 40) / 760.0) ** 2)
    t = np.clip(r, 0, 1) ** 1.35
    inner, outer = np.array((26, 40, 80), np.float32), np.array((8, 13, 26), np.float32)
    img = inner[None, None, :] * (1 - t[..., None]) + outer[None, None, :] * t[..., None]
    glow = np.exp(-(((x - W / 2) / 520.0) ** 2 + ((y - LOGO_Y) / 300.0) ** 2))
    img += glow[..., None] * np.array((10, 34, 60), np.float32) * 0.55
    # a little noise so the gradient doesn't band once it's an MPEG-2 frame
    if noise:
        rng = np.random.default_rng(7)
        img += rng.normal(0, 0.9, img.shape).astype(np.float32)
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def cairo_layer():
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    return surface, cairo.Context(surface)


def layer_to_image(surface):
    """cairo's premultiplied BGRA to a straight RGBA Pillow image."""
    buf = np.frombuffer(surface.get_data(), np.uint8).reshape(H, surface.get_stride() // 4, 4)[:, :W]
    b, g, r, a = [buf[..., i].astype(np.float32) for i in range(4)]
    alpha = np.maximum(a, 1) / 255.0
    rgba = np.dstack([np.clip(r / alpha, 0, 255), np.clip(g / alpha, 0, 255), np.clip(b / alpha, 0, 255), a]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def moon(ctx, cx, cy, radius):
    """The crescent: a disc with an offset disc taken out, cyan at the top to blue at the bottom."""
    ctx.push_group()
    grad = cairo.LinearGradient(cx - radius, cy - radius, cx + radius * 0.4, cy + radius)
    grad.add_color_stop_rgb(0, *[c / 255.0 for c in CYAN])
    grad.add_color_stop_rgb(1, *[c / 255.0 for c in BLUE])
    ctx.set_source(grad)
    ctx.arc(cx, cy, radius, 0, 2 * math.pi)
    ctx.fill()
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    ctx.arc(cx + radius * 0.46, cy - radius * 0.30, radius * 0.80, 0, 2 * math.pi)
    ctx.fill()
    ctx.set_operator(cairo.OPERATOR_OVER)
    ctx.pop_group_to_source()
    ctx.paint()


def rounded_bar(ctx, x0, y0, x1, y1):
    r = (y1 - y0) / 2.0
    ctx.new_path()
    ctx.arc(x0 + r, y0 + r, r, math.pi / 2, 3 * math.pi / 2)
    ctx.arc(x1 - r, y0 + r, r, -math.pi / 2, math.pi / 2)
    ctx.close_path()


def progress(ctx, percent):
    y0, y1 = BAR_Y - BAR_H / 2.0, BAR_Y + BAR_H / 2.0
    rounded_bar(ctx, BAR_X0, y0, BAR_X1, y1)
    ctx.set_source_rgba(1, 1, 1, 0.10)
    ctx.fill()
    end = BAR_X0 + (BAR_X1 - BAR_X0) * percent / 100.0
    if end - BAR_X0 < BAR_H:
        end = BAR_X0 + BAR_H
    grad = cairo.LinearGradient(BAR_X0, 0, BAR_X1, 0)
    grad.add_color_stop_rgb(0, *[c / 255.0 for c in CYAN])
    grad.add_color_stop_rgb(1, *[c / 255.0 for c in BLUE])
    # soft glow under the filled part
    for spread, alpha in ((14, 0.05), (9, 0.08), (5, 0.12)):
        rounded_bar(ctx, BAR_X0 - spread / 2.0, y0 - spread / 2.0, end + spread / 2.0, y1 + spread / 2.0)
        ctx.set_source_rgba(CYAN[0] / 255.0, CYAN[1] / 255.0, CYAN[2] / 255.0, alpha)
        ctx.fill()
    rounded_bar(ctx, BAR_X0, y0, end, y1)
    ctx.set_source(grad)
    ctx.fill()


def logo(img, d):
    """The moon and "LumaTV" (one word), centred together."""
    name = font("Roboto-Bold.ttf", 156)
    w_luma = d.textlength(u"Luma", font=name)
    w_tv = d.textlength(u"TV", font=name)
    radius, gap = 80, 46
    total = 2 * radius + gap + w_luma + w_tv
    x = (W - total) / 2.0
    surface, ctx = cairo_layer()
    # halo behind the moon
    halo = cairo.RadialGradient(x + radius, LOGO_Y, 0, x + radius, LOGO_Y, radius * 2.3)
    halo.add_color_stop_rgba(0, CYAN[0] / 255.0, CYAN[1] / 255.0, CYAN[2] / 255.0, 0.16)
    halo.add_color_stop_rgba(1, CYAN[0] / 255.0, CYAN[1] / 255.0, CYAN[2] / 255.0, 0)
    ctx.set_source(halo)
    ctx.paint()
    moon(ctx, x + radius, LOGO_Y, radius)
    img.alpha_composite(layer_to_image(surface))
    # the name, vertically centred on the moon: cap height of Roboto is ~0.711 em
    baseline = LOGO_Y + 0.711 * 156 / 2.0
    tx = x + 2 * radius + gap
    d.text((tx, baseline), u"Luma", font=name, fill=INK, anchor="ls")
    d.text((tx + w_luma, baseline), u"TV", font=name, fill=CYAN, anchor="ls")


def version_mark(d, version):
    label = font("Roboto-Medium.ttf", 34)
    small = font("Roboto-Regular.ttf", 34)
    right, baseline = 1824, 1004
    number = u"version %s" % version
    w_number = d.textlength(number, font=small)
    w_name = d.textlength(u"LumaTV  ", font=label)
    d.text((right - w_number, baseline), number, font=small, fill=GREY, anchor="ls")
    d.text((right - w_number - w_name, baseline), u"LumaTV", font=label, fill=CYAN, anchor="ls")


def bar_layer(percent):
    """The bar, its percentage and what the box is doing, on transparency (straight RGBA, full screen)."""
    surface, ctx = cairo_layer()
    progress(ctx, percent)
    layer = layer_to_image(surface)
    text = font("Roboto-Regular.ttf", 32)
    pct = font("Roboto-Medium.ttf", 32)
    for words, face, colour, x, anchor in ((status_for(percent), text, GREY, BAR_X0, "ls"),
                                            (u"%d%%" % percent, pct, SOFT, BAR_X1, "rs")):
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).text((x, TEXT_BASELINE), words, font=face, fill=255, anchor=anchor)
        ink = Image.new("RGBA", (W, H), colour + (0,))
        ink.putalpha(mask)
        layer.alpha_composite(ink)
    return layer


def frame(version, percent=None, plain=False):
    """A whole picture: the background, the logo (unless plain), the bar if there's a percent."""
    img = Image.fromarray(background(), "RGB").convert("RGBA")
    if plain:
        return img.convert("RGB")
    d = ImageDraw.Draw(img)
    logo(img, d)
    if percent is not None:
        img.alpha_composite(bar_layer(percent))
    d = ImageDraw.Draw(img)
    version_mark(d, version)
    return img.convert("RGB")


_cache = {}


def track_cover():
    """How much of each pixel of the strip the bar's track covers (0-1): 1 inside it, soft at its edge."""
    if "track" not in _cache:
        surface, ctx = cairo_layer()
        rounded_bar(ctx, BAR_X0, BAR_Y - BAR_H / 2.0, BAR_X1, BAR_Y + BAR_H / 2.0)
        ctx.set_source_rgba(1, 1, 1, 1)
        ctx.fill()
        surface.flush()
        buf = np.frombuffer(surface.get_data(), np.uint8).reshape(H, surface.get_stride() // 4, 4)[:, :W]
        _cache["track"] = buf[STRIP_Y:STRIP_Y + STRIP_H, :, 3:4].astype(np.float64) / 255.0
    return _cache["track"]


def strip(percent):
    """The rows boot/progress.py writes into /dev/fb0 for this percent, compressed: raw BGRA (enigma2 keeps
    0xAARRGGBB, 255 = solid, little-endian). Boxes differ in how they mix what's half see-through with
    the picture under it, so as little as possible is: the whole track is solid, worked out over the
    backdrop's own colours there, like the bar itself and the cores of the letters. Only the glow and the
    soft edges stay see-through, with the colour multiplied by the alpha the way enigma2's own blending
    (gpixmap.cpp: colour += (src - colour) * alpha / 256) leaves it on a cleared screen: at worst the glow
    is a little fainter, never a bright halo."""
    if "under" not in _cache:  # what the backdrop has under the strip
        _cache["under"] = background(noise=False)[STRIP_Y:STRIP_Y + STRIP_H].astype(np.float64)
    layer = np.asarray(bar_layer(percent))[STRIP_Y:STRIP_Y + STRIP_H].astype(np.float64)
    a = layer[..., 3:4] / 255.0
    rgb = layer[..., :3]
    seen = rgb * a + _cache["under"] * (1 - a)  # what it should look like over the backdrop
    t = track_cover()
    colour = (rgb * a) * (1 - t) + seen * t
    alpha = a * (1 - t) + t
    bgra = np.concatenate([colour[..., ::-1], alpha * 255.0], axis=-1)
    return zlib.compress(np.clip(bgra + 0.5, 0, 255).astype(np.uint8).tobytes(), 9)


def to_mvi(img, out):
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "frame.png")
        img.save(png)
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "format=yuv420p",
                               "-c:v", "mpeg2video", "-r", "25", "-frames:v", "1", "-q:v", "2",
                               "-aspect", "16:9", "-f", "mpeg2video", out])
    data = open(out, "rb").read()
    # MPEG-2 sequence header: 1920 x 1080, 16:9, 25 fps
    if data[:4] != b"\x00\x00\x01\xb3" or data[4:7] != bytes.fromhex("780438") or data[7] != 0x33:
        raise SystemExit("unexpected video header %s" % data[:8].hex())
    return len(data)


def pack(strips):
    """All the strips in one file, boot/bar.pack: a line "LUMABAR 1", a line of "percent:offset:length"
    (offsets from the end of that line), then each strip zlib-compressed."""
    index, data, at = [], [], 0
    for percent, blob in strips:
        index.append("%d:%d:%d" % (percent, at, len(blob)))
        data.append(blob)
        at += len(blob)
    return ("LUMABAR 1\n%s\n" % " ".join(index)).encode("ascii") + b"".join(data)


def make(version, folder, previews=None):
    os.makedirs(os.path.join(folder, "boot"), exist_ok=True)
    shutil.rmtree(os.path.join(folder, "boot", "osd"), ignore_errors=True)  # 1.4.14's first builds
    sizes = {}
    pictures = (("bootlogo.mvi", frame(version, 10)), ("boot/backdrop.mvi", frame(version)),
                ("background.mvi", frame(version, plain=True)))
    for name, img in pictures:
        sizes[name] = to_mvi(img, os.path.join(folder, name))
        if previews:
            img.save(os.path.join(previews, os.path.basename(name).replace(".mvi", ".png")))
    data = pack([(percent, strip(percent)) for percent in range(10, 101)])
    with open(os.path.join(folder, "boot", "bar.pack"), "wb") as f:
        f.write(data)
    sizes["boot/bar.pack"] = len(data)
    if previews:  # what the screen looks like: the backdrop with the bar drawn over it
        backdrop = frame(version).convert("RGBA")
        for percent in (10, 30, 60, 85, 95, 100):
            over = backdrop.copy()
            over.alpha_composite(bar_layer(percent))
            over.convert("RGB").save(os.path.join(previews, "screen_%d.png" % percent))
    Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(os.path.join(folder, "boot", "wait1.png"))
    return sizes


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    version = sys.argv[1]
    folder = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "luma", "plugin")
    previews = os.path.join(ROOT, "boot", "frames")
    os.makedirs(previews, exist_ok=True)
    sizes = make(version, folder, previews)
    print("%d files, %d bytes in all, version %s" % (len(sizes), sum(sizes.values()), version))
