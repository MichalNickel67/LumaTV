#!/usr/bin/env python3
"""Build Luma TV's channel logo pack for Hot Bird 13E from the picons project.

Every logo becomes a 220x132 picture: the logo is fitted (never stretched) onto a
rounded tile - light for normal logos, dark for white ones - so all logos look the
same size and stay readable on Luma TV's dark screens.

Source: github.com/picons/picons (GPL-3.0). Usage:
  make_logo_pack.py <picons checkout>/build-source/logos <srp.index> <output folder>
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import time

from PIL import Image, ImageDraw

W, H = 220, 132
LIGHT_TILE = (240, 243, 248, 255)
DARK_TILE = (30, 42, 72, 255)
S = 4  # supersampling for the rounded corners


def render(path):
    if path.endswith(".svg"):
        out = subprocess.run(["rsvg-convert", "-w", "1000", "-a", path], capture_output=True, timeout=60)
        if out.returncode or not out.stdout:
            return None
        return Image.open(io.BytesIO(out.stdout)).convert("RGBA")
    return Image.open(path).convert("RGBA")


def trim(im):
    box = im.getchannel("A").point(lambda a: 255 if a > 12 else 0).getbbox()
    return im.crop(box) if box else None


def lightness(im):
    """Average brightness (0-1) of the visible part of the logo."""
    small = im.copy()
    small.thumbnail((200, 200))
    total = weight = 0.0
    for r, g, b, a in small.getdata():
        if a > 40:
            w = a / 255.0
            total += w * (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
            weight += w
    return total / weight if weight else 0.5


def opaque(im):
    return im.getchannel("A").getextrema()[0] > 250


def tile(color):
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle([3 * S, 3 * S, (W - 3) * S - 1, (H - 3) * S - 1], radius=18 * S, fill=color)
    return big.resize((W, H), Image.LANCZOS)


def make(path):
    im = render(path)
    if im is None:
        return None
    im = trim(im)
    if im is None:
        return None
    full = opaque(im)
    dark_logo = not full and lightness(im) > 0.78  # white or very light logo: needs a dark tile
    base = tile(DARK_TILE if dark_logo else LIGHT_TILE)
    pad_x, pad_y = (10, 8) if full else (22, 16)
    box_w, box_h = W - 2 * pad_x, H - 2 * pad_y
    scale = min(box_w / im.width, box_h / im.height)
    size = (max(1, int(im.width * scale + 0.5)), max(1, int(im.height * scale + 0.5)))
    logo = im.resize(size, Image.LANCZOS)
    if full:  # the logo brings its own background: round its corners too
        mask = Image.new("L", (size[0] * S, size[1] * S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] * S - 1, size[1] * S - 1], radius=12 * S, fill=255)
        logo.putalpha(mask.resize(size, Image.LANCZOS))
    base.alpha_composite(logo, ((W - size[0]) // 2, (H - size[1]) // 2))
    out = io.BytesIO()
    base.quantize(colors=200, method=Image.Quantize.FASTOCTREE).save(out, "PNG", optimize=True)
    return out.getvalue()


def pick(files, name):
    """The default logo (made for light backgrounds) if there is one, otherwise a variant."""
    options = [f for f in files if f.startswith(name + ".")]
    rank = {"default.svg": 0, "default.png": 1, "light.svg": 2, "light.png": 3, "dark.svg": 4, "dark.png": 5}
    options.sort(key=lambda f: rank.get(f[len(name) + 1:], 9))
    return options[0] if options else None


def main():
    src, index_file, out = sys.argv[1:4]
    files = os.listdir(src)
    index = {}
    for line in open(index_file, encoding="utf-8"):
        line = line.strip()
        if "=" not in line:
            continue
        key, name = line.split("=", 1)
        parts = key.split("_")
        if len(parts) == 4 and len(parts[3]) == 6 and parts[3].upper().startswith("82"):
            index[key.upper()] = name
    names = sorted(set(index.values()))
    os.makedirs(out, exist_ok=True)
    made, failed = {}, []
    for i, name in enumerate(names):
        f = pick(files, name)
        data = make(os.path.join(src, f)) if f else None
        if data:
            made[name] = data
        else:
            failed.append(name)
        if i % 200 == 0:
            print(i, len(names), flush=True)
    keys = {k: v for k, v in index.items() if v in made}
    pack = os.path.join(out, "lumatv-logos-13e.tar.gz")
    with tarfile.open(pack, "w:gz") as tar:
        def add(name, data):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = int(time.time())
            tar.addfile(info, io.BytesIO(data))
        add("index.txt", ("\n".join("%s=%s" % kv for kv in sorted(keys.items())) + "\n").encode("utf-8"))
        for name, data in sorted(made.items()):
            add("logos/%s.png" % name, data)
    import hashlib
    digest = hashlib.sha256(open(pack, "rb").read()).hexdigest()
    meta = {"version": time.strftime("%Y-%m-%d"), "channels": len(keys), "logos": len(made), "bytes": os.path.getsize(pack), "sha256": digest,
            "source": "https://github.com/picons/picons (GPL-3.0)"}
    json.dump(meta, open(os.path.join(out, "pack.json"), "w"), indent=1)
    print(json.dumps(meta), "failed:", len(failed), failed[:20])


if __name__ == "__main__":
    main()
