#!/usr/bin/env python3
"""Write version.json for the box's updater from the files in skin/ and plugin/.

Usage: tools/make_manifest.py VERSION "Notes shown on the TV"

The notes are what boxes on 1.4.3 or older show when offering the update; newer boxes list the
titles of all the versions they're missing (from "history") instead.

Every file under skin/ is copied into /usr/share/enigma2/LumaTV on the box and every file
under plugin/ into the plugin folder. The box checks each file's SHA-256 before it writes
anything, so run this after the last change to those folders.
"""
import datetime
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def files(folder, base):
    out = []
    top = os.path.join(ROOT, folder)
    for here, dirs, names in os.walk(top):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(names):
            if name.endswith((".pyc", ".pyo")) or name.startswith("."):
                continue
            path = os.path.join(here, name)
            rel = os.path.relpath(path, top).replace(os.sep, "/")
            with open(path, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            out.append({"src": "%s/%s" % (folder, rel), "dest": rel, "base": base, "sha256": digest})
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    version, notes = sys.argv[1], sys.argv[2]
    with open(os.path.join(ROOT, "plugin", "changelog.json")) as f:
        changelog = json.load(f)
    if not changelog or changelog[0].get("version") != version:
        sys.exit("plugin/changelog.json should start with version %s" % version)
    manifest = {
        "name": "Luma TV",
        "version": version,
        "date": datetime.date.today().isoformat(),
        "notes": notes,
        # every version with its title, newest first: an update goes straight to the newest version,
        # and the box lists the ones it brings that it hasn't had yet
        "history": [{"version": e["version"], "title": e.get("title", "")} for e in changelog[:30]],
        # the USB download; it can be a version or two behind, the box updates itself once online
        "package": "releases/LumaTV-USB-install.zip",
        "files": files("skin", "skin") + files("plugin", "plugin"),
    }
    with open(os.path.join(ROOT, "version.json"), "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("version.json: %s, %d files" % (version, len(manifest["files"])))


if __name__ == "__main__":
    main()
