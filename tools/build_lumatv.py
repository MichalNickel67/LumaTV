#!/usr/bin/env python3
"""Build Luma TV: skin (base + overlay) and updater plugin, packaged as one .ipk.
Usage: build_lumatv.py VERSION"""
import hashlib, os, re, shutil, subprocess, sys, tarfile
from PIL import Image, ImageDraw, ImageFont

BUILD = "/home/claude/build"
VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.0.0"
NOVA = os.path.join(BUILD, "NovaFHD")
LUMA = os.path.join(BUILD, "luma")
PKG = os.path.join(BUILD, "pkg_luma")
SKIN = os.path.join(PKG, "data/usr/share/enigma2/LumaTV")
PLUG = os.path.join(PKG, "data/usr/lib/enigma2/python/Plugins/Extensions/LumaTV")

subprocess.check_call([sys.executable, "tools/make_bootlogo.py", VERSION], cwd=BUILD, stdout=subprocess.DEVNULL)  # version in the corner
subprocess.check_call([sys.executable, "tools/build_nova.py"], cwd=BUILD, stdout=subprocess.DEVNULL)
subprocess.check_call([sys.executable, "tools/build_nova.py", "--skyq"], cwd=BUILD, stdout=subprocess.DEVNULL)
subprocess.check_call([sys.executable, "tools/make_switches.py", NOVA], cwd=BUILD, stdout=subprocess.DEVNULL)  # on/off switches

shutil.rmtree(PKG, ignore_errors=True)
shutil.copytree(NOVA, SKIN)
for _f in ("README-NovaFHD.txt",):
    if os.path.exists(os.path.join(SKIN, _f)):
        os.remove(os.path.join(SKIN, _f))
os.rename(os.path.join(SKIN, "skin.xml"), os.path.join(SKIN, "skin_base.xml"))
p = os.path.join(SKIN, "skin_base.xml")
t = open(p, encoding="utf-8").read()
t, n = re.subn(r"<!-- NovaFHD 2\.0[^\n]*-->", "<!-- Luma TV base: modern re-theme of PLi-FullNightHD (palette, Roboto fonts, flat graphics, TV-style banner, menu and channel list). Layouts and credits above belong to the original authors. -->", t, count=1)
assert n == 1
open(p, "w", encoding="utf-8").write(t)
p = os.path.join(SKIN, "skin_templates.xml")
t = open(p, encoding="utf-8").read().replace("<!-- NovaFHD 2: ", "<!-- Luma TV: ")
open(p, "w", encoding="utf-8").write(t)
shutil.copy(os.path.join(LUMA, "skin/skin.xml"), os.path.join(SKIN, "skin.xml"))
open(os.path.join(SKIN, "version.txt"), "w").write(VERSION + "\n")
open(os.path.join(SKIN, "README-LumaTV.txt"), "w").write(
    "Luma TV %s - a modern TV-style skin for OpenPLi 8.3, 9.1, 9.2 and 10\n"
    "Switch on: Menu > Setup > System > GUI Settings > GUI Skin > LumaTV\n"
    "Updates:   Menu > Setup > Luma TV (GitHub or USB stick). The box also asks at start-up when GitHub has a newer version.\n"
    "Undo:      pick PLi-FullNightHD in the GUI Skin menu.\n\n"
    "skin.xml holds the Luma TV changes and loads skin_base.xml (the full skin) first.\n"
    "Credits: layouts based on PLi-FullNightHD (PLi-HD1, based on Magic_HD_Shadow_MiniTV by Vali).\n"
    "Fonts: Roboto (SIL Open Font License, see fonts/OFL-Roboto.txt).\n" % VERSION)

font = lambda w, s: ImageFont.truetype(os.path.join(SKIN, "fonts/Roboto-%s.ttf" % w), s)
prev = Image.new("RGB", (280, 210), (10, 15, 28))
shot = Image.open(os.path.join(BUILD, "previews/v2_menu.png")).convert("RGB").resize((280, 158), Image.LANCZOS)
prev.paste(shot, (0, 0))
d = ImageDraw.Draw(prev)
d.text((140, 184), "Luma TV", font=font("Medium", 24), fill=(242, 245, 250), anchor="mm")
prev.save(os.path.join(SKIN, "prev.png"), optimize=True)

os.makedirs(PLUG)
for f in ("plugin.py", "__init__.py", "free_channels.txt", "countries.json", "changelog.json", "bootlogo.mvi", "background.mvi"):
    shutil.copy(os.path.join(LUMA, "plugin", f), os.path.join(PLUG, f))
shutil.copytree(os.path.join(LUMA, "plugin", "icons"), os.path.join(PLUG, "icons"))
shutil.copytree(os.path.join(LUMA, "plugin", "boot"), os.path.join(PLUG, "boot"))  # start-up screen (make_bootlogo.py)
icon = Image.new("RGBA", (150, 60), (0, 0, 0, 0))
d = ImageDraw.Draw(icon)
d.rounded_rectangle([0, 0, 149, 59], radius=12, fill=(21, 30, 51, 255))
d.text((75, 30), "Luma TV", font=font("Bold", 26), fill=(141, 184, 255, 255), anchor="mm")
icon.save(os.path.join(PLUG, "plugin.png"), optimize=True)

ctrl = os.path.join(PKG, "control")
os.makedirs(ctrl)
open(os.path.join(ctrl, "control"), "w").write(
    "Package: enigma2-plugin-skins-lumatv\nVersion: %s\n"
    "Description: Luma TV - modern TV-style skin with GitHub/USB updater\n"
    "Section: base\nPriority: optional\nMaintainer: Michal Nickel\nArchitecture: all\nSource: https://github.com/MichalNickel67/LumaTV\n" % VERSION)
open(os.path.join(PKG, "debian-binary"), "w").write("2.0\n")

def tgz(name, root, arc):
    def reset(ti):
        ti.uid = ti.gid = 0; ti.uname = ti.gname = "root"
        return ti
    with tarfile.open(os.path.join(PKG, name), "w:gz", format=tarfile.GNU_FORMAT) as t:
        t.add(root, arcname=arc, filter=reset)

tgz("control.tar.gz", ctrl, ".")
tgz("data.tar.gz", os.path.join(PKG, "data"), ".")
out = os.path.join(BUILD, "lumatv_%s_all.ipk" % VERSION)
if os.path.exists(out):
    os.remove(out)
subprocess.check_call(["ar", "rc", out, "debian-binary", "control.tar.gz", "data.tar.gz"], cwd=PKG)
print(out, os.path.getsize(out), hashlib.sha256(open(out, "rb").read()).hexdigest()[:16])
