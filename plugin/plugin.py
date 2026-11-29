# -*- coding: utf-8 -*-
#
# Luma TV updater for OpenPLi (Enigma2), Python 2 and 3.
#
# - When the box starts, checks GitHub for a newer Luma TV and asks:
#   Update now / Not now / Skip this version. It never updates on its own.
# - Menu > Setup > Luma TV: check GitHub now, update from a USB stick,
#   switch the start-up check on or off, and hide locked (paid) channels.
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

from Components.config import config, configfile, ConfigSubsection, ConfigText, ConfigYesNo
from Components.Console import Console
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
import Screens.Standby

NAME = "Luma TV"
REPO = "MichalNickel67/LumaTV"
BRANCH = "main"
MANIFEST = "version.json"
SKIN_DIR = "/usr/share/enigma2/LumaTV"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(SKIN_DIR, "version.txt")
TOKEN_FILE = "/etc/enigma2/lumatv.token"  # only needed if the repo is made private
BASES = {"skin": SKIN_DIR, "plugin": PLUGIN_DIR}
USB_ROOTS = ("/media", "/autofs")
SKIP_MOUNTS = ("net", "autofs")
BOOT_DELAY = 40  # seconds after start-up, so the network is up

# Hiding locked channels: services get enigma2's "don't show" flag, so they
# disappear from the All, Satellites and Provider lists. Only services hidden
# by Luma TV are listed in HIDDEN_LIST, so switching it off restores exactly those.
LAMEDB = "/etc/enigma2/lamedb"
HIDDEN_LIST = "/etc/enigma2/lumatv_hidden"
FREE_LIST = os.path.join(PLUGIN_DIR, "free_channels.txt")  # checked free on this dish
DONT_SHOW = 2
TV_TYPES = (1, 17, 22, 25, 31, 134, 195, 211)
# Pay platforms on Hot Bird that don't always mark their channels as encrypted.
PAY_PROVIDERS = ("polsat", "canal+", "nc+", "skyitalia", "sky italia", "nova", "orange", "m7 group", "upc", "tvn")

config.plugins.lumatv = ConfigSubsection()
config.plugins.lumatv.check_on_start = ConfigYesNo(default=True)
config.plugins.lumatv.skipped = ConfigText(default="", fixed_size=False)
config.plugins.lumatv.hide_locked = ConfigYesNo(default=True)
config.plugins.lumatv.lock_icons_set = ConfigYesNo(default=False)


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


def _write_lines(path, lines):
	with open(path, "w") as f:
		f.write("\n".join(lines) + ("\n" if lines else ""))


def read_services():
	"""(sref, name, provider, has_ca, flags, type) for every service in lamedb."""
	with open(LAMEDB) as f:
		lines = f.read().split("\n")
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
		fields = meta.split(",")
		provider = ""
		flags = 0
		has_ca = False
		for field in fields:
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
		try:
			from Components.ServiceList import refreshServiceList
			refreshServiceList()
		except Exception:
			pass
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


# ---------------------------------------------------------------- dialogs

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

	def menu(self):
		on = config.plugins.lumatv.check_on_start.value
		hide = config.plugins.lumatv.hide_locked.value
		choices = [
			("Hide locked (paid) channels: %s" % ("On" if hide else "Off"), "hide"),
			("Check GitHub for updates now", "github"),
			("Update from USB stick", "usb"),
			("Ask about updates when the box starts: %s" % ("On" if on else "Off"), "toggle"),
		]
		self.session.openWithCallback(self.menu_choice, ChoiceBox, title="%s - version %s" % (NAME, installed_version()), list=choices)

	def menu_choice(self, choice):
		if not choice:
			return
		key = choice[1]
		if key == "github":
			self.check(silent=False)
		elif key == "usb":
			self.usb()
		elif key == "toggle":
			setting = config.plugins.lumatv.check_on_start
			setting.value = not setting.value
			_save(setting)
			self.menu()
		elif key == "hide":
			setting = config.plugins.lumatv.hide_locked
			setting.value = not setting.value
			_save(setting)
			try:
				count = apply_hiding(setting.value)
			except Exception as e:
				self.session.open(MessageBox, "Couldn't change the channel lists.\n\n%s" % e, MessageBox.TYPE_ERROR)
				return
			if setting.value:
				text = "%d locked channels are now hidden from the channel lists." % count
			else:
				text = "All channels are showing again. Locked ones have a padlock next to them."
			self.session.openWithCallback(lambda answer: self.menu(), MessageBox, text, MessageBox.TYPE_INFO, timeout=6)


# ---------------------------------------------------------------- hooks

_updater = None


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
	try:
		show_lock_icons()
		if config.plugins.lumatv.hide_locked.value:
			print("[LumaTV] hidden locked channels:", apply_hiding(True))
	except Exception as e:
		print("[LumaTV] couldn't hide locked channels:", e)


def sessionstart(reason, session=None, **kwargs):
	global _updater
	if reason == 0 and session is not None:
		_updater = Updater(session)
		reactor.callLater(8, _boot_channels)
		reactor.callLater(BOOT_DELAY, _boot_check)


def open_menu(session, **kwargs):
	global _updater
	if _updater is None:
		_updater = Updater(session)
	_updater.session = session
	_updater.menu()


def menu_hook(menuid, **kwargs):
	if menuid == "setup":
		return [(NAME, open_menu, "lumatv", 60)]
	return []


def Plugins(**kwargs):
	description = "Luma TV updates (GitHub or USB stick)"
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart),
		PluginDescriptor(name=NAME, description=description, where=PluginDescriptor.WHERE_MENU, fnc=menu_hook),
		PluginDescriptor(name=NAME, description=description, where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png", fnc=open_menu),
	]
