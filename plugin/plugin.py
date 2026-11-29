# -*- coding: utf-8 -*-
#
# Luma TV for OpenPLi (Enigma2), Python 2 and 3.
#
# - Home menu on the MENU button (Channels, TV guide, Recordings, Timers,
#   Luma TV settings, All settings, Standby / restart).
# - Countries with flags and categories, built as normal channel lists
#   ("userbouquet.luma_<country>.tv" with a sub-list per category).
# - Channel list colour buttons: Red = Countries, Green = All,
#   Yellow = Show/Hide paid channels, Blue = Favourites.
# - Hides locked (paid) channels from the All / Satellites / Provider lists.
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
import time

try:  # Python 3 (OpenPLi 9)
	from urllib.request import Request, urlopen
	from urllib.parse import quote
	from shlex import quote as shell_quote
except ImportError:  # Python 2 (OpenPLi 8)
	from urllib2 import Request, urlopen
	from urllib import quote
	from pipes import quote as shell_quote

from twisted.internet import reactor, threads

from enigma import eDVBDB, eServiceReference

from Components.ActionMap import ActionMap
from Components.config import config, configfile, ConfigSubsection, ConfigText, ConfigYesNo
from Components.Console import Console
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
import Screens.Standby
from Tools.LoadPixmap import LoadPixmap

NAME = "Luma TV"
REPO = "MichalNickel67/LumaTV"
BRANCH = "main"
MANIFEST = "version.json"
SKIN_DIR = "/usr/share/enigma2/LumaTV"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(PLUGIN_DIR, "icons")
CATALOG = os.path.join(PLUGIN_DIR, "catalog.json")
VERSION_FILE = os.path.join(SKIN_DIR, "version.txt")
TOKEN_FILE = "/etc/enigma2/lumatv.token"  # only needed if the repo is made private
BASES = {"skin": SKIN_DIR, "plugin": PLUGIN_DIR}
USB_ROOTS = ("/media", "/autofs")
SKIP_MOUNTS = ("net", "autofs")
BOOT_DELAY = 40  # seconds after start-up, so the network is up
E2 = "/etc/enigma2"

# Hiding locked channels: services get enigma2's "don't show" flag, so they
# disappear from the All, Satellites and Provider lists. Only services hidden
# by Luma TV are listed in HIDDEN_LIST, so switching it off restores exactly those.
LAMEDB = os.path.join(E2, "lamedb")
HIDDEN_LIST = os.path.join(E2, "lumatv_hidden")
FREE_LIST = os.path.join(PLUGIN_DIR, "free_channels.txt")  # checked free on this dish
DONT_SHOW = 2
TV_TYPES = (1, 17, 22, 25, 31, 134, 195, 211)
# Pay platforms on Hot Bird that don't always mark their channels as encrypted.
PAY_PROVIDERS = ("polsat", "canal+", "nc+", "skyitalia", "sky italia", "nova", "orange", "m7 group", "upc", "tvn",
	"kabelio", "warner bros", "discovery")

BOUQUET_REF = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet'
HINT = "OK  select        EXIT  back"

config.plugins.lumatv = ConfigSubsection()
config.plugins.lumatv.check_on_start = ConfigYesNo(default=True)
config.plugins.lumatv.skipped = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.hide_locked = ConfigYesNo(default=True)
config.plugins.lumatv.lock_icons_set = ConfigYesNo(default=False)
config.plugins.lumatv.home_menu = ConfigYesNo(default=True)
config.plugins.lumatv.channel_buttons = ConfigYesNo(default=True)
config.plugins.lumatv.catalog_hash = ConfigText(default="", fixed_size=False)


# ---------------------------------------------------------------- helpers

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
		folder = os.path.dirname(dest)
		if not os.path.isdir(folder):
			os.makedirs(folder)
		tmp = dest + ".lumatmp"
		with open(tmp, "wb") as f:
			f.write(data)
		os.chmod(tmp, 0o644)
		os.rename(tmp, dest)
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


def _save(element):
	element.save()
	configfile.save()


def _read_lines(path):
	try:
		with open(path) as f:
			return [line.strip() for line in f if line.strip()]
	except (IOError, OSError):
		return []


def _b(text):
	return text if isinstance(text, bytes) else text.encode("utf-8")


def _write_lines(path, lines):
	data = b"\n".join(_b(line) for line in lines) + (b"\n" if lines else b"")
	with open(path, "wb") as f:
		f.write(data)


def _refresh_lists():
	try:
		from Components.ServiceList import refreshServiceList
		refreshServiceList()
	except Exception:
		pass


# ---------------------------------------------------------------- locked channels

def read_services():
	"""(sref, name, provider, has_ca, flags, type) for every service in lamedb."""
	with open(LAMEDB, "rb") as f:
		lines = f.read().decode("utf-8", "replace").split("\n")
	try:
		i = lines.index("services") + 1
	except ValueError:
		return []
	result = []
	while i + 2 < len(lines) and lines[i] != "end":
		ids, name, meta = lines[i].split(":"), lines[i + 1], lines[i + 2]
		i += 3
		try:
			sid, ns, tsid, onid, stype = int(ids[0], 16), int(ids[1], 16), int(ids[2], 16), int(ids[3], 16), int(ids[4])
		except (IndexError, ValueError):
			continue
		provider = ""
		flags = 0
		has_ca = False
		for field in meta.split(","):
			if field.startswith("p:"):
				provider = field[2:]
			elif field.startswith("f:"):
				try:
					flags = int(field[2:], 16)
				except ValueError:
					pass
			elif field.startswith("C:"):
				has_ca = True
		sref = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (stype, sid, tsid, onid, ns)
		result.append((sref, name, provider, has_ca, flags, stype))
	return result


def locked_services():
	free = set(_read_lines(FREE_LIST))
	db = eDVBDB.getInstance()
	locked = []
	for sref, name, provider, has_ca, flags, stype in read_services():
		if stype not in TV_TYPES or sref in free:
			continue
		crypted = has_ca
		if not crypted:
			try:
				crypted = db.isCrypted(eServiceReference(sref))
			except Exception:
				pass
		low = provider.lower()
		if crypted or any(p in low for p in PAY_PROVIDERS):
			locked.append((sref, flags))
	return locked


def apply_hiding(hide):
	"""Hide (or show again) locked channels. Returns how many are hidden."""
	db = eDVBDB.getInstance()
	ours = set(_read_lines(HIDDEN_LIST))
	target = set()
	if hide:
		for sref, flags in locked_services():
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


def show_lock_icons():
	"""Once: switch on the padlock next to locked channels in the channel list."""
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


# ---------------------------------------------------------------- countries

def load_catalog():
	try:
		with open(CATALOG, "rb") as f:
			return json.loads(f.read().decode("utf-8"))
	except (IOError, OSError, ValueError):
		return {"countries": []}


def country_file(cc):
	return "userbouquet.luma_%s.tv" % cc


def category_file(cc, cat):
	return "subbouquet.luma_%s_%s.tv" % (cc, cat)


def country_categories(country):
	"""The country's categories with an "All channels" list first."""
	everything = []
	seen = set()
	for cat in country.get("categories", []):
		for name, sref in cat.get("channels", []):
			if sref not in seen:
				seen.add(sref)
				everything.append([name, sref])
	cats = [{"id": "all", "name": "All channels", "icon": "all", "channels": everything}]
	return cats + [c for c in country.get("categories", []) if c.get("channels")]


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
	catalog = load_catalog()
	digest = hashlib.sha256(json.dumps(catalog, sort_keys=True).encode("utf-8")).hexdigest()[:16]
	missing = any(not os.path.exists(os.path.join(E2, country_file(c["id"]))) for c in catalog.get("countries", []))
	if force or missing or digest != config.plugins.lumatv.catalog_hash.value:
		write_bouquets(catalog)
		config.plugins.lumatv.catalog_hash.value = digest
		_save(config.plugins.lumatv.catalog_hash)
		return True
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
		self["hint"] = StaticText(hint)
		actions = {"ok": self.ok, "cancel": self.close}
		contexts = ["OkCancelActions"]
		if menu:
			contexts.append("MenuActions")
			actions["menu"] = self.menu
		self["actions"] = ActionMap(contexts, actions, -1)
		self.setTitle(title)
		self.refresh()

	def refresh(self):
		index = self["list"].getIndex() if self["list"].list else 0
		rows = [(label, value or "", icon(iconname), key) for label, value, iconname, key in self.build()]
		self["list"].setList(rows)
		if rows:
			self["list"].setIndex(min(index, len(rows) - 1))

	def ok(self):
		current = self["list"].getCurrent()
		if current:
			self.select(self, current[3])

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


def _infobar():
	from Screens.InfoBar import InfoBar
	return InfoBar.instance


def show_in_list(session, csel, target):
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
	if opened_here:
		session.execDialog(csel)


def open_countries(session, csel=None, parent=None):
	catalog = load_catalog()

	def build():
		rows = []
		for country in catalog.get("countries", []):
			count = len(country_categories(country)[0]["channels"])
			rows.append((country["name"], "%d channels" % count, "flag_" + country.get("flag", ""), ("country", country)))
		rows.append(("All channels", "", "all", ("all", None)))
		rows.append(("Favourites", "", "star", ("fav", None)))
		return rows

	def select(screen, key):
		kind, country = key
		if kind == "all":
			screen.finish(lambda: show_in_list(session, csel, "all"))
		elif kind == "fav":
			screen.finish(lambda: show_in_list(session, csel, "fav"))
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


def open_home(session, all_settings):
	def build():
		return [
			("Channels", "", "tv", "channels"),
			("TV guide", "", "guide", "guide"),
			("Recordings", "", "rec", "recordings"),
			("Timers", "", "timer", "timers"),
			("Luma TV settings", "", "luma", "luma"),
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
			("Updates", "version %s" % installed_version(), "update", "updates"),
			("About", "", "info", "about"),
		]

	def select(screen, key):
		if key == "channels":
			open_channel_settings(session, screen)
		elif key == "updates":
			open_update_settings(session, screen, updater)
		elif key == "about":
			session.open(MessageBox, "%s %s\n\nA modern TV-style interface for OpenPLi.\nUpdates come from github.com/%s" % (NAME, installed_version(), REPO), MessageBox.TYPE_INFO)

	if parent:
		parent.open_child("Luma TV settings", build, select)
	else:
		open_root(session, "Luma TV settings", build, select)


def open_channel_settings(session, parent):
	lc = config.plugins.lumatv

	def build():
		return [
			("Hide paid channels", _on_off(lc.hide_locked.value), "lock", "hide"),
			("Countries and categories", "", "globe", "countries"),
			("Colour buttons in channel list", _on_off(lc.channel_buttons.value), "buttons", "buttons"),
			("Home menu on MENU button", _on_off(lc.home_menu.value), "home", "home"),
			("Rebuild country lists", "", "refresh", "rebuild"),
		]

	def select(screen, key):
		if key == "hide":
			lc.hide_locked.value = not lc.hide_locked.value
			_save(lc.hide_locked)
			try:
				count = apply_hiding(lc.hide_locked.value)
				text = ("%d paid channels are now hidden." % count) if lc.hide_locked.value else "All channels are showing again. Paid ones have a padlock next to them."
			except Exception as e:
				text = "Couldn't change the channel lists.\n\n%s" % e
			session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=6)
			screen.refresh()
		elif key == "countries":
			open_countries(session, parent=screen)
		elif key in ("buttons", "home"):
			setting = lc.channel_buttons if key == "buttons" else lc.home_menu
			setting.value = not setting.value
			_save(setting)
			screen.refresh()
			session.open(MessageBox, "This changes after the TV interface restarts.", MessageBox.TYPE_INFO, timeout=5)
		elif key == "rebuild":
			try:
				ensure_bouquets(force=True)
				text = "The country lists have been rebuilt."
			except Exception as e:
				text = "Couldn't rebuild the lists.\n\n%s" % e
			session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=5)

	parent.open_child("Channels", build, select)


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


# ---------------------------------------------------------------- updater dialogs

class Updater(object):
	def __init__(self, session):
		self.session = session
		self.console = None

	# GitHub --------------------------------------------------------------
	def check(self, silent=False):
		d = threads.deferToThread(get_manifest)
		d.addCallback(self.got_manifest, silent)
		d.addErrback(self.check_failed, silent)

	def got_manifest(self, manifest, silent):
		local = installed_version()
		remote = manifest["version"]
		if not is_newer(remote, local):
			if not silent:
				self.session.open(MessageBox, "%s is up to date (version %s)." % (NAME, local), MessageBox.TYPE_INFO, timeout=8)
			return
		if silent and remote == config.plugins.lumatv.skipped.value:
			return
		notes = manifest.get("notes", "")
		text = "%s %s is available. You have %s.%s\n\nUpdate now?" % (NAME, remote, local, ("\n\n" + notes) if notes else "")
		choices = [("Update now", "update"), ("Not now", "later"), ("Skip this version", "skip")]
		self.session.openWithCallback(lambda answer: self.answered(answer, manifest), MessageBox, text, MessageBox.TYPE_YESNO, list=choices)

	def answered(self, answer, manifest):
		if answer == "update":
			self.session.open(MessageBox, "Downloading %s %s..." % (NAME, manifest["version"]), MessageBox.TYPE_INFO, timeout=3)
			d = threads.deferToThread(apply_update, manifest)
			d.addCallback(self.updated)
			d.addErrback(self.update_failed)
		elif answer == "skip":
			config.plugins.lumatv.skipped.value = manifest["version"]
			_save(config.plugins.lumatv.skipped)

	def updated(self, manifest):
		self.ask_restart("%s updated to %s." % (NAME, manifest["version"]))

	def check_failed(self, failure, silent):
		print("[LumaTV] update check failed:", failure.getErrorMessage())
		if not silent:
			self.session.open(MessageBox, "Couldn't reach GitHub.\n\n%s" % failure.getErrorMessage(), MessageBox.TYPE_ERROR, timeout=15)

	def update_failed(self, failure):
		print("[LumaTV] update failed:", failure.getErrorMessage())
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
			csel.showAllServices()
		elif key == "yellow":
			setting = config.plugins.lumatv.hide_locked
			setting.value = not setting.value
			_save(setting)
			apply_hiding(setting.value)
			csel["key_yellow"].setText(_paid_label())
			csel.setRoot(csel.getRoot())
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
				self["key_green"].setText("All")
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
	if _updater is None or not config.plugins.lumatv.check_on_start.value:
		return
	try:
		first_run = config.misc.firstrun.value
	except AttributeError:
		first_run = False
	if first_run or Screens.Standby.inStandby:
		reactor.callLater(300, _boot_check)  # try again in 5 minutes
		return
	_updater.check(silent=True)


def _boot_channels():
	for name, task in (("lock icons", show_lock_icons), ("country lists", ensure_bouquets)):
		try:
			task()
		except Exception as e:
			print("[LumaTV] %s failed:" % name, e)
	try:
		if config.plugins.lumatv.hide_locked.value:
			print("[LumaTV] hidden paid channels:", apply_hiding(True))
	except Exception as e:
		print("[LumaTV] couldn't hide paid channels:", e)


def sessionstart(reason, session=None, **kwargs):
	if reason == 0 and session is not None:
		_get_updater(session)
		reactor.callLater(8, _boot_channels)
		reactor.callLater(BOOT_DELAY, _boot_check)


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
