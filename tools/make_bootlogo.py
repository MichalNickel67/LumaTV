#!/usr/bin/env python3
"""LumaTV's start-up pictures: the logo, a progress bar and what the box is doing.

Usage: tools/make_bootlogo.py VERSION [plugin folder]

The box shows these while it starts, one after the other. Each is a single MPEG-2 frame, 1920x1080,
25 fps, like OpenPLi's own bootlogo.mvi, and is put on the screen with showiframe:

  bootlogo.mvi            10%  Starting the box...                  OpenPLi's boot script, early in start-up
  boot/backdrop.mvi       30%  Loading settings and channels...    OpenPLi's enigma2 start script
  boot/step_35..65     35-65%  Loading settings and channels...    boot/progress.sh, while enigma2 loads
  boot/step_70.mvi        70%  Loading plugins...                   its settings (stopping before it sets
                                                                    up the picture)
  boot/tv_90.mvi          90%  Starting the TV...                   LumaTV, once the plugins are loaded
  boot/ready_100.mvi     100%  Ready                                LumaTV, then a short pause before the
                                                                    first channel
  background.mvi          the plain background (no logo) for when no channel is playing
  boot/wait1.png          one see-through dot that stands in for OpenPLi's spinning wheel (its busy
                          sign, which would sit on top of the progress bar during start-up)

Every picture has the version in the bottom right corner.
"""
import math
import os
import subprocess
import sys
import tempfile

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

# OpenPLi shows the first two itself (bootlogo.sh at power-on, enigma2.sh as enigma2 starts); boot/progress.sh
# moves the bar from 35% to 70% while enigma2 loads its settings; Luma TV shows 90% and 100% once the
# plugins are loaded, just before the first channel.
STAGES = [("bootlogo.mvi", 10, u"Starting the box…"),
          ("boot/backdrop.mvi", 30, u"Loading settings and channels…")]
STAGES += [("boot/step_%d.mvi" % p, p, u"Loading settings and channels…") for p in range(35, 70, 5)]
STAGES += [("boot/step_70.mvi", 70, u"Loading plugins…"),
           ("boot/tv_90.mvi", 90, u"Starting the TV…"),
           ("boot/ready_100.mvi", 100, u"Ready")]


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def background():
    """Deep navy, lighter behind the logo, with a faint blue glow."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / 1150.0) ** 2 + ((y - LOGO_Y - 40) / 760.0) ** 2)
    t = np.clip(r, 0, 1) ** 1.35
    inner, outer = np.array((26, 40, 80), np.float32), np.array((8, 13, 26), np.float32)
    img = inner[None, None, :] * (1 - t[..., None]) + outer[None, None, :] * t[..., None]
    glow = np.exp(-(((x - W / 2) / 520.0) ** 2 + ((y - LOGO_Y) / 300.0) ** 2))
    img += glow[..., None] * np.array((10, 34, 60), np.float32) * 0.55
    # a little noise so the gradient doesn't band once it's an MPEG-2 frame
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


def frame(version, percent=None, status=None, plain=False):
    img = Image.fromarray(background(), "RGB").convert("RGBA")
    if plain:
        return img.convert("RGB")
    d = ImageDraw.Draw(img)
    logo(img, d)
    d = ImageDraw.Draw(img)
    surface, ctx = cairo_layer()
    progress(ctx, percent)
    img.alpha_composite(layer_to_image(surface))
    d = ImageDraw.Draw(img)
    text = font("Roboto-Regular.ttf", 32)
    pct = font("Roboto-Medium.ttf", 32)
    d.text((BAR_X0, TEXT_BASELINE), status, font=text, fill=GREY, anchor="ls")
    d.text((BAR_X1, TEXT_BASELINE), u"%d%%" % percent, font=pct, fill=SOFT, anchor="rs")
    version_mark(d, version)
    return img.convert("RGB")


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


def make(version, folder, previews=None):
    os.makedirs(os.path.join(folder, "boot"), exist_ok=True)
    sizes = {}
    for name, percent, status in STAGES:
        img = frame(version, percent, status)
        sizes[name] = to_mvi(img, os.path.join(folder, name))
        if previews:
            img.save(os.path.join(previews, os.path.basename(name).replace(".mvi", ".png")))
    plain = frame(version, plain=True)
    sizes["background.mvi"] = to_mvi(plain, os.path.join(folder, "background.mvi"))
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
    print("%d pictures, %d bytes in all, version %s" % (len(sizes), sum(sizes.values()), version))
