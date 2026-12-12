# -*- coding: utf-8 -*-
"""Luma TV start-up screen: the progress bar while enigma2 starts.

OpenPLi's enigma2.sh shows Luma TV's backdrop (the logo) through the video decoder as it starts
enigma2, and first runs /usr/bin/enigma2_pre_start.sh, which Luma TV put there to start this (with
python3, or python on OpenPLi 8.3). This draws the bar on the on-screen display layer, /dev/fb0, where
enigma2 draws its menus: that never touches the video decoder, and it changes without the black flash
that every new picture through the decoder gives on these boxes.

Once enigma2 has set up the display memory, the bar carries on from the 10% of OpenPLi's bootlogo
towards 90% over the time the last start-up took (Luma TV notes it in /etc/enigma2/lumatv_boot_time),
slowing down near the end rather than stopping, until Luma TV says start-up is done
(/tmp/lumatv_boot_done). Then it runs to 100% "Ready", says so (/tmp/lumatv_boot_ready) and stops;
Luma TV holds it a moment, then the first channel starts. It stops without drawing any more if enigma2
finishes starting without Luma TV, draws on the screen itself, or stops. It draws nothing at all unless
the picture enigma2.sh put up is Luma TV's logo without a bar (boot/backdrop.mvi): an older start-up
picture with a bar of its own would show through.

The strips (bar.pack, made by tools/make_bootlogo.py: one for each percent from 10 to 100) are rows
620-719 of a 1920 x 1080 screen as enigma2 keeps it: 32-bit BGRA, 7680 bytes a row. They go into the
display memory the way enigma2 draws (mapped), then on the screen the way enigma2 puts its drawing there
(FBIO_BLIT): on the Zgemma boxes nothing drawn shows until then. Nothing is drawn unless the screen is
1920 pixels wide at 32 bits a pixel. Python 2.7 and 3.
"""
import os
import signal
import time
import zlib

try:
	import mmap
except ImportError:  # written with os.write then
	mmap = None
try:
	import fcntl
except ImportError:  # no way to tell the box to show it
	fcntl = None

ENV = os.environ.get
HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(HERE, "bar.pack")
BACKDROP = os.path.join(HERE, "backdrop.mvi")
# the pictures OpenPLi's enigma2.sh looks for as it starts enigma2, in its order (8.3, 9.2 and 10)
SHOWN = ENV("LUMATV_SHOWN", "/etc/enigma2/backdrop.mvi:/etc/enigma2/bootlogo.mvi:/usr/share/bootlogo.mvi").split(":")
FB = ENV("LUMATV_FB", "/dev/fb0")
FBSYS = ENV("LUMATV_FBSYS", "/sys/class/graphics/fb0")
E2NAME = ENV("LUMATV_E2", "enigma2")
PIDFILE = ENV("LUMATV_PIDFILE", "/tmp/lumatv_progress.pid")
DONE = ENV("LUMATV_DONE", "/tmp/lumatv_boot_done")
READY = ENV("LUMATV_READY", "/tmp/lumatv_boot_ready")
TIMES = ENV("LUMATV_TIMES", "/etc/enigma2/lumatv_boot_time")
PROFILE = ENV("LUMATV_PROFILE", "/etc/enigma2/profile")

WIDTH, ROW, ROWS = 1920, 620, 100
STRIDE = WIDTH * 4
CHECK = 20  # row 640 of the screen, through the middle of the bar: still there as drawn?
FBIO_BLIT = 0x22  # enigma2's (lib/gdi/fb.cpp): put what has been drawn on the screen
TICK = 0.1  # seconds: at most ten steps a second

clock = getattr(time, "monotonic", None) or (lambda: os.times()[4])  # Python 2: never jumps either


def read(path, binary=False):
	try:
		with open(path, "rb" if binary else "r") as f:
			return f.read()
	except (IOError, OSError):
		return b"" if binary else ""


def write(path, text):
	try:
		with open(path, "w") as f:
			f.write(text)
	except (IOError, OSError):
		pass


def number(text, default=0):
	try:
		return int(text.strip())
	except ValueError:
		return default


def uptime():
	try:
		return float(read("/proc/uptime").split()[0])
	except (ValueError, IndexError):
		return 0.0


def alive(pid):
	return os.path.isdir("/proc/%d" % pid)


def take_over():
	"""Only one of these at a time: enigma2.sh starts enigma2 (and the hook) again after a crash."""
	old = number(read(PIDFILE))
	if old > 0 and old != os.getpid() and "progress.py" in read("/proc/%d/cmdline" % old):
		try:
			os.kill(old, signal.SIGTERM)
		except OSError:
			pass
	write(PIDFILE, "%d\n" % os.getpid())


def let_go():
	if number(read(PIDFILE)) == os.getpid():
		try:
			os.remove(PIDFILE)
		except OSError:
			pass


def logo_on_screen():
	"""The picture enigma2.sh put up is Luma TV's logo without a bar. Not on the first start after
	installing over an older Luma TV by hand: /etc/enigma2 still has its pictures (with a bar) until Luma TV
	puts the new ones there, a few seconds after this start."""
	for path in SHOWN:
		if os.path.exists(path):
			picture = read(path, binary=True)
			return len(picture) > 0 and picture == read(BACKDROP, binary=True)
	return False


def expected(cold):
	"""Seconds from enigma2 starting to Luma TV's session start last time: Luma TV's note for this kind
	of start (else the other kind), else OpenPLi's own timings, else 25."""
	times = {}
	for line in read(TIMES).splitlines():
		words = line.split()
		if len(words) == 2:
			try:
				times[words[0]] = float(words[1])
			except ValueError:
				pass
	kinds = ("cold", "restart") if cold else ("restart", "cold")
	secs = times.get(kinds[0]) or times.get(kinds[1])
	if not secs:
		for line in read(PROFILE).splitlines():  # "%7.3f\t%s": seconds from enigma2's Python starting
			words = line.split("\t")
			if len(words) == 2 and words[1].strip() == "Init:Session":
				try:
					secs = float(words[0]) + 1.0  # and about a second before Python gets going
				except ValueError:
					pass
				break
	return min(max(secs or 25.0, 8.0), 120.0)


def target(elapsed, total):
	"""Where the bar should be: from 10% on, steadily over the expected time, slowing down after 78% so
	that it's still moving (towards 90%) if this start-up takes longer than the last."""
	x = elapsed / float(total)
	if x > 0.85:
		late = x - 0.85
		x = 0.85 + 0.15 * late / (late + 0.15)
	return min(90, 10 + int(80 * x))


def enigma2():
	"""enigma2's process id, or None."""
	try:
		names = os.listdir("/proc")
	except OSError:
		return None
	for name in names:
		if name.isdigit() and read("/proc/%s/comm" % name).strip() == E2NAME:
			return int(name)
	return None


def has_open(pid, path):
	try:
		fds = os.listdir("/proc/%d/fd" % pid)
	except OSError:
		return False
	for fd in fds:
		try:
			if os.readlink("/proc/%d/fd/%s" % (pid, fd)) == path:
				return True
		except OSError:
			pass
	return False


def layout():
	"""(where row 620 of the page on show starts in the display memory, how the screen is set up), or
	None if the strips don't fit the screen as it's set up now."""
	try:
		width, height = [int(v) for v in read(FBSYS + "/virtual_size").split(",")]
		bpp = int(read(FBSYS + "/bits_per_pixel"))
		stride = int(read(FBSYS + "/stride"))
		top = int(read(FBSYS + "/pan").split(",")[1])
	except (ValueError, IndexError):
		return None
	if width != WIDTH or bpp != 32 or stride != STRIDE or top < 0 or top + 1080 > height:
		return None
	return (top + ROW) * STRIDE, (width, height, top)


class Strips(object):
	"""bar.pack: a line "LUMABAR 1", a line of "percent:offset:length", then the strips, zlib-compressed."""

	def __init__(self, path):
		self.where = {}
		data = read(path, binary=True)
		head, _, rest = data.partition(b"\n")
		line, _, self.data = rest.partition(b"\n")
		if head.strip() != b"LUMABAR 1":
			return
		for item in line.decode("ascii", "replace").split():
			try:
				percent, offset, length = [int(v) for v in item.split(":")]
			except ValueError:
				continue
			self.where[percent] = (offset, length)

	def __contains__(self, percent):
		return percent in self.where

	def get(self, percent):
		if percent not in self.where:
			return None
		offset, length = self.where[percent]
		try:
			data = zlib.decompress(self.data[offset:offset + length])
		except zlib.error:
			return None
		return data if len(data) == ROWS * STRIDE else None


class Display(object):
	"""Rows 620-719 of the screen, drawn on the way enigma2 draws."""

	def __init__(self, strips):
		self.strips = strips
		self.fd = os.open(FB, os.O_RDWR)
		self.memory = None
		self.offset = None
		self.setup = None
		self.shown = 0  # the percent on the screen
		self.row = None  # row 640 as drawn
		self.checkable = True  # reading the screen back gives what was drawn

	def fits(self):
		"""True if the strips fit the screen. If enigma2 has set it up anew (it clears it then), the bar
		is drawn again."""
		where = layout()
		if where is None:
			return False
		if where != (self.offset, self.setup):
			self.offset, self.setup = where
			if self.memory is not None:
				self.memory.close()
				self.memory = None
			if mmap is not None:
				try:
					self.memory = mmap.mmap(self.fd, self.offset + ROWS * STRIDE)
				except (EnvironmentError, ValueError):
					self.memory = None
			if self.shown:
				self.draw(self.shown)
		return True

	def put(self, data):
		if self.memory is not None:
			self.memory[self.offset:self.offset + len(data)] = data
		else:
			os.lseek(self.fd, self.offset, 0)
			while data:
				data = data[os.write(self.fd, data):]

	def get(self, offset, size):
		if self.memory is not None:
			return self.memory[offset:offset + size]
		os.lseek(self.fd, offset, 0)
		return os.read(self.fd, size)

	def draw(self, percent):
		data = self.strips.get(percent)
		if data is None:
			return False
		try:
			self.put(data)
		except (EnvironmentError, ValueError):
			return False
		if fcntl is not None:
			try:
				fcntl.ioctl(self.fd, FBIO_BLIT)  # refused (or nothing to do) where drawing shows at once
			except (EnvironmentError, ValueError):
				pass
		self.shown = percent
		self.row = data[CHECK * STRIDE:(CHECK + 1) * STRIDE]
		return True

	def intact(self):
		"""The bar is still there as drawn."""
		if not self.checkable:
			return True
		try:
			return self.get(self.offset + CHECK * STRIDE, STRIDE) == self.row
		except (EnvironmentError, ValueError):
			return False


def run(strips):
	start = clock()
	total = expected(uptime() < 120)  # the box was only just switched on, or enigma2 is restarting

	# wait for enigma2 to open the display memory: it sets it up and clears it straight after
	fb = os.path.realpath(FB)
	pid = None
	while True:
		if pid is None or not alive(pid):
			pid = enigma2()
		if pid is not None and has_open(pid, fb):
			break
		if clock() - start > 30:
			return
		time.sleep(TICK)
	time.sleep(0.5)

	display = Display(strips)
	first = None  # when the bar went up
	emptied = False
	while True:
		now = clock()
		if not alive(pid) or now - start > 180:
			return
		# enigma2 empties its timings file as it starts and writes it as it finishes starting
		timings = read(PROFILE)
		if not timings:
			emptied = True
		elif emptied and "RunReactor" in timings:
			return  # finished starting without Luma TV saying so: gone before it draws its own screens
		if not display.fits():
			if os.path.exists(DONE):
				write(READY, "")  # nothing on the screen: Luma TV needn't wait
				return
			time.sleep(TICK)
			continue
		if display.shown and not display.intact():
			if now - first > 3:
				return  # enigma2 has drawn on the screen: its own screens are coming
			display.draw(display.shown)  # cleared while it was still setting the screen up
		if os.path.exists(DONE):
			percent = display.shown or 10
			while percent < 100:  # quickly, slowing down at the end
				percent = min(100, percent + max(1, (104 - percent) // 5))
				display.draw(percent)
				time.sleep(0.05)
			write(READY, "")
			return
		if not display.shown:
			if display.draw(10):  # where OpenPLi's bootlogo left it
				first = now
				display.checkable = display.intact()
		elif display.shown < target(now - start, total):
			display.draw(display.shown + 1)  # a percent at a time: smooth
		time.sleep(TICK)


def stop(signum, frame):
	raise SystemExit(0)


def main():
	signal.signal(signal.SIGTERM, stop)
	take_over()
	try:
		for name in (DONE, READY):
			try:
				os.remove(name)
			except OSError:
				pass
		strips = Strips(PACK)
		if 10 in strips and 100 in strips and logo_on_screen():
			run(strips)
	finally:
		let_go()


if __name__ == "__main__":
	main()
