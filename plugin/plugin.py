# -*- coding: utf-8 -*-
#
# Luma TV for OpenPLi (Enigma2), Python 2 and 3.
#
# - Home menu on the MENU button.
# - Channel check: tunes every channel once and records whether it plays free,
#   is locked (paid) or doesn't work ("service not found"), and which language
#   its sound is in. Lists then only show channels that play.
# - Countries with flags and categories, built from the checked free channels
#   with the rules in countries.json, written as normal channel lists.
# - All free channels with flags, channel list colour buttons, hide paid channels.
# - Channel logos: downloaded from the picons project (github.com/picons/picons) for the
#   channels on this dish, or copied from another box on the network.
# - Luma TV start-up picture instead of OpenPLi's (the original is kept and put back if
#   it's switched off).
# - Fit to screen for TVs that zoom in and cut off the edges.
# - Updates from GitHub (asked at start-up, never forced) or a USB stick.
#
# GitHub updates are described by version.json in the repo. Every file is
# downloaded and checked against its sha256 before anything is written, and
# files can only be written inside the Luma TV skin and plugin folders.
#
from __future__ import print_function

import base64
import hashlib
import json
import os
import re
import socket
import sys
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
E2 = "/etc/enigma2"

LAMEDB = os.path.join(E2, "lamedb")
HIDDEN_LIST = os.path.join(E2, "lumatv_hidden")
CHECK_FILE = os.path.join(E2, "lumatv_check.json")
FREE_LIST = os.path.join(PLUGIN_DIR, "free_channels.txt")  # checked by hand, used until the box has done its own check
DONT_SHOW = 2
TV_TYPES = (1, 17, 22, 25, 31, 134, 195, 211)
DECIDED = ("free", "locked", "dead")
ADULT = re.compile(r"xxx|\bsex|erot|\badult|porn|hustler|dorcel|playboy|vivid|\bprivate\b|redlight|babes|brazzers|penthouse|18\+|\bxxl\b", re.I)
PICON_DIRS = ("/usr/share/enigma2/picon", "/picon", "/media/hdd/picon", "/media/usb/picon", "/media/USB/picon", "/media/mmc/picon", "/data/picon")
FB_LEFT = "/proc/stb/fb/dst_left"
LOGO_INDEX = os.path.join(PLUGIN_DIR, "logos_13e.txt")
LOGO_URL = "https://raw.githubusercontent.com/picons/picons/master/build-source/logos/"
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
	"""Text the way this Python's enigma2 wants it (utf-8 bytes on Python 2)."""
	if PY2:
		return text if isinstance(text, bytes) else text.encode("utf-8")
	return _u(text)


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
	"""Re-read the channel list that is showing, without jumping to another list."""
	try:
		from Components.ServiceList import redrawServiceList
		redrawServiceList()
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
		print("[LumaTV]", text, e)


def _log(*parts):
	"""Print to the enigma2 log and keep a copy in /tmp/lumatv.log (cleared when the box restarts)."""
	line = " ".join(_u(p) if isinstance(p, bytes) else (p if isinstance(p, type(u"")) else str(p)) for p in parts)
	print("[LumaTV]", _n(line))
	try:
		with open(LOG_FILE, "ab") as f:
			f.write(_b(time.strftime("%H:%M:%S ") + line + "\n"))
	except (IOError, OSError):
		pass


def _show(session, text, timeout=8, kind=None):
	"""A message on top of whatever is showing (falls back to a popup if a screen is mid-close)."""
	kind = MessageBox.TYPE_INFO if kind is None else kind
	try:
		session.open(MessageBox, _n(text), kind, timeout=timeout)
	except Exception as e:
		print("[LumaTV] message as popup:", e)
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


def fetch(path):
	token = _token()
	if token:  # private repo: GitHub API with a read-only token
		url = "https://api.github.com/repos/%s/contents/%s?ref=%s" % (REPO, quote(path), BRANCH)
		headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github.raw"}
	else:  # public repo
		url = "https://raw.githubusercontent.com/%s/%s/%s?t=%d" % (REPO, BRANCH, quote(path), int(time.time()))
		headers = {}
	headers["User-Agent"] = "LumaTV-Updater"
	return urlopen(Request(url, headers=headers), timeout=25).read()


def get_manifest():
	data = fetch(MANIFEST)
	if not isinstance(data, str):
		data = data.decode("utf-8")
	manifest = json.loads(data)
	if not manifest.get("version"):
		raise ValueError("version.json has no version")
	return manifest


def _dest_path(entry):
	base = BASES.get(entry.get("base", "skin"))
	if not base:
		raise ValueError("unknown folder %r" % entry.get("base"))
	dest = os.path.normpath(os.path.join(base, entry["dest"]))
	if not dest.startswith(base + os.sep):
		raise ValueError("refusing to write outside %s: %s" % (base, entry["dest"]))
	return dest


def apply_update(manifest):
	"""Runs in a worker thread. Downloads and verifies every file before writing any."""
	staged = []
	for entry in manifest.get("files", []):
		if not entry.get("sha256"):
			raise ValueError("%s has no checksum" % entry.get("src"))
		data = fetch(entry["src"])
		if entry.get("encoding") == "base64":
			data = base64.b64decode(data)
		if hashlib.sha256(data).hexdigest() != entry["sha256"].lower():
			raise ValueError("checksum mismatch for %s" % entry["src"])
		staged.append((_dest_path(entry), data))
	for dest, data in staged:
		_makedirs(os.path.dirname(dest))
		_write_bytes(dest, data)
		os.chmod(dest, 0o644)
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


def free_channels():
	"""[(sref, name, provider, languages)] for every TV channel that plays without a subscription."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	result = []
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype in TV_TYPES and name and channel_status(sref, has_ca, checks, free) == "free":
			result.append((sref, name, provider, checks.get(sref, {}).get("l") or []))
	return result


def channels_to_hide(hide_paid):
	"""Channels that don't work are always hidden; paid ones only when hide_paid is on."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	hide = ("locked", "dead") if hide_paid else ("dead",)
	return [(sref, flags) for sref, name, provider, has_ca, flags, stype in read_services()
		if stype in TV_TYPES and channel_status(sref, has_ca, checks, free) in hide]


def apply_hiding(hide_paid):
	"""Hide (or show again) paid and broken channels. Returns how many are hidden."""
	db = eDVBDB.getInstance()
	ours = set(_read_lines(HIDDEN_LIST))
	target = set()
	for sref, flags in channels_to_hide(hide_paid):
		if sref in ours or not flags & DONT_SHOW:  # leave channels hidden by something else alone
			target.add(sref)
	for sref in ours - target:
		db.removeFlag(eServiceReference(sref), DONT_SHOW)
	for sref in target - ours:
		db.addFlag(eServiceReference(sref), DONT_SHOW)
	_write_lines(HIDDEN_LIST, sorted(target))
	if ours != target:
		db.saveServicelist()
		_refresh_lists()
	return len(target)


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
		self.min_group = data.get("min_group", 3)
		self.always = set(data.get("always_show", []))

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
		"""(country id, language code or None)"""
		for rule in self.strong:
			if self._hit(rule, name, provider):
				return rule[0], None
		for rule in self.brands:
			if self._hit(rule, name, provider):
				return rule[0], None
		for code in langs or []:
			if code in self.lang_country:
				return self.lang_country[code], code
		for rule in self.providers:
			if self._hit(rule, name, provider):
				return rule[0], None
		lang = (langs or [None])[0]
		return "other", lang

	def category(self, cc, name, provider):
		for rule in self.category_rules:
			if rule[3] in (None, cc) and self._hit(rule, name, provider):
				return rule[0]
		return "general"

	def classify(self, sref, name, provider, langs):
		"""[(country, category, language)] - a channel can be in more than one place."""
		override = self.overrides.get(sref)
		if override:
			if override and not isinstance(override[0], list):
				override = [override]
			return [(cc, cat, None) for cc, cat in override]
		cc, lang = self.country(name, provider, langs)
		return [(cc, self.category(cc, name, provider), lang)]

	def language_name(self, code):
		return self.language_names.get(code or "", (code or "?").upper())


def build_catalog(rules=None, channels=None):
	"""{"countries": [{id, name, flag, categories: [{id, name, icon, channels: [[name, sref]]}]}]}

	Every country's first category is "All channels". Language groups with only a few channels
	go into "Other countries", which is split by language instead of by category.
	"""
	rules = rules or Rules()
	channels = free_channels() if channels is None else channels
	grouped = {}  # country -> {category -> {sref: name}}
	langs_of = {}  # sref -> language code, for Other countries
	for sref, name, provider, langs in channels:
		for cc, cat, lang in rules.classify(sref, name, provider, langs):
			if cc not in rules.by_id:
				cc = "other"
			if cc == "other":
				code = lang or next(iter(langs or []), None)
				cat = "lang_" + (code or "unknown")
				langs_of[sref] = code
			grouped.setdefault(cc, {}).setdefault(cat, {})[sref] = name
	for cc in list(grouped):
		if cc == "other" or cc in rules.always:
			continue
		count = len(set(s for cat in grouped[cc].values() for s in cat))
		if count < rules.min_group:
			code = (rules.by_id[cc].get("langs") or [cc])[0]
			for cat, items in grouped.pop(cc).items():
				grouped.setdefault("other", {}).setdefault("lang_" + code, {}).update(items)

	countries = []
	for country in rules.countries:
		cc = country["id"]
		cats = grouped.get(cc)
		if not cats:
			continue
		first = rules.first.get(cc, [])

		def order(item, first=first):
			low = item[0].lower()
			return (first.index(low) if low in first else len(first), low, item[1])

		everything = {}
		for items in cats.values():
			everything.update(items)
		categories = [{"id": "all", "name": "All channels", "icon": "all",
			"channels": sorted(([n, s] for s, n in everything.items()), key=order)}]
		if cc == "other":
			names = sorted((k for k in cats), key=lambda k: (k == "lang_unknown", rules.language_name(k[5:]).lower()))
			for key in names:
				label = "Other languages" if key == "lang_unknown" else rules.language_name(key[5:])
				categories.append({"id": key, "name": label, "icon": "globe",
					"channels": sorted(([n, s] for s, n in cats[key].items()), key=order)})
		else:
			for cat in rules.categories:
				items = cats.get(cat["id"])
				if items:
					categories.append({"id": cat["id"], "name": cat["name"], "icon": cat.get("icon", "tv"),
						"channels": sorted(([n, s] for s, n in items.items()), key=order)})
		countries.append({"id": cc, "name": country["name"], "flag": country.get("flag", "world"), "categories": categories})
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
	"""Write a channel list per country (with a sub-list per category) and put them first in bouquets.tv."""
	written = set()
	tops = []
	for country in catalog.get("countries", []):
		cc = country["id"]
		top = [b"#NAME " + _b(country["name"])]
		for cat in country_categories(country):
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
	keep = [line.rstrip(b"\r") for line in old if line.strip() and b".luma_" not in line]
	header = keep.pop(0) if keep and keep[0].startswith(b"#NAME") else b"#NAME User - bouquets (TV)"
	_write_lines(path, [header] + tops + keep)
	for name in os.listdir(E2):
		if (name.startswith("userbouquet.luma_") or name.startswith("subbouquet.luma_")) and name not in written:
			try:
				os.remove(os.path.join(E2, name))
			except OSError:
				pass
	eDVBDB.getInstance().reloadBouquets()
	_refresh_lists()


def ensure_bouquets(force=False):
	catalog = build_catalog()
	digest = hashlib.sha256(json.dumps(catalog, sort_keys=True).encode("utf-8")).hexdigest()[:16]
	missing = any(not os.path.exists(os.path.join(E2, country_file(c["id"]))) for c in catalog.get("countries", []))
	if force or missing or digest != config.plugins.lumatv.catalog_hash.value:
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


def _logo_index():
	index = {}
	for line in _read_lines(LOGO_INDEX):
		if "=" in line and not line.startswith("#"):
			key, name = line.split("=", 1)
			index[key.strip().upper()] = name.strip()
	return index


def logo_jobs(srefs, index=None):
	"""[(file name on the box, logo file in the picons project)] for the channels that have a logo."""
	index = _logo_index() if index is None else index
	jobs = []
	seen = set()
	for sref in srefs:
		f = sref.split(":")
		if len(f) < 10:
			continue
		name = index.get("_".join(f[3:7]).upper())
		if not name and not f[6].upper().endswith("0000"):
			name = index.get("_".join(f[3:6] + [f[6][:-4] + "0000"]).upper())
		if name and re.match(r"^[\w.+-]+\.(svg|png)$", name):
			filename = "_".join(f[:10]).upper() + "." + name.rsplit(".", 1)[1]
			if filename not in seen:
				seen.add(filename)
				jobs.append((filename, name))
	return jobs


def _has_logo(folders, filename):
	stem = filename.rsplit(".", 1)[0]
	return any(os.path.exists(os.path.join(folder, stem + ext)) for folder in folders for ext in (".png", ".svg"))


def visible_channels():
	"""Channels that show in the lists: free and unchecked ones, and paid ones when they aren't hidden."""
	checks = load_checks()
	free = set(_read_lines(FREE_LIST))
	show = ("free", "unknown") if config.plugins.lumatv.hide_locked.value else ("free", "unknown", "locked")
	return [sref for sref, name, provider, has_ca, flags, stype in read_services()
		if stype in TV_TYPES and channel_status(sref, has_ca, checks, free) in show]


def _fetch_logo(name):
	for attempt in range(3):
		try:
			return urlopen(Request(LOGO_URL + quote(name), headers={"User-Agent": "LumaTV"}), timeout=20).read()
		except HTTPError as e:
			if e.code != 429:  # 429: GitHub asks us to slow down
				return None
			time.sleep(20 * (attempt + 1))
		except Exception:
			time.sleep(2)
	return None


def download_logos(srefs):
	"""Runs in a worker thread: fetches missing logos. Returns (added, already there, with a logo, folder)."""
	jobs = logo_jobs(srefs)
	if not jobs:
		return 0, 0, 0, None
	folders = [d for d in PICON_DIRS if os.path.isdir(d)]
	todo = [job for job in jobs if not _has_logo(folders, job[0])]
	have = len(jobs) - len(todo)
	if not todo:
		return 0, have, len(jobs), folders[0] if folders else None
	target = picon_target(len(todo) * 60 * 1024)
	_makedirs(target)
	added = [0]
	lock = threading.Lock()

	def worker():
		while True:
			with lock:
				if not todo:
					return
				filename, name = todo.pop()
			data = _fetch_logo(name)
			if not data or len(data) > 300 * 1024:  # very large pictures make the channel list slow
				continue
			if not (data[:4] == b"\x89PNG" or b"<svg" in data[:4096]):
				continue
			try:
				_write_bytes(os.path.join(target, filename), data)
			except (IOError, OSError) as e:
				_log("logo not saved:", filename, e)
				continue
			with lock:
				added[0] += 1

	workers = [threading.Thread(target=worker) for _ in range(3)]
	for w in workers:
		w.start()
	for w in workers:
		w.join()
	return added[0], have, len(jobs), target


_logo_busy = [False]


def get_logos(session, notify="popup"):
	"""Download logos for the channels in the lists, in the background.

	notify: "popup" (a short note when it's done), "box" (a message, when asked from the menu) or None.
	"""
	if _logo_busy[0]:
		if notify == "box":
			_show(session, "Channel logos are already downloading.", 5)
		return
	_logo_busy[0] = True
	config.plugins.lumatv.logos_last.value = time.strftime("%Y-%m-%d")
	_save(config.plugins.lumatv.logos_last)
	if notify == "box":
		_show(session, "Downloading channel logos. This takes a few minutes - you can carry on watching.", 8)
	job = threads.deferToThread(download_logos, visible_channels())

	def done(result):
		_logo_busy[0] = False
		added, have, total, folder = result
		_log("logos: %d added, %d already there, %d channels have one" % (added, have, total))
		if folder and (added or have):
			_use_picon_folder(folder)
		if notify == "box":
			if not total:
				text = "No logos were found for your channels."
			elif added:
				text = "Added %d channel logos. %d of your channels now have one." % (added, added + have)
			elif have >= total:
				text = "Your channels already have their logos (%d)." % have
			else:
				text = "Couldn't download the logos.\n\nCheck the box is connected to the internet, then try again."
			_show(session, text, 10)
		elif notify and added:
			_popup("Added %d channel logos." % added, 8, "LumaLogos")

	def failed(failure):
		_logo_busy[0] = False
		_log("logos failed:", failure.getErrorMessage())
		if notify == "box":
			_show(session, "Couldn't download the logos.\n\n%s" % failure.getErrorMessage(), 15, MessageBox.TYPE_ERROR)

	job.addCallbacks(done, failed)


def auto_logos(session):
	get_logos(session, "popup")


def logos_summary():
	folders = [d for d in PICON_DIRS if os.path.isdir(d)]
	if _logo_busy[0]:
		return "downloading"
	if not folders:
		return "none yet"
	jobs = logo_jobs(visible_channels())
	return "%d channels" % sum(1 for filename, name in jobs if _has_logo(folders, filename))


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
		session.openWithCallback(lambda saved=False: saved and _show(session, "Saved. The box will keep this size.", 5), FitScreen)
	else:
		session.open(MessageBox, "This box can't shrink its picture.\n\n"
			"Your TV is zooming in. On the TV's remote, open Picture settings and set Picture size (or Aspect ratio) to Just Scan, Screen Fit, Full Pixel, 1:1 or Original.\n\n"
			"Luma TV's own screens already stay clear of the edges.", MessageBox.TYPE_INFO)


def _same_file(a, b):
	try:
		with open(a, "rb") as fa:
			with open(b, "rb") as fb:
				return fa.read() == fb.read()
	except (IOError, OSError):
		return False


def apply_bootlogo(on):
	"""Luma TV's start-up picture, or OpenPLi's back. Returns True if Luma TV's is in place."""
	if not os.path.exists(BOOTLOGO) or not os.path.exists(OUR_BOOTLOGO):
		return False
	try:
		if on:
			if _same_file(BOOTLOGO, OUR_BOOTLOGO):
				return True
			if not os.path.exists(BOOTLOGO_BACKUP):
				with open(BOOTLOGO, "rb") as f:
					_write_bytes(BOOTLOGO_BACKUP, f.read())
			with open(OUR_BOOTLOGO, "rb") as f:
				_write_bytes(BOOTLOGO, f.read())
			_log("start-up picture: Luma TV")
			return True
		if os.path.exists(BOOTLOGO_BACKUP):
			with open(BOOTLOGO_BACKUP, "rb") as f:
				_write_bytes(BOOTLOGO, f.read())
			os.remove(BOOTLOGO_BACKUP)
			_log("start-up picture: OpenPLi")
	except (IOError, OSError) as e:
		_log("start-up picture:", e)
	return False


# ---------------------------------------------------------------- screens

_icons = {}


def icon(name):
	if not name:
		return None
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

	def __init__(self, session, title, build, select, hint=HINT, menu=None):
		Screen.__init__(self, session)
		self.skinName = ["LumaList"]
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
				self.session.open(MessageBox, "Something went wrong.\n\n%s" % e, MessageBox.TYPE_ERROR, timeout=10)

	def menu(self):
		self.finish(self.menu_action)

	def open_child(self, title, build, select, hint=HINT):
		self.session.openWithCallback(self.child_closed, LumaList, title, build, select, hint)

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
	session.openWithCallback(_after_close, LumaList, title, build, select, hint, menu)


def _play(nav, ref):
	"""Play a channel without asking for a PIN and without moving the channel list around."""
	for kwargs in ({"checkParentalControl": False, "adjust": False}, {"checkParentalControl": False}, {}):
		try:
			return nav.playService(ref, **kwargs)
		except TypeError:
			continue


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
		self.counts = {"free": 0, "locked": 0, "dead": 0, "other": 0}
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
		self["dead"].text = "%d not working" % self.counts["dead"]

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
		_play(self.session.nav, eServiceReference(sref))
		self.zapped = time.time()
		self.deadline = self.zapped + (self.SAME_TP_WAIT if tp == self.last_tp else self.NEW_TP_WAIT)
		self.last_tp = tp
		later(0.15, self.poll)

	def probe(self):
		"""(status, languages), or (None, None) while still waiting."""
		from enigma import eDVBServicePMTHandler as H
		service = self.session.nav.getCurrentService()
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
		if self.pmt_cached and time.time() < self.zapped + 2.0:
			return None, None  # lamedb remembers this channel's PMT PID too: give the real table time to arrive
		langs = []
		tracks = service.audioTracks()
		for i in range(tracks.getNumberOfTracks() if tracks else 0):
			code = norm_lang(tracks.getTrackInfo(i).getLanguage())
			if code and code not in langs:
				langs.append(code)
		crypted = info.getInfo(iServiceInformation.sIsCrypted) == 1
		return ("locked" if crypted else "free"), langs[:3]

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
		self.session.openWithCallback(self.stop_answered, MessageBox,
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
			if config.plugins.lumatv.logos_auto.value:
				text += "\n\nChannel logos are being added now. You can carry on watching."
			return text
		return "Stopped after %d of %d channels.\n\n%d play for free so far. The next check carries on from here." % (done, self.total, free)

	def restore(self):
		if self.hide_errors is not None:
			config.usage.hide_zap_errors.value = self.hide_errors
		if self.muted and self.volume:
			self.volume.volumeUnMute()
		if self.previous:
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
	counts = {"free": 0, "locked": 0, "dead": 0}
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
	session.openWithCallback(lambda text=None: text and _show(session, text, 30), ChannelCheck, services, total, counts)


def start_check(session):
	try:
		if session.nav.getRecordings():
			_show(session, "The box is recording. Run the channel check after the recording has finished.", 10)
			return
	except Exception:
		pass
	everything, left, counts = check_progress()
	if not everything:
		_show(session, "There are no channels yet. Run a channel search first.", 10)
		return
	done = len(everything) - len(left)
	if not done:
		session.openWithCallback(lambda yes: yes and run_check(session, everything, len(everything), None), MessageBox,
			"Check which of your %d channels work?\n\nIt takes about %s. The screen goes dark and the sound is off while the box tries each channel. You can stop at any time with EXIT and carry on later.\n\nAfterwards only channels that play are in your lists." % (len(everything), _minutes(len(everything))),
			MessageBox.TYPE_YESNO)
	elif left and config.plugins.lumatv.check_state.value != "done":
		session.openWithCallback(lambda yes: yes and run_check(session, left, len(everything), counts), MessageBox,
			"Carry on checking your channels?\n\n%d of %d are done, %d to go (about %s)." % (done, len(everything), len(left), _minutes(len(left))),
			MessageBox.TYPE_YESNO)
	else:
		choices = [("Check every channel again (about %s)" % _minutes(len(everything)), "all")]
		if left:
			choices.insert(0, ("Check the %d channels without a result (about %s)" % (len(left), _minutes(len(left))), "left"))

		def chosen(choice):
			if choice and choice[1] == "left":
				run_check(session, left, len(everything), counts)
			elif choice:
				run_check(session, everything, len(everything), None)

		session.openWithCallback(chosen, ChoiceBox, title="Your channels were checked on %s." % _check_day(), list=choices)


def _check_day():
	stamps = [r.get("t", 0) for r in load_checks().values() if r.get("s") in DECIDED]
	return time.strftime("%d %b", time.localtime(max(stamps))) if stamps else "?"


def _infobar():
	from Screens.InfoBar import InfoBar
	return InfoBar.instance


def show_in_list(session, csel, target, show=True):
	"""Point the channel list at a country/category (or All / Favourites) and show it."""
	opened_here = csel is None
	if csel is None:
		csel = _infobar().servicelist
	try:
		if target == "all":
			csel.showAllServices()
		elif target == "fav":
			csel.clearPath()
			if hasattr(csel, "recallBouquetMode"):
				csel.recallBouquetMode()
			csel.enterPath(csel.bouquet_root)
		else:
			cc, cat = target
			csel.clearPath()
			if hasattr(csel, "recallBouquetMode"):
				csel.recallBouquetMode()
			csel.enterPath(csel.bouquet_root)
			csel.enterPath(eServiceReference(BOUQUET_REF % country_file(cc)))
			csel.enterPath(eServiceReference(BOUQUET_REF % category_file(cc, cat)))
	except Exception as e:
		print("[LumaTV] couldn't open that list:", e)
	if opened_here and show:
		session.execDialog(csel)
	return csel


def zap_to(session, sref, cc, csel=None):
	"""Play a channel, with the channel list set to its country so P+/P- stay in that country."""
	ref = eServiceReference(sref)
	try:
		csel = show_in_list(session, csel, (cc, "all"), show=False)
		csel.setCurrentSelection(ref)
		if getattr(csel, "execing", False):
			csel.channelSelected()  # plays it and closes the channel list
		else:
			csel.zap()
	except Exception as e:
		print("[LumaTV] zap via channel list failed:", e)
		session.nav.playService(ref)


def open_countries(session, csel=None, parent=None):
	catalog = build_catalog()

	def build():
		rows = []
		for country in catalog.get("countries", []):
			rows.append((country["name"], "%d channels" % country_size(country), "flag_" + country.get("flag", "world"), ("country", country)))
		rows.append(("All free channels", "with flags", "all", ("allflags", None)))
		rows.append(("Favourites", "", "star", ("fav", None)))
		rows.append(("Full satellite list", "paid hidden" if config.plugins.lumatv.hide_locked.value else "with paid", "globe", ("all", None)))
		return rows

	def select(screen, key):
		kind, country = key
		if kind == "all":
			screen.finish(lambda: show_in_list(session, csel, "all"))
		elif kind == "fav":
			screen.finish(lambda: show_in_list(session, csel, "fav"))
		elif kind == "allflags":
			open_all_flags(session, csel, screen, catalog)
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

	parent.open_child(country["name"], build, select)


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


def open_home(session, all_settings):
	def build():
		return [
			("Channels", "", "tv", "channels"),
			("TV guide", "", "guide", "guide"),
			("Recordings", "", "rec", "recordings"),
			("Timers", "", "timer", "timers"),
			("Luma TV settings", "", "luma", "luma"),
			("Fit to screen", "", "buttons", "fit"),
			("All settings", "", "gear", "settings"),
			("Standby / restart", "", "power", "power"),
		]

	def select(screen, key):
		infobar = _infobar()
		if key == "channels":
			open_countries(session, parent=screen)
		elif key == "guide":
			def guide():
				for name in ("openMultiServiceEPG", "showDefaultEPG", "openEventView"):
					if hasattr(infobar, name):
						getattr(infobar, name)()
						return
			screen.finish(guide)
		elif key == "recordings":
			screen.finish(lambda: infobar.showMovies())
		elif key == "timers":
			from Screens.TimerEdit import TimerEditList
			session.open(TimerEditList)
		elif key == "luma":
			open_settings(session, parent=screen)
		elif key == "fit":
			fit_to_screen(session)
		elif key == "settings":
			screen.finish(all_settings)
		elif key == "power":
			open_power(session, screen)

	open_root(session, "Home", build, select, "OK  select        EXIT  back        MENU  all settings", all_settings)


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
			screen.finish(lambda: session.open(Standby))
		elif key == "gui":
			session.open(TryQuitMainloop, 3)
		elif key == "reboot":
			session.open(TryQuitMainloop, 2)

	parent.open_child("Standby / restart", build, select)


def _on_off(value):
	return "On" if value else "Off"


def open_settings(session, parent=None):
	updater = _get_updater(session)

	def build():
		return [
			("Channels", "", "tv", "channels"),
			("Screen and look", "", "buttons", "look"),
			("Updates", "version %s" % installed_version(), "update", "updates"),
			("About", "", "info", "about"),
		]

	def select(screen, key):
		if key == "channels":
			open_channel_settings(session, screen)
		elif key == "look":
			open_look_settings(session, screen)
		elif key == "updates":
			open_update_settings(session, screen, updater)
		elif key == "about":
			session.open(MessageBox, "%s %s\n\nA modern TV-style interface for OpenPLi.\nUpdates come from github.com/%s" % (NAME, installed_version(), REPO), MessageBox.TYPE_INFO)

	if parent:
		parent.open_child("Luma TV settings", build, select)
	else:
		open_root(session, "Luma TV settings", build, select)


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
			("Check which channels work", _checked_summary(), "refresh", "check"),
			("Hide paid channels", _on_off(lc.hide_locked.value), "lock", "hide"),
			("Countries and categories", "", "globe", "countries"),
			("Download channel logos", logos_summary(), "tv", "logos"),
			("Copy logos from another box", "", "tv", "picons"),
			("Show logos in channel list", _on_off(getattr(getattr(config.usage, "service_icon_enable", None), "value", False)), "star", "showlogos"),
			("Get new logos automatically", _on_off(lc.logos_auto.value), "bell", "autologos"),
			("Rebuild country lists", "", "refresh", "rebuild"),
		]

	def select(screen, key):
		if key == "check":
			start_check(session)
		elif key == "hide":
			try:
				toggle_paid(session)
			except Exception as e:
				session.open(MessageBox, "Couldn't change the channel lists.\n\n%s" % e, MessageBox.TYPE_ERROR)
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


def open_look_settings(session, parent):
	lc = config.plugins.lumatv

	def build():
		return [
			("Fit to screen", "", "buttons", "fit"),
			("Luma TV start-up picture", _on_off(lc.bootlogo.value) if os.path.exists(BOOTLOGO) else "not on this box", "luma", "bootlogo"),
			("Home menu on MENU button", _on_off(lc.home_menu.value), "home", "home"),
			("Colour buttons in channel list", _on_off(lc.channel_buttons.value), "buttons", "buttons"),
		]

	def select(screen, key):
		if key == "fit":
			fit_to_screen(session)
		elif key == "bootlogo":
			if not os.path.exists(BOOTLOGO):
				_show(session, "This box doesn't use a start-up picture file, so it can't be changed.", 8)
				return
			lc.bootlogo.value = not lc.bootlogo.value
			_save(lc.bootlogo)
			apply_bootlogo(lc.bootlogo.value)
			screen.refresh()
			_show(session, "You'll see the %s picture the next time the box starts." % ("Luma TV" if lc.bootlogo.value else "OpenPLi"), 5)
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
			("Ask about updates at start-up", _on_off(lc.check_on_start.value), "bell", "ask"),
		]

	def select(screen, key):
		if key == "github":
			updater.check(silent=False)
		elif key == "usb":
			updater.usb()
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
		if not boxes:
			_show(session, "No other box found on the network.\n\nCheck the other box is switched on and connected, then try again.", 15)
			return
		choices = [("%s  (%s)" % (model, host), host) for host, model in boxes]
		session.openWithCallback(lambda choice: choice and copy_from(choice[1]), ChoiceBox, title="Copy channel logos from which box?", list=choices)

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
				self.session.open(MessageBox, "%s is up to date (version %s)." % (NAME, local), MessageBox.TYPE_INFO, timeout=8)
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
		self.offer(manifest)

	def offer(self, manifest):
		if self.asking:
			return
		self.asking = True
		local = installed_version()
		notes = manifest.get("notes", "")
		text = "%s %s is available. You have %s.%s\n\nUpdate now?" % (NAME, manifest["version"], local, ("\n\n" + notes) if notes else "")
		choices = [("Update now", "update"), ("Not now", "later"), ("Skip this version", "skip")]
		try:
			self.session.openWithCallback(lambda answer: self.answered(answer, manifest), MessageBox, _n(text), MessageBox.TYPE_YESNO, list=choices)
		except Exception as e:  # a screen was closing at that moment: try again shortly
			_log("update question postponed:", e)
			self.asking = False
			self.waiting = True
			later(10, self.offer_when_watching, manifest)

	def answered(self, answer, manifest):
		self.asking = False
		if answer == "update":
			self.session.open(MessageBox, "Downloading %s %s..." % (NAME, manifest["version"]), MessageBox.TYPE_INFO, timeout=3)
			d = threads.deferToThread(apply_update, manifest)
			d.addCallback(self.updated)
			d.addErrback(self.update_failed)
			return
		if answer == "skip":
			config.plugins.lumatv.skipped.value = manifest["version"]
			_save(config.plugins.lumatv.skipped)
		else:
			config.plugins.lumatv.snooze.value = str(int(time.time() + 12 * 3600))
			_save(config.plugins.lumatv.snooze)
		_ask_check(self.session)

	def updated(self, manifest):
		_log("updated to", manifest["version"])
		self.ask_restart("%s updated to %s." % (NAME, manifest["version"]))

	def failed(self, message, silent, reason="menu"):
		self.busy = False
		_log("update check failed (%s): %s" % (reason, message))
		if not silent:
			self.session.open(MessageBox, "Couldn't reach GitHub.\n\nCheck the box is connected to the internet (Menu > Setup > Network), then try again.\n\n%s" % message, MessageBox.TYPE_ERROR, timeout=20)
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

	def update_failed(self, failure):
		_log("update failed:", failure.getErrorMessage())
		self.session.open(MessageBox, "The update didn't finish.\n\n%s" % failure.getErrorMessage(), MessageBox.TYPE_ERROR)

	# USB -----------------------------------------------------------------
	def usb(self):
		packages = find_usb_packages()
		if not packages:
			self.session.open(MessageBox, "No Luma TV package found on a USB stick.\n\nCopy the .ipk file (its name contains \"lumatv\") onto the stick, plug it into the box and try again.", MessageBox.TYPE_INFO)
		elif len(packages) == 1:
			self.confirm_usb(packages[0])
		else:
			choices = [("%s (version %s)" % (os.path.basename(p), package_version(p)), p) for p in packages]
			self.session.openWithCallback(lambda choice: choice and self.confirm_usb(choice[1]), ChoiceBox, title="Which Luma TV package?", list=choices)

	def confirm_usb(self, path):
		text = "Install %s %s from the USB stick?\n\nYou have %s." % (NAME, package_version(path), installed_version())
		self.session.openWithCallback(lambda yes: yes and self.install_usb(path), MessageBox, text, MessageBox.TYPE_YESNO)

	def install_usb(self, path):
		self.console = Console()
		self.console.ePopen("opkg install --force-reinstall --force-downgrade %s" % shell_quote(path), self.usb_done)

	def usb_done(self, result, retval, extra_args=None):
		if not isinstance(result, str):
			result = (result or b"").decode("utf-8", "replace")
		if retval == 0:
			self.ask_restart("%s %s installed from the USB stick." % (NAME, installed_version()))
		else:
			self.session.open(MessageBox, "The USB install failed.\n\n%s" % (result or "")[-600:], MessageBox.TYPE_ERROR)

	# shared --------------------------------------------------------------
	def ask_restart(self, text):
		self.session.openWithCallback(self.restart, MessageBox, text + "\n\nRestart the TV interface now so the changes show?", MessageBox.TYPE_YESNO)

	def restart(self, yes):
		if yes:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)


_updater = None


def _get_updater(session):
	global _updater
	if _updater is None:
		_updater = Updater(session)
	_updater.session = session
	return _updater


def _ask_check(session):
	"""After start-up: offer the channel check until it has been done once (at most once a day)."""
	lc = config.plugins.lumatv
	if Screens.Standby.inStandby or lc.check_state.value == "done":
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
			open_all_flags(csel.session, csel=csel)
		elif key == "yellow":
			toggle_paid(csel.session)
			csel["key_yellow"].setText(_paid_label())
		elif key == "blue":
			show_in_list(csel.session, csel, "fav")
	except Exception as e:
		print("[LumaTV] channel list button failed:", e)
		return 0
	return None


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
				self["key_green"].setText("All + flags")
				self["key_yellow"].setText(_paid_label())
				self["key_blue"].setText("Favourites")
			self["LumaColourActions"] = ActionMap(["ColorActions"], {
				"red": lambda: _csel_key(self, "red"),
				"green": lambda: _csel_key(self, "green"),
				"yellow": lambda: _csel_key(self, "yellow"),
				"blue": lambda: _csel_key(self, "blue"),
			}, -3)
		except Exception as e:
			print("[LumaTV] channel list buttons not added:", e)

	ChannelSelection.__init__ = init
	ChannelSelection._luma_patched = True


def _patch_main_menu():
	from Screens.InfoBarGenerics import InfoBarMenu
	if getattr(InfoBarMenu, "_luma_patched", False):
		return
	original = InfoBarMenu.mainMenu

	def mainMenu(self):
		if config.plugins.lumatv.home_menu.value:
			try:
				open_home(self.session, lambda: original(self))
				return
			except Exception as e:
				print("[LumaTV] home menu failed, using the normal menu:", e)
		original(self)

	InfoBarMenu.mainMenu = mainMenu
	InfoBarMenu._luma_patched = True


for _patch in (_patch_channel_selection, _patch_main_menu):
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
	"""Once a week, fetch logos for any new channels (only after the channel check has been done)."""
	lc = config.plugins.lumatv
	if _updater is None or not lc.logos_auto.value or lc.check_state.value != "done":
		return
	try:
		last = time.mktime(time.strptime(lc.logos_last.value, "%Y-%m-%d")) if lc.logos_last.value else 0
	except ValueError:
		last = 0
	if time.time() - last > 7 * 86400:
		get_logos(_updater.session, "popup")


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
		_get_updater(session)
		_boot_fit()
		try:
			config.misc.standbyCounter.addNotifier(_standby_started, initial_call=False)
		except AttributeError:
			pass
		later(8, _boot_channels)
		later(BOOT_DELAY, _boot_check)
		later(120, _boot_logos)
		later(RECHECK_HOURS * 3600, _timer_check)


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
