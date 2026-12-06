#!/usr/bin/env python3
"""Draw Luma TV's on/off switches (menu/switch_on.png, menu/switch_off.png) for yes/no settings,
and the rounded LOCKED badge of the info bar (menu/badge_locked.png: OpenPLi 8 has no cornerRadius).

Usage: tools/make_switches.py FOLDER [FOLDER...]   (each a skin folder; menu/ is created)
"""
import os
import sys
from PIL import Image, ImageDraw

W, H = 68, 36          # fits the 45 px rows of OpenPLi's setup screens and the 64 px rows of Luma's
S = 4                  # drawn 4x bigger, then scaled down for smooth edges
ON_TRACK = (61, 123, 255, 255)     # accent blue
OFF_TRACK = (38, 50, 78, 255)      # the skin's line colour
OFF_EDGE = (74, 88, 120, 255)
KNOB_ON = (255, 255, 255, 255)
KNOB_OFF = (163, 174, 194, 255)


def switch(on):
    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = H * S // 2
    if on:
        d.rounded_rectangle((0, 0, W * S - 1, H * S - 1), r, fill=ON_TRACK)
    else:
        d.rounded_rectangle((0, 0, W * S - 1, H * S - 1), r, fill=OFF_EDGE)
        d.rounded_rectangle((2 * S, 2 * S, W * S - 1 - 2 * S, H * S - 1 - 2 * S), r - 2 * S, fill=OFF_TRACK)
    knob = (H - 8) * S
    x = (W - H + 4) * S if on else 4 * S
    d.ellipse((x, 4 * S, x + knob, 4 * S + knob), fill=KNOB_ON if on else KNOB_OFF)
    return img.resize((W, H), Image.LANCZOS)


BADGE = (132, 32, 8, (245, 158, 11, 255))  # width, height, corner radius, #F59E0B


def badge():
    w, h, r, colour = BADGE
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w * S - 1, h * S - 1), r * S, fill=colour)
    return img.resize((w, h), Image.LANCZOS)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for folder in sys.argv[1:]:
        os.makedirs(os.path.join(folder, "menu"), exist_ok=True)
        for on, name in ((True, "switch_on.png"), (False, "switch_off.png")):
            switch(on).save(os.path.join(folder, "menu", name), optimize=True)
        badge().save(os.path.join(folder, "menu", "badge_locked.png"), optimize=True)
        print("switches and badge written to", os.path.join(folder, "menu"))


if __name__ == "__main__":
    main()
