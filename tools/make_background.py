#!/usr/bin/env python3
"""Luma TV's plain background: the start-up picture's blue gradient without the logo or "Starting up".

Usage: tools/make_background.py [bootlogo.png] [out.mvi]

The box shows it when no channel is playing (a new box has none yet), so the menus don't sit on top of
the start-up picture. Same format as the start-up picture: one MPEG-2 frame, 1920x1080, 25 fps.

The gradient is radial, so it is measured outside the logo and text, by distance from the centre, and
drawn again where the logo and text were.
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTENT = (480, 360, 1440, 800)  # logo, "Starting up" and the dots, with room to spare
FEATHER = 40  # pixels over which the redrawn part blends into the original


def make(base, out_mvi, out_png=None):
    im = np.asarray(Image.open(base).convert("RGB")).astype(np.float64)
    h, w, _ = im.shape
    if (w, h) != (1920, 1080):
        raise SystemExit("the base picture must be 1920x1080")
    y, x = np.mgrid[0:h, 0:w]
    r = np.sqrt(((x - w / 2.0) / (w / 2.0)) ** 2 + ((y - h / 2.0) / (h / 2.0)) ** 2)
    x0, y0, x1, y1 = CONTENT
    inside = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
    bins = np.linspace(0, r.max() + 1e-6, 600)
    which = np.digitize(r, bins)
    free = ~inside
    model = np.zeros_like(im)
    centres, colours = [], []
    for b in range(1, len(bins)):
        sel = free & (which == b)
        if sel.any():
            centres.append((bins[b - 1] + bins[b]) / 2.0)
            colours.append(im[sel].mean(axis=0))
    centres = np.array(centres)
    colours = np.array(colours)
    for c in range(3):
        model[..., c] = np.interp(r, centres, colours[:, c])
    error = np.abs(model[free] - im[free]).max()
    # blend: the model inside the logo box, the original outside, feathered at the edges
    dx = np.minimum(x - x0, x1 - 1 - x)
    dy = np.minimum(y - y0, y1 - 1 - y)
    weight = np.clip(np.minimum(dx, dy) / float(FEATHER), 0, 1) * inside
    out = im * (1 - weight[..., None]) + model * weight[..., None]
    picture = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))
    if out_png:
        picture.save(out_png)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "frame.png")
        picture.save(png)
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "format=yuv420p",
                               "-c:v", "mpeg2video", "-r", "25", "-frames:v", "1", "-q:v", "2",
                               "-aspect", "16:9", "-f", "mpeg2video", out_mvi])
    data = open(out_mvi, "rb").read()
    if data[:4] != b"\x00\x00\x01\xb3" or data[4:7] != bytes.fromhex("780438") or data[7] != 0x33:
        raise SystemExit("unexpected video header %s" % data[:8].hex())
    return len(data), error


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "boot", "bootlogo.png")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "luma", "plugin", "background.mvi")
    size, error = make(base, out, os.path.join(ROOT, "boot", "background.png"))
    print("%s: %d bytes (gradient fits the original to within %.1f levels outside the logo)" % (out, size, error))
