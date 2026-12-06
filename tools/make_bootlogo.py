#!/usr/bin/env python3
"""Luma TV start-up picture with the version in the bottom right corner.

Usage: tools/make_bootlogo.py VERSION [base.png] [out.mvi]

The box shows /usr/share/bootlogo.mvi while it starts: a single MPEG-2 frame, 1920x1080, 25 fps
(the same format as OpenPLi's own). The plugin copies its bootlogo.mvi there at every start, so a
new version's picture shows from the next time the box starts.
"""
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONT = os.path.join(ROOT, "NovaFHD", "fonts", "Roboto-Regular.ttf")
FONT_MEDIUM = os.path.join(ROOT, "NovaFHD", "fonts", "Roboto-Medium.ttf")


def make(version, base, out_mvi, out_png=None):
    im = Image.open(base).convert("RGB")
    if im.size != (1920, 1080):
        raise SystemExit("the base picture must be 1920x1080")
    d = ImageDraw.Draw(im)
    label = ImageFont.truetype(FONT_MEDIUM, 34)
    small = ImageFont.truetype(FONT, 34)
    # bottom right, inside the 5% safe area that TVs which zoom in still show
    right, baseline = 1824, 1004
    number = "version %s" % version
    w_number = d.textlength(number, font=small)
    w_name = d.textlength("Luma TV  ", font=label)
    d.text((right - w_number, baseline), number, font=small, fill=(163, 174, 194), anchor="ls")
    d.text((right - w_number - w_name, baseline), "Luma TV", font=label, fill=(34, 195, 238), anchor="ls")
    if out_png:
        im.save(out_png)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "frame.png")
        im.save(png)
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "format=yuv420p",
                               "-c:v", "mpeg2video", "-r", "25", "-frames:v", "1", "-q:v", "2",
                               "-aspect", "16:9", "-f", "mpeg2video", out_mvi])
    data = open(out_mvi, "rb").read()
    # MPEG-2 sequence header: 1920 x 1080, 16:9, 25 fps
    if data[:4] != b"\x00\x00\x01\xb3" or data[4:7] != bytes.fromhex("780438") or data[7] != 0x33:
        raise SystemExit("unexpected video header %s" % data[:8].hex())
    return len(data)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    version = sys.argv[1]
    base = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "boot", "bootlogo.png")
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "luma", "plugin", "bootlogo.mvi")
    size = make(version, base, out, os.path.join(ROOT, "boot", "bootlogo_%s.png" % version))
    print("%s: %d bytes, version %s" % (out, size, version))
