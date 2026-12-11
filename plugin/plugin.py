# -*- coding: utf-8 -*-
#
# Luma TV for OpenPLi (Enigma2), Python 2 and 3.
#
# - Home menu on the MENU button, TV guide on the GUIDE button.
# - Channel check: tunes every channel once and records whether it plays free,
#   is locked (paid), shows nothing ("empty", like data channels) or doesn't work
#   ("service not found"), and which language its sound is in. Lists then only
#   show channels that play. While you watch, a channel that has changed (a free
#   window ending, say) is noticed and the lists follow.
# - Countries with flags in one list (Polska and English first, then Europe, then
#   the rest), built from the checked free channels with the rules in
#   countries.json and written as normal channel lists. Small countries hold
#   their channels directly; big ones have categories.
# - Hide any channel by hand; hidden channels can be brought back.
# - Channel logos: Luma TV's logo pack (tiles made from the picons project,
#   github.com/picons/picons), or copied from another box on the network.
# - About this box, What's new (changelog.json), match the TV's picture size.
# - Network & Wi-Fi: the Wi-Fi network, signal and IP address; pick a network, set a fixed IP, test.
# - Every screen opens through open_screen(): if one fails to build, the screen underneath is woken
#   again (enigma2 would otherwise leave the remote dead).
# - Luma TV start-up picture instead of OpenPLi's (the original is kept and put back if
#   it's switched off).
# - Fit to screen for TVs that zoom in and cut off the edges.
# - Updates from GitHub (offered when you're watching TV, never forced) or a USB stick, shown on their
#   own screen: downloading and installing with progress bars, then a question about restarting.
#
# GitHub updates are described by version.json in the repo. Every file is
# downloaded and checked against its sha256 before anything is written, and
# files can only be written inside the Luma TV skin and plugin folders.
#
from __future__ import print_function

import base64
import hashlib
import io
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tarfile
import threading
import time

try:  # Python 3 (OpenPLi 9)
	from urllib.request import Request, urlopen
	from urllib.parse import quote
	from urllib.error import HTTPError
	from shlex import quote as shell_quote
except ImportError:  # Python 2 (OpenPLi 8)
	from urllib2 import Request, urlopen, HTTPError
	from urllib import quote
	from pipes import quote as shell_quote

from twisted.internet import threads

from enigma import eDVBDB, eServiceReference, eTimer, iServiceInformation

from Components.ActionMap import ActionMap
from Components.config import config, configfile, ConfigSubsection, ConfigText, ConfigYesNo
from Components.Console import Console
from Components.Sources.List import List
from Components.Sources.Progress import Progress
from Components.Sources.StaticText import StaticText
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
import Screens.Standby
from Tools.LoadPixmap import LoadPixmap

PY2 = sys.version_info[0] == 2

NAME = "Luma TV"
REPO = "MichalNickel67/LumaTV"
BRANCH = "main"
MANIFEST = "version.json"
SKIN_DIR = "/usr/share/enigma2/LumaTV"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(PLUGIN_DIR, "icons")
RULES_FILE = os.path.join(PLUGIN_DIR, "countries.json")
VERSION_FILE = os.path.join(SKIN_DIR, "version.txt")
TOKEN_FILE = "/etc/enigma2/lumatv.token"  # only needed if the repo is made private
BASES = {"skin": SKIN_DIR, "plugin": PLUGIN_DIR}
USB_ROOTS = ("/media", "/autofs")
SKIP_MOUNTS = ("net", "autofs")
BOOT_DELAY = 25  # seconds after start-up before the first update check
RETRY_DELAYS = (30, 60, 120, 300, 600, 1800)  # when GitHub can't be reached yet (Wi-Fi still connecting)
RECHECK_HOURS = 6  # while the box stays on
STALE_OFFER = 30 * 60  # an update question waiting longer than this checks GitHub again first
E2 = "/etc/enigma2"

LAMEDB = os.path.join(E2, "lamedb")
HIDDEN_LIST = os.path.join(E2, "lumatv_hidden")
USER_HIDDEN = os.path.join(E2, "lumatv_userhidden")  # channels hidden with "Hide this channel"
CHECK_FILE = os.path.join(E2, "lumatv_check.json")
FREE_LIST = os.path.join(PLUGIN_DIR, "free_channels.txt")  # checked by hand, used until the box has done its own check
DONT_SHOW = 2
TV_TYPES = (1, 17, 22, 25, 31, 134, 195, 211)
DECIDED = ("free", "locked", "dead", "empty")  # empty: tunes, but there's no picture (data or radio services)
ADULT = re.compile(r"xxx|\bsex|erot|\badult|porn|hustler|dorcel|playboy|vivid|\bprivate\b|redlight|babes|brazzers|penthouse|18\+|\bxxl\b", re.I)
PICON_DIRS = ("/usr/share/enigma2/picon", "/picon", "/media/hdd/picon", "/media/usb/picon", "/media/USB/picon", "/media/mmc/picon", "/data/picon")
FB_LEFT = "/proc/stb/fb/dst_left"
LOGO_PACK = "https://raw.githubusercontent.com/%s/logos/lumatv-logos-13e.tar.gz" % REPO  # built by tools/make_logo_pack.py
LOGO_META = "https://raw.githubusercontent.com/%s/logos/pack.json" % REPO
CHANGELOG = os.path.join(PLUGIN_DIR, "changelog.json")
FLAT_MAX = 12  # countries with this many channels or fewer open straight to their channels
BOOTLOGO = "/usr/share/bootlogo.mvi"
BOOTLOGO_BACKUP = "/usr/share/bootlogo.mvi.openpli"
OUR_BOOTLOGO = os.path.join(PLUGIN_DIR, "bootlogo.mvi")
LOG_FILE = "/tmp/lumatv.log"

BOUQUET_REF = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet'
HINT = "OK  select        EXIT  back"
NO_LANGS = ("und", "qaa", "qab", "qac", "mis", "mul", "zxx", "nar", "orj", "org", "qad", "aud", "dub", "ori", "nos", "sub", "sur", "snd")
LANG_WORDS = {
	"polski": "pol", "polish": "pol", "english": "eng", "italiano": "ita", "italian": "ita", "deutsch": "ger", "german": "ger",
	"francais": "fre", "français": "fre", "french": "fre", "espanol": "spa", "español": "spa", "spanish": "spa",
	"arabic": "ara", "russian": "rus", "turkce": "tur", "türkçe": "tur", "turkish": "tur",
}

config.plugins.lumatv = ConfigSubsection()
config.plugins.lumatv.check_on_start = ConfigYesNo(default=True)
config.plugins.lumatv.skipped = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.hide_locked = ConfigYesNo(default=True)
config.plugins.lumatv.lock_icons_set = ConfigYesNo(default=False)
config.plugins.lumatv.home_menu = ConfigYesNo(default=True)
config.plugins.lumatv.channel_buttons = ConfigYesNo(default=True)
config.plugins.lumatv.catalog_hash = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.check_asked = ConfigYesNo(default=False)
config.plugins.lumatv.fit = ConfigText(default="", fixed_size=False)  # "x,y" margins, only used if the box has no overscan plugin
config.plugins.lumatv.check_state = ConfigText(default="", fixed_size=False)  # "", "stopped" or "done"
config.plugins.lumatv.check_asked_day = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.logos_auto = ConfigYesNo(default=True)
config.plugins.lumatv.logos_last = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.bootlogo = ConfigYesNo(default=True)
config.plugins.lumatv.snooze = ConfigText(default="", fixed_size=False)  # "Not now": don't ask again before this time (except after a restart)
config.plugins.lumatv.logo_pack = ConfigText(default="", fixed_size=False)  # version of the logo pack on the box
config.plugins.lumatv.recheck_offered = ConfigYesNo(default=False)
config.plugins.lumatv.match_tv = ConfigYesNo(default=True)
config.plugins.lumatv.tv_seen = ConfigText(default="", fixed_size=False)  # the TV's modes when we last matched (or were told not to)
config.plugins.lumatv.guide_button = ConfigYesNo(default=True)
config.plugins.lumatv.subscription = ConfigYesNo(default=False)  # encrypted channels that play (your own card or module) count as watchable
config.plugins.lumatv.skin_offered = ConfigYesNo(default=False)  # asked once whether to switch to the Luma TV look
config.plugins.lumatv.setup_offered = ConfigYesNo(default=False)  # asked once whether to use the easy settings (UK time, TV on/off with the box, ...)


# ---------------------------------------------------------------- small helpers

_timers = []  # running timers: kept here so they aren't thrown away before they fire


def later(seconds, function, *args):
	"""Run function(*args) after a delay, on enigma2's own main-loop timer.

	Twisted's reactor.callLater isn't used for this: when it's called from a screen or a
	key press, enigma2 can sit waiting for the next event before running it (the 1.3.0-1.3.2
	channel check waited at "Getting ready..." until a button was pressed).
	"""
	timer = eTimer()

	def fire():
		if entry in _timers:
			_timers.remove(entry)
		try:
			function(*args)
		except Exception as e:
			_log("timer job %s failed: %s" % (getattr(function, "__name__", "?"), e))

	entry = (timer, fire)
	_timers.append(entry)
	timer.callback.append(fire)
	timer.start(max(0, int(seconds * 1000)), True)
	return timer


def installed_version():
	try:
		with open(VERSION_FILE) as f:
			return f.read().strip() or "0"
	except (IOError, OSError):
		return "0"


def version_key(v):
	return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def is_newer(remote, local):
	return version_key(remote) > version_key(local)


def _save(element):
	element.save()
	configfile.save()


def _b(text):
	return text if isinstance(text, bytes) else text.encode("utf-8")


def _u(text):
	return text.decode("utf-8", "replace") if isinstance(text, bytes) else text


def _n(text):
	"""Text the way this Python's enigma2 wants it (utf-8 bytes on Python 2).

	Everything handed to enigma2's C++ side goes through here: on Python 2 (OpenPLi 8) it refuses
	unicode - a channel reference, a picture's path, a label's text - and text read from Luma TV's
	JSON files or decoded from a file is unicode there. Anything that isn't text is passed on as it is."""
	if PY2:
		if isinstance(text, bytes):
			return text
		return text.encode("utf-8") if isinstance(text, type(u"")) else text
	return _u(text) if isinstance(text, bytes) else text


def _ref(sref):
	"""eServiceReference from a channel or list reference, on Python 2 as well."""
	return eServiceReference(_n(sref))


def _write_bytes(path, data):
	tmp = path + ".lumatmp"
	with open(tmp, "wb") as f:
		f.write(data)
	os.rename(tmp, path)


def _write_lines(path, lines):
	_write_bytes(path, b"\n".join(_b(line) for line in lines) + (b"\n" if lines else b""))


def _read_lines(path):
	try:
		with open(path, "rb") as f:
			return [line.strip() for line in f.read().decode("utf-8", "replace").split("\n") if line.strip()]
	except (IOError, OSError):
		return []


def _read_json(path, default):
	try:
		with open(path, "rb") as f:
			return json.loads(f.read().decode("utf-8"))
	except (IOError, OSError, ValueError):
		return default


def _makedirs(folder):
	if not os.path.isdir(folder):
		os.makedirs(folder)


def _refresh_lists():
	"""Re-read the channel list that is showing, without jumping to another list. This is what OpenPLi
	9's redrawServiceList does; OpenPLi 8 doesn't have it, and its refreshServiceList jumps back to the
	saved list, so it's done here the same way on both."""
	try:
		from Screens.InfoBar import InfoBar
		instance = InfoBar.instance  # a Screen is a dict: test for None, not for truth
		csel = getattr(instance, "servicelist", None) if instance is not None else None
		if csel is not None and getattr(csel, "servicelist", None) is not None:
			csel.servicelist.setMode(csel.servicelist.mode)
			csel.servicelist.resetRoot()
			return
	except Exception:
		pass
	try:
		from Components.ServiceList import refreshServiceList
		refreshServiceList()
	except Exception:
		pass


def _popup(text, seconds=5, popup_id="LumaTV"):
	try:
		from Tools.Notifications import AddPopup
		AddPopup(_n(text), MessageBox.TYPE_INFO, seconds, popup_id)
	except Exception as e:
		print("[LumaTV]", _n(text), e)


def _log(*parts):
	"""Print to the enigma2 log and keep a copy in /tmp/lumatv.log (cleared when the box restarts)."""
	line = " ".join(_u(p) if isinstance(p, bytes) else (p if isinstance(p, type(u"")) else str(p)) for p in parts)
	print("[LumaTV]", _n(line))
	try:
		with open(LOG_FILE, "ab") as f:
			f.write(_b(time.strftime("%H:%M:%S ") + line + "\n"))
	except (IOError, OSError):
		pass


def open_screen(session, screen, *args, **kwargs):
	"""session.open / openWithCallback that can't leave the remote dead.

	enigma2 puts the screen underneath to sleep before it builds a new one. If building the new
	one fails, nothing wakes the old one again: the picture keeps playing but no button - not
	even power - does anything. This wakes it, logs what went wrong and returns None.
	"""
	callback = kwargs.pop("callback", None)
	if getattr(screen, "__name__", "") in OPENPLI_TEXT_SCREENS:
		args, kwargs = _native_texts(args, kwargs)
	stack = getattr(session, "dialog_stack", None)
	depth = len(stack) if stack is not None else -1
	before = getattr(session, "current_dialog", None)
	try:
		if callback is not None:
			return session.openWithCallback(callback, screen, *args, **kwargs)
		return session.open(screen, *args, **kwargs)
	except Exception as e:
		_log("couldn't open %s: %s" % (getattr(screen, "__name__", screen), e))
		_wake(session, depth, before)
		return None


OPENPLI_TEXT_SCREENS = ("MessageBox", "ChoiceBox", "VirtualKeyBoard", "InputBox")


def _native_texts(args, kwargs):
	"""OpenPLi's message, choice and keyboard screens show their texts in C++ labels and lists, which
	on Python 2 refuse unicode (a list shows "<not-a-string>"): pass them as native strings. Only the
	label of each choice is changed; the value handed back stays as it was."""
	def label(entry):
		if isinstance(entry, tuple) and entry:
			return (_n(entry[0]),) + entry[1:]
		return _n(entry)
	args = tuple(_n(a) if isinstance(a, (bytes, type(u""))) else a for a in args)
	kwargs = dict(kwargs)
	for key in ("text", "title", "windowTitle"):
		if isinstance(kwargs.get(key), (bytes, type(u""))):
			kwargs[key] = _n(kwargs[key])
	if isinstance(kwargs.get("list"), list):
		kwargs["list"] = [label(entry) for entry in kwargs["list"]]
	return args, kwargs


def open_with_callback(session, callback, screen, *args, **kwargs):
	kwargs["callback"] = callback
	return open_screen(session, screen, *args, **kwargs)


def _wake(session, depth, before):
	try:
		if depth >= 0 and not session.in_exec and len(session.dialog_stack) == depth + 1 and session.current_dialog is before:
			session.popCurrent()
			_log("woke the screen underneath again")
	except Exception as e:
		_log("couldn't wake the screen underneath:", e)


def _show(session, text, timeout=8, kind=None):
	"""A message on top of whatever is showing (falls back to a popup if a screen is mid-close)."""
	kind = MessageBox.TYPE_INFO if kind is None else kind
	if open_screen(session, MessageBox, _n(text), kind, timeout=timeout) is None:
		_popup(text, timeout if timeout > 0 else 10)


def clean_name(name):
	return re.sub(u"[\x80-\x9f]", u"", _u(name or u"")).strip()


def norm_lang(value):
	"""ISO 639-2 code from an audio track language ("pol", "POL", "pol/eng", "Polski"), or None."""
	value = _u(value or u"").strip().lower()
	for part in re.split(u"[/,;+ ]+", value):
		if part in LANG_WORDS:
			return LANG_WORDS[part]
		if re.match(u"^[a-z]{3}$", part) and part not in NO_LANGS:
			return part
	return None


# ---------------------------------------------------------------- GitHub / USB updates

def _token():
	try:
		with open(TOKEN_FILE) as f:
			return f.read().strip()
	except (IOError, OSError):
		return ""


def fetch(path, ref=None):
	"""A file from the repo: from commit ref if given (always exactly that version), else the branch."""
	token = _token()
	if token:  # private repo: GitHub API with a read-only token
		url = "https://api.github.com/repos/%s/contents/%s?ref=%s" % (REPO, quote(path), ref or BRANCH)
		headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github.raw"}
	else:  # public repo
		url = "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, ref or BRANCH, quote(path))
		headers = {}
	headers["User-Agent"] = "LumaTV-Updater"
	return urlopen(Request(url, headers=headers), timeout=25).read()


def latest_commit():
	"""The newest commit on the branch, asked of GitHub itself."""
	url = "https://api.github.com/repos/%s/commits/%s" % (REPO, BRANCH)
	headers = {"Accept": "application/vnd.github.sha", "User-Agent": "LumaTV-Updater"}
	token = _token()
	if token:
		headers["Authorization"] = "Bearer " + token
	sha = urlopen(Request(url, headers=headers), timeout=15).read()
	if not isinstance(sha, str):
		sha = sha.decode("ascii", "replace")
	sha = sha.strip()
	if not re.match(r"^[0-9a-f]{40}$", sha):
		raise ValueError("GitHub didn't say which commit is the newest")
	return sha


def get_manifest():
	"""The newest version.json. GitHub's file server keeps copies of files for 5 minutes or more after
	they change (a ?t= on the address doesn't get round it), so it can still hand out the previous
	version. Instead, ask GitHub which commit is the newest and read everything from that exact
	commit: the box always sees the latest version, and the files always match the list."""
	ref = None
	try:
		ref = latest_commit()
	except Exception as e:
		_log("couldn't ask GitHub for the newest commit, reading the branch instead:", e)
	data = fetch(MANIFEST, ref)
	if not isinstance(data, str):
		data = data.decode("utf-8")
	manifest = json.loads(data)
	if not manifest.get("version"):
		raise ValueError("version.json has no version")
	manifest["_ref"] = ref  # the files come from the same commit
	manifest["_fetched"] = time.time()
	return manifest


def update_summary(manifest, local):
	"""What an update brings. It always goes straight to the newest version, so list every version
	since the one on the box (the newest few, then how many more)."""
	newer = [h for h in manifest.get("history") or [] if isinstance(h, dict) and is_newer(h.get("version"), local)]
	if len(newer) < 2:
		return manifest.get("notes", "")
	lines = [u"One update takes you straight to %s, with everything since %s:" % (manifest["version"], local)]
	for h in newer[:4]:
		lines.append(u"•  %s  %s" % (h["version"], h.get("title", "")))
	if len(newer) > 4:
		lines.append(u"•  and %d earlier updates" % (len(newer) - 4))
	return u"\n".join(lines)


def _dest_path(entry):
	base = BASES.get(entry.get("base", "skin"))
	if not base:
		raise ValueError("unknown folder %r" % entry.get("base"))
	dest = os.path.normpath(os.path.join(base, entry["dest"]))
	if not dest.startswith(base + os.sep):
		raise ValueError("refusing to write outside %s: %s" % (base, entry["dest"]))
	return dest


def apply_update(manifest, report=None):
	"""Runs in a worker thread. Downloads and verifies every file before writing any.

	report(stage, done, total) hears how far it has got: stage "download", then "install".
	"""
	report = report or (lambda stage, done, total: None)
	files = manifest.get("files", [])
	staged = []
	report("download", 0, len(files))
	for entry in files:
		if not entry.get("sha256"):
			raise ValueError("%s has no checksum" % entry.get("src"))
		data = fetch(entry["src"], manifest.get("_ref"))
		if entry.get("encoding") == "base64":
			data = base64.b64decode(data)
		if hashlib.sha256(data).hexdigest() != entry["sha256"].lower():
			raise ValueError("checksum mismatch for %s" % entry["src"])
		staged.append((_dest_path(entry), data))
		report("download", len(staged), len(files))
	report("install", 0, len(staged))
	for done, (dest, data) in enumerate(staged, 1):
		_makedirs(os.path.dirname(dest))
		_write_bytes(dest, data)
		os.chmod(dest, 0o644)
		report("install", done, len(staged))
	for entry in manifest.get("remove", []):
		try:
			os.remove(_dest_path(entry))
		except (OSError, ValueError, KeyError, TypeError, AttributeError):
			pass
	with open(VERSION_FILE, "w") as f:
		f.write(manifest["version"] + "\n")
	return manifest


def find_usb_packages():
	found = []
	for root in USB_ROOTS:
		try:
			mounts = os.listdir(root)
		except OSError:
			continue
		for mount in mounts:
			folder = os.path.join(root, mount)
			if mount in SKIP_MOUNTS or not os.path.isdir(folder):
				continue
			try:
				names = os.listdir(folder)
			except OSError:
				continue
			for name in names:
				low = name.lower()
				if low.endswith(".ipk") and "lumatv" in low:
					found.append(os.path.realpath(os.path.join(folder, name)))
	return sorted(set(found))


def package_version(path):
	m = re.search(r"_(\d+(?:\.\d+)*)_", os.path.basename(path))
	return m.group(1) if m else "?"


# ---------------------------------------------------------------- channels: database, check results, hiding

def read_services(with_cache=False):
	"""(sref, name, provider, has_ca, flags, type) for every service in lamedb.

	with_cache adds a 7th field: True if lamedb keeps the channel's PMT PID (cache entry 16),
	which makes enigma2 report programme info before the real table has arrived.
	"""
	try:
		with open(LAMEDB, "rb") as f:
			lines = f.read().decode("utf-8", "replace").split(u"\n")
	except (IOError, OSError):
		return []
	try:
		i = lines.index(u"services") + 1
	except ValueError:
		return []
	result = []
	while i + 2 < len(lines) and lines[i] != u"end":
		ids, name, meta = lines[i].split(u":"), lines[i + 1], lines[i + 2]
		i += 3
		try:
			sid, ns, tsid, onid, stype = int(ids[0], 16), int(ids[1], 16), int(ids[2], 16), int(ids[3], 16), int(ids[4])
		except (IndexError, ValueError):
			continue
		provider = u""
		flags = 0
		has_ca = False
		pmt_cached = False
		for field in meta.split(u","):
			if field.startswith(u"p:"):
				provider = field[2:]
			elif field.startswith(u"c:16"):
				pmt_cached = True
			elif field.startswith(u"f:"):
				try:
					flags = int(field[2:], 16)
				except ValueError:
					pass
			elif field.startswith(u"C:"):
				has_ca = True
		sref = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (stype, sid, tsid, onid, ns)
		if with_cache:
			result.append((sref, clean_name(name), provider, has_ca, flags, stype, pmt_cached))
		else:
			result.append((sref, clean_name(name), provider, has_ca, flags, stype))
	return result


def load_checks():
	return _read_json(CHECK_FILE, {})


def save_checks(results):
	_write_bytes(CHECK_FILE, json.dumps(results, sort_keys=True).encode("utf-8"))


def channel_status(sref, has_ca, checks, free):
	"""free / locked / dead / unknown for one channel."""
	status = checks.get(sref, {}).get("s")
	if status in DECIDED:
		return status
	if status == "skipped":
		return "locked"  # adult channels: kept out of the lists
	if sref in free:
		return "free"
	return "locked" if has_ca else "unknown"


def user_hidden():
	return set(_read_lines(USER_HIDDEN))


def free_channels():
	"""[(sref, name, provider, languages)] for every TV channel that plays without a subscription."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	mine = user_hidden()
	result = []
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype in TV_TYPES and name and sref not in mine and channel_status(sref, has_ca, checks, free) == "free":
			result.append((sref, name, provider, checks.get(sref, {}).get("l") or []))
	return result


def channels_to_hide(hide_paid):
	"""Channels that don't work, show nothing or were hidden by hand are always hidden; paid ones only when hide_paid is on."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	mine = user_hidden()
	hide = ("locked", "dead", "empty") if hide_paid else ("dead", "empty")
	return [(sref, flags) for sref, name, provider, has_ca, flags, stype in read_services()
		if stype in TV_TYPES and (sref in mine or channel_status(sref, has_ca, checks, free) in hide)]


def apply_hiding(hide_paid):
	"""Hide (or show again) paid and broken channels. Returns how many are hidden."""
	db = eDVBDB.getInstance()
	ours = set(_read_lines(HIDDEN_LIST))
	target = set()
	for sref, flags in channels_to_hide(hide_paid):
		if sref in ours or not flags & DONT_SHOW:  # leave channels hidden by something else alone
			target.add(sref)
	for sref in ours - target:
		db.removeFlag(_ref(sref), DONT_SHOW)
	for sref in target - ours:
		db.addFlag(_ref(sref), DONT_SHOW)
	_write_lines(HIDDEN_LIST, sorted(target))
	if ours != target:
		db.saveServicelist()
		_refresh_lists()
	return len(target)


def short_sref(sref):
	"""The first ten fields of a service reference, the way lamedb-based references are written here."""
	return ":".join((sref or "").split(":")[:10]) + ":"


def is_tv_sref(sref):
	"""True for a satellite TV channel (not radio or data)."""
	try:
		parts = sref.split(":")
		return parts[0] == "1" and parts[1] == "0" and int(parts[2], 16) in TV_TYPES and int(parts[3], 16) > 0
	except Exception:
		return False


def hide_channel(sref, hide=True):
	"""Hide a channel everywhere (or bring it back), and rebuild the lists."""
	mine = user_hidden()
	sref = short_sref(sref)
	if hide:
		mine.add(sref)
	else:
		mine.discard(sref)
	_write_lines(USER_HIDDEN, sorted(mine))
	apply_hiding(config.plugins.lumatv.hide_locked.value)
	ensure_bouquets(force=True)


def paid_count():
	return len(channels_to_hide(True)) - len(channels_to_hide(False))


def show_lock_icons():
	"""Once: padlocks next to locked channels in the channel list."""
	if config.plugins.lumatv.lock_icons_set.value:
		return
	try:
		if config.usage.crypto_icon_mode.value == "0":
			config.usage.crypto_icon_mode.value = "1"
			config.usage.crypto_icon_mode.save()
	except AttributeError:
		pass
	config.plugins.lumatv.lock_icons_set.value = True
	_save(config.plugins.lumatv.lock_icons_set)


# ---------------------------------------------------------------- countries and categories

class Rules(object):
	"""countries.json, compiled."""
	REGIONS = {"top": 0, "europe": 1, "world": 2, "last": 3}

	def __init__(self, data=None):
		data = data if data is not None else _read_json(RULES_FILE, {})
		self.countries = data.get("countries", [])
		self.by_id = dict((c["id"], c) for c in self.countries)
		self.lang_country = {}
		for country in self.countries:
			for code in country.get("langs", []):
				self.lang_country[code] = country["id"]
		self.categories = data.get("categories", [])
		self.strong = [self._compile(r, "country") for r in data.get("strong_rules", [])]
		weak = [self._compile(r, "country") for r in data.get("country_rules", [])]
		self.brands = [r for r in weak if r[1] is not None]  # channel names: specific, so they come before the sound language
		self.providers = [r for r in weak if r[1] is None]  # broadcasters carry foreign channels too, so they come after it
		self.category_rules = [self._compile(r, "category") for r in data.get("category_rules", [])]
		self.first = dict((cc, [n.lower() for n in names]) for cc, names in data.get("first", {}).items())
		self.overrides = data.get("overrides", {})
		self.language_names = data.get("language_names", {})

	@staticmethod
	def _compile(rule, key):
		name = re.compile(rule["name"], re.I | re.U) if rule.get("name") else None
		provider = re.compile(rule["provider"], re.I | re.U) if rule.get("provider") else None
		return rule[key], name, provider, rule.get("country_only")

	@staticmethod
	def _hit(rule, name, provider):
		target, name_re, provider_re, only = rule
		if name_re is None and provider_re is None:
			return False
		if name_re is not None and not name_re.search(name):
			return False
		if provider_re is not None and not provider_re.search(provider or u""):
			return False
		return True

	def country(self, name, provider, langs):
		"""Country (language group) id for a channel."""
		for rule in self.strong:
			if self._hit(rule, name, provider):
				return rule[0]
		for rule in self.brands:
			if self._hit(rule, name, provider):
				return rule[0]
		for code in langs or []:
			if code in self.lang_country:
				return self.lang_country[code]
		for rule in self.providers:
			if self._hit(rule, name, provider):
				return rule[0]
		code = (langs or [None])[0]
		return ("x_" + code) if code else "other"  # a language without its own entry gets one of its own

	def info(self, cc):
		"""{id, name, flag, region} for a country id, including languages that have no entry."""
		if cc in self.by_id:
			return self.by_id[cc]
		code = cc[2:] if cc.startswith("x_") else cc
		return {"id": cc, "name": self.language_names.get(code, code.upper()), "flag": "world", "region": "world"}

	def category(self, cc, name, provider):
		for rule in self.category_rules:
			if rule[3] in (None, cc) and self._hit(rule, name, provider):
				return rule[0]
		return "general"

	def classify(self, sref, name, provider, langs):
		"""[(country, category)] - a channel can be in more than one place."""
		override = self.overrides.get(sref)
		if override:
			if not isinstance(override[0], list):
				override = [override]
			return [(cc, cat) for cc, cat in override]
		cc = self.country(name, provider, langs)
		return [(cc, self.category(cc, name, provider))]

	def language_name(self, code):
		return self.language_names.get(code or "", (code or "?").upper())


def build_catalog(rules=None, channels=None):
	"""{"countries": [{id, name, flag, flat, categories: [{id, name, icon, channels: [[name, sref]]}]}]}

	Poland and English come first, then the other European languages and then the rest
	(biggest first), with channels in an unknown language last. Every country's first
	category is "All channels"; small countries ("flat") have only that.
	"""
	rules = rules or Rules()
	channels = free_channels() if channels is None else channels
	grouped = {}  # country -> {category -> {sref: name}}
	for sref, name, provider, langs in channels:
		for cc, cat in rules.classify(sref, name, provider, langs):
			grouped.setdefault(cc, {}).setdefault(cat, {})[sref] = name
	top_order = [c["id"] for c in rules.countries if c.get("region") == "top"]
	entries = []
	for cc, cats in grouped.items():
		info = rules.info(cc)
		everything = {}
		for items in cats.values():
			everything.update(items)
		region = Rules.REGIONS.get(info.get("region", "world"), 2)
		place = top_order.index(cc) if cc in top_order else 0
		entries.append(((region, place, -len(everything), info["name"].lower()), cc, info, cats, everything))
	entries.sort(key=lambda e: e[0])
	countries = []
	for key, cc, info, cats, everything in entries:
		first = rules.first.get(cc, [])

		def order(item, first=first):
			low = item[0].lower()
			return (first.index(low) if low in first else len(first), low, item[1])

		flat = len(everything) <= FLAT_MAX or cc == "other"
		categories = [{"id": "all", "name": "All channels", "icon": "all",
			"channels": sorted(([n, s] for s, n in everything.items()), key=order)}]
		if not flat:
			for cat in rules.categories:
				items = cats.get(cat["id"])
				if items:
					categories.append({"id": cat["id"], "name": cat["name"], "icon": cat.get("icon", "tv"),
						"channels": sorted(([n, s] for s, n in items.items()), key=order)})
			if len(categories) == 2:  # everything is in one category: no point splitting
				categories = categories[:1]
				flat = True
		countries.append({"id": cc, "name": info["name"], "flag": info.get("flag", "world"), "flat": flat, "categories": categories})
	return {"countries": countries}


def country_file(cc):
	return "userbouquet.luma_%s.tv" % cc


def category_file(cc, cat):
	return "subbouquet.luma_%s_%s.tv" % (cc, cat)


def country_categories(country):
	return [c for c in country.get("categories", []) if c.get("channels")]


def country_size(country):
	cats = country_categories(country)
	return len(cats[0]["channels"]) if cats else 0


def write_bouquets(catalog):
	"""Write a channel list per country and put them first in bouquets.tv.

	Big countries get a sub-list per category; small ("flat") ones list their channels directly.
	"""
	written = set()
	tops = []
	for country in catalog.get("countries", []):
		cc = country["id"]
		top = [b"#NAME " + _b(country["name"])]
		cats = country_categories(country)
		if country.get("flat") and cats:
			top += [b"#SERVICE " + _b(sref) for _name, sref in cats[0]["channels"]]
		else:
			for cat in cats:
				name = category_file(cc, cat["id"])
				lines = [b"#NAME " + _b(cat["name"])]
				lines += [b"#SERVICE " + _b(sref) for _name, sref in cat["channels"]]
				_write_lines(os.path.join(E2, name), lines)
				written.add(name)
				top.append(_b("#SERVICE " + BOUQUET_REF % name))
		_write_lines(os.path.join(E2, country_file(cc)), top)
		written.add(country_file(cc))
		tops.append(_b("#SERVICE " + BOUQUET_REF % country_file(cc)))
	path = os.path.join(E2, "bouquets.tv")
	old = []
	if os.path.exists(path):
		with open(path, "rb") as f:
			old = f.read().split(b"\n")
	keep = [line.rstrip(b"\r") for line in old if line.strip() and b".luma_" not in line and _b(LAST_SCANNED) not in line]
	header = keep.pop(0) if keep and keep[0].startswith(b"#NAME") else b"#NAME User - bouquets (TV)"
	_write_lines(path, [header] + tops + keep)
	try:
		os.remove(os.path.join(E2, LAST_SCANNED))  # OpenPLi's "Last Scanned" list: Luma TV sorts the channels itself
	except OSError:
		pass
	for name in os.listdir(E2):
		if (name.startswith("userbouquet.luma_") or name.startswith("subbouquet.luma_")) and name not in written:
			try:
				os.remove(os.path.join(E2, name))
			except OSError:
				pass
	eDVBDB.getInstance().reloadBouquets()
	_refresh_lists()


def is_flat(cc):
	"""A small country's list holds its channels directly (no category sub-lists)."""
	return not os.path.exists(os.path.join(E2, category_file(cc, "all")))


LAST_SCANNED = "userbouquet.LastScanned.tv"  # OpenPLi makes it after every scan (lib/dvb/scan.cpp)


def last_scanned_listed():
	"""True while OpenPLi's "Last Scanned" list is in the list of channel lists (or its file is there)."""
	if os.path.exists(os.path.join(E2, LAST_SCANNED)):
		return True
	try:
		with open(os.path.join(E2, "bouquets.tv"), "rb") as f:
			return _b(LAST_SCANNED) in f.read()
	except (IOError, OSError):
		return False


def ensure_bouquets(force=False):
	catalog = build_catalog()
	digest = hashlib.sha256(json.dumps(catalog, sort_keys=True).encode("utf-8")).hexdigest()[:16]
	missing = any(not os.path.exists(os.path.join(E2, country_file(c["id"]))) for c in catalog.get("countries", []))
	if force or missing or last_scanned_listed() or digest != config.plugins.lumatv.catalog_hash.value:
		write_bouquets(catalog)
		config.plugins.lumatv.catalog_hash.value = digest
		_save(config.plugins.lumatv.catalog_hash)
		return True
	return False


# ---------------------------------------------------------------- channel logos (picons) from another box

def local_ip():
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		s.connect(("10.255.255.255", 1))
		return s.getsockname()[0]
	except Exception:
		return None
	finally:
		s.close()


def _get_json(url, timeout):
	return json.loads(_u(urlopen(url, timeout=timeout).read()))


def find_boxes():
	"""Runs in a worker thread: other enigma2 boxes with OpenWebif on the local network."""
	me = local_ip()
	if not me:
		return []
	prefix = me.rsplit(".", 1)[0]
	hosts = ["%s.%d" % (prefix, i) for i in range(1, 255) if "%s.%d" % (prefix, i) != me]
	found = []
	lock = threading.Lock()

	def worker():
		while True:
			with lock:
				if not hosts:
					return
				host = hosts.pop()
			try:
				_get_json("http://%s/api/statusinfo" % host, 2)
			except HTTPError as e:
				if e.code == 401:
					with lock:
						found.append((host, "asks for a password"))
				continue
			except Exception:
				continue
			model = "box"
			try:
				about = _get_json("http://%s/api/about" % host, 6)
				info = about.get("info", about)
				model = " ".join(str(info.get(k)) for k in ("brand", "model") if info.get(k)) or model
			except Exception:
				pass
			with lock:
				found.append((host, model))

	workers = [threading.Thread(target=worker) for _ in range(32)]
	for w in workers:
		w.start()
	for w in workers:
		w.join()
	return sorted(found)


def picon_name(name):
	"""Logo file name made from a channel name, the way enigma2 looks for it."""
	try:
		import unicodedata
		name = unicodedata.normalize("NFKD", _u(name))
	except Exception:
		name = _u(name)
	name = name.replace(u"&", u"and").replace(u"+", u"plus").replace(u"*", u"star").lower()
	return re.sub(u"[^a-z0-9]", u"", name)


def wanted_picons():
	"""File names (without .png) enigma2 would look for, for every TV channel on this box."""
	names = set()
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype not in TV_TYPES:
			continue
		fields = sref.split(":")[:10]
		names.add("_".join(fields).upper())
		if not fields[6].endswith("0000"):
			names.add("_".join(fields[:6] + [fields[6][:-4] + "0000"] + fields[7:]).upper())
		names.add("_".join(fields[:2] + ["1"] + fields[3:]).upper())
		snp = picon_name(name)
		if snp:
			names.add(snp)
			if len(snp) > 2 and snp.endswith("hd"):
				names.add(snp[:-2])
	return names


def _free_bytes(folder):
	while folder and not os.path.isdir(folder):
		folder = os.path.dirname(folder)
	try:
		st = os.statvfs(folder or "/")
		return st.f_bavail * st.f_frsize
	except OSError:
		return 0


def picon_target(need):
	"""Where to put the logos: the box itself if there's room, otherwise a USB stick or hard disk."""
	if _free_bytes("/usr/share/enigma2/picon") > need + 25 * 1024 * 1024:
		return "/usr/share/enigma2/picon"
	for root in ("/media/hdd", "/media/usb", "/media/USB", "/media/mmc"):
		if os.path.ismount(root) and _free_bytes(root) > need + 5 * 1024 * 1024:
			return os.path.join(root, "picon")
	raise ValueError("There isn't enough free space for the logos. Plug a USB stick into the box and try again.")


def remote_picon_files(host):
	"""The other box's logo folder with the most .png files."""
	folders = list(PICON_DIRS)
	try:
		for d in _get_json("http://%s/file?dir=%s" % (host, quote("/media")), 15).get("dirs", []):
			folders.append(d.rstrip("/") + "/picon")
	except Exception:
		pass
	best = []
	for folder in folders:
		try:
			listing = _get_json("http://%s/file?dir=%s&pattern=%s" % (host, quote(folder), quote("*.png")), 20)
		except Exception:
			continue
		files = [f for f in listing.get("files", []) if f.lower().endswith(".png")]
		if len(files) > len(best):
			best = files
	return best


def copy_picons(host):
	"""Runs in a worker thread: copies the other box's logos for this box's channels. Returns (copied, matched, total, folder)."""
	files = remote_picon_files(host)
	if not files:
		raise ValueError("No channel logos found on %s." % host)
	wanted = wanted_picons()
	stems = dict((f, os.path.basename(f)[:-4]) for f in files)
	chosen = [f for f, stem in stems.items() if stem.upper() in wanted or stem.lower() in wanted]
	if not chosen:
		chosen = list(files)  # names don't match this box's list: copy them all and let enigma2 pick
	target = picon_target(len(chosen) * 20 * 1024)
	_makedirs(target)
	todo = [f for f in chosen if not os.path.exists(os.path.join(target, os.path.basename(f)))]
	copied = [0]
	lock = threading.Lock()

	def worker():
		while True:
			with lock:
				if not todo:
					return
				path = todo.pop()
			try:
				data = urlopen("http://%s/file?file=%s&action=download" % (host, quote(path)), timeout=20).read()
			except Exception:
				continue
			if data[:4] == b"\x89PNG":
				_write_bytes(os.path.join(target, os.path.basename(path)), data)
				with lock:
					copied[0] += 1

	workers = [threading.Thread(target=worker) for _ in range(4)]
	for w in workers:
		w.start()
	for w in workers:
		w.join()
	return copied[0], len(chosen), len(files), target


def _use_picon_folder(folder):
	"""Tell enigma2 about a new logo folder without a restart."""
	try:
		from Components.Renderer import Picon
		locator = getattr(Picon, "piconLocator", None)
		if locator is not None:
			locator.addSearchPath(folder)
			locator.activePiconPath = None
		elif hasattr(Picon, "searchPaths") and folder + "/" not in Picon.searchPaths:
			Picon.searchPaths.append(folder + "/")
	except Exception as e:
		print("[LumaTV] logo folder:", e)
	try:
		config.usage.service_icon_enable.value = True
		_save(config.usage.service_icon_enable)
	except AttributeError:
		pass
	_refresh_lists()


def _picon_file(sref):
	"""The logo file name enigma2 looks for first for a channel."""
	return "_".join(sref.split(":")[:10]).upper() + ".png"


def logo_folders():
	return [d for d in PICON_DIRS if os.path.isdir(d)]


def has_logo(folders, sref):
	stem = "_".join(sref.split(":")[:10]).upper()
	return any(os.path.exists(os.path.join(folder, stem + ext)) for folder in folders for ext in (".png", ".svg"))


def visible_channels():
	"""Channels that show in the lists: free and unchecked ones, and paid ones when they aren't hidden."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	show = ("free", "unknown") if config.plugins.lumatv.hide_locked.value else ("free", "unknown", "locked")
	return [sref for sref, name, provider, has_ca, flags, stype in read_services()
		if stype in TV_TYPES and channel_status(sref, has_ca, checks, free) in show]


def _download(url, timeout=60):
	return urlopen(Request(url + "?t=%d" % int(time.time()), headers={"User-Agent": "LumaTV"}), timeout=timeout).read()


def install_logo_pack(srefs):
	"""Runs in a worker thread: puts Luma TV's logo for each channel on the box.

	The pack (tools/make_logo_pack.py) has every Hot Bird logo already fitted on a 220x132
	tile, so logos are never stretched and dark ones stay readable. Returns
	(logos written, channels with a logo, folder, pack version).
	"""
	meta = json.loads(_u(_download(LOGO_META, 20)))
	data = _download(LOGO_PACK, 120)
	if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
		raise ValueError("The logo download was incomplete. Please try again.")
	tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
	index = {}
	for line in _u(tar.extractfile("index.txt").read()).splitlines():
		if "=" in line:
			key, name = line.split("=", 1)
			index[key.strip().upper()] = name.strip()
	jobs = []
	for sref in srefs:
		f = sref.split(":")
		if len(f) < 10:
			continue
		name = index.get("_".join(f[3:7]).upper())
		if not name and not f[6].upper().endswith("0000"):
			name = index.get("_".join(f[3:6] + [f[6][:-4] + "0000"]).upper())
		if name and re.match(r"^[\w.+-]+$", name):
			jobs.append((_picon_file(sref), name))
	if not jobs:
		return 0, 0, None, meta.get("version")
	target = picon_target(len(jobs) * 4 * 1024)
	_makedirs(target)
	written = 0
	for filename, name in jobs:
		try:
			member = tar.extractfile("logos/%s.png" % name)
		except KeyError:
			continue
		png = member.read() if member else b""
		if png[:4] != b"\x89PNG":
			continue
		dest = os.path.join(target, filename)
		try:
			with open(dest, "rb") as f:
				same = f.read() == png
		except (IOError, OSError):
			same = False
		if not same:
			_write_bytes(dest, png)
			written += 1
		old_svg = dest[:-4] + ".svg"  # a raw logo from an older version
		if os.path.exists(old_svg):
			os.remove(old_svg)
	return written, len(jobs), target, meta.get("version")


_logo_busy = [False]


def get_logos(session, notify="popup"):
	"""Fetch Luma TV's logos for every channel on this dish, in the background.

	notify: "popup" (a short note when done), "box" (a message, when asked from the menu) or None.
	"""
	if _logo_busy[0]:
		if notify == "box":
			_show(session, "Channel logos are already downloading.", 5)
		return
	_logo_busy[0] = True
	config.plugins.lumatv.logos_last.value = time.strftime("%Y-%m-%d")
	_save(config.plugins.lumatv.logos_last)
	if notify == "box":
		_show(session, "Getting the channel logos. This takes about a minute - you can carry on watching.", 8)
	srefs = [s[0] for s in read_services() if s[5] in TV_TYPES]
	job = threads.deferToThread(install_logo_pack, srefs)

	def done(result):
		_logo_busy[0] = False
		written, total, folder, version = result
		_log("logos: %d written, %d channels have a logo, pack %s" % (written, total, version))
		if version:
			config.plugins.lumatv.logo_pack.value = version
			_save(config.plugins.lumatv.logo_pack)
		if folder:
			_use_picon_folder(folder)
		if notify == "box":
			if not total:
				text = "No logos were found for your channels."
			else:
				text = "Done. %d of your channels have a logo." % total
			_show(session, text, 10)
		elif notify and written:
			_popup("Channel logos updated (%d)." % written, 8, "LumaLogos")

	def failed(failure):
		_logo_busy[0] = False
		_log("logos failed:", failure.getErrorMessage())
		if notify == "box":
			_show(session, "Couldn't get the logos.\n\nCheck the box is connected to the internet, then try again.\n\n%s" % failure.getErrorMessage(), 15, MessageBox.TYPE_ERROR)

	job.addCallbacks(done, failed)


def auto_logos(session):
	get_logos(session, "popup")


def logos_summary():
	if _logo_busy[0]:
		return "downloading"
	folders = logo_folders()
	if not folders:
		return "none yet"
	return "%d channels" % sum(1 for sref in visible_channels() if has_logo(folders, sref))


# ---------------------------------------------------------------- fit to screen (TV overscan)

def can_fit():
	return os.path.exists(FB_LEFT)


def read_fit():
	try:
		import Plugins.SystemPlugins.OSDPositionSetup.plugin  # noqa: F401 (defines its settings)
		c = config.plugins.OSDPositionSetup
		return int(c.dst_left.value), int(c.dst_top.value)
	except Exception:
		try:
			x, y = config.plugins.lumatv.fit.value.split(",")
			return int(x), int(y)
		except ValueError:
			return 0, 0


def set_fit(mx, my):
	"""Shrink the picture the box draws by mx/my (in 720x576 units) on each side."""
	left, width, top, height = mx, 720 - 2 * mx, my, 576 - 2 * my
	for name, value in (("left", left), ("width", width), ("top", top), ("height", height)):
		try:
			with open("/proc/stb/fb/dst_%s" % name, "w") as f:
				f.write("%08x" % value)
		except (IOError, OSError):
			pass
	try:
		with open("/proc/stb/fb/dst_apply", "w") as f:
			f.write("1")
	except (IOError, OSError):
		pass


def save_fit(mx, my):
	try:
		import Plugins.SystemPlugins.OSDPositionSetup.plugin  # noqa: F401
		c = config.plugins.OSDPositionSetup
		for element, value in ((c.dst_left, mx), (c.dst_width, 720 - 2 * mx), (c.dst_top, my), (c.dst_height, 576 - 2 * my)):
			element.value = value
			element.save()
		configfile.save()
	except Exception:
		config.plugins.lumatv.fit.value = "%d,%d" % (mx, my)
		_save(config.plugins.lumatv.fit)


class FitScreen(Screen):
	"""Arrow keys shrink the picture until the orange frame is visible on all four sides."""
	skin = """
	<screen name="LumaFit" position="fill" flags="wfNoBorder" backgroundColor="#00101828">
		<eLabel position="0,0" size="1920,12" backgroundColor="#00F59E0B" zPosition="1"/>
		<eLabel position="0,1068" size="1920,12" backgroundColor="#00F59E0B" zPosition="1"/>
		<eLabel position="0,0" size="12,1080" backgroundColor="#00F59E0B" zPosition="1"/>
		<eLabel position="1908,0" size="12,1080" backgroundColor="#00F59E0B" zPosition="1"/>
		<widget source="title" render="Label" position="260,300" size="1400,80" font="Regular;56" halign="center" valign="center" transparent="1" zPosition="1"/>
		<widget source="text" render="Label" position="260,400" size="1400,330" font="Regular;36" halign="center" valign="top" transparent="1" zPosition="1"/>
		<widget source="size" render="Label" position="260,760" size="1400,60" font="Regular;40" halign="center" valign="center" foregroundColor="#00F59E0B" transparent="1" zPosition="1"/>
	</screen>"""
	MAX_X = 72  # 10% of the width
	MAX_Y = 58  # 10% of the height

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["LumaFit"]
		self.start = read_fit()
		self.mx, self.my = self.start
		self["title"] = StaticText("Fit to screen")
		self["text"] = StaticText(
			"Can you see the orange line on all four edges of the TV?\n\n"
			"DOWN  smaller        UP  bigger\n"
			"LEFT  narrower        RIGHT  wider\n\n"
			"OK  save        YELLOW  full size        EXIT  cancel")
		self["size"] = StaticText("")
		self["actions"] = ActionMap(["DirectionActions", "OkCancelActions", "ColorActions"], {
			"down": lambda: self.change(2, 2),
			"up": lambda: self.change(-2, -2),
			"left": lambda: self.change(2, 0),
			"right": lambda: self.change(-2, 0),
			"yellow": lambda: self.change(-self.mx, -self.my),
			"ok": self.keep,
			"cancel": self.cancel,
		}, -1)
		self.change(0, 0)

	def change(self, dx, dy):
		self.mx = max(0, min(self.MAX_X, self.mx + dx))
		self.my = max(0, min(self.MAX_Y, self.my + dy))
		set_fit(self.mx, self.my)
		self["size"].text = "Picture size: %d%% wide, %d%% high" % (round(100.0 * (720 - 2 * self.mx) / 720), round(100.0 * (576 - 2 * self.my) / 576))

	def keep(self):
		save_fit(self.mx, self.my)
		self.close(True)

	def cancel(self):
		set_fit(*self.start)
		self.close(False)


def fit_to_screen(session):
	if can_fit():
		open_with_callback(session, lambda saved=False: saved and _show(session, "Saved. The box will keep this size.", 5), FitScreen)
	else:
		open_screen(session, MessageBox, "This box can't shrink its picture.\n\n"
			"Your TV is zooming in. On the TV's remote, open Picture settings and set Picture size (or Aspect ratio) to Just Scan, Screen Fit, Full Pixel, 1:1 or Original.\n\n"
			"Luma TV's own screens already stay clear of the edges.", MessageBox.TYPE_INFO)


# ---------------------------------------------------------------- start-up screen

BOOT_DIR = os.path.join(PLUGIN_DIR, "boot")  # the progress pictures (tools/make_bootlogo.py)
ETC_BOOTLOGO = os.path.join(E2, "bootlogo.mvi")  # OpenPLi shows this when the box is switched on (bootlogo.sh)
ETC_BACKDROP = os.path.join(E2, "backdrop.mvi")  # ... and this each time the TV interface starts (enigma2.sh)
BOOT_STATE = os.path.join(E2, "lumatv_boot.json")  # what Luma TV put there, so it only ever removes its own
SPINNER_DIR = "/usr/share/enigma2/skin_default/spinner"  # OpenPLi's spinning wheel: wait1.png, wait2.png, ...
SPINNER_KEPT = os.path.join(SPINNER_DIR, "openpli")
OUR_SPINNER = os.path.join(BOOT_DIR, "wait1.png")  # one see-through dot


def _sha1(path):
	try:
		with open(path, "rb") as f:
			return hashlib.sha1(f.read()).hexdigest()
	except (IOError, OSError):
		return None


def _boot_state():
	try:
		with open(BOOT_STATE) as f:
			state = json.load(f)
		return state if isinstance(state, dict) else {}
	except (IOError, OSError, ValueError):
		return {}


def _save_boot_state(state):
	try:
		if state:
			_write_bytes(BOOT_STATE, json.dumps(state, sort_keys=True).encode("utf-8"))
		elif os.path.exists(BOOT_STATE):
			os.remove(BOOT_STATE)
	except (IOError, OSError) as e:
		_log("start-up screen:", e)


def _undo_old_bootlogo():
	"""Luma TV 1.4.11 and older put its picture over OpenPLi's own (/usr/share/bootlogo.mvi): put OpenPLi's
	back. Luma TV's pictures now go in /etc/enigma2, where OpenPLi looks first."""
	if not os.path.exists(BOOTLOGO_BACKUP):
		return
	try:
		with open(BOOTLOGO_BACKUP, "rb") as f:
			_write_bytes(BOOTLOGO, f.read())
		os.remove(BOOTLOGO_BACKUP)
		_log("start-up screen: OpenPLi's own picture is back in /usr/share")
	except (IOError, OSError) as e:
		_log("start-up screen: OpenPLi's picture:", e)


def apply_bootlogo(on):
	"""Luma TV's start-up screen, or OpenPLi's. Luma TV's pictures go in /etc/enigma2, where OpenPLi looks
	first, so none of OpenPLi's own files change; a picture something else had put there is kept and put
	back when Luma TV's start-up screen is switched off. Returns True if Luma TV's is in place."""
	_undo_old_bootlogo()
	state = _boot_state()
	done = True
	for ours, target in ((OUR_BOOTLOGO, ETC_BOOTLOGO), (os.path.join(BOOT_DIR, "backdrop.mvi"), ETC_BACKDROP)):
		name = os.path.basename(target)
		kept = target + ".lumatv-kept"
		try:
			now = _sha1(target)
			if on:
				want = _sha1(ours)
				if want is None:
					done = False
					continue
				if now != want:
					if now is not None and now != state.get(name) and not os.path.exists(kept):
						os.rename(target, kept)  # not Luma TV's: kept for later
					with open(ours, "rb") as f:
						_write_bytes(target, f.read())
				state[name] = want
			else:
				if now is not None and now == state.get(name):
					os.remove(target)
				if os.path.exists(kept) and not os.path.exists(target):
					os.rename(kept, target)
				state.pop(name, None)
		except (IOError, OSError) as e:
			_log("start-up screen %s: %s" % (name, e))
			done = False
	_save_boot_state(state)
	_apply_spinner(on)
	_apply_pre_start(on and not state.get("simple"))
	for name in OLD_BOOT_FILES:  # 1.4.12's progress pictures
		try:
			os.remove(os.path.join(BOOT_DIR, name))
		except OSError:
			pass
	_log("start-up screen:", ("Luma TV" + (" (no moving bar)" if state.get("simple") else "")) if on and done else "OpenPLi")
	return on and done


def _apply_spinner(on):
	"""OpenPLi puts a spinning wheel on the screen whenever it's busy for a moment, so all through start-up
	too, on top of the progress bar. With Luma TV's start-up screen its pictures are swapped for a
	see-through dot; OpenPLi's are kept in spinner/openpli and put back when the start-up screen is switched
	off. enigma2 reads the pictures when it starts, so until then the wheel is just switched off."""
	try:
		from enigma import setSpinnerOnOff
		setSpinnerOnOff(0 if on else int(config.usage.show_spinner.value))
	except Exception as e:
		_log("spinning wheel:", e)
	ours = _sha1(OUR_SPINNER)
	if ours is None or not os.path.isdir(SPINNER_DIR):
		return
	first = os.path.join(SPINNER_DIR, "wait1.png")
	try:
		if on:
			if _sha1(first) == ours:
				return
			frames = [n for n in os.listdir(SPINNER_DIR) if re.match(r"wait\d+\.png$", n)]
			if frames and not os.path.isdir(SPINNER_KEPT):
				os.makedirs(SPINNER_KEPT)
			for n in frames:  # after an OpenPLi update these are its new ones: they replace the kept copies
				os.rename(os.path.join(SPINNER_DIR, n), os.path.join(SPINNER_KEPT, n))
			with open(OUR_SPINNER, "rb") as f:
				_write_bytes(first, f.read())
			_log("spinning wheel: hidden (OpenPLi's %d pictures kept in %s)" % (len(frames), SPINNER_KEPT))
		elif os.path.isdir(SPINNER_KEPT):
			if _sha1(first) == ours:
				os.remove(first)
			for n in os.listdir(SPINNER_KEPT):
				if not os.path.exists(os.path.join(SPINNER_DIR, n)):
					os.rename(os.path.join(SPINNER_KEPT, n), os.path.join(SPINNER_DIR, n))
			if not os.listdir(SPINNER_KEPT):
				os.rmdir(SPINNER_KEPT)
			_log("spinning wheel: OpenPLi's is back")
	except (IOError, OSError) as e:
		_log("spinning wheel:", e)


# ---------------------------------------------------------------- screens

_icons = {}


def icon(name):
	if not name:
		return None
	name = _n(name)  # a country's flag name comes from JSON: unicode on Python 2, which loadPNG refuses
	if name not in _icons:
		path = os.path.join(ICON_DIR, name + ".png")
		_icons[name] = LoadPixmap(path) if os.path.exists(path) else None
	return _icons[name]


class LumaList(Screen):
	"""One list screen for every Luma TV menu: rows of (label, value, icon, key)."""
	skin = """
	<screen name="LumaList" position="center,center" size="1000,760" title="Luma TV">
		<widget source="list" render="Listbox" position="20,20" size="960,650" scrollbarMode="showOnDemand">
			<convert type="TemplatedMultiContent">
				{"template": [
					MultiContentEntryPixmapAlphaBlend(pos = (10,11), size = (72,48), png = 2),
					MultiContentEntryText(pos = (100,0), size = (540,70), flags = RT_HALIGN_LEFT|RT_VALIGN_CENTER, text = 0),
					MultiContentEntryText(pos = (640,0), size = (300,70), flags = RT_HALIGN_RIGHT|RT_VALIGN_CENTER, text = 1)
				],
				"fonts": [gFont("Regular",32)],
				"itemHeight": 70
				}
			</convert>
		</widget>
		<widget source="hint" render="Label" position="20,690" size="960,50" font="Regular;28" halign="left" valign="center"/>
	</screen>"""

	def __init__(self, session, title, build, select, hint=HINT, menu=None, layout=None):
		Screen.__init__(self, session)
		self.skinName = ["LumaInfo", "LumaList"] if layout == "info" else ["LumaList"]
		self.build = build
		self.select = select
		self.menu_action = menu
		self["list"] = List([])
		self["hint"] = StaticText(_n(hint))
		actions = {"ok": self.ok, "cancel": self.close}
		contexts = ["OkCancelActions"]
		if menu:
			contexts.append("MenuActions")
			actions["menu"] = self.menu
		self["actions"] = ActionMap(contexts, actions, -1)
		self.setTitle(_n(title))
		self.refresh()

	def refresh(self):
		index = self["list"].getIndex() if self["list"].list else 0
		rows = [(_n(label), _n(value or ""), icon(iconname), key) for label, value, iconname, key in self.build()]
		self["list"].setList(rows)
		if rows:
			self["list"].setIndex(min(index, len(rows) - 1))

	def ok(self):
		current = self["list"].getCurrent()
		if current:
			try:
				self.select(self, current[3])
			except Exception as e:
				print("[LumaTV] menu action failed:", e)
				open_screen(self.session, MessageBox, "Something went wrong.\n\n%s" % e, MessageBox.TYPE_ERROR, timeout=10)

	def menu(self):
		self.finish(self.menu_action)

	def open_child(self, title, build, select, hint=HINT, layout=None):
		open_with_callback(self.session, self.child_closed, LumaList, title, build, select, hint, None, layout)

	def child_closed(self, result=None):
		if isinstance(result, tuple) and result and result[0] == "done":
			self.close(result)
		else:
			self.refresh()

	def finish(self, action=None):
		"""Close every Luma menu down to live TV (or the channel list), then run action."""
		self.close(("done", action))


def _after_close(result=None):
	"""Callback of the first Luma menu: runs the chosen action once all menus have closed."""
	if isinstance(result, tuple) and len(result) == 2 and result[0] == "done" and result[1]:
		try:
			result[1]()
		except Exception as e:
			print("[LumaTV] action failed:", e)


def open_root(session, title, build, select, hint=HINT, menu=None):
	return open_with_callback(session, _after_close, LumaList, title, build, select, hint, menu)


def _play(nav, ref):
	"""Play a channel without asking for a PIN and without moving the channel list around."""
	for kwargs in ({"checkParentalControl": False, "adjust": False}, {"checkParentalControl": False}, {}):
		try:
			return nav.playService(ref, **kwargs)
		except TypeError:
			continue


_sizes_seen = [False]  # set once this box has reported a picture size, so "no picture" can be trusted
SUBSCRIPTION_WAIT = 5.0  # seconds an encrypted channel gets to show a picture when there is a subscription (the check waits 6 s at most)
_check_running = [False]


def probe_service(session, zapped, pmt_cached=False, picture_wait=5.0):
	"""(status, languages) of the channel that's playing, or (None, None) while still waiting.

	status: free, locked, dead (service not found), empty (no picture), nosignal or busy.
	picture_wait: seconds to wait for a picture before calling a free channel empty (0: don't).
	"""
	from enigma import eDVBServicePMTHandler as H
	service = session.nav.getCurrentService()
	info = service and service.info()
	if not info:
		return None, None
	state = info.getInfo(iServiceInformation.sDVBState)
	if state in (H.eventNoPATEntry, H.eventNoPMT):
		return "dead", None
	if state in (H.eventNoPAT, H.eventTuneFailed, H.eventMisconfiguration):
		return "nosignal", None
	if state == H.eventNoResources:
		return "busy", None
	# enigma2 first reports the PIDs it remembers from last time (no PMT PID, no encryption
	# info); only the channel's real programme table has a PMT PID.
	if info.getInfo(iServiceInformation.sPMTPID) <= 0:
		return None, None
	now = time.time()
	if pmt_cached and now < zapped + 2.0:
		return None, None  # lamedb remembers this channel's PMT PID too: give the real table time to arrive
	langs = []
	tracks = service.audioTracks()
	for i in range(tracks.getNumberOfTracks() if tracks else 0):
		code = norm_lang(tracks.getTrackInfo(i).getLanguage())
		if code and code not in langs:
			langs.append(code)
	langs = langs[:3]
	if info.getInfo(iServiceInformation.sIsCrypted) == 1:
		if not config.plugins.lumatv.subscription.value or not decoder_ready():
			return "locked", langs  # nothing on the box can open it: no point waiting for a picture
		# a subscription card or module may unlock it: only a picture proves it plays
		if info.getInfo(iServiceInformation.sVideoWidth) > 0:
			_sizes_seen[0] = True
			return "free", langs
		if now < zapped + SUBSCRIPTION_WAIT:
			return None, None
		return "locked", langs
	if info.getInfo(iServiceInformation.sVideoPID) <= 0:
		return "empty", langs  # no picture at all: a data or radio service
	if picture_wait:
		if info.getInfo(iServiceInformation.sVideoWidth) > 0:
			_sizes_seen[0] = True
		elif _sizes_seen[0]:
			if now < zapped + picture_wait:
				return None, None
			return "empty", langs  # the picture never started
		elif now < zapped + 3.0:
			return None, None  # give the first channels a moment, in case this box reports picture sizes
	return "free", langs


def note_status(sref, status, langs=None, name=None):
	"""Record what a channel did when it was watched; update the lists if that changes them."""
	if status not in DECIDED:
		return False
	results = load_checks()
	old = results.get(sref, {})
	if old.get("s") == status:
		return False
	entry = {"s": status, "n": name or old.get("n", ""), "t": int(time.time())}
	if langs or old.get("l"):
		entry["l"] = langs or old.get("l")
	results[sref] = entry
	save_checks(results)
	_log("channel %s: %s -> %s" % (entry["n"] or sref, old.get("s"), status))
	if "free" in (status, old.get("s")) or status in ("dead", "empty"):
		lists_changed_soon()
	return True


_lists_pending = [False]


def lists_changed_soon():
	"""Rebuild the lists a few seconds later (once, however many channels changed)."""
	_catalog_cache[1] = None
	if _lists_pending[0]:
		return
	_lists_pending[0] = True

	def update():
		_lists_pending[0] = False
		try:
			apply_hiding(config.plugins.lumatv.hide_locked.value)
			ensure_bouquets()
		except Exception as e:
			_log("lists update failed:", e)

	later(4, update)


class LiveCheck(object):
	"""Keeps the lists honest while you watch.

	When you switch to a channel, Luma TV looks at what it really does. A "free" channel that
	has become paid (some are free only for a while) or that turns out to be a data or
	"service not found" channel is taken out of the lists; a paid one that has become free
	goes in.
	"""

	def __init__(self, session):
		self.session = session
		self.sref = None
		self.zapped = 0
		try:
			session.nav.event.append(self.event)
		except Exception as e:
			_log("live check not started:", e)

	def event(self, what):
		try:
			from enigma import iPlayableService
			if what != iPlayableService.evStart or _check_running[0]:
				return
			sref = playing_sref(self.session)
			if not sref or not is_tv_sref(sref):
				return  # radio, streams and recordings are left alone
			self.sref = sref
			self.zapped = time.time()
			later(1.0, self.poll, self.sref)
		except Exception as e:
			_log("live check:", e)

	def poll(self, sref):
		if sref != self.sref or _check_running[0] or Screens.Standby.inStandby:
			return
		try:
			status, langs = probe_service(self.session, self.zapped, picture_wait=0)
		except Exception as e:
			_log("live check failed:", e)
			return
		if status is None:
			if time.time() < self.zapped + 12:
				later(0.5, self.poll, sref)
			return
		if status in DECIDED:
			name = _service_name(sref)
			if ADULT.search(name or u""):
				return  # never sorted into the lists
			note_status(sref, status, langs, name)


class ChannelCheck(Screen):
	"""Tunes each channel once and records free / locked / dead and the sound language.

	The screen covers the picture and the sound is off while it runs. EXIT stops; what has
	been checked is kept, and the next check carries on from there.
	"""
	skin = """
	<screen name="LumaCheck" position="fill" flags="wfNoBorder" backgroundColor="#000A0F1C">
		<widget source="title" render="Label" position="260,226" size="1400,70" font="Regular;52" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="percent" render="Label" position="260,310" size="1400,160" font="Regular;130" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<eLabel position="360,496" size="1200,24" backgroundColor="#0026324E"/>
		<widget source="progress" render="Progress" position="360,496" size="1200,24" foregroundColor="#003D7BFF" backgroundColor="#0026324E" borderWidth="0" zPosition="1"/>
		<widget source="channel" render="Label" position="260,552" size="1400,56" font="Regular;40" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="status" render="Label" position="260,616" size="1400,50" font="Regular;34" halign="center" valign="center" foregroundColor="#008DB8FF" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="free" render="Label" position="360,690" size="400,50" font="Regular;34" halign="center" valign="center" foregroundColor="#0022C55E" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="paid" render="Label" position="760,690" size="400,50" font="Regular;34" halign="center" valign="center" foregroundColor="#00F59E0B" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="dead" render="Label" position="1160,690" size="400,50" font="Regular;34" halign="center" valign="center" foregroundColor="#00EF4444" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="hint" render="Label" position="260,880" size="1400,96" font="Regular;28" halign="center" valign="center" foregroundColor="#00A3AEC2" backgroundColor="#000A0F1C" transparent="1"/>
	</screen>"""
	NEW_TP_WAIT = 9.0  # seconds to wait for a channel on a new transponder (enigma2 gives up on PAT/PMT after 4 s each)
	SAME_TP_WAIT = 6.0
	SAVE_EVERY = 20  # channels between saves, so a power cut loses little

	def __init__(self, session, services, total=None, counts=None):
		Screen.__init__(self, session)
		self.skinName = ["LumaCheck"]
		self.services = services
		self.total = max(1, total or len(services))
		self.before = self.total - len(services)  # checked in an earlier run
		self.counts = {"free": 0, "locked": 0, "dead": 0, "empty": 0, "other": 0}
		self.counts.update(counts or {})
		self["title"] = StaticText("Checking your channels")
		self["percent"] = StaticText("")
		self["progress"] = Progress(value=self.before, range=self.total)
		self["channel"] = StaticText("Getting ready...")
		self["status"] = StaticText("")
		self["free"] = StaticText("")
		self["paid"] = StaticText("")
		self["dead"] = StaticText("")
		self["hint"] = StaticText("The sound is off while the box checks.\nEXIT stops. Nothing is lost: the next check carries on from here.")
		self["actions"] = ActionMap(["OkCancelActions"], {"cancel": self.ask_stop, "ok": lambda: None}, -1)
		self.results = load_checks()
		self.index = 0
		self.started = time.time()
		self.touched = time.time()
		self.ended = False
		self.asking = False
		self.pending = None
		self.failed_tps = set()
		self.good_tps = set()
		self.last_tp = None
		self.deadline = 0
		self.zapped = 0
		self.pmt_cached = False
		self.previous = session.nav.getCurrentlyPlayingServiceOrGroup()
		self.hide_errors = None
		try:
			self.hide_errors = config.usage.hide_zap_errors.value
			config.usage.hide_zap_errors.value = True
		except AttributeError:
			pass
		self.volume = None
		self.muted = False
		try:
			from enigma import eDVBVolumecontrol
			self.volume = eDVBVolumecontrol.getInstance()
			if not self.volume.isMuted():
				self.volume.volumeMute()
				self.muted = True
		except Exception as e:
			_log("couldn't turn the sound off:", e)
		_check_running[0] = True
		_log("channel check: %d to check, %d done before, %d in all" % (len(services), self.before, self.total))
		self.show_progress(None)
		later(1.0, self.next)
		later(5.0, self.watchdog)

	# progress -------------------------------------------------------------
	def show_progress(self, name):
		done = self.before + self.index
		self["progress"].value = done
		self["percent"].text = "%d%%" % int(100.0 * done / self.total)
		if name is not None:
			self["channel"].text = _n(u"Now checking:  " + _u(name))
		left = len(self.services) - self.index
		if self.index >= 5:
			seconds = (time.time() - self.started) / self.index * left
			eta = "less than a minute left" if seconds < 60 else "about %d minutes left" % int(seconds / 60 + 1)
		elif left:
			eta = "working out the time left"
		else:
			eta = "finishing"
		self["status"].text = "%d of %d channels   |   %s" % (done, self.total, eta)
		self["free"].text = "%d free" % self.counts["free"]
		self["paid"].text = "%d paid" % self.counts["locked"]
		self["dead"].text = "%d not working" % (self.counts["dead"] + self.counts.get("empty", 0))

	def record(self, sref, name, status, langs=None):
		old = self.results.get(sref, {}).get("s")
		if status in DECIDED or old not in DECIDED:  # a bad moment doesn't undo an earlier good result
			entry = {"s": status, "n": name, "t": int(time.time())}
			if langs:
				entry["l"] = langs
			self.results[sref] = entry
		self.counts[status if status in self.counts else "other"] += 1
		self.index += 1
		if self.index % self.SAVE_EVERY == 0:
			try:
				save_checks(self.results)
			except (IOError, OSError) as e:
				_log("couldn't save the check so far:", e)

	# tuning ---------------------------------------------------------------
	def next(self):
		if self.ended:
			return
		self.touched = time.time()
		try:
			self.tune_next()
		except Exception as e:
			_log("check: skipping a channel after an error:", e)
			self.index += 1
			later(0.1, self.next)

	def tune_next(self):
		if Screens.Standby.inStandby:
			self.end(None)
			return
		if self.index >= len(self.services):
			self.end(self.summary(True), complete=True)
			return
		sref, name, tp, self.pmt_cached = self.services[self.index]
		self.show_progress(name)
		if tp in self.failed_tps:
			self.record(sref, name, "nosignal")
			later(0, self.next)
			return
		_play(self.session.nav, _ref(sref))
		self.zapped = time.time()
		self.deadline = self.zapped + (self.SAME_TP_WAIT if tp == self.last_tp else self.NEW_TP_WAIT)
		self.last_tp = tp
		later(0.15, self.poll)

	def probe(self):
		"""(status, languages), or (None, None) while still waiting."""
		return probe_service(self.session, self.zapped, self.pmt_cached)

	def poll(self):
		if self.ended:
			return
		self.touched = time.time()
		if self.index >= len(self.services):
			later(0, self.next)
			return
		sref, name, tp, cached = self.services[self.index]
		try:
			status, langs = self.probe()
		except Exception as e:
			_log("check failed for", name, e)
			status, langs = "unknown", None
		if status is None:
			if time.time() < self.deadline:
				later(0.15, self.poll)
				return
			status = "timeout"
		if status == "nosignal":
			self.failed_tps.add(tp)
			if not self.good_tps and len(self.failed_tps) >= 4:
				self.end("No signal from the dish.\n\nCheck the satellite cable is plugged into the box (LNB IN) and the tuner is set up, then run the check again.", save=False)
				return
		elif status in DECIDED:
			self.good_tps.add(tp)
		self.record(sref, name, status, langs)
		later(0.05, self.next)

	def watchdog(self):
		"""If the check ever stalls, nudge it on to the next channel."""
		if self.ended:
			return
		if time.time() - self.touched > 25 and not self.asking:
			_log("check stalled at channel", self.index, "- carrying on")
			self.touched = time.time()
			self.index = min(self.index + 1, len(self.services))
			later(0, self.next)
		later(5.0, self.watchdog)

	# stopping -------------------------------------------------------------
	def ask_stop(self):
		if self.asking or self.ended:
			return
		self.asking = True
		open_with_callback(self.session, self.stop_answered, MessageBox,
			"Stop checking for now?\n\nWhat has been checked is kept. Next time, the check carries on from here.", MessageBox.TYPE_YESNO)

	def stop_answered(self, yes):
		self.asking = False
		if self.pending is not None:
			args = self.pending
			self.pending = None
			self.end(*args)
		elif yes:
			self.end(self.summary(False))

	def summary(self, complete):
		done = self.before + self.index
		free = sum(1 for r in self.results.values() if r.get("s") == "free")
		if complete:
			text = "All %d channels checked.\n\n%d play for free and are sorted into countries. Paid channels and channels that don't work are hidden." % (self.total, free)
			mine = len(user_hidden())
			if mine:
				text += "\n\n%d channel%s you hid yourself stay%s hidden: Luma TV settings > Channels > Hidden channels." % (mine, "s" if mine != 1 else "", "" if mine != 1 else "s")
			if config.plugins.lumatv.logos_auto.value:
				text += "\n\nChannel logos are being added now. You can carry on watching."
			return text
		return "Stopped after %d of %d channels.\n\n%d play for free so far. The next check carries on from here." % (done, self.total, free)

	def restore(self):
		if self.hide_errors is not None:
			config.usage.hide_zap_errors.value = self.hide_errors
		if self.muted and self.volume:
			self.volume.volumeUnMute()
		if self.previous is not None and not _is_list_ref(self.previous):
			_play(self.session.nav, self.previous)

	def end(self, text, save=True, complete=False):
		if self.ended:
			return
		if self.asking:  # the "Stop checking?" question is open: finish once it's answered
			self.pending = (text, save, complete)
			return
		if self.session.current_dialog is not self:  # something else popped up on top: wait for it
			later(1.0, self.end, text, save, complete)
			return
		self.ended = True
		_check_running[0] = False
		_log("channel check ended: %d of %d done, complete=%s" % (self.before + self.index, self.total, complete))
		self.restore()
		if save:
			save_checks(self.results)
			config.plugins.lumatv.check_state.value = "done" if complete else "stopped"
			_save(config.plugins.lumatv.check_state)
			try:
				apply_hiding(config.plugins.lumatv.hide_locked.value)
				ensure_bouquets(force=True)
			except Exception as e:
				_log("lists after check:", e)
			if config.plugins.lumatv.logos_auto.value:
				later(3, auto_logos, self.session)
			try:
				ensure_good_channel(self.session, u"the channel that was on doesn't play here (channel check)")
			except Exception as e:
				_log("channel after the check:", e)
		self.close(text)


def check_candidates():
	"""Every TV channel, ordered by transponder so the dish changes as little as possible."""
	result = []
	for sref, name, provider, has_ca, flags, stype, pmt_cached in read_services(with_cache=True):
		if stype not in TV_TYPES or ADULT.search(name or u""):
			continue
		parts = sref.split(":")
		result.append((":".join(parts[4:7]), int(parts[3], 16), sref, name or u"?", pmt_cached))
	result.sort()
	return [(sref, name, tp, pmt_cached) for tp, sid, sref, name, pmt_cached in result]


def check_progress():
	"""(every channel, the ones not checked yet, counts of earlier results)"""
	everything = check_candidates()
	results = load_checks()
	left = []
	counts = {"free": 0, "locked": 0, "dead": 0, "empty": 0}
	for item in everything:
		status = results.get(item[0], {}).get("s")
		if status in DECIDED:
			counts[status] += 1
		else:
			left.append(item)
	return everything, left, counts


def _mark_adult():
	results = load_checks()
	changed = False
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype in TV_TYPES and ADULT.search(name or u"") and results.get(sref, {}).get("s") != "skipped":
			results[sref] = {"s": "skipped", "n": name, "t": int(time.time())}
			changed = True
	if changed:
		save_checks(results)


def _minutes(count):
	"""Rough time for checking count channels, as text."""
	minutes = max(1, int(count * 1.2 / 60 + 0.5))
	return "a minute" if minutes == 1 else "%d minutes" % minutes


def run_check(session, services, total, counts):
	_mark_adult()
	open_with_callback(session, lambda text=None: text and _show(session, text, 30), ChannelCheck, services, total, counts)


def start_check(session):
	try:
		if session.nav.getRecordings():
			_show(session, "The box is recording. Run the channel check after the recording has finished.", 10)
			return
	except Exception:
		pass
	everything, left, counts = check_progress()
	if not everything:
		offer_channel_search(session)
		return
	done = len(everything) - len(left)
	if not done:
		open_with_callback(session, lambda yes: yes and run_check(session, everything, len(everything), None), MessageBox,
			"Check which of your %d channels work?\n\nIt takes about %s. The screen goes dark and the sound is off while the box tries each channel. You can stop at any time with EXIT and carry on later.\n\nAfterwards only channels that play are in your lists." % (len(everything), _minutes(len(everything))),
			MessageBox.TYPE_YESNO)
	elif left and config.plugins.lumatv.check_state.value != "done":
		open_with_callback(session, lambda yes: yes and run_check(session, left, len(everything), counts), MessageBox,
			"Carry on checking your channels?\n\n%d of %d are done, %d to go (about %s)." % (done, len(everything), len(left), _minutes(len(left))),
			MessageBox.TYPE_YESNO)
	else:
		free = free_to_recheck(everything)
		choices = [("Check every channel again (about %s)" % _minutes(len(everything)), "all")]
		if free:
			choices.insert(0, ("Check the %d free channels again (about %s)" % (len(free), _minutes(len(free))), "free"))
		if left:
			choices.insert(0, ("Check the %d channels without a result (about %s)" % (len(left), _minutes(len(left))), "left"))

		def chosen(choice):
			if choice and choice[1] == "left":
				run_check(session, left, len(everything), counts)
			elif choice and choice[1] == "free":
				run_check(session, free, len(free), None)
			elif choice:
				run_check(session, everything, len(everything), None)

		open_with_callback(session, chosen, ChoiceBox, title="Your channels were checked on %s." % _check_day(), list=choices)


def free_to_recheck(everything=None):
	"""The channels the last check found free, in check order."""
	everything = check_candidates() if everything is None else everything
	results = load_checks()
	return [item for item in everything if results.get(item[0], {}).get("s") == "free"]


def offer_recheck(session):
	"""Once, after updating to 1.4: the check can now spot channels that show nothing."""
	free = free_to_recheck()
	config.plugins.lumatv.recheck_offered.value = True
	_save(config.plugins.lumatv.recheck_offered)
	if not free:
		return
	open_with_callback(session, lambda yes: yes and run_check(session, free, len(free), None), MessageBox,
		"Luma TV %s is installed (see Luma TV settings > What's new).\n\n"
		"It can now spot channels that show nothing - like DATA - and channels that have become paid.\n\n"
		"Check your %d free channels again? It takes about %s." % (installed_version(), len(free), _minutes(len(free))),
		MessageBox.TYPE_YESNO)


def _check_day():
	stamps = [r.get("t", 0) for r in load_checks().values() if r.get("s") in DECIDED]
	return time.strftime("%d %b", time.localtime(max(stamps))) if stamps else "?"


def _infobar():
	from Screens.InfoBar import InfoBar
	return InfoBar.instance


# ---------------------------------------------------------------- search for channels (dish and scan)
#
# A new or reset box has its tuner's dish inputs on "automatic", which OpenPLi counts as no satellite:
# every scan then finds nothing. Search for channels first runs OpenPLi's own satellite finder
# (Screens.AutoDiseqc, what "automatic" in Tuner configuration runs) on each satellite tuner that isn't
# set up, then scans the satellites it found - free channels only, unless the box can open paid ones -
# and offers the channel check. It looks at what the box has instead of assuming: which tuners and of
# what kind, and how this OpenPLi version calls the finder. Boxes with only an aerial or cable tuner
# get OpenPLi's own Automatic scan, which knows those.

SAT_AUTO = "3600"  # OpenPLi's "automatic": the satellite finder fills the dish input in
SAT_NONE = "3601"  # "nothing connected"
DISH_PORTS = 2  # inputs the finder tries: a dish with one LNB, or two satellites on an A/B switch
DISH_KEYS = ("configMode", "diseqcMode", "diseqcA", "diseqcB", "diseqcC", "diseqcD")
DISH_AUTO = {"configMode": "simple", "diseqcMode": "diseqc_a_b", "diseqcA": SAT_AUTO, "diseqcB": SAT_AUTO,
	"diseqcC": SAT_NONE, "diseqcD": SAT_NONE}
SIMPLE_MODES = ("single", "toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d")  # not motorised dishes
SAT_NAMES = {130: u"Hotbird", 192: u"Astra", 235: u"Astra", 282: u"Astra", 48: u"Astra", 90: u"Eutelsat",
	160: u"Eutelsat", 70: u"Eutelsat", 360: u"Eutelsat", 3592: u"Thor", 420: u"Turksat", 390: u"Hellas Sat",
	3300: u"Hispasat"}
DISH_ADVICE = (u"Check that the cable from the dish is plugged into the box's LNB IN socket and that nothing blocks "
	u"the dish's view of the sky, then search again.")
SHOWIFRAME = "/usr/bin/showiframe"
BACKGROUND = os.path.join(PLUGIN_DIR, "background.mvi")  # the start-up screen's plain background, for when no channel plays
_searching = [False]


def _nims():
	from Components.NimManager import nimmanager
	return nimmanager


def _tuners(kind):
	"""The box's tuners of one kind: "sat" (FBC links left out: they follow their first tuner) or
	"other" (aerial, cable or ATSC)."""
	try:
		slots = list(_nims().nim_slots)
	except Exception as e:
		_log("tuners:", e)
		return []
	result = []
	for nim in slots:
		try:
			sat = nim.isCompatible("DVB-S")
			if kind == "sat" and sat and not getattr(nim, "isFBCLink", lambda: False)():
				result.append(nim)
			elif kind == "other" and not sat and any(nim.isCompatible(t) for t in ("DVB-C", "DVB-T", "ATSC")):
				result.append(nim)
		except Exception:
			continue
	return result


def tuner_sats(slot):
	"""[(orbital position, name)] the tuner is set up for: empty while its dish inputs are still on
	"automatic" or "nothing connected" (a new or reset box)."""
	try:
		nm = _nims()
		if not nm.somethingConnected(slot):
			return []
		return [(int(s[0]), _u(s[1])) for s in nm.getSatListForNim(slot)]
	except Exception as e:
		_log("tuner %s satellites: %s" % (slot, e))
		return []


def box_sats():
	"""Every satellite the box's tuners are set up for, once each, in tuner order."""
	seen = []
	for nim in _tuners("sat"):
		for pos, name in tuner_sats(nim.slot):
			if pos not in [p for p, n in seen]:
				seen.append((pos, name))
	return seen


def sat_label(pos, name=u""):
	"""u"Hotbird 13.0°E" from an orbital position (130) and OpenPLi's name for the satellite."""
	east = pos <= 1800
	where = u"%.1f°%s" % ((pos if east else 3600 - pos) / 10.0, u"E" if east else u"W")
	short = SAT_NAMES.get(pos)
	if not short:
		short = re.sub(u"^\\s*\\d+(\\.\\d+)?\\s*[EeWw]\\s*", u"", _u(name or u"")).split(u"/")[0].strip()[:18] or u"Satellite"
	return u"%s %s" % (short, where)


def sats_text(sats):
	labels = [sat_label(p, n) for p, n in sats]
	return labels[0] if len(labels) == 1 else u", ".join(labels[:-1]) + u" and " + labels[-1]


def dish_summary():
	"""For the Channels menu: the satellites the box searches, or what's missing."""
	if not _tuners("sat"):
		return u"aerial / cable" if _tuners("other") else u"no tuner"
	sats = box_sats()
	if not sats:
		return u"dish not set up"
	label = sat_label(*sats[0])
	return label if len(sats) == 1 else u"%s +%d" % (label, len(sats) - 1)


def has_channels():
	return bool(check_candidates())


def _dish_settings(slot):
	nim = config.Nims[slot]
	return dict((key, getattr(nim, key).value) for key in DISH_KEYS if hasattr(nim, key))


def _set_dish(slot, values):
	"""Set and save a tuner's dish settings and pass them to the tuner driver, as OpenPLi's Tuner
	configuration does."""
	nim = config.Nims[slot]
	for key in DISH_KEYS:
		if key in values and hasattr(nim, key):
			try:
				getattr(nim, key).value = values[key]
			except Exception as e:
				_log("dish setting %s=%s: %s" % (key, values[key], e))
	try:
		nim.save()
		configfile.save()
	except Exception as e:
		_log("saving the dish settings:", e)
	try:
		_nims().sec.update()
	except Exception as e:
		_log("tuner update:", e)


def _finder_tuners(again):
	"""Satellite tuners for the finder: the ones without a satellite, or with again ("Find the satellite
	dish again") every one in OpenPLi's simple mode. Advanced settings, motorised dishes and tuners that
	share another tuner's cable are left alone; a tuner switched off is only used if nothing else can be."""
	simple, off = [], []
	for nim in _tuners("sat"):
		try:
			c = config.Nims[nim.slot]
			mode = c.configMode.value
			if mode == "simple" and c.diseqcMode.value in SIMPLE_MODES:
				if again or not tuner_sats(nim.slot):
					simple.append(nim.slot)
			elif mode == "nothing":
				off.append(nim.slot)
		except Exception as e:
			_log("tuner %s: %s" % (nim.slot, e))
	if not simple and off and not box_sats():
		return off[:1]
	return simple


def _finder(slot):
	"""OpenPLi's satellite finder and its arguments for this box, going by the names it takes:
	OpenPLi 8.3 (tuner, inputs, voltage/tone setting, DiSEqC-on-change setting), 9.1 the same plus the
	search order, 9.2 and 10 (tuner, inputs, search order)."""
	from Screens.AutoDiseqc import AutoDiseqc
	init = getattr(AutoDiseqc.__init__, "__func__", AutoDiseqc.__init__)
	code = getattr(init, "__code__", None) or getattr(init, "func_code", None)
	names = code.co_varnames[:code.co_argcount] if code is not None else ()
	args = [slot, DISH_PORTS]
	if "simple_tone" in names:
		nim = config.Nims[slot]
		args += [nim.simpleDiSEqCSetVoltageTone, nim.simpleDiSEqCOnlyOnSatChange]
	if "order" in names:
		args.append("all")
	return AutoDiseqc, tuple(args)


def scan_plan(only_free):
	"""OpenPLi's scan list for the satellite tuners, each satellite once (like its Automatic scan):
	[{"transponders", "feid", "flags"}]. The scan follows the satellite's network tables to find new
	transponders and replaces the channels it had for those satellites."""
	from Screens.ScanSetup import getInitialTransponderList
	from enigma import eComponentScan
	flags = eComponentScan.scanNetworkSearch | eComponentScan.scanRemoveServices
	if only_free:
		flags |= eComponentScan.scanOnlyFree
	plan, done = [], []
	for nim in _tuners("sat"):
		tlist = []
		for pos, name in tuner_sats(nim.slot):
			if pos not in done:
				done.append(pos)
				getInitialTransponderList(tlist, pos, nim.slot)
		if tlist:
			plan.append({"transponders": tlist, "feid": nim.slot, "flags": flags})
	return plan


def first_channel():
	"""(sref, country id) of the first channel of the first country list. Before there are lists (no
	channel check yet, on a satellite Luma TV has no free list for): the first TV channel that isn't
	encrypted, with country None. (None, None) when there's nothing to play."""
	try:
		for country in build_catalog().get("countries", []):
			for category in country.get("categories", []):
				for name, sref in category.get("channels", []):
					return sref, country["id"]
	except Exception as e:
		_log("first channel:", e)
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype in TV_TYPES and name and not has_ca and not ADULT.search(name):
			return sref, None
	return None, None


def show_background(session):
	"""With no channel playing (a new box has none yet) the start-up screen would stay behind the menus.
	Put its plain background there instead. Only then: while a channel is on, enigma2 has the video
	decoder, and a picture sent to it can leave the box with no picture or sound until it restarts."""
	if not config.plugins.lumatv.bootlogo.value or not os.path.exists(BACKGROUND) or not os.path.exists(SHOWIFRAME):
		return
	try:
		if Screens.Standby.inStandby or session.nav.getCurrentlyPlayingServiceReference() is not None:
			return
		Console().ePopen("%s %s" % (SHOWIFRAME, BACKGROUND), lambda *args: None)
		_log("nothing playing: plain background")
	except Exception as e:
		_log("background:", e)


# ---------------------------------------------------------------- start-up progress bar
#
# showiframe puts a picture on the screen through the video decoder that the TV uses. That is safe
# while nothing else touches the decoder: before enigma2 starts (OpenPLi's own bootlogo.sh and
# enigma2.sh), while it loads its settings, and once its plugins are loaded but before the first
# channel. It isn't safe while enigma2 and its Videomode plugin set up the picture, or right as the
# first channel starts: on a Zgemma H9S (OpenPLi 9.2) Luma TV 1.4.12's pictures at those moments left
# the box with no picture or sound until it restarted. So:
#   10%      OpenPLi's bootlogo.sh, when the box is switched on (/etc/enigma2/bootlogo.mvi)
#   30%      OpenPLi's enigma2.sh, as enigma2 starts (/etc/enigma2/backdrop.mvi)
#   35-70%   boot/progress.sh, started by /usr/bin/enigma2_pre_start.sh, while enigma2 loads its
#            settings; it stops before enigma2 sets up the picture
#   90, 100% Luma TV, once the plugins are loaded, then a pause before the first channel
# After that Luma TV checks that the first channel has a picture. If it hasn't, this box gets the
# start-up screen without the moving bar (just OpenPLi's two pictures) and a restart is offered.

PRE_START = "/usr/bin/enigma2_pre_start.sh"  # OpenPLi's enigma2.sh runs this just before enigma2
PRE_START_KEPT = "/usr/bin/enigma2_pre_start.lumatv-kept"  # one that was there before Luma TV's
PRE_START_MARK = "# Luma TV start-up screen"
PROGRESS_PID = "/tmp/lumatv_progress.pid"  # boot/progress.sh while it runs
BOOT_HOLD = 1.8  # seconds at 100% (after showiframe has finished) before the first channel
PICTURE_WAIT = 15  # seconds a channel may have its signal but no picture before it counts as stuck
OLD_BOOT_FILES = ["plugins_%d.mvi" % p for p in range(40, 90, 5)] + ["tv.mvi"]  # 1.4.12's
_boot_used = [False]  # Luma TV's pictures went to the decoder in this start-up


def _pre_start_text():
	return ("#!/bin/sh\n"
		"%s: the progress bar while enigma2 starts. Put here by Luma TV\n"
		"# (Luma TV settings > Screen and look > Luma TV start-up screen); switching that off takes it away.\n"
		"[ -x %s ] && %s\n"
		"[ -f %s/progress.sh ] && /bin/sh %s/progress.sh </dev/null >/dev/null 2>&1 &\n"
		"exit 0\n") % (PRE_START_MARK, PRE_START_KEPT, PRE_START_KEPT, BOOT_DIR, BOOT_DIR)


def _apply_pre_start(on):
	"""Luma TV's enigma2_pre_start.sh (it starts boot/progress.sh), or whatever was there before."""
	try:
		now = None
		if os.path.exists(PRE_START):
			with open(PRE_START) as f:
				now = f.read()
		mine = now is not None and PRE_START_MARK in now
		if on:
			want = _pre_start_text()
			if now != want:
				if now is not None and not mine and not os.path.exists(PRE_START_KEPT):
					os.rename(PRE_START, PRE_START_KEPT)  # someone else's: kept, and still run first
				_write_bytes(PRE_START, want.encode("utf-8"))
			if os.stat(PRE_START).st_mode & 0o777 != 0o755:
				os.chmod(PRE_START, 0o755)
		else:
			if mine:
				os.remove(PRE_START)
			if os.path.exists(PRE_START_KEPT) and not os.path.exists(PRE_START):
				os.rename(PRE_START_KEPT, PRE_START)
	except (IOError, OSError) as e:
		_log("start-up progress bar:", e)


def _stop_progress_animator():
	"""Stop boot/progress.sh if it's still going (this start-up was quicker than the last)."""
	try:
		with open(PROGRESS_PID) as f:
			pid = int(f.read().strip() or 0)
	except (IOError, OSError, ValueError):
		return False
	running = False
	try:
		with open("/proc/%d/cmdline" % pid) as f:
			running = "progress.sh" in f.read()
	except (IOError, OSError):
		pass
	if running:
		try:
			os.kill(pid, signal.SIGTERM)
			_log("start-up: stopped the progress bar's script, which was still going")
		except OSError:
			running = False
	try:
		os.remove(PROGRESS_PID)
	except OSError:
		pass
	return running


_monotonic = getattr(time, "monotonic", None) or (lambda: os.times()[4])  # Python 2: os.times()[4] never jumps


def _showiframe(path):
	"""Put a picture on the screen. showiframe hands it to the video decoder and returns straight away;
	a copy of it keeps the decoder for about 0.2 s more."""
	with open(os.devnull, "wb") as null:  # close_fds: it mustn't hold on to enigma2's devices (Python 2 keeps them by default)
		if PY2:
			subprocess.call([SHOWIFRAME, path], stdout=null, stderr=null, close_fds=True)
		else:
			subprocess.call([SHOWIFRAME, path], stdout=null, stderr=null, close_fds=True, timeout=5)


def _showiframe_busy():
	"""True while a showiframe still has the video decoder. (One that has ended but not been tidied away
	yet - a zombie - holds nothing any more.)"""
	try:
		pids = [p for p in os.listdir("/proc") if p.isdigit()]
	except OSError:
		return False
	for pid in pids:
		try:
			with open("/proc/%s/stat" % pid) as f:
				stat = f.read()  # "1234 (showiframe) S 1 ..."
		except (IOError, OSError):
			continue
		name, _, rest = stat.partition("(")[2].rpartition(")")
		if name == "showiframe" and rest.split()[:1] != ["Z"]:
			return True
	return False


def _wait_showiframe(limit):
	"""Wait (at most limit seconds) until showiframe has let go of the video decoder: a second picture, or
	the first channel, can't use it before then."""
	until = _monotonic() + limit
	while _showiframe_busy() and _monotonic() < until:
		time.sleep(0.05)


def _starting_up():
	"""True while enigma2 is starting: OpenPLi's Tools.Profile has its timings file open until then."""
	try:
		from Tools import Profile
	except ImportError:
		return False
	return getattr(Profile, "profile_file", None) is not None


def _starting_in_standby():
	"""enigma2 is about to go into standby (a timer woke the box, or it starts in standby)."""
	try:
		from Tools import Notifications
		return any(getattr(n[0], "__name__", "") == "Standby" for n in Notifications.notifications)
	except Exception:
		return False


def _boot_moving():
	"""The moving progress bar is on for this box (not just OpenPLi's two pictures)."""
	return config.plugins.lumatv.bootlogo.value and not _boot_state().get("simple")


def _boot_import():
	"""When enigma2 loads Luma TV during start-up, which is while it loads its plugins (the Videomode
	plugin sets up the picture then): boot/progress.sh should have finished long before, but if this
	start-up is quicker than the last one, stop it now. And no spinning wheel on top of the bar."""
	if not _starting_up():
		return
	_stop_progress_animator()
	if config.plugins.lumatv.bootlogo.value:
		try:
			from enigma import setSpinnerOnOff
			setSpinnerOnOff(0)
		except Exception:
			pass


def _boot_finish(session):
	"""At session start: every plugin is loaded and the first channel comes next. Take the bar to 90%
	and 100%, then wait a moment, so the box has settled and showiframe let go of the video decoder
	well before the first channel starts."""
	if not _boot_moving() or not os.path.exists(SHOWIFRAME) or not _starting_up() or _starting_in_standby():
		return
	pictures = [os.path.join(BOOT_DIR, name) for name in ("tv_90.mvi", "ready_100.mvi")]
	if not all(os.path.exists(p) for p in pictures):
		return
	try:
		_stop_progress_animator()
		_boot_used[0] = True
		_wait_showiframe(2.0)
		_showiframe(pictures[0])  # 90% Starting the TV...
		time.sleep(1.0)
		_wait_showiframe(2.0)
		_showiframe(pictures[1])  # 100% Ready
		time.sleep(0.3)
		_wait_showiframe(2.0)
		time.sleep(BOOT_HOLD)
	except Exception as e:
		_log("start-up screen:", e)


def _picture_check(session, since=None, until=None):
	"""After a start-up with Luma TV's moving progress bar: the first channel should have a picture. If
	the channel comes in (signal, a video stream) but no picture comes, the video decoder is stuck."""
	now = time.time()
	if until is None:
		until = now + 45
	try:
		if Screens.Standby.inStandby or not _boot_moving():
			return
		service = session.nav.getCurrentService()
		info = service and service.info()
		if info:
			if info.getInfo(iServiceInformation.sVideoWidth) > 0:
				return  # a picture: fine
			from enigma import iFrontendInformation
			feinfo = service.frontendInfo()
			locked = feinfo is not None and feinfo.getFrontendInfo(iFrontendInformation.lockState) == 1
			sref = playing_sref(session)
			# only a channel known to have a picture (the channel check or watching it found it "free"),
			# so a channel that's just off the air can't count
			known = bool(sref) and load_checks().get(sref, {}).get("s") == "free"
			if known and info.getInfo(iServiceInformation.sVideoPID) > 0 and locked and not playing_failed(session):
				since = since or now
				if now - since >= PICTURE_WAIT:
					_picture_stuck(session)
					return
			else:
				since = None
		else:
			since = None
	except Exception as e:
		_log("picture check:", e)
		return
	if now < until:
		later(3, _picture_check, session, since, until)


def _picture_stuck(session):
	"""The first channel has its signal but no picture: Luma TV's moving start-up screen doesn't suit
	this box. Use OpenPLi's two pictures only from now on, and offer the restart that clears it."""
	state = _boot_state()
	state["simple"] = True
	_save_boot_state(state)
	_apply_pre_start(False)
	_log("picture check: the channel has a signal but no picture - the start-up screen won't move on this box any more")

	def answered(restart):
		if restart:
			from Screens.Standby import TryQuitMainloop
			open_screen(session, TryQuitMainloop, 2)
	open_screen(session, MessageBox,
		"The TV picture didn't start. On some boxes Luma TV's moving start-up screen can stop the picture, "
		"so this box will show the start-up screen without the moving bar from now on.\n\n"
		"Restart the box now to get the picture back?", MessageBox.TYPE_YESNO, callback=answered)


class ChannelSearch(object):
	"""One run of Search for channels: the dish (when it isn't set up, or again on request), the scan,
	then a picture and the offer to check which channels work."""

	def __init__(self, session, again=False):
		self.session = session
		self.again = again
		self.queue = []
		self.saved = {}
		self.found = []
		self.slot = None
		try:
			self.previous = session.nav.getCurrentlyPlayingServiceOrGroup()
		except Exception:
			self.previous = None

	def guard(self, function):
		"""function as a callback that can't take the box down (enigma2 restarts on an error in one):
		an error ends the search with a message."""
		def run(*args):
			try:
				return function(*args)
			except Exception as e:
				_log("channel search stopped in %s: %s" % (getattr(function, "__name__", "?"), e))
				_searching[0] = False
				_show(self.session, u"The channel search stopped because of an error.\n\n%s" % e, 20)
		return run

	def start(self):
		if _searching[0] or _check_running[0]:
			return
		_searching[0] = True
		self.queue = _finder_tuners(self.again)
		_log("channel search: satellites %s, dish finder on tuners %s" % (
			sats_text(box_sats()) if box_sats() else "none", ",".join(chr(65 + s) for s in self.queue) or "none"))
		if not self.queue:
			self.scan()
			return
		try:
			self.session.nav.stopService()
		except Exception as e:
			_log("stopping the TV:", e)
		self.next_tuner()

	def next_tuner(self):
		if not self.queue:
			sats = box_sats()
			if self.found or (sats and not self.again):
				self.scan()
			elif sats:
				self.finish(u"Luma TV couldn't find a satellite, so the dish settings are as they were (%s).\n\n%s" % (sats_text(sats), DISH_ADVICE))
			else:
				self.finish(u"Luma TV couldn't find a satellite.\n\n" + DISH_ADVICE)
			return
		slot = self.slot = self.queue.pop(0)
		self.saved[slot] = _dish_settings(slot)
		try:
			_set_dish(slot, DISH_AUTO)
			screen, args = _finder(slot)
		except Exception as e:
			_log("satellite finder:", e)
			self.finder_done(False)
			return
		_log("looking for the dish on tuner %s" % chr(65 + slot))
		if open_with_callback(self.session, self.guard(self.finder_done), screen, *args) is None:
			self.finder_done(False)

	def finder_done(self, found=False, *rest):
		slot = self.slot
		sats = tuner_sats(slot) if found else []
		if sats:
			_log("tuner %s: %s" % (chr(65 + slot), sats_text(sats)))
			self.found.extend(sats)
		else:
			_log("tuner %s: no satellite found, its settings are as before" % chr(65 + slot))
			_set_dish(slot, self.saved.get(slot) or {})
		self.next_tuner()

	def scan(self):
		only_free = not decoder_ready()
		try:
			plan = scan_plan(only_free)
		except Exception as e:
			_log("scan list:", e)
			plan = []
		if not plan:
			self.finish(u"There's nothing to search: this box has no satellite set up.\n\n" + DISH_ADVICE)
			return
		_log("channel search: %d transponders on %s, %s" % (sum(len(p["transponders"]) for p in plan), sats_text(box_sats()),
			"free channels only" if only_free else "free and paid channels"))
		try:
			from Screens.ServiceScan import ServiceScan
		except Exception as e:
			self.finish(u"The channel search couldn't start.\n\n%s" % e)
			return
		if open_with_callback(self.session, self.guard(self.scan_done), ServiceScan, scanList=plan) is None:
			self.finish(u"The channel search couldn't start.")

	def scan_done(self, *result):
		_searching[0] = False
		try:
			apply_hiding(config.plugins.lumatv.hide_locked.value)
			ensure_bouquets(force=True)
		except Exception as e:
			_log("lists after the search:", e)
		everything, left, counts = check_progress()
		_log("channel search done: %d channels, %d not checked yet" % (len(everything), len(left)))
		if not everything:
			self.finish(u"The search didn't find any channels.\n\n" + DISH_ADVICE +
				u"\n\nIf the box was moved or the dish changed, choose Find the satellite dish again.")
			return
		self.play()
		session = self.session
		if not left:
			_show(session, u"The search found %d channels. Your lists are up to date." % len(everything), 8)
			return
		lc = config.plugins.lumatv
		lc.check_state.value = ""
		_save(lc.check_state)
		done = len(everything) - len(left)

		def answered(yes=False):
			if yes:
				run_check(session, left, len(everything), counts if done else None)
			else:
				_show(session, u"Your lists show the channels Luma TV already knows are free. To sort the rest: "
					u"Luma TV settings > Channels > Check which channels work.", 10)

		open_with_callback(session, answered, MessageBox, _n(
			u"The search found %d channels%s.\n\nCheck which ones work now? It takes about %s. The screen goes dark while "
			u"the box tries each channel, and afterwards only channels that play are in your lists."
			% (len(everything), (u" (%d new)" % len(left)) if done else u"", _minutes(len(left)))), MessageBox.TYPE_YESNO)

	def play(self):
		"""A picture after the search, with the channel list on one of Luma TV's countries: the channel
		OpenPLi's scan put on (OK on a found channel) or the one that was on before, if it's in Luma TV's
		lists, or else the first channel of the first list. Never OpenPLi's "Last Scanned" list."""
		catalog = build_catalog()
		before = short_sref(self.previous.toString()) if self.previous is not None else None
		for sref in (playing_sref(self.session), before):
			country = country_of(catalog, sref) if sref else None
			if country:
				zap_to(self.session, sref, country["id"])
				return
		go_to_first_channel(self.session, u"after the channel search")

	def finish(self, text):
		_searching[0] = False
		self.play()
		show_background(self.session)
		_show(self.session, text, 60)


def start_search(session, again=False):
	search = ChannelSearch(session, again)
	search.guard(search.start)()


def _search_question(intro=u""):
	sats = box_sats()
	what = u"channels" if decoder_ready() else u"free channels"
	if sats:
		how = u"The box searches %s for %s. It takes a few minutes, and the picture is off while it searches." % (sats_text(sats), what)
	else:
		how = (u"First the box finds which satellite your dish points at, then it searches it for %s. It takes about 5 "
			u"minutes, and the picture is off while it searches." % what)
	return _n((intro + u"\n\n" if intro else u"") + u"Search for channels now?\n\n" + how)


def openpli_scan(session):
	"""OpenPLi's own Automatic scan, for aerial and cable tuners. The lists are redone when it closes."""
	try:
		from Screens.ScanSetup import ScanSimple
	except Exception as e:
		_show(session, u"Couldn't open OpenPLi's automatic scan.\n\n%s" % e, 10)
		return
	search = ChannelSearch(session)
	open_with_callback(session, search.guard(search.scan_done), ScanSimple)


def offer_channel_search(session, intro=u"There are no channels on this box yet."):
	"""Yes/No: search for channels (when there are none, at start-up or from the channel check)."""
	if _searching[0] or _check_running[0]:
		return
	if not _tuners("sat"):
		if _tuners("other"):
			open_with_callback(session, lambda yes=False: yes and openpli_scan(session), MessageBox, _n(
				intro + u"\n\nThis box's tuner is for an aerial or cable. Search with OpenPLi's automatic scan now?"), MessageBox.TYPE_YESNO)
		else:
			_show(session, intro + u"\n\nThis box has no tuner to search with.", 10)
		return
	open_with_callback(session, lambda yes=False: yes and start_search(session), MessageBox, _search_question(intro), MessageBox.TYPE_YESNO)


def open_channel_search(session):
	"""Luma TV settings > Channels > Search for channels."""
	if _searching[0] or _check_running[0]:
		return
	try:
		if session.nav.getRecordings():
			_show(session, u"The box is recording. Search for channels after the recording has finished.", 10)
			return
	except Exception:
		pass
	sat, other = _tuners("sat"), _tuners("other")
	sats = box_sats()
	if not sat or (not sats and not other):
		offer_channel_search(session, u"")
		return
	choices = []
	if sats:
		choices.append((_n(u"Search %s" % sats_text(sats)), "search"))
		choices.append((_n(u"Find the satellite dish again, then search"), "dish"))
	else:
		choices.append((_n(u"Find the satellite dish, then search"), "search"))
	if other:
		choices.append((_n(u"Aerial or cable: OpenPLi's automatic scan"), "other"))

	def chosen(choice=None):
		if not choice:
			return
		if choice[1] == "other":
			openpli_scan(session)
		else:
			start_search(session, again=choice[1] == "dish")

	open_with_callback(session, chosen, ChoiceBox, title=_n(u"Search for channels. It takes a few minutes, and the picture is "
		u"off while it searches."), list=choices)


# ---------------------------------------------------------------- Favourites

FAV_FILE = "userbouquet.favourites.tv"
FAV_REF = BOUQUET_REF % FAV_FILE


def ensure_favourites():
	"""Make sure OpenPLi's Favourites list exists and is in bouquets.tv. Returns True if it was added."""
	path = os.path.join(E2, FAV_FILE)
	changed = False
	if not os.path.exists(path):
		_write_lines(path, ["#NAME Favourites (TV)"])
		changed = True
	bouquets = os.path.join(E2, "bouquets.tv")
	lines = _read_lines(bouquets)
	if not any(FAV_FILE in line for line in lines):
		if not lines or not lines[0].startswith("#NAME"):
			lines.insert(0, "#NAME User - bouquets (TV)")
		lines.append("#SERVICE " + FAV_REF)
		_write_lines(bouquets, lines)
		changed = True
	if changed:
		eDVBDB.getInstance().reloadBouquets()
	return changed


def favourite_srefs():
	"""The channels in the Favourites list, in order."""
	out = []
	for line in _read_lines(os.path.join(E2, FAV_FILE)):
		if line.startswith("#SERVICE "):
			sref = short_sref(line[9:].strip())
			if sref.startswith("1:0:") and sref not in out:
				out.append(sref)
	return out


def set_favourite(sref, add=True):
	"""Add a channel to the Favourites list (at the end), or take it out."""
	ensure_favourites()
	path = os.path.join(E2, FAV_FILE)
	sref = short_sref(sref)
	lines = _read_lines(path) or ["#NAME Favourites (TV)"]
	out = []
	skip_description = False
	for line in lines:
		if skip_description and line.startswith("#DESCRIPTION"):
			skip_description = False
			continue
		skip_description = False
		if line.startswith("#SERVICE ") and short_sref(line[9:].strip()) == sref:
			skip_description = True  # taken out (and added again below, if adding)
			continue
		out.append(line)
	if add:
		out.append("#SERVICE " + sref)
	_write_lines(path, out)
	eDVBDB.getInstance().reloadBouquets()
	_refresh_lists()


def _enter_list(csel, target):
	"""Point the channel list at a country/category, All, Favourites or the list of lists. Raises if it can't."""
	if target == "all":
		csel.showAllServices()
		return
	if target == "fav":
		ensure_favourites()
	csel.clearPath()
	if hasattr(csel, "recallBouquetMode"):
		csel.recallBouquetMode()
	csel.enterPath(csel.bouquet_root)
	if target == "fav":
		csel.enterPath(_ref(FAV_REF))
	elif target != "lists":
		cc, cat = target
		csel.enterPath(_ref(BOUQUET_REF % country_file(cc)))
		if not is_flat(cc):
			csel.enterPath(_ref(BOUQUET_REF % category_file(cc, cat)))


def show_in_list(session, csel, target, show=True):
	"""Point the channel list at a country/category (or All / Favourites) and show it."""
	opened_here = csel is None
	if csel is None:
		csel = _infobar().servicelist
	try:
		_enter_list(csel, target)
	except Exception as e:
		_log("couldn't open that list:", e)
	if opened_here and show:
		session.execDialog(csel)
	return csel


def _same_channel(a, b):
	try:
		return a is not None and b is not None and short_sref(a.toString()) == short_sref(b.toString())
	except Exception:
		return False


def _is_list_ref(ref):
	"""True for a channel list (a bouquet), which isn't something to play."""
	try:
		return ref is not None and "FROM BOUQUET" in ref.toString()
	except Exception:
		return False


def _country_root(cc):
	"""OpenPLi's saved channel-list path (config.tv.lastroot) for a country's channel list, or None."""
	if not cc or not os.path.exists(os.path.join(E2, country_file(cc))):
		return None
	path = [BOUQUET_REF % "bouquets.tv", BOUQUET_REF % country_file(cc)]
	if not is_flat(cc):
		path.append(BOUQUET_REF % category_file(cc, "all"))
	return _n(";".join(path) + ";")


def _remember_start_channel(ref, cc=None):
	"""Make ref the start-up channel, with OpenPLi's saved channel list on its country. At start-up
	OpenPLi opens the saved list, puts the cursor on the saved channel and plays whatever the cursor is
	on: a channel that isn't in the saved list would leave it playing the list's first line instead."""
	root = _country_root(cc)
	if root is None:
		return False
	try:
		config.tv.lastroot.value = root
		config.tv.lastroot.save()
		config.tv.lastservice.value = _n(ref.toString())
		config.tv.lastservice.save()
		return True
	except Exception as e:
		_log("start-up channel not saved:", e)
		return False


def _fix_start_channel():
	"""Runs before OpenPLi plays the start-up channel. If the saved channel is a whole channel list, or
	the saved list is the list of lists, OpenPLi would "play" a channel list: no picture and no channel.
	(Luma TV 1.4.9 and 1.4.10 left that behind on OpenPLi 8.) Start on the first channel of the first
	country instead."""
	try:
		if config.servicelist.lastmode.value == "radio":
			return False
		service = config.tv.lastservice.value or ""
		root = [x for x in (config.tv.lastroot.value or "").split(";") if x]
	except AttributeError:
		return False
	on_list_of_lists = not root or (len(root) == 1 and '"bouquets.tv"' in root[0])
	if "FROM BOUQUET" not in service and not (service and on_list_of_lists):
		return False
	sref, cc = first_channel()
	if sref and _remember_start_channel(_ref(sref), cc):
		_log("the start-up channel was a channel list: now %s" % sref)
	else:
		config.tv.lastservice.value = ""
		config.tv.lastservice.save()
		_log("the start-up channel was a channel list: none for now")
	return True


def zap_to(session, sref, cc, csel=None):
	"""Play a channel, with the channel list set to its country so P+/P- stay in that country.

	It only ever zaps to the channel itself. If the list can't be set to the country, or the channel
	isn't in it, the channel is played directly and becomes the start-up channel. (1.4.9 and 1.4.10
	on OpenPLi 8: the country list couldn't be opened, the channel list stayed on the list of lists,
	and its zap "played" the first country's list - no picture, and that list became the start-up
	channel.) Returns True if the channel list did the zap."""
	ref = _ref(sref)
	try:
		if csel is None:
			csel = _infobar().servicelist
		_enter_list(csel, (cc, "all"))
		csel.setCurrentSelection(ref)
		if not _same_channel(csel.getCurrentSelection(), ref):
			raise ValueError("the channel isn't in that list")
		if getattr(csel, "execing", False):
			csel.channelSelected()  # plays it and closes the channel list
		else:
			csel.zap()
		return True
	except Exception as e:
		_log("zap to %s through the channel list didn't work (%s): playing it directly" % (sref, e))
	session.nav.playService(ref)
	_remember_start_channel(ref, cc)
	return False


def open_countries(session, csel=None, parent=None):
	catalog = build_catalog()

	def build():
		rows = []
		for country in catalog.get("countries", []):
			rows.append((country["name"], "%d channels" % country_size(country), "flag_" + country.get("flag", "world"), ("country", country)))
		favourites = len(favourite_srefs())
		rows.insert(0, ("Favourites", u"%d channel%s" % (favourites, "s" if favourites != 1 else "") if favourites else u"add with MENU in the channel list", "star", ("fav", None)))
		rows.append(("All free channels", "with flags", "all", ("allflags", None)))
		rows.append(("Full satellite list", "paid hidden" if config.plugins.lumatv.hide_locked.value else "with paid", "globe", ("all", None)))
		rows.append(("All channel lists", "", "more", ("lists", None)))
		return rows

	def select(screen, key):
		kind, country = key
		if kind == "all":
			screen.finish(lambda: show_in_list(session, csel, "all"))
		elif kind == "fav":
			if not favourite_srefs():
				_show(session, NO_FAVOURITES, 10)
				return
			screen.finish(lambda: show_in_list(session, csel, "fav"))
		elif kind == "lists":
			screen.finish(lambda: show_in_list(session, csel, "lists"))
		elif kind == "allflags":
			open_all_flags(session, csel, screen, catalog)
		elif country.get("flat") or len(country_categories(country)) < 2:
			cc = country["id"]
			screen.finish(lambda: show_in_list(session, csel, (cc, "all")))
		else:
			open_categories(screen, session, csel, country)

	if parent:
		parent.open_child("Countries", build, select)
	else:
		open_root(session, "Countries", build, select)


def open_categories(parent, session, csel, country):
	cc = country["id"]

	def build():
		return [(cat["name"], "%d" % len(cat["channels"]), cat.get("icon", "tv"), cat["id"]) for cat in country_categories(country)]

	def select(screen, cat):
		screen.finish(lambda: show_in_list(session, csel, (cc, cat)))

	if parent:
		parent.open_child(country["name"], build, select)
	else:
		open_root(session, country["name"], build, select)


_catalog_cache = [0.0, None]


def recent_catalog(seconds=60):
	"""build_catalog(), reused for a minute: P+ / P- in the channel list ask for it on every press."""
	if _catalog_cache[1] is None or time.time() - _catalog_cache[0] > seconds:
		_catalog_cache[1] = build_catalog()
		_catalog_cache[0] = time.time()
	return _catalog_cache[1]


def list_country(csel, catalog):
	"""(country id, category id or None) of the Luma list the channel list is showing, or (None, None)."""
	files = {}
	for country in catalog.get("countries", []):
		files['"%s"' % country_file(country["id"])] = (country["id"], None)
		for cat in country.get("categories", []):
			files['"%s"' % category_file(country["id"], cat["id"])] = (country["id"], cat["id"])
	refs = list(getattr(csel, "servicePath", None) or [])
	try:
		root = csel.getRoot()
		if root:
			refs.append(root)
	except Exception:
		pass
	for ref in reversed(refs):
		try:
			text = ref.toString()
		except Exception:
			continue
		for name, found in files.items():
			if name in text:
				return found
	return None, None


def country_of(catalog, sref):
	"""The country whose list holds this channel, or None."""
	for country in catalog.get("countries", []):
		cats = country_categories(country)
		if sref and cats and any(s == sref for n, s in cats[0]["channels"]):
			return country
	return None


def _csel_categories(csel):
	"""GREEN in the channel list: the categories of the country being shown (or being watched)."""
	session = csel.session
	catalog = recent_catalog()
	cc, cat = list_country(csel, catalog)
	country = next((c for c in catalog.get("countries", []) if c["id"] == cc), None) or country_of(catalog, playing_sref(session))
	if not country:
		open_countries(session, csel=csel)
		return
	if country.get("flat") or len(country_categories(country)) < 2:
		_show(session, u"%s has %d channels, so they're all in one list." % (_u(country["name"]), country_size(country)), 5)
		return
	open_categories(None, session, csel, country)


def _csel_step(csel, direction):
	"""P+ / P- in the channel list: the next or previous country. Returning 0 keeps the normal button."""
	if not config.plugins.lumatv.channel_buttons.value or getattr(csel, "movemode", False) or getattr(csel, "bouquet_mark_edit", 0):
		return 0
	try:
		catalog = recent_catalog()
		cc, cat = list_country(csel, catalog)
		ids = [c["id"] for c in catalog.get("countries", [])]
		if cc not in ids:
			return 0  # not one of Luma TV's country lists: P+ / P- do what they always do
		show_in_list(csel.session, csel, (ids[(ids.index(cc) + direction) % len(ids)], "all"), show=False)
	except Exception as e:
		_log("channel list P+/P-:", e)
		return 0
	return None


def open_all_flags(session, csel=None, parent=None, catalog=None):
	catalog = catalog or build_catalog()
	rows = []
	seen = set()
	for country in catalog.get("countries", []):
		cats = country_categories(country)
		if not cats:
			continue
		label = {}
		for cat in cats[1:]:
			for name, sref in cat["channels"]:
				label.setdefault(sref, cat["name"])
		for name, sref in cats[0]["channels"]:
			if sref not in seen:  # a channel in two countries is listed once, under the first
				seen.add(sref)
				rows.append((name, label.get(sref, ""), "flag_" + country.get("flag", "world"), (sref, country["id"])))
	rows.sort(key=lambda row: row[0].lower())

	def build():
		return rows or [("No free channels yet", "run the channel check", "info", None)]

	def select(screen, key):
		if key:
			sref, cc = key
			screen.finish(lambda: zap_to(session, sref, cc, csel))

	hint = "OK  watch        LEFT / RIGHT  page        EXIT  back"
	if parent:
		parent.open_child("All free channels", build, select, hint)
	else:
		open_root(session, "All free channels", build, select, hint)


def _service_name(sref):
	try:
		from enigma import eServiceCenter
		ref = _ref(sref)
		info = eServiceCenter.getInstance().info(ref)
		return clean_name(info.getName(ref)) if info else u""
	except Exception:
		return u""


def channel_works(sref):
	"""False for a channel this box can't play: gone from the channel list, hidden, or found dead or
	empty (no picture) by the channel check. Channels that haven't been checked get the benefit of the doubt."""
	if not sref:
		return False
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	mine = user_hidden()
	for s, name, provider, has_ca, flags, stype in read_services():
		if s == sref:
			if s in mine or flags & DONT_SHOW:
				return False
			if checks.get(s, {}).get("s") == "nosignal":
				return False  # the check couldn't receive its transponder ("No data on transponder")
			return channel_status(s, has_ca, checks, free) not in ("dead", "empty")
	return False


def go_to_first_channel(session, why):
	"""Play the first channel of the first country list, with the channel list on that country (it
	becomes the start-up channel). Before there are lists: the first unencrypted TV channel."""
	sref, cc = first_channel()
	if not sref:
		return False
	_log("start channel %s: %s" % (sref, why))
	if cc:
		zap_to(session, sref, cc)
	else:
		show_in_list(session, None, "lists", show=False)  # off OpenPLi's "Last Scanned" list
		session.nav.playService(_ref(sref))
	return True


def ensure_good_channel(session, why=u"the channel that was on doesn't play here"):
	"""On a channel that doesn't work here, or on OpenPLi's "Last Scanned" list: go to the first channel
	of the first list instead (and no "No data on transponder" message at the next start)."""
	try:
		if Screens.Standby.inStandby or config.servicelist.lastmode.value == "radio" or not has_channels():
			return False
	except Exception:
		pass
	sref = playing_sref(session)
	try:
		root = config.tv.lastroot.value or ""
	except Exception:
		root = ""
	if sref and channel_works(sref) and LAST_SCANNED not in root:
		return False
	return go_to_first_channel(session, why)


TUNE_ERRORS = ("eventTuneFailed", "eventNoPAT", "eventNoPATEntry", "eventNoPMT", "eventMisconfiguration")  # not "No free tuner": a recording has it


def playing_failed(session):
	"""True if the channel that's on reports that it can't be received: "No data on transponder",
	"Tune failed!", "Service not found!" and the like."""
	try:
		from enigma import eDVBServicePMTHandler
		service = session.nav.getCurrentService()
		info = service and service.info()
		if not info:
			return False
		state = info.getInfo(iServiceInformation.sDVBState)
		return state in [getattr(eDVBServicePMTHandler, name) for name in TUNE_ERRORS if hasattr(eDVBServicePMTHandler, name)]
	except Exception:
		return False


BOOT_WATCH = 45  # seconds after start-up to watch the start-up channel (enigma2 waits 20 s for its PAT)


def _boot_start_channel(session):
	if _check_running[0] or _searching[0]:
		return
	if not ensure_good_channel(session, u"the box started on a channel that doesn't play here"):
		later(2, _boot_watch, session, playing_sref(session), time.time() + BOOT_WATCH)


def _boot_watch(session, sref, until):
	"""Until the start-up channel shows it plays: if it says it can't be received, go to the first
	channel of the first country (once - not if that's the channel that failed)."""
	if not sref or _check_running[0] or _searching[0] or Screens.Standby.inStandby or playing_sref(session) != sref:
		return  # nothing on, or the channel was changed meanwhile
	if playing_failed(session):
		if first_channel()[0] != sref:
			go_to_first_channel(session, u"the start-up channel can't be received here")
		return
	if time.time() < until:
		later(2, _boot_watch, session, sref, until)


def playing_sref(session):
	"""The TV channel being watched (short reference), or None."""
	try:
		ref = session.nav.getCurrentlyPlayingServiceReference()
		sref = ref and ref.toString()
		return short_sref(sref) if sref and sref.startswith("1:0:") else None
	except Exception:
		return None


def ask_hide_channel(session, sref, done=None):
	"""Ask, then hide. done(then) closes the menus first; the note is shown once they're closed."""
	name = _service_name(sref) or u"this channel"

	def answered(yes):
		if yes:
			hide_channel(sref)
			note = lambda: _show(session, u"%s is hidden.\n\nTo bring it back: Luma TV settings > Channels > Hidden channels." % name, 8)
			if done:
				done(note)
			else:
				note()

	open_with_callback(session, _safe(answered), MessageBox, _n(u"Hide %s?\n\nIt won't be in any channel list. You can bring it back any time in Luma TV settings > Channels > Hidden channels." % name), MessageBox.TYPE_YESNO)


def has_recording_storage():
	"""True if a hard drive or USB stick is plugged in to record to."""
	try:
		from Components.Harddisk import harddiskmanager
		return bool(harddiskmanager.HDDList())
	except Exception:
		return True  # can't tell: keep Recordings in the menu


def open_home(session, all_settings):
	def build():
		rows = [
			("Channels", "", "tv", "channels"),
			("TV guide", "", "guide", "guide"),
		]
		if not has_channels():
			rows.insert(0, ("Search for channels", "no channels yet", "tv", "search"))
		if has_recording_storage():
			rows.append(("Recordings", "", "rec", "recordings"))
		rows += [
			("Luma TV settings", "", "luma", "luma"),
			("Network & Wi-Fi", _network_short(), "wifi", "network"),
			("Fit to screen", "", "buttons", "fit"),
			("All settings", "", "gear", "settings"),
			("Standby / restart", "", "power", "power"),
		]
		return rows

	def select(screen, key):
		infobar = _infobar()
		if key == "search":
			open_channel_search(session)
		elif key == "channels":
			open_countries(session, parent=screen)
		elif key == "guide":
			screen.finish(lambda: open_guide(session))
		elif key == "recordings":
			screen.finish(lambda: infobar.showMovies())
		elif isinstance(key, tuple) and key[0] == "hide":
			ask_hide_channel(session, key[1], screen.finish)
		elif key == "luma":
			open_settings(session, parent=screen)
		elif key == "network":
			open_network(session, screen)
		elif key == "fit":
			fit_to_screen(session)
		elif key == "settings":
			screen.finish(all_settings)
		elif key == "power":
			open_power(session, screen)

	return open_root(session, "Home", build, select, "OK  select        EXIT  back        MENU  all settings", all_settings)


# ---------------------------------------------------------------- TV guide

NETWORK_HINT = "OK  select        EXIT  back"
GUIDE_HINT = u"OK  watch        LEFT / RIGHT  earlier / later        INFO  more        EXIT  back"
_guide_picons = {}


def _safe(function):
	"""Run a button action without letting an error take the box down (enigma2 stops on uncaught errors)."""
	def run(*args):
		try:
			return function(*args)
		except Exception as e:
			_log("%s failed: %s" % (getattr(function, "__name__", "action"), e))
	return run


def _clock(t):
	return time.strftime("%H:%M", time.localtime(t))


def picon_pixmap(sref):
	if sref not in _guide_picons:
		path = None
		try:
			from Components.Renderer.Picon import getPiconName
			path = getPiconName(_n(sref))
		except Exception:
			pass
		_guide_picons[sref] = LoadPixmap(_n(path)) if path and os.path.exists(path) else None
	return _guide_picons[sref]


def epg_events(srefs, when=None):
	"""{sref: (programme, next programme)}, each (begin, duration, title, short text, long text) or None."""
	from enigma import eEPGCache
	epg = eEPGCache.getInstance()
	t = int(when) if when else -1
	current = {}
	try:
		for row in epg.lookupEvent(["RIBDTSE"] + [(_n(s), 0, t) for s in srefs]) or []:  # Python 2 skips unicode references
			if row and len(row) >= 7 and row[1]:
				current[short_sref(row[0])] = tuple(row[2:7])
	except Exception as e:
		_log("guide:", e)
	following = {}
	query = [(_n(s), 1, current[s][0]) for s in srefs if s in current]
	if query:
		try:
			for row in epg.lookupEvent(["RIBDTSE"] + query) or []:
				if row and len(row) >= 7 and row[1]:
					following[short_sref(row[0])] = tuple(row[2:7])
		except Exception as e:
			_log("guide:", e)
	return dict((s, (current.get(s), following.get(s))) for s in srefs)


def guide_country(catalog, sref):
	"""The country whose list has the channel being watched (otherwise the first)."""
	countries = catalog.get("countries", [])
	for country in countries:
		cats = country_categories(country)
		if cats and any(s == sref for n, s in cats[0]["channels"]):
			return country
	return countries[0] if countries else None


class LumaGuide(Screen):
	"""A simple TV guide: what's on each channel now and next, with the details alongside."""
	skin = """
	<screen name="LumaGuide" position="fill" flags="wfNoBorder" backgroundColor="#100A0F1C">
		<widget source="title" render="Label" position="110,80" size="1100,70" font="Regular;48" transparent="1"/>
		<widget source="when" render="Label" position="1300,90" size="500,50" font="Regular;36" halign="right" transparent="1"/>
		<widget source="list" render="Listbox" position="100,176" size="1060,768" scrollbarMode="showOnDemand" transparent="1">
			<convert type="TemplatedMultiContent">
				{"template": [
					MultiContentEntryPixmapAlphaBlend(pos = (14,12), size = (120,72), png = 5, flags = 92),
					MultiContentEntryText(pos = (150,6), size = (880,30), font = 1, flags = RT_HALIGN_LEFT|RT_VALIGN_CENTER, text = 0),
					MultiContentEntryText(pos = (150,34), size = (880,40), font = 0, flags = RT_HALIGN_LEFT|RT_VALIGN_CENTER, text = 1),
					MultiContentEntryProgress(pos = (150,80), size = (160,6), percent = -3, borderWidth = 0),
					MultiContentEntryText(pos = (330,70), size = (700,26), font = 2, flags = RT_HALIGN_LEFT|RT_VALIGN_CENTER, text = 2)
				],
				"fonts": [gFont("Regular",32), gFont("Regular",24), gFont("Regular",22)],
				"itemHeight": 96
				}
			</convert>
		</widget>
		<widget source="event" render="Label" position="1200,176" size="600,100" font="Regular;36" transparent="1"/>
		<widget source="time" render="Label" position="1200,282" size="600,40" font="Regular;28" transparent="1"/>
		<widget source="progress" render="Progress" position="1200,330" size="600,8" borderWidth="1" transparent="1"/>
		<widget source="description" render="Label" position="1200,360" size="600,480" font="Regular;28" transparent="1"/>
		<widget source="next" render="Label" position="1200,860" size="600,80" font="Regular;28" transparent="1"/>
		<widget source="hint" render="Label" position="110,960" size="1450,44" font="Regular;28" transparent="1"/>
		<widget source="key_blue" render="Label" position="1580,960" size="230,44" font="Regular;28" foregroundColor="#004D8DFF" transparent="1"/>
	</screen>"""

	def __init__(self, session, country=None):
		Screen.__init__(self, session)
		self.skinName = ["LumaGuide"]
		self.catalog = build_catalog()
		self.playing = playing_sref(session)
		self.country = country or guide_country(self.catalog, self.playing)
		self.offset = 0  # hours from now
		self.first_fill = True
		self["list"] = List([])
		self["title"] = StaticText("")
		self["when"] = StaticText("")
		self["event"] = StaticText("")
		self["time"] = StaticText("")
		self["progress"] = Progress(value=0, range=100)
		self["description"] = StaticText("")
		self["next"] = StaticText("")
		self["hint"] = StaticText(_n(GUIDE_HINT))
		self["key_blue"] = StaticText("Countries")
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "EPGSelectActions"], {
			"ok": _safe(self.watch),
			"cancel": self.close,
			"left": _safe(lambda: self.shift(-1)),
			"right": _safe(lambda: self.shift(1)),
			"prevDay": _safe(lambda: self.shift(-24)),
			"nextDay": _safe(lambda: self.shift(24)),
			"info": _safe(self.more),
			"blue": _safe(self.pick_country),
			"nextBouquet": _safe(lambda: self.step_country(1)),
			"prevBouquet": _safe(lambda: self.step_country(-1)),
		}, -1)
		self["list"].onSelectionChanged.append(self.selected)
		self.onLayoutFinish.append(self.fill)  # a method: enigma2 exec()s anything else in onLayoutFinish
		self.onClose.append(_guide_picons.clear)

	def fill(self):
		try:
			self._fill()
		except Exception as e:
			_log("guide: couldn't fill the list:", e)

	def selected(self):
		try:
			self._selected()
		except Exception as e:
			_log("guide: couldn't show the details:", e)

	def _fill(self):
		country = self.country
		cats = country_categories(country) if country else []
		channels = [(s, n) for n, s in (cats[0]["channels"] if cats else [])]
		self.when = None
		if self.offset:
			self.when = int(time.time()) // 3600 * 3600 + self.offset * 3600
		events = epg_events([s for s, n in channels], self.when)
		index = self["list"].getIndex() if self["list"].list else 0
		rows = [self.row(s, n, *events.get(s, (None, None))) for s, n in channels]
		self["list"].setList(rows)
		if self.first_fill:
			self.first_fill = False
			index = next((i for i, (s, n) in enumerate(channels) if s == self.playing), 0)
		if rows:
			self["list"].setIndex(min(index, len(rows) - 1))
		title = u"TV guide  ·  %s" % (_u(country["name"]) if country else u"no channels yet")
		self["title"].text = _n(title)
		self.setTitle(_n(title))
		if not self.when:
			self["when"].text = "Now"
		elif self.offset < 24 and time.localtime(self.when).tm_mday == time.localtime(time.time()).tm_mday:
			self["when"].text = "Today " + _clock(self.when)
		else:
			self["when"].text = time.strftime("%a %d %b  %H:%M", time.localtime(self.when))
		self.selected()

	def row(self, sref, name, now_ev, next_ev):
		percent = 0
		if now_ev:
			begin, duration, title, short, extended = now_ev
			end = begin + duration
			t = time.time()
			if begin <= t < end:
				timeline = u"%s – %s     %d min left" % (_clock(begin), _clock(end), int((end - t) / 60) + 1)
				percent = int(100 * (t - begin) / max(1, duration))
			else:
				timeline = u"%s – %s" % (_clock(begin), _clock(end))
			title = _u(title or u"")
		else:
			title, timeline = u"No programme information", u""
		if next_ev:
			timeline += u"     Next  %s  %s" % (_clock(next_ev[0]), _u(next_ev[2] or u""))
		return (_n(name), _n(title), _n(timeline), percent, u"", picon_pixmap(sref), (sref, now_ev, next_ev))

	def _selected(self):
		current = self["list"].getCurrent()
		if not current:
			for key in ("event", "time", "description", "next"):
				self[key].text = ""
			self["event"].text = "No channels here yet"
			return
		sref, now_ev, next_ev = current[6]
		if now_ev:
			begin, duration, title, short, extended = now_ev
			end = begin + duration
			t = time.time()
			when = u"%s – %s" % (_clock(begin), _clock(end))
			if begin <= t < end:
				when += u"     %d min left" % (int((end - t) / 60) + 1)
			self["event"].text = _n(_u(title or u""))
			self["time"].text = _n(when)
			self["progress"].value = current[3]
			text = u"\n\n".join(_u(x) for x in (short, extended) if x and _u(x) != _u(title or u""))
			self["description"].text = _n(text or u"No description.")
		else:
			self["event"].text = _n(current[0])
			self["time"].text = ""
			self["progress"].value = 0
			self["description"].text = "No programme information for this channel."
		self["next"].text = _n(u"Next   %s   %s" % (_clock(next_ev[0]), _u(next_ev[2] or u""))) if next_ev else ""

	def shift(self, hours):
		self.offset = max(0, min(7 * 24, self.offset + hours))
		self.fill()

	def watch(self):
		current = self["list"].getCurrent()
		if current and self.country:
			zap_to(self.session, current[6][0], self.country["id"])
		self.close()

	def more(self):
		current = self["list"].getCurrent()
		if not current or not current[6][1]:
			return
		begin, duration, title, short, extended = current[6][1]
		text = u"%s\n%s, %s – %s\n\n%s" % (_u(title or u""), time.strftime("%A %d %B", time.localtime(begin)), _clock(begin), _clock(begin + duration),
			u"\n\n".join(_u(x) for x in (short, extended) if x) or u"No description.")
		open_screen(self.session, MessageBox, _n(text), MessageBox.TYPE_INFO)

	def step_country(self, direction):
		countries = self.catalog.get("countries", [])
		if not countries:
			return
		ids = [c["id"] for c in countries]
		i = ids.index(self.country["id"]) if self.country and self.country["id"] in ids else 0
		self.country = countries[(i + direction) % len(countries)]
		self.first_fill = True
		self.fill()

	def pick_country(self):
		countries = self.catalog.get("countries", [])

		def build():
			return [(c["name"], "%d channels" % country_size(c), "flag_" + c.get("flag", "world"), c["id"]) for c in countries]

		def select(screen, cc):
			screen.close(("guide", cc))

		def chosen(result=None):
			if isinstance(result, tuple) and result[0] == "guide":
				self.country = next((c for c in countries if c["id"] == result[1]), self.country)
				self.first_fill = True
				self.fill()

		open_with_callback(self.session, chosen, LumaList, "Guide for which country?", build, select)


def open_guide(session, country=None):
	"""The Luma TV guide, or None if it couldn't open (the remote keeps working either way)."""
	return open_screen(session, LumaGuide, country)


def open_power(session, parent):
	def build():
		return [
			("Standby", "", "power", "standby"),
			("Restart the TV interface", "", "refresh", "gui"),
			("Restart the box", "", "refresh", "reboot"),
		]

	def select(screen, key):
		from Screens.Standby import Standby, TryQuitMainloop
		if key == "standby":
			screen.finish(lambda: open_screen(session, Standby))
		elif key == "gui":
			open_screen(session, TryQuitMainloop, 3)
		elif key == "reboot":
			open_screen(session, TryQuitMainloop, 2)

	parent.open_child("Standby / restart", build, select)


def _on_off(value):
	return "On" if value else "Off"


def _boot_setting_text():
	if not config.plugins.lumatv.bootlogo.value:
		return "Off"
	return "On, without the moving bar" if _boot_state().get("simple") else "On"


# ---------------------------------------------------------------- TV and box: clock, TV on/off with the box, sound, standby

UK_ZONE = ("Europe", "London")
IDLE_STANDBY = "14400"  # standby after 4 hours without a button press (OpenPLi asks first, and not 6-11 pm)


def clock_zone():
	try:
		return config.timezone.area.value, config.timezone.val.value
	except AttributeError:
		return None, None


def clock_is_uk():
	return clock_zone() == UK_ZONE


def clock_fixed():
	"""True for a zone that never changes for summer time (UTC, GMT): what a box that was never told
	its time zone usually has."""
	area, val = clock_zone()
	return area in ("Etc", "Generic", "UTC", "GMT") or (val or "").upper().startswith(("UTC", "GMT", "ETC/"))


def set_clock_uk():
	config.timezone.area.value = UK_ZONE[0]  # OpenPLi's own notifiers switch the box's clock over
	config.timezone.val.value = UK_ZONE[1]
	config.timezone.area.save()
	config.timezone.val.save()
	configfile.save()


def cec_on():
	try:
		return bool(config.hdmicec.enabled.value)
	except AttributeError:
		return False


def has_cec():
	try:
		return config.hdmicec.enabled is not None
	except AttributeError:
		return False


def set_cec(on):
	config.hdmicec.enabled.value = on
	_save(config.hdmicec.enabled)


def sound_setting():
	try:
		return config.autolanguage.audio_autoselect1.value, config.autolanguage.audio_autoselect2.value
	except AttributeError:
		return None, None


def sound_polish():
	return sound_setting()[0] == "pol"


def set_sound_polish(on):
	al = config.autolanguage
	if on:
		al.audio_autoselect1.value = "pol"
		al.audio_autoselect2.value = "eng"
	else:
		al.audio_autoselect2.value = ""  # the second first: OpenPLi only lets the first be empty when the second is
		al.audio_autoselect1.value = ""
	al.audio_autoselect1.save()
	al.audio_autoselect2.save()
	configfile.save()


def idle_standby_on():
	try:
		return config.usage.inactivity_timer.value not in ("0", "", None)
	except AttributeError:
		return False


def set_idle_standby(on):
	config.usage.inactivity_timer.value = IDLE_STANDBY if on else "0"
	_save(config.usage.inactivity_timer)


def easy_settings():
	"""The easy settings this box doesn't have yet: [(what it does, how to switch it on)]."""
	out = []
	if clock_fixed():
		out.append((u"The clock on UK time (it changes for summer time by itself)", set_clock_uk))
	if has_cec() and not cec_on():
		out.append((u"The TV switches on and off with the box (HDMI-CEC)", lambda: set_cec(True)))
	if sound_setting()[0] == "":
		out.append((u"Sound in Polish first, then English", lambda: set_sound_polish(True)))
	if not idle_standby_on():
		out.append((u"Standby after 4 hours without a button press (it asks first, never 6-11 pm)", lambda: set_idle_standby(True)))
	return out


CEC_NOTE = u"The TV now switches on and off with the box, and switches over to it.\n\nYour TV needs it switched on too (on Samsung TVs: Anynet+ (HDMI-CEC), under General or External device manager)."


def apply_easy_settings(session, settings):
	done = []
	for text, switch_on in settings:
		try:
			switch_on()
			done.append(text)
		except Exception as e:
			_log("easy setting failed (%s): %s" % (text, e))
	_log("easy settings switched on:", len(done))
	if done:
		note = u"Done:\n\n" + u"\n".join(u"•  " + text for text in done)
		if any(u"HDMI-CEC" in text for text in done):
			note += u"\n\nFor the TV part, your TV needs HDMI-CEC switched on too (Samsung: Anynet+)."
		_show(session, note, 15)


def _offer_easy_settings(session):
	"""Once: offer the easy settings this box doesn't have yet, when live TV is showing."""
	lc = config.plugins.lumatv
	if lc.setup_offered.value:
		return
	settings = easy_settings()
	if not settings:
		lc.setup_offered.value = True
		_save(lc.setup_offered)
		return
	if Screens.Standby.inStandby or not _watching_tv(session):
		later(30, _offer_easy_settings, session)
		return
	lc.setup_offered.value = True
	_save(lc.setup_offered)
	text = (u"Luma TV can set this box up the easy way:\n\n" + u"\n".join(u"•  " + t for t, f in settings) +
		u"\n\nUse these settings? You can change each one in Luma TV settings > TV and box.")
	open_with_callback(session, lambda yes: yes and apply_easy_settings(session, settings), MessageBox, _n(text), MessageBox.TYPE_YESNO,
		list=[("Yes, use them", True), ("No thanks", False)])


def open_tv_and_box(session, parent):
	def build():
		area, val = clock_zone()
		if clock_is_uk():
			clock = u"UK time  ·  changes for summer time by itself"
		elif area:
			clock = u"%s/%s%s" % (area, val, u"  ·  doesn't change for summer time" if clock_fixed() else u"")
		else:
			clock = u""
		first, second = sound_setting()
		if first == "pol":
			sound = u"Polish, then English" if second == "eng" else u"Polish"
		elif first:
			sound = u"set in OpenPLi's settings"
		else:
			sound = u"each channel's own"
		rows = [("Clock", clock, "timer", "clock")]
		if has_cec():
			rows.append(("TV on/off with the box", _on_off(cec_on()), "tv", "cec"))
		rows.append(("Sound language", sound, "music", "sound"))
		rows.append(("Standby when not used", u"after 4 hours" if idle_standby_on() else u"Off", "power", "standby"))
		return rows

	def select(screen, key):
		try:
			if key == "clock":
				if clock_is_uk():
					_show(session, u"The clock is on UK time and changes for summer time by itself.", 8)
					return

				def answered(yes):
					if yes:
						set_clock_uk()
						screen.refresh()
						_show(session, u"The clock is on UK time now.", 5)

				open_with_callback(session, answered, MessageBox, _n(u"Put the clock on UK time? It changes for summer time by itself."), MessageBox.TYPE_YESNO)
				return
			if key == "cec":
				set_cec(not cec_on())
				screen.refresh()
				if cec_on():
					_show(session, CEC_NOTE, 15)
			elif key == "sound":
				if sound_setting()[0] not in ("", "pol"):
					_show(session, u"The sound language was set in OpenPLi's own settings (Menu > Setup > System > Language).", 10)
					return
				set_sound_polish(not sound_polish())
				screen.refresh()
			elif key == "standby":
				set_idle_standby(not idle_standby_on())
				screen.refresh()
				if idle_standby_on():
					_show(session, u"After 4 hours without a button press the box asks, then goes to standby. It never does it between 6 and 11 pm.", 10)
		except Exception as e:
			_log("TV and box:", e)
			_show(session, u"Couldn't change that setting.\n\n%s" % e, 10, MessageBox.TYPE_ERROR)

	parent.open_child("TV and box", build, select, layout="info")


def open_settings(session, parent=None):
	updater = _get_updater(session)

	def build():
		return [
			("Channels", "", "tv", "channels"),
			("Screen and look", "", "buttons", "look"),
			("TV and box", "", "gear", "tvbox"),
			("Network & Wi-Fi", _network_short(), "wifi", "network"),
			("Updates", "version %s" % installed_version(), "update", "updates"),
			("What's new", "", "news", "whatsnew"),
			("About this box", "", "info", "about"),
		]

	def select(screen, key):
		if key == "channels":
			open_channel_settings(session, screen)
		elif key == "look":
			open_look_settings(session, screen)
		elif key == "tvbox":
			open_tv_and_box(session, screen)
		elif key == "network":
			open_network(session, screen)
		elif key == "updates":
			open_update_settings(session, screen, updater)
		elif key == "whatsnew":
			open_whats_new(session, screen)
		elif key == "about":
			open_about(session, screen)

	if parent:
		parent.open_child("Luma TV settings", build, select)
	else:
		open_root(session, "Luma TV settings", build, select)


# ---------------------------------------------------------------- about this box, what's new

def _read_first(paths):
	for path in paths:
		try:
			with open(path) as f:
				value = f.read().strip()
			if value:
				return value
		except (IOError, OSError):
			pass
	return ""


def _box_name():
	try:
		from Components.SystemInfo import BoxInfo
		name = "%s %s" % (BoxInfo.getItem("displaybrand") or "", BoxInfo.getItem("displaymodel") or "")
		if name.strip():
			return name.strip()
	except Exception:
		pass
	try:  # OpenPLi 8 has no BoxInfo: its About screen uses this ("H11.S (1-2)")
		from Components.About import getHardwareTypeString
		name = getHardwareTypeString()
		if name and name.strip():
			return name.strip()
	except Exception:
		pass
	return _read_first(("/proc/stb/info/model", "/proc/stb/info/boxtype")) or "Receiver"


def _image_name():
	try:
		from Components.SystemInfo import BoxInfo
		distro = BoxInfo.getItem("displaydistro") or BoxInfo.getItem("distro") or "OpenPLi"
		version = BoxInfo.getItem("imageversion") or ""
		return ("%s %s" % (distro, version)).strip()
	except Exception:
		pass
	try:  # OpenPLi 8: what its About screen shows ("Openpli 8.3-release")
		from Components.About import getImageTypeString
		name = getImageTypeString()
		if name and "unavailable" not in name.lower():
			return name.strip().replace("Openpli", "OpenPLi")
	except Exception:
		pass
	return "OpenPLi"


def _tuner_name():
	try:
		from Components.NimManager import nimmanager
		nims = nimmanager.nimList()
		if nims:
			return nims[0].split(":", 1)[-1].strip()
	except Exception:
		pass
	return "satellite tuner"


def _network_text():
	ip = local_ip()
	if not ip:
		return "not connected"
	if _read_first(("/sys/class/net/wlan0/operstate",)) == "up":
		quality = _wifi_quality("wlan0")
		return u"Wi-Fi  ·  %s%s" % (ip, u"  ·  signal %d%%" % quality if quality is not None else u"")
	return u"cable  ·  %s" % ip


# ---------------------------------------------------------------- network & Wi-Fi

WIRELESS_PROC = "/proc/net/wireless"
WPA_FILES = ("/etc/wpa_supplicant.%s.conf", "/etc/wpa_supplicant.conf")


def _wifi_quality(iface):
	"""Wi-Fi signal in % (from /proc/net/wireless), or None."""
	try:
		with open(WIRELESS_PROC) as f:
			for line in f:
				if line.strip().startswith(iface + ":"):
					return min(100, int(float(line.split()[2].strip(".")) * 100 / 70))
	except (IOError, OSError, ValueError, IndexError):
		pass
	return None


def _wifi_name(iface):
	"""The name of the Wi-Fi network the box is set to join (never the password)."""
	for path in WPA_FILES:
		path = path % iface if "%s" in path else path
		try:
			with open(path, "rb") as f:
				text = _u(f.read())
		except (IOError, OSError):
			continue
		m = re.search(u'^\\s*ssid="(.*)"\\s*$', text, re.M)
		if m:
			return m.group(1)
	return u""


def _network():
	"""(interface, is Wi-Fi, address or "", automatic address) of the connection in use."""
	try:
		from Components.Network import iNetwork
		names = list(iNetwork.getAdapterList() or [])

		def address(name):
			value = iNetwork.getAdapterAttribute(name, "ip") or []
			return ".".join(str(x) for x in value) if any(value) else ""

		connected = [n for n in names if address(n)]
		wired = [n for n in connected if not iNetwork.isWirelessInterface(n)]
		wifi = [n for n in names if iNetwork.isWirelessInterface(n)]
		name = (wired or connected or wifi or names or [None])[0]
		if not name:
			return None, False, "", True
		return name, bool(iNetwork.isWirelessInterface(name)), address(name), bool(iNetwork.getAdapterAttribute(name, "dhcp"))
	except Exception as e:
		_log("network:", e)
		return None, False, local_ip() or "", True


def _network_short():
	"""The box's IP address for the menus (their value column is narrow)."""
	iface, wifi, ip, dhcp = _network()
	return ip or "not connected"


def open_network(session, parent):
	"""Network & Wi-Fi: the Wi-Fi network (pick one, type the password, connected), the box's address,
	a connection test, the box's name on the network, and advanced settings (fixed IP, DNS)."""
	def build():
		iface, wifi, ip, dhcp = _network()
		if not iface:
			return [("No network adapter found", "", "info", None)]
		rows = []
		if wifi:
			if ip:
				value = _wifi_name(iface) or u"connected"
				quality = _wifi_quality(iface)
				if quality is not None:
					value += u"  ·  signal %d%%" % quality
			else:
				value = u"not connected - press OK to choose one"
			rows.append(("Wi-Fi network", value, "wifi", "wifi"))
		else:
			rows.append(("Connection", u"cable" if ip else u"not connected - check the cable", "globe", None))
		rows.append(("IP address", (u"%s  ·  %s" % (ip, u"automatic" if dhcp else u"fixed")) if ip else u"none", "info", "ip"))
		rows.append(("Test the connection", u"", "refresh", "test"))
		rows.append(("Box name on the network", network_name(), "tv", "name"))
		rows.append(("Advanced settings", u"fixed IP address, DNS", "gear", "advanced"))
		return rows

	def select(screen, key):
		iface, wifi, ip, dhcp = _network()
		if not iface or not key:
			return

		def refresh(*answer):
			screen.refresh()

		def changed(*answer):
			network_changed(session)
			screen.refresh()

		if key == "wifi":
			try:
				from Plugins.SystemPlugins.WirelessLan.Wlan import iWlan  # noqa: F401 - only checking it's there
			except ImportError:
				_show(session, "The Wi-Fi part of OpenPLi isn't installed on this box.", 10)
				return
			open_with_callback(session, refresh, WifiNetworks, iface)
		elif key == "ip":
			if not ip:
				_show(session, u"The box has no address: it isn't connected to your network.", 8)
			elif dhcp:
				_show(session, u"The box's address is %s.\n\nYour router gives it to the box automatically. To fix it, use Advanced settings." % ip, 10)
			else:
				_show(session, u"The box's address is %s. It's a fixed address.\n\nTo change it, use Advanced settings." % ip, 10)
		elif key == "test":
			open_with_callback(session, refresh, ConnectionTest)
		elif key == "name":
			rename_box(session, screen)
		elif key == "advanced":
			from Screens.NetworkSetup import AdapterSetup
			open_with_callback(session, changed, AdapterSetup, iface)

	parent.open_child("Network & Wi-Fi", build, select, NETWORK_HINT, layout="info")


# ---------------------------------------------------------------- the box's name on the network

HOSTNAME_FILE = "/etc/hostname"
HOSTS_FILE = "/etc/hosts"
_consoles = []  # console commands still running (a console that's thrown away stops its command)


def _shell(command, callback=None):
	"""Run a shell command without making the box wait; callback(output, exit code) afterwards."""
	console = Console()
	_consoles.append(console)

	def done(output, code, extra=None):
		if console in _consoles:
			_consoles.remove(console)
		if callback:
			callback(output, code)

	console.ePopen(_n(command), done)


def network_name():
	"""The box's name on the network (its hostname)."""
	return _u(_read_first((HOSTNAME_FILE,)) or socket.gethostname() or u"").strip()


def valid_network_name(text):
	"""A hostname from what was typed (letters, numbers, hyphens), or None."""
	name = _u(text or u"").strip().lower().replace(u" ", u"-")
	return name if re.match(u"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$", name) else None


def set_network_name(name):
	"""Rename the box on the network: /etc/hostname, /etc/hosts, the running system and its
	name.local address (avahi)."""
	old = network_name()
	_write_bytes(HOSTNAME_FILE, _b(name + u"\n"))
	try:
		with open(HOSTS_FILE) as f:
			hosts = f.read()
		if old and old != name:
			changed = re.sub(r"(?m)(?<=\s)%s(?=\s|$)" % re.escape(old), name, hosts)
			if changed != hosts:
				_write_bytes(HOSTS_FILE, _b(changed))
	except (IOError, OSError) as e:
		_log("hosts file:", e)
	_shell("hostname %s" % name)
	if os.path.exists("/etc/init.d/avahi-daemon"):
		_shell("/etc/init.d/avahi-daemon restart")
	_log("box renamed on the network: %s -> %s" % (old, name))


def rename_box(session, screen, typed_before=None):
	from Screens.VirtualKeyBoard import VirtualKeyBoard
	current = network_name()

	def typed(value=None):
		if value is None:
			return
		name = valid_network_name(value)
		if not name:
			open_with_callback(session, lambda *answer: rename_box(session, screen, value), MessageBox,
				_n(u"Use letters, numbers and hyphens (-) only, like lounge-tv. Up to 63 characters."), MessageBox.TYPE_ERROR, timeout=10)
			return
		if name == current:
			return
		try:
			set_network_name(name)
		except Exception as e:
			_show(session, u"Couldn't rename the box.\n\n%s" % e, 10, MessageBox.TYPE_ERROR)
			return
		screen.refresh()
		_show(session, u"The box is now called %s on your network.\n\nIts web page: http://%s.local" % (name, name), 10)

	open_with_callback(session, typed, VirtualKeyBoard, title=_n(u"Box name on the network (letters, numbers and -)"),
		text=_n(current if typed_before is None else typed_before))


# ---------------------------------------------------------------- Wi-Fi: pick a network, type the password, connected

WIFI_WAIT = 45  # seconds the box gets to join a Wi-Fi network and get an address
SIOCGIFADDR = 0x8915


def _signal_word(percent):
	if percent is None:
		return u""
	if percent >= 70:
		return u"strong signal"
	if percent >= 45:
		return u"good signal"
	if percent >= 25:
		return u"fair signal"
	return u"weak signal"


def _quality_percent(text):
	"""'56/70' or '80/100' from a Wi-Fi scan, as %."""
	try:
		have, best = [float(x) for x in str(text).split("/")[:2]]
		return int(max(0, min(100, 100 * have / best))) if best else None
	except (ValueError, TypeError):
		return None


def scan_wifi(iface):
	"""[{"name", "secured", "signal"}] of the Wi-Fi networks in range, strongest first, one per name
	(hidden networks left out). Can run in a worker thread while the adapter is up."""
	from Plugins.SystemPlugins.WirelessLan.Wlan import iWlan
	iWlan.setInterface(iface)
	best = {}
	for ap in (iWlan.getNetworkList() or {}).values():
		name = _u(ap.get("essid") or u"").strip()
		if not name:
			continue
		percent = _quality_percent(ap.get("quality"))
		if name not in best or (percent or 0) > (best[name]["signal"] or 0):
			best[name] = {"name": name, "secured": ap.get("encrypted") is not False, "signal": percent}
	return sorted(best.values(), key=lambda n: (-(n["signal"] or 0), n["name"].lower()))


def wifi_config_file(iface):
	try:
		from Plugins.SystemPlugins.WirelessLan.Wlan import getWlanConfigName
		return getWlanConfigName(iface)
	except ImportError:
		return "/etc/wpa_supplicant.%s.conf" % iface


def write_wifi_config(iface, name, password):
	"""Save the network and password the way OpenPLi's own Wi-Fi settings do (so they read them back
	the same), and make sure the network setup starts Wi-Fi on this adapter."""
	from Plugins.SystemPlugins.WirelessLan.Wlan import wpaSupplicant
	from Components.Network import iNetwork
	wlan = config.plugins.wlan
	wlan.essid.value = _n(name)  # Python 2's settings take utf-8 bytes (a non-English network name is unicode here)
	wlan.hiddenessid.value = False
	wlan.wepkeytype.value = "ASCII"
	if password:
		wlan.encryption.value = "WPA/WPA2"
		if wlan.encryption.value != "WPA/WPA2":  # some adapters only offer WPA2
			wlan.encryption.value = "WPA2"
	else:
		wlan.encryption.value = "Unencrypted"
	wlan.psk.value = _n(password or "")
	wpaSupplicant().writeConfig(iface)
	iNetwork.setAdapterAttribute(iface, "up", True)
	try:
		from Plugins.SystemPlugins.WirelessLan.plugin import configStrings
		iNetwork.setAdapterAttribute(iface, "configStrings", configStrings(iface))
	except Exception as e:
		_log("Wi-Fi start-up lines:", e)
	iNetwork.writeNetworkConfig()


def restart_adapter(iface, callback):
	"""Switch the adapter off and on again (OpenPLi's ifdown / ifup), then callback()."""
	from Components.Network import iNetwork

	def up(*args):
		iNetwork.activateInterface(iface, lambda *a: callback())

	iNetwork.deactivateInterface(iface, up)


def iface_ip(iface):
	"""The adapter's IPv4 address right now, or ""."""
	import fcntl
	import struct
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		packed = fcntl.ioctl(s.fileno(), SIOCGIFADDR, struct.pack("256s", _b(iface[:15])))
		return socket.inet_ntoa(packed[20:24])
	except (IOError, OSError):
		return ""
	finally:
		s.close()


def wifi_status(iface, callback):
	"""callback(state, network name) from wpa_supplicant; state is COMPLETED once the box is in."""
	def done(output, code):
		state = name = u""
		for line in _u(output or u"").splitlines():
			key, sep, value = line.partition(u"=")
			if key == u"wpa_state":
				state = value.strip()
			elif key == u"ssid":
				name = value.strip()
		callback(state, name)

	_shell("wpa_cli -i %s status" % iface, done)


class WifiConnect(Screen):
	"""Joins a Wi-Fi network and checks the box really got in: "Connecting to ...", then
	"Connected" (or "Couldn't connect"). Closes with "ok" or "failed"."""
	STAGES = {
		u"SCANNING": u"Looking for %s...",
		u"ASSOCIATING": u"Connecting to %s...",
		u"ASSOCIATED": u"Connecting to %s...",
		u"AUTHENTICATING": u"Connecting to %s...",
		u"4WAY_HANDSHAKE": u"Checking the password...",
		u"GROUP_HANDSHAKE": u"Checking the password...",
		u"COMPLETED": u"Getting an address from the router...",
	}

	def __init__(self, session, iface, name, write):
		Screen.__init__(self, session)
		self.skinName = ["LumaUpdate"]
		self.iface = iface
		self.name = name
		self.write = write  # saves the settings for this network
		self.started = 0.0
		self.next_check = 0.0
		self.restarted = False
		self.checking = False
		self.over = False
		self.result = None
		self["title"] = StaticText(_n(u"Connecting to %s" % name))
		self["percent"] = StaticText("")
		self["progress"] = Progress(value=0, range=100)
		self["stage"] = StaticText("Saving the Wi-Fi settings...")
		self["detail"] = StaticText("")
		self["hint"] = StaticText("Please wait - this can take up to %d seconds." % WIFI_WAIT)
		self["actions"] = ActionMap(["OkCancelActions"], {"ok": self.ok, "cancel": self.cancel}, -1)
		later(0.3, self.start)

	def start(self):
		try:
			self.write()
		except Exception as e:
			_log("Wi-Fi: couldn't save the settings:", e)
			self.failed(u"Couldn't save the Wi-Fi settings.")
			return
		_log("Wi-Fi: connecting to", self.name)  # never the password
		self.started = time.time()
		self.next_check = self.started + 3
		self["stage"].text = _n(u"Connecting to %s..." % self.name)
		try:
			restart_adapter(self.iface, self.adapter_up)
		except Exception as e:
			_log("Wi-Fi: couldn't restart the adapter:", e)
			self.failed()
			return
		self.tick()

	def adapter_up(self):
		self.restarted = True
		self.next_check = 0.0  # look straight away

	def tick(self):
		if self.over:
			return
		try:
			elapsed = time.time() - self.started
			percent = min(95, int(100 * elapsed / WIFI_WAIT))
			self["progress"].value = percent
			self["percent"].text = "%d%%" % percent
			if elapsed > WIFI_WAIT and (self.restarted or elapsed > WIFI_WAIT + 30):
				self.failed()
				return
			if not self.checking and time.time() >= self.next_check:
				self.checking = True
				self.next_check = time.time() + 2
				wifi_status(self.iface, self.status)
		except Exception as e:
			_log("Wi-Fi connect:", e)
		later(0.5, self.tick)

	def status(self, state, name):
		self.checking = False
		if self.over:
			return
		stage = self.STAGES.get(state)
		if stage:
			self["stage"].text = _n(stage % self.name if u"%s" in stage else stage)
		ip = iface_ip(self.iface)
		if self.restarted and state == u"COMPLETED" and (not name or name == self.name) and ip and not ip.startswith("169.254."):
			self.connected(ip)

	def connected(self, ip):
		self.over = True
		self.result = "ok"
		_log("Wi-Fi: connected to %s (%s)" % (self.name, ip))
		self["progress"].value = 100
		self["percent"].text = "100%"
		self["stage"].text = _n(u"Connected to %s" % self.name)
		self["detail"].text = _n(u"IP address %s" % ip)
		self["hint"].text = "OK  done"
		try:
			from Components.Network import iNetwork
			iNetwork.getInterfaces()  # so the menus show the new address
		except Exception as e:
			_log("Wi-Fi: interfaces:", e)
		network_changed(self.session)

	def failed(self, message=None):
		self.over = True
		self.result = "failed"
		_log("Wi-Fi: couldn't connect to", self.name)
		self["percent"].text = ""
		self["stage"].text = _n(u"Couldn't connect to %s" % self.name)
		self["detail"].text = _n(message or u"Check the password, and that the router is on and not too far away.")
		self["hint"].text = "OK  continue"

	def ok(self):
		if self.over:
			self.close(self.result)

	def cancel(self):
		if self.over:
			self.close(self.result)


class WifiNetworks(LumaList):
	"""The Wi-Fi networks in range: pick one, type its password, and the box connects and checks it
	really got in."""

	def __init__(self, session, iface):
		self.iface = iface
		self.networks = None  # None: still searching
		self.error = u""
		self.tried = False  # True once the settings were changed here
		self.old_config = None  # the Wi-Fi settings from before, to go back to
		self.old_name = u""
		LumaList.__init__(self, session, "Choose your Wi-Fi network", self.rows, self.chosen, "Searching...", None, "info")
		self.onClose.append(self.closed)
		later(0.3, self.search)

	def connected_name(self):
		return _wifi_name(self.iface) if iface_ip(self.iface) else u""

	def rows(self):
		if self.networks is None:
			return [(u"Searching for Wi-Fi networks...", u"", "wifi", None)]
		current = self.connected_name()
		out = []
		for net in sorted(self.networks, key=lambda n: n["name"] != current):  # the one in use first
			words = [u"connected"] if net["name"] == current else []
			if not net["secured"]:
				words.append(u"open (no password)")
			if net["signal"] is not None:
				words.append(_signal_word(net["signal"]))
			out.append((net["name"], u"  ·  ".join(words), "wifi", ("net", net["name"], net["secured"])))
		if not out:
			out.append((u"No Wi-Fi networks found" if not self.error else u"Couldn't search for Wi-Fi networks", self.error, "info", None))
		out.append((u"Search again", u"", "refresh", "search"))
		return out

	def search(self):
		if self.networks is None and getattr(self, "searching", False):
			return
		self.searching = True
		self.networks = None
		self.error = u""
		self["hint"].text = "Searching...        EXIT  back"
		self.refresh()
		try:
			from Components.Network import iNetwork
			up = iNetwork.getAdapterAttribute(self.iface, "up")
		except Exception:
			up = False
		if up:
			d = threads.deferToThread(scan_wifi, self.iface)
			d.addCallbacks(self.found, self.scan_failed)
		else:  # switching the adapter on runs console commands: not from a worker thread
			try:
				self.found(scan_wifi(self.iface))
			except Exception as e:
				self.scan_failed(e)

	def found(self, networks):
		self.searching = False
		self.networks = networks or []
		_log("Wi-Fi: %d networks in range" % len(self.networks))
		self.show_results()

	def scan_failed(self, failure):
		self.searching = False
		self.networks = []
		self.error = _u(str(getattr(failure, "getErrorMessage", lambda: failure)()))
		_log("Wi-Fi search failed:", self.error)
		self.show_results()

	def show_results(self):
		try:
			self["hint"].text = "OK  connect        EXIT  back"
			self.refresh()
		except Exception as e:
			_log("Wi-Fi list:", e)

	def chosen(self, screen, key):
		if key == "search":
			self.search()
			return
		if not isinstance(key, tuple) or key[0] != "net":
			return
		name, secured = key[1], key[2]
		if name == self.connected_name():
			def answered(choice):
				if choice == "password":
					self.ask_password(name)
			open_with_callback(self.session, answered, MessageBox, _n(u"The box is connected to %s." % name), MessageBox.TYPE_YESNO,
				list=[(u"Stay connected", "stay"), (u"Type the password again", "password")])
		elif secured:
			self.ask_password(name)
		else:
			open_with_callback(self.session, lambda yes: yes and self.connect(name, None), MessageBox,
				_n(u"%s is an open network (no password). Connect to it?" % name), MessageBox.TYPE_YESNO)

	def ask_password(self, name, typed_before=u""):
		from Screens.VirtualKeyBoard import VirtualKeyBoard

		def typed(password=None):
			if password is None:
				return
			if not 8 <= len(password) <= 63:
				open_with_callback(self.session, lambda *answer: self.ask_password(name, password), MessageBox,
					_n(u"A Wi-Fi password is 8 to 63 characters long. Check it and type it again."), MessageBox.TYPE_ERROR, timeout=10)
				return
			self.connect(name, password)

		open_with_callback(self.session, typed, VirtualKeyBoard, title=_n(u"Wi-Fi password for %s" % name), text=_n(typed_before))

	def connect(self, name, password):
		if not self.tried:  # remember what worked before, to be able to go back to it
			self.tried = True
			self.old_name = self.connected_name()
			try:
				with open(wifi_config_file(self.iface), "rb") as f:
					self.old_config = f.read()
			except (IOError, OSError):
				self.old_config = None
		iface = self.iface
		open_with_callback(self.session, lambda result=None: self.after(name, result), WifiConnect, iface, name,
			lambda: write_wifi_config(iface, name, password))

	def after(self, name, result):
		if result == "ok":
			self.close()
			return
		choices = [(u"Type the password again", "retry")]
		if self.old_config is not None and self.old_name:  # the settings that worked before, even for the same network
			choices.append((_n(u"Go back to %s" % self.old_name if self.old_name != name else u"Go back to the password that worked"), "back"))
		choices.append((u"Close", "close"))

		def answered(choice):
			if choice == "retry":
				self.ask_password(name)
			elif choice == "back":
				self.go_back()
			else:
				self.refresh()

		open_with_callback(self.session, answered, MessageBox, _n(u"The box couldn't connect to %s." % name), MessageBox.TYPE_YESNO, list=choices)

	def go_back(self):
		path, data, name = wifi_config_file(self.iface), self.old_config, self.old_name
		open_with_callback(self.session, lambda result=None: self.back_done(result), WifiConnect, self.iface, name,
			lambda: _write_bytes(path, data))

	def back_done(self, result):
		if result == "ok":
			self.close()
		else:
			_show(self.session, u"The box couldn't connect to %s either.\n\nCheck that the router is on, then try again from Network & Wi-Fi." % self.old_name, 12)
			self.refresh()

	def closed(self):
		try:
			from Plugins.SystemPlugins.WirelessLan.Wlan import iWlan
			if self.tried:
				iWlan.oldInterfaceState = None  # the adapter stays on: it's in use now
			else:
				iWlan.stopGetNetworkList()  # switches it off again if the search switched it on
		except Exception as e:
			_log("Wi-Fi list closed:", e)


def _uptime_text():
	try:
		seconds = int(float(_read_first(("/proc/uptime",)).split()[0]))
	except (ValueError, IndexError):
		return "?"
	days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
	if days:
		return "%d day%s %d hour%s" % (days, "s" if days != 1 else "", hours, "s" if hours != 1 else "")
	return "%d hour%s %d min" % (hours, "s" if hours != 1 else "", minutes)


def _temperature_text():
	value = _read_first(("/proc/stb/sensors/temp0/value", "/proc/stb/fp/temp_sensor", "/proc/stb/fp/temp_sensor_avs", "/sys/class/thermal/thermal_zone0/temp"))
	try:
		number = float(value.split()[0])
		if number > 1000:
			number /= 1000.0
		return u"%d°C" % number
	except (ValueError, IndexError):
		return ""


def _storage_text():
	free = _free_bytes("/")
	return "%d MB free" % (free // (1024 * 1024)) if free else "?"


def _channels_text():
	results = load_checks()
	counts = {}
	for r in results.values():
		counts[r.get("s")] = counts.get(r.get("s"), 0) + 1
	if not counts.get("free"):
		return "not checked yet"
	return u"%d free  ·  %d paid  ·  %d not working" % (counts.get("free", 0), counts.get("locked", 0), counts.get("dead", 0) + counts.get("empty", 0))


def open_about(session, parent):
	def build():
		rows = [
			("Luma TV", "version %s" % installed_version(), "luma", None),
			("Receiver", u"%s  ·  %s" % (_box_name(), _image_name()), "tv", None),
			("Satellite tuner", u"%s  ·  Hot Bird 13°E" % _tuner_name(), "globe", None),
			("Network", _network_text(), "wifi", "network"),
			("Picture", picture_text(), "buttons", "picture"),
			("Channels", _channels_text(), "all", None),
			("Channel logos", logos_summary(), "star", None),
			("Storage on the box", _storage_text(), "docs", None),
			("Running for", _uptime_text(), "timer", None),
		]
		temperature = _temperature_text()
		if temperature:
			rows.append(("Temperature", temperature, "info", None))
		rows += [
			("What's new in Luma TV", "", "news", "whatsnew"),
			("OpenPLi details", "", "gear", "openpli"),
		]
		return rows

	def select(screen, key):
		if key == "whatsnew":
			open_whats_new(session, screen)
		elif key == "picture":
			match_tv(session)
		elif key == "openpli":
			try:
				from Screens.About import About
				open_screen(session, About)
			except Exception as e:
				_show(session, "Couldn't open OpenPLi's About screen.\n\n%s" % e, 8)

	parent.open_child("About this box", build, select, layout="info")


def load_changelog():
	return _read_json(CHANGELOG, [])


def _nice_date(day):
	try:
		return time.strftime("%d %b %Y", time.strptime(day, "%Y-%m-%d")).lstrip("0")
	except (ValueError, TypeError):
		return day or ""


def open_whats_new(session, parent):
	entries = load_changelog()
	mine = installed_version()

	def build():
		rows = []
		for entry in entries:
			label = u"%s  ·  %s" % (entry["version"], entry.get("title", ""))
			value = _nice_date(entry.get("date"))
			if entry["version"] == mine:
				value = u"yours  ·  " + value
			rows.append((label, value, "news", entry))
		return rows or [("No history yet", "", "info", None)]

	def select(screen, entry):
		if not entry:
			return
		text = u"Luma TV %s  ·  %s\n%s\n\n%s" % (entry["version"], _nice_date(entry.get("date")), entry.get("title", ""),
			u"\n".join(u"•  " + line for line in entry.get("changes", [])))
		open_screen(session, MessageBox, _n(text), MessageBox.TYPE_INFO)

	parent.open_child("What's new", build, select, "OK  read        EXIT  back", layout="info")


# ---------------------------------------------------------------- picture size: match the TV

TV_MODES = (("2160p50", "2160p", "50Hz", "4K (2160p)"), ("1080p50", "1080p", "50Hz", "Full HD (1080p)"),
	("1080i50", "1080i", "50Hz", "HD (1080i)"), ("720p50", "720p", "50Hz", "HD (720p)"))


def tv_modes():
	"""(modes the TV says it supports, modes the box can send) - from the TV over HDMI."""
	def read(path):
		try:
			with open(path) as f:
				return f.read().split()
		except (IOError, OSError):
			return []
	return read("/proc/stb/video/videomode_preferred"), read("/proc/stb/video/videomode_choices")


def best_tv_mode():
	preferred, available = tv_modes()
	if len(preferred) < 2 or not available:
		return None  # the TV didn't say (or the box can't tell)
	for name, mode, rate, label in TV_MODES:
		if name in preferred and name in available:
			return mode, rate, label
	return None


def current_video():
	try:
		port = config.av.videoport.value
		mode = config.av.videomode[port].value
		return port, mode, config.av.videorate[mode].value
	except Exception:
		return None, None, None


def picture_text():
	port, mode, rate = current_video()
	text = ("%s %s" % (mode, rate)) if mode else "?"
	best = best_tv_mode()
	if best:
		text += u"  ·  TV: up to %s" % best[2]
	return text


def _set_video(port, mode, rate, save=False):
	from Plugins.SystemPlugins.Videomode.VideoHardware import video_hw
	video_hw.setMode(port, mode, rate)
	if save:
		video_hw.saveMode(port, mode, rate)
		configfile.save()


def match_tv(session, quiet=False):
	"""Switch the picture to the best size the TV says it takes; it goes back unless you confirm."""
	best = best_tv_mode()
	port, mode, rate = current_video()
	if not best or port != "DVI":
		if not quiet:
			_show(session, "Your TV doesn't tell the box which picture sizes it takes, so Luma TV can't match it.\n\nYou can choose one in All settings > System > Audio/Video.", 12)
		return
	new_mode, new_rate, label = best
	if (mode, rate) == (new_mode, new_rate):
		if not quiet:
			_show(session, "The picture already matches your TV: %s." % label, 6)
		return
	signature = " ".join(sorted(tv_modes()[0]))
	try:
		_set_video(port, new_mode, new_rate)
	except Exception as e:
		_log("picture size %s %s not possible: %s" % (new_mode, new_rate, e))
		config.plugins.lumatv.tv_seen.value = _n(signature)  # don't ask again about this TV
		_save(config.plugins.lumatv.tv_seen)
		if not quiet:
			_show(session, "The box can't send %s.\n\nYou can choose a picture size in All settings > System > Audio/Video." % label, 12)
		return

	def answered(keep):
		config.plugins.lumatv.tv_seen.value = _n(signature)
		_save(config.plugins.lumatv.tv_seen)
		try:
			if keep:
				_set_video(port, new_mode, new_rate, save=True)
				_log("picture matched to the TV:", new_mode, new_rate)
			else:
				_set_video(port, mode, rate)
		except Exception as e:
			_log("picture size:", e)

	text = "The picture is now %s to match your TV.\n\nCan you see this clearly? If you don't answer, it goes back in 20 seconds." % label
	if open_with_callback(session, answered, MessageBox, text, MessageBox.TYPE_YESNO, timeout=20, default=False, timeout_default=False) is None:
		open_with_callback(session, answered, MessageBox, text, MessageBox.TYPE_YESNO, timeout=20, default=False)  # older images


def auto_match_tv(session):
	"""After start-up: offer the TV's best picture size once per TV."""
	if not config.plugins.lumatv.match_tv.value or Screens.Standby.inStandby:
		return
	best = best_tv_mode()
	port, mode, rate = current_video()
	if not best or port != "DVI" or (mode, rate) == best[:2]:
		return
	if " ".join(sorted(tv_modes()[0])) == config.plugins.lumatv.tv_seen.value:
		return  # already asked about this TV
	if not _watching_tv(session):
		later(30, auto_match_tv, session)
		return
	match_tv(session, quiet=True)


def _checked_summary():
	everything, left, counts = check_progress()
	done = len(everything) - len(left)
	if not done:
		return "not done yet"
	if config.plugins.lumatv.check_state.value == "done" or not left:
		return "%d free, %s" % (counts["free"], _check_day())
	return "%d of %d done" % (done, len(everything))


def toggle_paid(session):
	setting = config.plugins.lumatv.hide_locked
	setting.value = not setting.value
	_save(setting)
	count = apply_hiding(setting.value)
	paid = paid_count()
	if setting.value:
		text = "%d paid channels are hidden." % paid
	else:
		text = "%d paid channels are showing again, with a padlock." % paid
	if not any(r.get("s") in DECIDED for r in load_checks().values()):
		text += "\n\nFor a complete list, run Luma TV settings > Channels > Check which channels work."
	_show(session, text, 4)
	return count


def open_channel_settings(session, parent):
	lc = config.plugins.lumatv

	def build():
		return [
			("Search for channels", dish_summary(), "tv", "search"),
			("Check which channels work", _checked_summary(), "refresh", "check"),
			("Hide paid channels", _on_off(lc.hide_locked.value), "lock", "hide"),
			("Paid channels and subscriptions", _on_off(lc.subscription.value), "lock", "subscriptions"),
			("Countries and categories", "", "globe", "countries"),
			("Download channel logos", logos_summary(), "tv", "logos"),
			("Copy logos from another box", "", "tv", "picons"),
			("Show logos in channel list", _on_off(getattr(getattr(config.usage, "service_icon_enable", None), "value", False)), "star", "showlogos"),
			("Get new logos automatically", _on_off(lc.logos_auto.value), "bell", "autologos"),
			("Hidden channels", "%d" % len(user_hidden()), "lock", "hidden"),
			("Rebuild country lists", "", "refresh", "rebuild"),
		]

	def select(screen, key):
		if key == "hidden":
			open_hidden(session, screen)
		elif key == "subscriptions":
			open_subscriptions(session, screen)
		elif key == "search":
			open_channel_search(session)
		elif key == "check":
			start_check(session)
		elif key == "hide":
			try:
				toggle_paid(session)
			except Exception as e:
				open_screen(session, MessageBox, "Couldn't change the channel lists.\n\n%s" % e, MessageBox.TYPE_ERROR)
			screen.refresh()
		elif key == "countries":
			open_countries(session, parent=screen)
		elif key == "logos":
			get_logos(session, "box")
			screen.refresh()
		elif key == "picons":
			start_picon_copy(session)
		elif key == "showlogos":
			try:
				config.usage.service_icon_enable.value = not config.usage.service_icon_enable.value
				_save(config.usage.service_icon_enable)
			except AttributeError:
				pass
			screen.refresh()
		elif key == "autologos":
			lc.logos_auto.value = not lc.logos_auto.value
			_save(lc.logos_auto)
			screen.refresh()
		elif key == "rebuild":
			try:
				ensure_bouquets(force=True)
				text = "The country lists have been rebuilt."
			except Exception as e:
				text = "Couldn't rebuild the lists.\n\n%s" % e
			_show(session, text, 5)

	parent.open_child("Channels", build, select)


def show_hidden_again():
	"""Bring back every channel hidden by hand. Returns how many."""
	mine = user_hidden()
	if mine:
		_write_lines(USER_HIDDEN, [])
		apply_hiding(config.plugins.lumatv.hide_locked.value)
		ensure_bouquets(force=True)
	return len(mine)


def open_hidden(session, parent):
	"""Channels hidden with "Hide this channel" (MENU in the channel list): OK brings one back."""
	def build():
		names = dict((s[0], s[1]) for s in read_services())
		rows = [(names.get(sref) or sref, "", "lock", sref) for sref in sorted(user_hidden(), key=lambda s: (names.get(s) or s).lower())]
		if len(rows) > 1:
			rows.insert(0, (u"Show all %d again" % len(rows), u"", "refresh", "all"))
		return rows or [("No hidden channels", "hide one with MENU in the channel list", "info", None)]

	def select(screen, sref):
		if not sref:
			return
		if sref == "all":
			def answered_all(yes):
				if yes:
					count = show_hidden_again()
					screen.refresh()
					_show(session, u"%d channels are back in the channel lists." % count, 6)

			open_with_callback(session, answered_all, MessageBox, _n(u"Show all %d hidden channels in the channel lists again?" % len(user_hidden())), MessageBox.TYPE_YESNO)
			return
		name = _service_name(sref) or sref

		def answered(yes):
			if yes:
				hide_channel(sref, False)
				screen.refresh()

		open_with_callback(session, answered, MessageBox, _n(u"Show %s in the channel lists again?" % name), MessageBox.TYPE_YESNO)

	parent.open_child("Hidden channels", build, select, "OK  show again        EXIT  back")


def open_look_settings(session, parent):
	lc = config.plugins.lumatv

	def build():
		return [
			("Fit to screen", "", "buttons", "fit"),
			("Picture", picture_text(), "tv", "picture"),
			("Match the TV's picture size", _on_off(lc.match_tv.value), "buttons", "matchtv"),
			("Luma TV start-up screen", _boot_setting_text() if os.path.exists(SHOWIFRAME) else "not on this box", "luma", "bootlogo"),
			("Luma TV guide on GUIDE button", _on_off(lc.guide_button.value), "guide", "guidebutton"),
			("Home menu on MENU button", _on_off(lc.home_menu.value), "home", "home"),
			("Colour buttons in channel list", _on_off(lc.channel_buttons.value), "buttons", "buttons"),
		]

	def select(screen, key):
		if key == "fit":
			fit_to_screen(session)
		elif key == "picture":
			match_tv(session)
		elif key in ("matchtv", "guidebutton"):
			setting = lc.match_tv if key == "matchtv" else lc.guide_button
			setting.value = not setting.value
			_save(setting)
			screen.refresh()
		elif key == "bootlogo":
			if not os.path.exists(SHOWIFRAME):
				_show(session, "This box can't show start-up pictures, so this can't be changed.", 8)
				return
			lc.bootlogo.value = not lc.bootlogo.value
			_save(lc.bootlogo)
			state = _boot_state()
			if state.pop("simple", None):  # switched off and on again: the moving bar gets another go
				_save_boot_state(state)
			apply_bootlogo(lc.bootlogo.value)
			screen.refresh()
			if lc.bootlogo.value:
				_show(session, "The next time the box starts you'll see Luma TV's start-up screen, with a progress bar that says what the box is doing.", 6)
			else:
				_show(session, "The next time the box starts you'll see OpenPLi's start-up picture and its spinning wheel.", 6)
		else:
			setting = lc.channel_buttons if key == "buttons" else lc.home_menu
			setting.value = not setting.value
			_save(setting)
			screen.refresh()
			_show(session, "This changes after the TV interface restarts.", 5)

	parent.open_child("Screen and look", build, select)


def open_update_settings(session, parent, updater):
	lc = config.plugins.lumatv

	def build():
		return [
			("Check for updates now", "", "update", "github"),
			("Update from USB stick", "", "usb", "usb"),
			("Update OpenPLi (the box's system)", _openpli_version(), "gear", "openpli"),
			("Ask about updates at start-up", _on_off(lc.check_on_start.value), "bell", "ask"),
			("What's new", "", "news", "whatsnew"),
		]

	def select(screen, key):
		if key == "whatsnew":
			open_whats_new(session, screen)
		elif key == "github":
			updater.check(silent=False)
		elif key == "usb":
			updater.usb()
		elif key == "openpli":
			open_screen(session, ConnectionTest, True)
		elif key == "ask":
			lc.check_on_start.value = not lc.check_on_start.value
			_save(lc.check_on_start)
			screen.refresh()

	parent.open_child("Updates", build, select)


def start_picon_copy(session):
	_show(session, "Looking for your other box on the network. This takes about 15 seconds...", 15)
	d = threads.deferToThread(find_boxes)

	def found(boxes):
		_close_info(session)
		later(0.3, show_boxes, boxes)  # enigma2 can't open a screen in the same moment one closes

	def show_boxes(boxes):
		if not boxes:
			_show(session, "No other box found on the network.\n\nCheck the other box is switched on and connected, then try again.", 15)
			return
		choices = [("%s  (%s)" % (model, host), host) for host, model in boxes]
		open_with_callback(session, lambda choice: choice and copy_from(choice[1]), ChoiceBox, title="Copy channel logos from which box?", list=choices)

	def copy_from(host):
		_show(session, "Copying channel logos from %s. This can take a few minutes..." % host, 10)
		job = threads.deferToThread(copy_picons, host)

		def done(result):
			copied, matched, total, folder = result
			_use_picon_folder(folder)
			_show(session, "Copied %d channel logos for your channels (the other box has %d).\n\nThey show in the channel list and the channel banner." % (copied or matched, total), 15)

		job.addCallback(done)
		job.addErrback(lambda failure: _show(session, "Couldn't copy the logos.\n\n%s" % failure.getErrorMessage(), 15, MessageBox.TYPE_ERROR))

	d.addCallback(found)
	d.addErrback(lambda failure: _show(session, "Couldn't search the network.\n\n%s" % failure.getErrorMessage(), 15, MessageBox.TYPE_ERROR))


def _close_info(session):
	"""Close the "Looking for..." message if it's still on screen."""
	try:
		current = session.current_dialog
		if isinstance(current, MessageBox) and "Looking for your other box" in str(current["text"].getText()):
			current.close()
	except Exception:
		pass


# ---------------------------------------------------------------- updater dialogs

def _watching_tv(session):
	"""True when live TV is showing (no menu, list or other screen open), so a question won't get in the way."""
	try:
		from Screens.InfoBar import InfoBar
		return not Screens.Standby.inStandby and InfoBar.instance is not None and session.current_dialog is InfoBar.instance
	except Exception:
		return True


def _snoozed_until():
	try:
		return int(config.plugins.lumatv.snooze.value or 0)
	except ValueError:
		return 0


# ---------------------------------------------------------------- network: plain names, connection test

NETWORK_LABELS = (
	("Use interface", "Use this connection"),
	("Use DHCP", "Get the IP address automatically"),
	("IP address", "IP address"),
	("Netmask", "Subnet mask"),
	("Use a gateway", "Use a router (gateway)"),
	("Gateway", "Router address"),
	("Hidden network", "Hidden Wi-Fi network"),
	("Network name (SSID)", "Wi-Fi network name"),
	("Encryption", "Wi-Fi security"),
	("Encryption key", "Wi-Fi password"),
	("Encryption key type", "Password type"),
	("Primary DNS", "DNS server"),
	("Secondary DNS", "Second DNS server"),
)
NETWORK_TEXTS = (
	("introduction", "Right now"),
	("Adaptertext", "Connection"),
	("IPtext", "IP address"),
	("Netmasktext", "Subnet mask"),
	("DNS1text", "DNS"),
	("DNS2text", "Second DNS"),
	("introduction2", "To fix the box's address, switch off \"Get the IP address automatically\". GREEN saves and the box reconnects."),
)
WIFI_ROWS = ("hiddenessid", "essid", "encryption", "wepkeytype", "psk")  # chosen in Network & Wi-Fi > Wi-Fi network instead


def _patch_network_setup():
	"""OpenPLi's Wi-Fi and IP settings with plain names: Wi-Fi password instead of Encryption key."""
	from Screens.NetworkSetup import AdapterSetup
	if getattr(AdapterSetup, "_luma_patched", False):
		return
	original_init = AdapterSetup.__init__
	original_setup = AdapterSetup.createSetup
	original_layout = AdapterSetup.layoutFinished
	try:
		translate = _  # noqa: F821 - enigma2 installs gettext's _ for everyone
	except NameError:
		translate = lambda text: text
	names = dict((translate(old), new) for old, new in NETWORK_LABELS)  # OpenPLi's own labels are translated

	def plain(entry):
		if entry and entry[0] in names:
			return (names[entry[0]],) + tuple(entry[1:])
		return entry

	def createSetup(self, *args, **kwargs):
		original_setup(self, *args, **kwargs)
		try:
			wlan = getattr(config.plugins, "wlan", None)
			wifi_rows = [x for x in (getattr(wlan, name, None) for name in WIFI_ROWS) if x is not None] if wlan else []
			power = getattr(self, "activateInterfaceEntry", None)
			keep = []
			for entry in self.list:
				element = entry[1] if len(entry) > 1 else None
				if any(element is row for row in wifi_rows):
					continue  # the Wi-Fi network and its password: Network & Wi-Fi > Wi-Fi network
				if power is not None and element is power and power.value:
					continue  # switching the connection off would only cut the box off
				keep.append(entry)
			self.list = [plain(entry) for entry in keep]
			for attr in ("wlanSSID", "encryptionKey"):  # OpenPLi compares the current row with these
				if getattr(self, attr, None):
					setattr(self, attr, plain(getattr(self, attr)))
			self["config"].list = self.list
		except Exception as e:
			_log("network names:", e)

	def texts(self):
		for key, text in NETWORK_TEXTS:
			if key in self:
				self[key].setText(_n(text))
		if "Gatewaytext" in self and self["Gatewaytext"].getText():
			self["Gatewaytext"].setText("Router")

	def init(self, *args, **kwargs):
		original_init(self, *args, **kwargs)
		try:
			self.setTitle("Advanced network settings")
			texts(self)
		except Exception as e:
			_log("network texts:", e)

	def layoutFinished(self, *args, **kwargs):
		original_layout(self, *args, **kwargs)
		try:
			texts(self)
		except Exception as e:
			_log("network texts:", e)

	AdapterSetup.__init__ = init
	AdapterSetup.createSetup = createSetup
	AdapterSetup.layoutFinished = layoutFinished
	AdapterSetup._luma_patched = True


# ---------------------------------------------------------------- a fixed (static) IP that just works

RESOLV_CONF = "/etc/resolv.conf"
PUBLIC_DNS = [8, 8, 8, 8]  # a backup DNS server after the router's


def _ip(text):
	try:
		parts = [int(x) for x in text.strip().split(".")]
	except (ValueError, AttributeError):
		return None
	return parts if len(parts) == 4 and all(0 <= x <= 255 for x in parts) and any(parts) else None


def resolv_nameservers():
	"""The DNS servers the box is using now (from /etc/resolv.conf)."""
	found = []
	try:
		with open(RESOLV_CONF) as f:
			for line in f:
				words = line.split()
				if len(words) > 1 and words[0] == "nameserver":
					ip = _ip(words[1])
					if ip and ip not in found:
						found.append(ip)
	except (IOError, OSError):
		pass
	return found


def default_dns(gateway=None, known=None):
	"""DNS servers for a fixed IP: the ones in use now, otherwise the router; then a public one as a backup."""
	servers = [list(s) for s in (known or []) if s and any(s)]
	if not servers and gateway and any(gateway):
		servers.append(list(gateway))
	if PUBLIC_DNS not in servers:
		servers.append(list(PUBLIC_DNS))
	return servers[:2]


def ensure_dns():
	"""A fixed IP saved without DNS servers leaves the box unable to find anything online ("Temporary
	failure in name resolution"). Put the router and a public DNS server in place, now and for next time.
	Returns True if it changed anything."""
	if resolv_nameservers():
		return False
	try:
		from Components.Network import iNetwork
		names = list(iNetwork.getAdapterList() or [])
	except Exception:
		return False
	for iface in names:
		ip = iNetwork.getAdapterAttribute(iface, "ip")
		if iNetwork.getAdapterAttribute(iface, "dhcp") or not ip or not any(ip):
			continue
		configured = iNetwork.getAdapterAttribute(iface, "dns-nameservers") or []
		dns = [list(s) for s in configured if s and any(s)] or default_dns(iNetwork.getAdapterAttribute(iface, "gateway"))
		try:
			_write_bytes(os.path.realpath(RESOLV_CONF), _b("".join("nameserver %d.%d.%d.%d\n" % tuple(s) for s in dns)))
		except (IOError, OSError) as e:
			_log("couldn't set the DNS servers:", e)
			return False
		if not configured:  # and keep them for the next start
			try:
				iNetwork.setAdapterAttribute(iface, "dns-nameservers", dns)
				iNetwork.writeNetworkConfig()
			except Exception as e:
				_log("couldn't save the DNS servers:", e)
		_log("fixed IP on %s had no DNS server: now using %s" % (iface, ", ".join("%d.%d.%d.%d" % tuple(s) for s in dns)))
		return True
	return False


def _patch_static_ip():
	"""Switching Get the IP address automatically to no keeps everything that works now - address,
	subnet mask, router - and fills in the DNS servers too, so nothing else needs typing in."""
	from Screens.NetworkSetup import AdapterSetup
	if getattr(AdapterSetup, "_luma_static", False):
		return
	original_config = AdapterSetup.createConfig
	original_apply = AdapterSetup.applyConfig

	def suggested(self):
		from Components.Network import iNetwork
		gateway = self.gatewayConfigEntry.value if self.hasGatewayConfigEntry.value else iNetwork.getAdapterAttribute(self.iface, "gateway")
		# iNetwork.nameservers is there on every OpenPLi; getNameservers() isn't on 8.3
		return default_dns(gateway, list(getattr(iNetwork, "nameservers", None) or []) or resolv_nameservers())

	def createConfig(self, *args, **kwargs):
		original_config(self, *args, **kwargs)
		try:
			if self.primaryDNS.value == [0, 0, 0, 0] and self.secondaryDNS.value == [0, 0, 0, 0]:
				dns = suggested(self)
				for entry, value in zip((self.primaryDNS, self.secondaryDNS), dns):
					entry.default = list(value)
					entry.value = list(value)
		except Exception as e:
			_log("fixed IP: couldn't suggest DNS servers:", e)

	def applyConfig(self, ret=False, *args, **kwargs):
		try:
			if ret and not self.dhcpConfigEntry.value and self.primaryDNS.value == [0, 0, 0, 0] and self.secondaryDNS.value == [0, 0, 0, 0]:
				dns = suggested(self)
				self.primaryDNS.value = list(dns[0])
				if len(dns) > 1:
					self.secondaryDNS.value = list(dns[1])
				_log("fixed IP saved without DNS: using", dns)
		except Exception as e:
			_log("fixed IP: couldn't fill in DNS servers:", e)
		return original_apply(self, ret, *args, **kwargs)

	AdapterSetup.createConfig = createConfig
	AdapterSetup.applyConfig = applyConfig
	AdapterSetup._luma_static = True


def network_changed(session):
	"""After the network settings change: make sure a fixed IP has DNS, then look for updates."""
	try:
		ensure_dns()
	except Exception as e:
		_log("network check:", e)
	if _updater is not None and not Screens.Standby.inStandby:
		later(15, _updater.check, True, "network")


OPENPLI_ONLINE = "http://downloads.openpli.org/online.php"  # what OpenPLi's own update checks first (and gives it 5 seconds)


def _seconds(started):
	return "%.1f s" % (time.time() - started)


def connection_tests(results, done):
	"""Runs in a worker thread: name lookups, GitHub, OpenPLi's update server. Writes into results."""
	started = time.time()
	try:
		socket.getaddrinfo("downloads.openpli.org", 80)
		socket.getaddrinfo("raw.githubusercontent.com", 443)
		results["dns"] = (u"working  (%s)" % _seconds(started), "ok")
	except Exception as e:
		results["dns"] = (u"not working - the box can't look up names (%s)" % e, "bad")
	started = time.time()
	try:
		get_manifest()
		took = time.time() - started
		results["github"] = (u"OK  (%.1f s)" % took, "ok" if took < 5 else "slow")
	except Exception as e:
		results["github"] = (u"can't reach GitHub (%s)" % e, "bad")
	started = time.time()
	try:
		urlopen(Request(OPENPLI_ONLINE, headers={"User-Agent": "LumaTV"}), timeout=20).read()
		took = time.time() - started
		if took < 4:
			results["openpli"] = (u"OK  (%.1f s)" % took, "ok")
		else:
			results["openpli"] = (u"answers slowly (%.1f s) - OpenPLi's update gives up after 5 s" % took, "slow")
	except Exception as e:
		results["openpli"] = (u"no answer after %s (%s)" % (_seconds(started), e), "bad")
	done[0] = True


class ConnectionTest(LumaList):
	"""Tests the box's connection one step at a time, in the Luma TV look. With openpli=True it
	finishes by offering OpenPLi's own software update when OpenPLi's server answers."""

	def __init__(self, session, openpli=False):
		self.openpli = openpli
		self.results = {}
		self.done = [False]
		self.running = False
		title = "Update OpenPLi" if openpli else "Test the connection"
		LumaList.__init__(self, session, title, self.rows, self.chosen, "Testing...", None, "info")
		later(0.3, self.start)

	def rows(self):
		out = []
		for key, label in (("connection", "Connection"), ("address", "IP address"), ("dns", "Name lookups (DNS)"),
				("github", "Luma TV updates (GitHub)"), ("openpli", "OpenPLi updates")):
			value, state = self.results.get(key, (u"checking..." if self.running else u"", "wait"))
			out.append((label, value, "test_" + state, key))
		if self.openpli:
			out.append(("OpenPLi on this box", _openpli_version(), "info", None))
		return out

	def start(self):
		if self.running:
			return
		self.running = True
		self.results.clear()
		self.done[0] = False
		iface, wifi, ip, dhcp = _network()
		if not iface:
			self.results["connection"] = (u"no network adapter found", "bad")
		elif wifi:
			quality = _wifi_quality(iface)
			name = _wifi_name(iface) or u"Wi-Fi"
			if not ip:
				self.results["connection"] = (u"Wi-Fi not connected (%s)" % name, "bad")
			elif quality is not None and quality < 40:
				self.results["connection"] = (u"Wi-Fi  ·  %s  ·  weak signal %d%%" % (name, quality), "slow")
			else:
				self.results["connection"] = (u"Wi-Fi  ·  %s%s" % (name, u"  ·  signal %d%%" % quality if quality is not None else u""), "ok")
		else:
			self.results["connection"] = (u"cable" if ip else u"cable not connected", "ok" if ip else "bad")
		self.results["address"] = ((u"%s  ·  %s" % (ip, u"automatic" if dhcp else u"fixed")) if ip else u"none", "ok" if ip else "bad")
		self["hint"].text = "Testing... EXIT  back"
		self.refresh()
		if ip:
			threads.deferToThread(connection_tests, self.results, self.done)
		else:
			for key in ("dns", "github", "openpli"):
				self.results[key] = (u"skipped - not connected", "bad")
			self.done[0] = True
		self.tick()

	def tick(self):
		try:
			self.refresh()
		except Exception as e:
			_log("connection test:", e)
			return
		if not self.done[0]:
			later(0.4, self.tick)
			return
		self.running = False
		self.refresh()
		state = self.results.get("openpli", ("", "bad"))[1]
		if self.openpli and state == "ok":
			self["hint"].text = "OK  update OpenPLi now        EXIT  back"
		elif self.openpli and state == "slow":
			self["hint"].text = "OK  try OpenPLi's update anyway        EXIT  back"
		else:
			self["hint"].text = "OK  test again        EXIT  back"
		_log("connection test:", ", ".join("%s %s" % (k, v[1]) for k, v in sorted(self.results.items())))

	def chosen(self, screen, key):
		if self.running:
			return
		state = self.results.get("openpli", ("", "bad"))[1]
		if self.openpli and state in ("ok", "slow"):
			try:
				from Screens.SoftwareUpdate import UpdatePlugin
			except ImportError:
				_show(self.session, "OpenPLi's software update isn't on this box.", 8)
				return
			open_screen(self.session, UpdatePlugin)
		else:
			self.start()


def _openpli_version():
	"""OpenPLi's version and build date, like "9.2  ·  17 Nov 2026"."""
	try:
		import enigma
		text = enigma.getEnigmaVersionString()
	except Exception:
		return u""
	m = re.match(r"(\d{4})-(\d{2})-(\d{2})-.*?(\d+(?:\.\d+)*)$", text or "")
	if m:
		return u"%s  ·  built %s" % (m.group(4), _nice_date("%s-%s-%s" % (m.group(1), m.group(2), m.group(3))))
	return _u(text)


# ---------------------------------------------------------------- paid channels and subscriptions

SUBSCRIPTION_HELP = (
	u"Paid channels are unlocked by a subscription from the broadcaster, for example CANAL+ or Polsat Box. "
	u"They give you a card (sometimes inside a CI module) that unlocks the channels you pay for.\n\n"
	u"To use it in a box like this one, the box needs a card reader or a CI slot, and the broadcaster has to "
	u"allow its card outside its own decoder - many only work in their own decoder or app.\n\n"
	u"When a card or module unlocks channels: turn on \"I have a subscription\", then \"Check the paid channels "
	u"again\". Every channel that plays joins your lists. When the subscription ends they leave again by themselves.\n\n"
	u"Codes, files or \"lines\" sold online to type into a box are card sharing, which is illegal. Luma TV doesn't use them."
)


def card_readers():
	"""Smartcard readers in this box (/dev/sci0, /dev/sci1, ...)."""
	try:
		return sorted(name for name in os.listdir("/dev") if re.match(r"^sci\d+$", name))
	except OSError:
		return []


def ci_slots():
	"""How many CI slots (for subscription modules) this box has."""
	try:
		from Components.SystemInfo import BoxInfo
		return int(BoxInfo.getItem("CommonInterface") or 0)
	except Exception:
		pass
	try:
		from Components.SystemInfo import SystemInfo
		return int(SystemInfo.get("CommonInterface") or 0)
	except Exception:
		return 0


def ci_modules():
	"""Text about what's in the CI slots."""
	slots = ci_slots()
	if not slots:
		return u"none on this box"
	parts = []
	try:
		from enigma import eDVBCI_UI
		ui = eDVBCI_UI.getInstance()
		for slot in range(slots):
			state = ui.getState(slot)
			if state == 2:
				parts.append(_u(ui.getAppName(slot) or u"module ready"))
			elif state == 1:
				parts.append(u"module starting")
			else:
				parts.append(u"empty")
	except Exception:
		parts = [u"%d slot%s" % (slots, u"s" if slots != 1 else u"")]
	return u"  ·  ".join(parts)


_decoder = [0.0, False]  # (when it was last looked at, whether a card or module can open paid channels)


def _decoder_ready_now():
	slots = ci_slots()
	if slots:
		try:
			from enigma import eDVBCI_UI
			ui = eDVBCI_UI.getInstance()
			if any(ui.getState(slot) == 2 for slot in range(slots)):
				return True  # a subscription module that's ready
		except Exception:
			pass
	if card_readers():
		try:
			from Tools.camcontrol import CamControl
			cam = CamControl("softcam").current()
			if cam and cam.lower() != "none":
				return True  # a card reader with its card software switched on
		except Exception:
			pass
	return False


def decoder_ready():
	"""True if something on this box can open paid channels right now: a CI module that's ready, or
	the card reader with its card software running. Looked at again every 30 seconds."""
	if time.time() - _decoder[0] > 30:
		_decoder[1] = _decoder_ready_now()
		_decoder[0] = time.time()
	return _decoder[1]


def paid_to_recheck(everything=None):
	"""The channels the last check found paid (locked), in check order."""
	everything = check_candidates() if everything is None else everything
	results = load_checks()
	return [item for item in everything if results.get(item[0], {}).get("s") == "locked"]


def open_subscriptions(session, parent):
	lc = config.plugins.lumatv

	def build():
		paid = paid_to_recheck()
		readers = card_readers()
		return [
			("I have a subscription", _on_off(lc.subscription.value), "lock", "toggle"),
			("Card or module working", u"yes - paid channels get a few seconds to show a picture" if decoder_ready() else u"no - paid channels are skipped straight away", "info", None),
			("Check the paid channels again", u"%d channels  ·  about %s" % (len(paid), _minutes(len(paid))) if paid else u"no paid channels found yet", "refresh", "recheck"),
			("Card reader", u"yes (%d)" % len(readers) if readers else u"none on this box", "info", None),
			("CI slot", ci_modules(), "info", "ci" if ci_slots() else None),
			("How subscriptions work", u"", "info", "help"),
		]

	def recheck(screen):
		paid = paid_to_recheck()
		if not paid:
			_show(session, "No paid channels to check - run the channel check first.", 6)
		elif not lc.subscription.value:
			_show(session, "Turn on \"I have a subscription\" first.\n\nWithout it, encrypted channels always count as paid.", 8)
		elif not decoder_ready():
			_show(session, "No card or module is working in the box right now, so it can't open paid channels.\n\nPut your subscription card or module in first, then check again.", 10)
		else:
			run_check(session, paid, len(paid), None)

	def select(screen, key):
		if key == "toggle":
			lc.subscription.value = not lc.subscription.value
			_save(lc.subscription)
			screen.refresh()
			if lc.subscription.value and paid_to_recheck() and decoder_ready():
				open_with_callback(session, lambda yes: yes and recheck(screen), MessageBox,
					"Check your %d paid channels now? Any your subscription unlocks will join your lists. It takes about %s." % (len(paid_to_recheck()), _minutes(len(paid_to_recheck()))),
					MessageBox.TYPE_YESNO)
		elif key == "recheck":
			recheck(screen)
		elif key == "ci":
			try:
				from Screens.Ci import CiSelection
				open_screen(session, CiSelection)
			except ImportError:
				_show(session, "OpenPLi's CI settings aren't on this box.", 8)
		elif key == "help":
			open_screen(session, MessageBox, _n(SUBSCRIPTION_HELP), MessageBox.TYPE_INFO)

	parent.open_child("Paid channels and subscriptions", build, select, layout="info")


# ---------------------------------------------------------------- after installing on another box: the Luma TV look

def _offer_skin(session):
	"""Once, when Luma TV is installed but another look is in use: offer to switch to the Luma TV look."""
	lc = config.plugins.lumatv
	try:
		current = config.skin.primary_skin.value
	except AttributeError:
		return
	if lc.skin_offered.value or current.startswith("LumaTV/") or not os.path.exists(os.path.join(SKIN_DIR, "skin.xml")):
		return
	if Screens.Standby.inStandby or not _watching_tv(session):
		later(30, _offer_skin, session)
		return
	lc.skin_offered.value = True
	_save(lc.skin_offered)

	def answered(yes):
		if yes:
			config.skin.primary_skin.value = "LumaTV/skin.xml"
			config.skin.primary_skin.save()
			configfile.save()
			from Screens.Standby import TryQuitMainloop
			open_screen(session, TryQuitMainloop, 3)

	open_with_callback(session, answered, MessageBox,
		"Luma TV is installed.\n\nSwitch to the Luma TV look now? The TV picture restarts, which takes about 20 seconds.\n\n"
		"You can switch later in Menu > Setup > System > GUI settings > Skin.", MessageBox.TYPE_YESNO)


# ---------------------------------------------------------------- the update screen

def newest_manifest(manifest, report=None):
	"""Just before installing: if an even newer version has come out since the question was asked,
	install that one instead. Runs in the worker thread."""
	try:
		fresh = get_manifest()
	except Exception as e:
		_log("couldn't look again before updating, installing %s:" % manifest["version"], e)
		return manifest
	if is_newer(fresh["version"], manifest["version"]):
		_log("an even newer version came out: installing %s instead of %s" % (fresh["version"], manifest["version"]))
		if report:
			report("version", fresh["version"], 0)
		return fresh
	return manifest


def github_job(manifest):
	"""Update from GitHub, in a worker thread: the newest version there is, in one go."""
	def work(report):
		return apply_update(newest_manifest(manifest, report), report)

	def job(report, finished):
		d = threads.deferToThread(work, report)
		d.addCallbacks(lambda result: finished(None), lambda failure: finished(failure.getErrorMessage() or "unknown error"))
	return job


def usb_job(path):
	"""Install a package from a USB stick with opkg. opkg doesn't say how far it has got, so the
	bar creeps up while it works and fills when it's done."""
	keep = {}

	def job(report, finished):
		state = {"percent": 5, "over": False}

		def creep():
			if state["over"]:
				return
			state["percent"] = min(90, state["percent"] + 6)
			report("install", state["percent"], 100)
			later(0.5, creep)

		def ended(result, retval, extra_args=None):
			state["over"] = True
			if not isinstance(result, str):
				result = (result or b"").decode("utf-8", "replace")
			if retval == 0:
				report("install", 100, 100)
				finished(None)
			else:
				finished((result or "opkg stopped with error %s" % retval)[-400:])

		report("install", 5, 100)
		keep["console"] = Console()
		keep["console"].ePopen(_n("opkg install --force-reinstall --force-downgrade %s" % shell_quote(path)), ended)
		later(0.5, creep)
	return job


class UpdateScreen(Screen):
	"""An update from start to finish: downloading, then installing, each with a progress bar,
	then a question about restarting. It stays on screen until the update is done."""
	skin = """
	<screen name="LumaUpdate" position="fill" flags="wfNoBorder" backgroundColor="#000A0F1C">
		<widget source="title" render="Label" position="260,226" size="1400,70" font="Regular;52" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="percent" render="Label" position="260,310" size="1400,160" font="Regular;130" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<eLabel position="360,496" size="1200,24" backgroundColor="#0026324E"/>
		<widget source="progress" render="Progress" position="360,496" size="1200,24" foregroundColor="#003D7BFF" backgroundColor="#0026324E" borderWidth="0" zPosition="1"/>
		<widget source="stage" render="Label" position="260,552" size="1400,56" font="Regular;40" halign="center" valign="center" foregroundColor="#00F2F5FA" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="detail" render="Label" position="260,616" size="1400,100" font="Regular;34" halign="center" valign="top" foregroundColor="#008DB8FF" backgroundColor="#000A0F1C" transparent="1"/>
		<widget source="hint" render="Label" position="260,880" size="1400,96" font="Regular;28" halign="center" valign="center" foregroundColor="#00A3AEC2" backgroundColor="#000A0F1C" transparent="1"/>
	</screen>"""
	TICK = 0.1  # seconds between redraws
	STEP = 4.0  # the bar moves at most this many % a tick, so even a quick update can be followed
	HOLD = 0.6  # seconds a finished stage stays at 100% before the next one starts
	NAMES = {"download": "Downloading", "install": "Installing"}

	def __init__(self, session, version, job, stages=("download", "install"), source=""):
		Screen.__init__(self, session)
		self.skinName = ["LumaUpdate"]
		self.version = version
		self.job = job
		self.stages = list(stages)
		self.stage = self.stages[0]
		self.source = source
		self.state = (self.stage, 0, 0)  # written by the job (possibly from a worker thread)
		self.result = None  # "ok", or what went wrong
		self.newest = None  # set if a newer version turned up just before downloading
		self.shown = 0.0
		self.held = 0.0
		self.over = False
		self.asking = False
		self["title"] = StaticText(_n(u"Updating Luma TV to %s" % version))
		self["percent"] = StaticText("0%")
		self["progress"] = Progress(value=0, range=100)
		self["stage"] = StaticText("Getting ready...")
		self["detail"] = StaticText(_n(source))
		self["hint"] = StaticText("Please don't switch the box off. This takes under a minute.")
		self["actions"] = ActionMap(["OkCancelActions"], {"ok": self.ok, "cancel": self.cancel}, -1)
		later(0.3, self.start)

	def start(self):
		try:
			self.job(self.report, self.finished)
		except Exception as e:
			self.finished(str(e))
		self.tick()

	def report(self, stage, done, total):
		if stage == "version":
			self.newest = done  # a single assignment: safe from a worker thread
			return
		self.state = (stage, done, total)  # a single assignment: safe from a worker thread

	def finished(self, error):
		self.result = "ok" if error is None else (error or "unknown error")

	def tick(self):
		if self.over:
			return
		try:
			if self.result not in (None, "ok"):
				self.failed(self.result)
				return
			if self.newest and self.newest != self.version:
				self.version = self.newest
				self["title"].text = _n(u"Updating Luma TV to %s" % self.version)
			stage, done, total = self.state
			here = self.stages.index(self.stage)
			there = self.stages.index(stage) if stage in self.stages else here
			if there > here or self.result == "ok":
				target = 100.0  # the stage on screen has finished: fill it up
			elif total:
				target = 100.0 * done / total
			else:
				target = 0.0
			self.shown = min(target, self.shown + self.STEP) if self.shown < target else self.shown
			self.draw(done if there == here else total, total)
			if self.shown >= 100.0:
				self.held += self.TICK
				if self.held >= self.HOLD:
					if here + 1 < len(self.stages):
						self.stage, self.shown, self.held = self.stages[here + 1], 0.0, 0.0
					elif self.result == "ok":
						self.done()
						return
		except Exception as e:
			_log("update screen:", e)
		later(self.TICK, self.tick)

	def draw(self, done, total):
		percent = int(self.shown)
		self["stage"].text = self.NAMES.get(self.stage, "Working") + "..."
		self["percent"].text = "%d%%" % percent
		self["progress"].value = percent
		if self.source:
			self["detail"].text = _n(self.source)
		elif total:
			self["detail"].text = "%d of %d files" % (min(done, total) if percent < 100 else total, total)

	def done(self):
		self.over = True
		_log("updated to", self.version)
		try:
			apply_bootlogo(config.plugins.lumatv.bootlogo.value)  # shows the new version from the next start
		except Exception as e:
			_log("start-up picture:", e)
		self["stage"].text = _n(u"Luma TV %s is installed" % self.version)
		self["percent"].text = "100%"
		self["progress"].value = 100
		self["detail"].text = ""
		self["hint"].text = "OK  restart now        EXIT  later"
		self.ask()

	def ask(self):
		self.asking = True
		open_with_callback(self.session, self.answered, MessageBox,
			_n(u"Luma TV %s is installed.\n\nRestart the TV interface now to start using it? It takes about 20 seconds." % self.version),
			MessageBox.TYPE_YESNO, list=[("Restart now", True), ("Later", False)])

	def answered(self, restart):
		self.asking = False
		if restart:
			from Screens.Standby import TryQuitMainloop
			open_screen(self.session, TryQuitMainloop, 3)
		else:
			self.close()
			later(0.3, _show, self.session, u"Luma TV %s starts the next time the box restarts." % self.version, 6)

	def failed(self, message):
		self.over = True
		_log("update failed:", message)
		stage = self.state[0]
		self["stage"].text = "The update didn't finish"
		self["percent"].text = ""
		self["detail"].text = _n(_u(message)[:160])
		if stage == "download":
			self["hint"].text = "Nothing on the box was changed. Try again later from Luma TV settings > Updates.\nOK or EXIT closes this."
		else:
			self["hint"].text = "Try the update again from Luma TV settings > Updates.\nOK or EXIT closes this."

	def ok(self):
		if self.over and self.result == "ok" and not self.asking:
			self.answered(True)
		elif self.over and self.result != "ok":
			self.close()

	def cancel(self):
		if self.over and self.result == "ok" and not self.asking:
			self.answered(False)
		elif self.over and self.result != "ok":
			self.close()


class Updater(object):
	def __init__(self, session):
		self.session = session
		self.console = None
		self.busy = False
		self.asking = False
		self.waiting = False
		self.failures = 0
		self.last_ok = 0

	# GitHub --------------------------------------------------------------
	def check(self, silent=False, reason="menu"):
		"""reason: menu (asked from the menu), boot, wake (switched on from standby), timer or retry."""
		if self.busy:
			if not silent:
				_show(self.session, "Already checking for updates...", 5)
			return
		if silent and (self.asking or self.waiting):
			return
		if silent and not local_ip():
			self.failed("the box isn't connected to the network yet", silent, reason)
			return
		self.busy = True
		_log("update check (%s)" % reason)
		d = threads.deferToThread(get_manifest)
		d.addCallback(self.got_manifest, silent, reason)
		d.addErrback(lambda failure: self.failed(failure.getErrorMessage(), silent, reason))

	def got_manifest(self, manifest, silent, reason="menu"):
		self.busy = False
		self.failures = 0
		self.last_ok = time.time()
		local = installed_version()
		remote = manifest["version"]
		_log("update check: GitHub has %s, the box has %s" % (remote, local))
		if not is_newer(remote, local):
			if not silent:
				open_screen(self.session, MessageBox, "%s is up to date (version %s)." % (NAME, local), MessageBox.TYPE_INFO, timeout=8)
			else:
				_ask_check(self.session)
			return
		if silent and remote == config.plugins.lumatv.skipped.value:
			_ask_check(self.session)
			return
		if silent and reason != "boot" and time.time() < _snoozed_until():
			return  # "Not now" was pressed earlier today; a restart asks again
		if silent and not _watching_tv(self.session):
			self.waiting = True
			later(20, self.offer_when_watching, manifest)
			return
		self.offer(manifest)

	def offer_when_watching(self, manifest):
		"""Wait until a menu or the channel list is closed before asking."""
		if Screens.Standby.inStandby:
			self.waiting = False  # asked again when the box is switched on
			return
		if not _watching_tv(self.session):
			later(20, self.offer_when_watching, manifest)
			return
		self.waiting = False
		if time.time() - manifest.get("_fetched", 0) > STALE_OFFER:
			self.check(silent=True, reason="fresh")  # look again rather than offer an old version
			return
		self.offer(manifest)

	def offer(self, manifest):
		if self.asking:
			return
		self.asking = True
		local = installed_version()
		notes = update_summary(manifest, local)
		text = "%s %s is available. You have %s.%s\n\nUpdate now?" % (NAME, manifest["version"], local, ("\n\n" + notes) if notes else "")
		choices = [("Update now", "update"), ("Not now", "later"), ("Skip this version", "skip")]
		if open_with_callback(self.session, lambda answer: self.answered(answer, manifest), MessageBox, _n(text), MessageBox.TYPE_YESNO, list=choices) is None:
			_log("update question postponed")  # a screen was closing at that moment: try again shortly
			self.asking = False
			self.waiting = True
			later(10, self.offer_when_watching, manifest)

	def answered(self, answer, manifest):
		self.asking = False
		if answer == "update":
			open_screen(self.session, UpdateScreen, manifest["version"], github_job(manifest))
			return
		if answer == "skip":
			config.plugins.lumatv.skipped.value = manifest["version"]
			_save(config.plugins.lumatv.skipped)
		else:
			config.plugins.lumatv.snooze.value = str(int(time.time() + 12 * 3600))
			_save(config.plugins.lumatv.snooze)
		_ask_check(self.session)

	def failed(self, message, silent, reason="menu"):
		self.busy = False
		_log("update check failed (%s): %s" % (reason, message))
		text = message or ""
		if reason != "dns" and ("name resolution" in text or "Errno -2" in text or "Errno -3" in text):
			try:
				fixed = ensure_dns()
			except Exception as e:
				_log("DNS check:", e)
				fixed = False
			if fixed:
				later(2, self.check, silent, "dns")
				return
		if not silent:
			open_screen(self.session, MessageBox, "Couldn't reach GitHub.\n\nCheck the box is connected to the internet (Menu > Setup > Network), then try again.\n\n%s" % message, MessageBox.TYPE_ERROR, timeout=20)
			return
		if self.failures == 0:
			_ask_check(self.session)  # the channel check doesn't need the internet
		if self.failures < len(RETRY_DELAYS):
			later(RETRY_DELAYS[self.failures], self.retry)
			self.failures += 1
		else:
			self.failures = 0  # give up until the box is next switched on or restarted

	def retry(self):
		if Screens.Standby.inStandby:
			return  # checked again when the box is switched on
		self.check(silent=True, reason="retry")

	# USB -----------------------------------------------------------------
	def usb(self):
		packages = find_usb_packages()
		if not packages:
			open_screen(self.session, MessageBox, "No Luma TV package found on a USB stick.\n\nCopy the .ipk file (its name contains \"lumatv\") onto the stick, plug it into the box and try again.", MessageBox.TYPE_INFO)
		elif len(packages) == 1:
			self.confirm_usb(packages[0])
		else:
			choices = [("%s (version %s)" % (os.path.basename(p), package_version(p)), p) for p in packages]
			open_with_callback(self.session, lambda choice: choice and self.confirm_usb(choice[1]), ChoiceBox, title="Which Luma TV package?", list=choices)

	def confirm_usb(self, path):
		text = "Install %s %s from the USB stick?\n\nYou have %s." % (NAME, package_version(path), installed_version())
		open_with_callback(self.session, lambda yes: yes and self.install_usb(path), MessageBox, text, MessageBox.TYPE_YESNO)

	def install_usb(self, path):
		open_screen(self.session, UpdateScreen, package_version(path), usb_job(path), ("install",), "from the USB stick")


_updater = None
_live = None


def _get_updater(session):
	global _updater
	if _updater is None:
		_updater = Updater(session)
	_updater.session = session
	return _updater


def _ask_check(session):
	"""After start-up: offer a channel search while the box has no channels, and the channel check until
	it has been done once (each at most once a day)."""
	lc = config.plugins.lumatv
	if Screens.Standby.inStandby:
		return
	if not has_channels():
		today = time.strftime("%Y-%m-%d")
		if lc.check_asked_day.value != today:
			lc.check_asked_day.value = today
			_save(lc.check_asked_day)
			offer_channel_search(session)
		return
	if lc.check_state.value == "done":
		if not lc.recheck_offered.value:
			offer_recheck(session)
		return
	today = time.strftime("%Y-%m-%d")
	if lc.check_asked_day.value == today:
		return
	everything, left, counts = check_progress()
	if not everything:
		return
	if len(left) * 20 < len(everything):  # nearly everything has a result: the rest had no signal
		lc.check_state.value = "done"
		_save(lc.check_state)
		if not lc.recheck_offered.value:
			offer_recheck(session)
		return
	lc.check_asked_day.value = today
	_save(lc.check_asked_day)
	start_check(session)


_ask_first_check = _ask_check  # older name


# ---------------------------------------------------------------- channel list buttons and home menu

def _paid_label():
	return "Show paid" if config.plugins.lumatv.hide_locked.value else "Hide paid"


def _csel_key(csel, key):
	"""Colour buttons in the channel list. Returning 0 lets the normal button action run."""
	if not config.plugins.lumatv.channel_buttons.value:
		return 0
	if getattr(csel, "movemode", False) or getattr(csel, "bouquet_mark_edit", 0):
		return 0  # editing a list: keep the normal buttons
	try:
		if key == "red":
			open_countries(csel.session, csel=csel)
		elif key == "green":
			_csel_categories(csel)
		elif key == "yellow":
			toggle_paid(csel.session)
			csel["key_yellow"].setText(_paid_label())
		elif key == "blue":
			if favourite_srefs():
				show_in_list(csel.session, csel, "fav")
			else:
				_show(csel.session, NO_FAVOURITES, 10)
	except Exception as e:
		print("[LumaTV] channel list button failed:", e)
		return 0
	return None


NO_FAVOURITES = u"No favourites yet.\n\nIn the channel list, press MENU on a channel and choose Add to Favourites."


def _reset_list(csel):
	try:
		csel.servicelist.resetRoot()
	except Exception as e:
		_log("channel list refresh:", e)


def open_channel_menu(csel, ref):
	"""MENU on a channel in the channel list: Favourites, hide it, or OpenPLi's own options."""
	session = csel.session
	sref = short_sref(ref.toString())
	name = _service_name(sref) or u"This channel"

	def build():
		rows = []
		if sref in favourite_srefs():
			rows.append(("Remove from Favourites", u"", "star", "unfav"))
		else:
			rows.append(("Add to Favourites", u"", "star", "fav"))
		if is_tv_sref(sref):
			rows.append(("Hide this channel", u"", "lock", "hide"))
		rows.append(("More options (OpenPLi)", u"", "more", "openpli"))
		return rows

	def select(screen, key):
		if key in ("fav", "unfav"):
			try:
				set_favourite(sref, key == "fav")
			except Exception as e:
				_show(session, u"Couldn't change the Favourites list.\n\n%s" % e, 10, MessageBox.TYPE_ERROR)
				return
			note = u"%s is in your Favourites.\n\nBLUE in the channel list shows them." % name if key == "fav" else u"%s is no longer in your Favourites." % name
			screen.finish(lambda: (_reset_list(csel), _show(session, note, 5)))
		elif key == "hide":
			ask_hide_channel(session, sref, lambda note: screen.finish(lambda: (_reset_list(csel), note())))
		elif key == "openpli":
			screen.finish(csel.doContext)

	return open_root(session, name, build, select, u"OK  select        EXIT  back")


def _csel_menu(csel):
	"""MENU in the channel list: a short Luma TV menu for the highlighted channel. Returning 0 lets
	OpenPLi's own menu open instead (editing a list, folders and markers)."""
	if not config.plugins.lumatv.channel_buttons.value or getattr(csel, "movemode", False) or getattr(csel, "bouquet_mark_edit", 0):
		return 0
	try:
		ref = csel.getCurrentSelection()
		skip = getattr(eServiceReference, "isDirectory", 1) | getattr(eServiceReference, "isMarker", 64)
		if not ref or not ref.valid() or ref.flags & skip or not ref.toString().startswith("1:0:"):
			return 0
		if open_channel_menu(csel, ref) is None:
			return 0
	except Exception as e:
		_log("channel list menu:", e)
		return 0
	return None


# ---------------------------------------------------------------- the top of the channel list: flag and country

LUMA_LIST_RE = re.compile(r'"(?:userbouquet\.luma_([a-z0-9]+)\.tv|subbouquet\.luma_([a-z0-9]+)_([a-z0-9_]+)\.tv)"')
LIST_HINT = u"P+ / P-  change country"
_country_table = [None, None]  # (countries.json's modification time, {id: country})


def country_table():
	"""countries.json's countries by id, read again only if the file changes."""
	try:
		mtime = os.path.getmtime(RULES_FILE)
	except OSError:
		mtime = None
	if _country_table[1] is None or _country_table[0] != mtime:
		data = _read_json(RULES_FILE, {})
		_country_table[1] = dict((c["id"], c) for c in data.get("countries", []) if c.get("id"))
		_country_table[0] = mtime
	return _country_table[1]


def _list_name(csel, ref):
	try:
		name = csel.getServiceName(ref)
	except Exception:
		return u""
	try:
		name = csel.removeModeStr(name)  # "Favourites (TV)" -> "Favourites"
	except Exception:
		pass
	return _u(name or u"").strip()


def list_header(csel):
	"""(icon, title, hint) for the top of the channel list: a country's flag and name (and the
	category), or a plain name for other lists. (None, None, "") leaves OpenPLi's title."""
	path = list(getattr(csel, "servicePath", None) or [])
	cc = cat = cat_ref = None
	for ref in path:
		try:
			m = LUMA_LIST_RE.search(ref.toString())
		except Exception:
			continue
		if m and m.group(1):
			cc = m.group(1)
		elif m:
			cc, cat, cat_ref = m.group(2), m.group(3), ref
	if cc:
		country = country_table().get(cc) or {}
		title = _u(country.get("name") or cc.upper())
		if cat and cat != "all":
			title += u"  ·  " + (_list_name(csel, cat_ref) or _u(cat.capitalize()))
		hint = LIST_HINT if config.plugins.lumatv.channel_buttons.value else u""
		return "flag_" + country.get("flag", "world"), title, hint
	if not path:
		return None, None, u""
	try:
		text = path[-1].toString()
	except Exception:
		text = ""
	radio = getattr(csel, "mode", 0) == 1
	if "userbouquet.favourites." in text:
		return "star", u"Favourites", u""
	if len(path) == 1 and 'FROM BOUQUET "bouquets.' in text:
		return "all", u"Channel lists", u""
	return ("music" if radio else "tv"), _list_name(csel, path[-1]) or None, u""


def show_list_header(csel):
	"""Show the flag and the name of the list at the top of the channel list, instead of OpenPLi's
	"Channel selection (TV) - User bouquets/../All channels", which doesn't change between countries."""
	if "LumaFlag" not in csel:
		return
	try:
		pic, title, hint = list_header(csel)
		if not title:
			csel["LumaFlag"].hide()
			csel["LumaHint"].text = ""
			return
		csel.setTitle(_n(title + _u(getattr(csel, "functiontitle", "") or "")))  # e.g. " [move mode]", translated
		csel["LumaHint"].text = _n(hint)
		flag = csel["LumaFlag"]
		if flag.instance is not None:
			pixmap = icon(pic) or (icon("flag_world") if pic and pic.startswith("flag_") else None)
			if pixmap is not None:
				flag.instance.setPixmap(pixmap)
				flag.show()
			else:
				flag.hide()
	except Exception as e:
		_log("channel list header:", e)


def _add_list_header(csel):
	from Components.Pixmap import Pixmap
	csel["LumaFlag"] = Pixmap()
	csel["LumaHint"] = StaticText("")
	csel.onLayoutFinish.append(csel._luma_header)  # a bound method: enigma2 exec()s anything else here
	csel.onShown.append(csel._luma_header)


def _after_title(original):
	def title(self, *args, **kwargs):
		result = original(self, *args, **kwargs)
		show_list_header(self)
		return result
	return title


def _patch_channel_selection():
	from Screens.ChannelSelection import ChannelSelection
	if getattr(ChannelSelection, "_luma_patched", False):
		return
	original_init = ChannelSelection.__init__

	def init(self, *args, **kwargs):
		original_init(self, *args, **kwargs)
		try:
			if config.plugins.lumatv.channel_buttons.value:
				self["key_red"].setText("Countries")
				self["key_green"].setText("Categories")
				self["key_yellow"].setText(_paid_label())
				self["key_blue"].setText("Favourites")
			self["LumaColourActions"] = ActionMap(["ColorActions"], {
				"red": lambda: _csel_key(self, "red"),
				"green": lambda: _csel_key(self, "green"),
				"yellow": lambda: _csel_key(self, "yellow"),
				"blue": lambda: _csel_key(self, "blue"),
			}, -3)
			self["LumaCountryActions"] = ActionMap(["ChannelSelectBaseActions"], {
				"nextBouquet": lambda: _csel_step(self, 1),
				"prevBouquet": lambda: _csel_step(self, -1),
			}, -3)
			self["LumaMenuActions"] = ActionMap(["ChannelSelectEditActions"], {
				"contextMenu": lambda: _csel_menu(self),
			}, -3)
		except Exception as e:
			print("[LumaTV] channel list buttons not added:", e)
		try:
			_add_list_header(self)
		except Exception as e:
			print("[LumaTV] channel list header not added:", e)

	ChannelSelection.__init__ = init
	ChannelSelection._luma_header = show_list_header
	# OpenPLi 9 puts the title together in compileTitle (also used for the edit modes), OpenPLi 8 in buildTitleString
	for name in ("compileTitle", "buildTitleString"):
		if hasattr(ChannelSelection, name):
			setattr(ChannelSelection, name, _after_title(getattr(ChannelSelection, name)))
			break
	ChannelSelection._luma_patched = True


def _patch_main_menu():
	from Screens.InfoBarGenerics import InfoBarMenu
	if getattr(InfoBarMenu, "_luma_patched", False):
		return
	original = InfoBarMenu.mainMenu

	def mainMenu(self):
		if config.plugins.lumatv.home_menu.value:
			try:
				if open_home(self.session, lambda: original(self)) is not None:
					return
			except Exception as e:
				_log("home menu failed:", e)
			_log("using OpenPLi's menu instead")
		original(self)

	InfoBarMenu.mainMenu = mainMenu
	InfoBarMenu._luma_patched = True


def _patch_guide_button():
	"""The GUIDE (EPG) button opens the Luma TV guide."""
	from Screens.InfoBarGenerics import InfoBarEPG
	if getattr(InfoBarEPG, "_luma_patched", False):
		return

	def wrap(original):
		def guide(self):
			if config.plugins.lumatv.guide_button.value:
				try:
					if open_guide(self.session) is not None:
						return
				except Exception as e:
					_log("guide failed:", e)
				_log("using OpenPLi's guide instead")
			original(self)
		return guide

	for name in ("showSingleEPG", "showMultiEPG"):
		if hasattr(InfoBarEPG, name):
			setattr(InfoBarEPG, name, wrap(getattr(InfoBarEPG, name)))
	InfoBarEPG._luma_patched = True


for _patch in (_patch_channel_selection, _patch_main_menu, _patch_guide_button, _patch_network_setup, _patch_static_ip):
	try:
		_patch()
	except Exception as e:
		print("[LumaTV] couldn't add", _patch.__name__, e)


# ---------------------------------------------------------------- hooks

def _boot_check():
	if _updater is None:
		return
	try:
		first_run = config.misc.firstrun.value
	except AttributeError:
		first_run = False
	if first_run:
		later(300, _boot_check)  # the first-start wizard is running
		return
	if Screens.Standby.inStandby:  # started in standby: check when it's switched on
		_standby_started()
		return
	if config.plugins.lumatv.check_on_start.value:
		_updater.check(silent=True, reason="boot")
	else:
		_ask_check(_updater.session)


def _standby_started(configElement=None):
	"""The box went into standby: look for updates when it's switched on again."""
	try:
		from Screens.Standby import inStandby
		if inStandby is not None and _switched_on not in inStandby.onClose:
			inStandby.onClose.append(_switched_on)
	except Exception as e:
		_log("standby hook:", e)


def _switched_on():
	later(20, _wake_check)


def _wake_check():
	if _updater is None or Screens.Standby.inStandby or not config.plugins.lumatv.check_on_start.value:
		return
	_updater.failures = 0
	_updater.check(silent=True, reason="wake")


def _timer_check():
	"""While the box stays on, look for updates every few hours."""
	later(RECHECK_HOURS * 3600, _timer_check)
	if _updater is None or Screens.Standby.inStandby or not config.plugins.lumatv.check_on_start.value:
		return
	if time.time() - _updater.last_ok > RECHECK_HOURS * 3600 - 300:
		_updater.check(silent=True, reason="timer")


def _boot_logos():
	"""Fetch Luma TV's logo pack once, then look for new logos once a week."""
	lc = config.plugins.lumatv
	if _updater is None or not lc.logos_auto.value:
		return
	try:
		last = time.mktime(time.strptime(lc.logos_last.value, "%Y-%m-%d")) if lc.logos_last.value else 0
	except ValueError:
		last = 0
	if not lc.logo_pack.value or time.time() - last > 7 * 86400:
		get_logos(_updater.session, "popup")


def _boot_dns():
	try:
		ensure_dns()
	except Exception as e:
		_log("DNS check:", e)


def _boot_channels():
	for name, task in (("lock icons", show_lock_icons), ("country lists", ensure_bouquets), ("start-up picture", lambda: apply_bootlogo(config.plugins.lumatv.bootlogo.value))):
		try:
			task()
		except Exception as e:
			print("[LumaTV] %s failed:" % name, e)
	try:
		print("[LumaTV] hidden channels:", apply_hiding(config.plugins.lumatv.hide_locked.value))
	except Exception as e:
		print("[LumaTV] couldn't hide channels:", e)


def _boot_fit():
	"""Only needed on boxes without OpenPLi's overscan plugin, which restores the size itself."""
	try:
		import Plugins.SystemPlugins.OSDPositionSetup.plugin  # noqa: F401
		return
	except Exception:
		pass
	x, y = read_fit()
	if (x or y) and can_fit():
		set_fit(x, y)


def sessionstart(reason, session=None, **kwargs):
	if reason == 0 and session is not None:
		_boot_finish(session)  # 90%, 100% and a pause before the first channel
		try:
			_fix_start_channel()  # before OpenPLi plays the start-up channel
		except Exception as e:
			_log("start-up channel check:", e)
		_get_updater(session)
		_boot_fit()
		try:
			config.misc.standbyCounter.addNotifier(_standby_started, initial_call=False)
		except AttributeError:
			pass
		global _live
		_live = LiveCheck(session)
		later(5, _boot_dns)
		later(8, _boot_channels)
		later(6, _boot_start_channel, session)  # not stuck on a channel that doesn't play here
		later(20, show_background, session)  # no channel playing (none yet): not the start-up screen
		later(BOOT_DELAY, _boot_check)
		later(60, auto_match_tv, session)
		later(BOOT_DELAY + 20, _offer_skin, session)
		later(BOOT_DELAY + 45, _offer_easy_settings, session)
		later(120, _boot_logos)
		later(RECHECK_HOURS * 3600, _timer_check)
		if _boot_used[0]:
			later(20, _picture_check, session)  # the first channel should have a picture


def open_menu(session, **kwargs):
	open_settings(session)


def menu_hook(menuid, **kwargs):
	if menuid == "setup":
		return [(NAME, open_menu, "lumatv", 60)]
	return []


def Plugins(**kwargs):
	description = "Luma TV: channels, updates and settings"
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart),
		PluginDescriptor(name=NAME, description=description, where=PluginDescriptor.WHERE_MENU, fnc=menu_hook),
		PluginDescriptor(name=NAME, description=description, where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png", fnc=open_menu),
	]


_boot_import()  # while enigma2 starts: no progress pictures while it sets up the picture, no spinning wheel
