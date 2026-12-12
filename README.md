# Luma TV

A modern TV-style interface for OpenPLi satellite boxes (Zgemma H9S / H11S), with a built-in updater.

## Install
- **On any OpenPLi 8.3, 9.1, 9.2 or 10 box, from a USB stick:** download
  [lumatv_1.4.3_all.ipk](https://github.com/MichalNickel67/LumaTV/raw/main/releases/lumatv_1.4.3_all.ipk) straight onto the top level of a stick (not in a folder),
  or the [zip with instructions](https://github.com/MichalNickel67/LumaTV/raw/main/releases/LumaTV-USB-install.zip),
  and follow [INSTALL.md](INSTALL.md) (plug it in, Install extensions, restart, say Yes to the Luma TV look).
  It may be a version behind: once online, the box offers the newest version. OpenPLi's scanner only looks at the
  top level of the stick and in a folder called `ipk`.
  **OpenPLi 8:** add OpenPLi's free *Software management* plugin once first
  (**Menu > Plugins > GREEN (Download plugins) > systemplugins > softwaremanager**, needs the internet).
  OpenPLi 9 installs from a stick by itself; OpenPLi 8 only can with this plugin, and otherwise says
  *"No displayable files on this medium found!"*.
- **Over the network:** `opkg install https://raw.githubusercontent.com/MichalNickel67/LumaTV/main/releases/lumatv_1.4.3_all.ipk`
- After installing, the box offers to switch to the Luma TV look (or: **Menu > Setup > System > GUI settings > Skin > LumaTV**).

## Menus
- **MENU** opens the Luma TV Home menu: Channels, TV guide, Recordings (only with a USB stick or drive), Luma TV settings, Network & Wi-Fi,
  Fit to screen, All settings, Standby / restart. Press MENU again for the full OpenPLi menu.
- **GUIDE** opens the Luma TV guide (it can be switched back to OpenPLi's in Luma TV settings > Screen and look).
- **Channel list**: Red Countries, Green the categories of the country you're in, Yellow show/hide paid channels,
  Blue your Favourites. **P+ / P-** jump to the next or previous country. The top of the list shows the country's flag
  and name (and the category), not OpenPLi's "User bouquets/../All channels" path. **MENU** on a channel: Add to (or Remove
  from) Favourites, Hide this channel, or OpenPLi's own channel options. The Countries list (RED) starts with Favourites and
  ends with All channel lists. Favourites are OpenPLi's `userbouquet.favourites.tv`.
- **Luma TV settings**: Channels, Screen and look, TV and box, Network & Wi-Fi, Updates, What's new and About this box.

## TV and box
- **Clock**: UK time (`config.timezone` Europe/London), so summer time changes by itself.
- **TV on/off with the box**: OpenPLi's HDMI-CEC (`config.hdmicec.enabled`); the TV needs it on too (Samsung: Anynet+).
- **Sound language**: Polish first, then English (`config.autolanguage.audio_autoselect1/2`).
- **Standby when not used**: after 4 hours without a button press (`config.usage.inactivity_timer`); OpenPLi asks
  first and never does it between 6 and 11 pm.
- Once, when live TV is showing, the box offers to switch on whichever of these it doesn't have yet (UK time only
  when the clock is on a fixed UTC/GMT zone, the sound language only when none is set).

## Network & Wi-Fi
- Home menu (or Luma TV settings) > **Network & Wi-Fi**: Wi-Fi network, IP address, Test the connection, Box name on the
  network, Advanced settings.
- **Wi-Fi network** lists the networks in range (strongest first, the one in use on top). Pick one, type its password
  (8 to 63 characters) and the box saves it the way OpenPLi does, restarts the Wi-Fi and checks it really got in
  (wpa_supplicant says COMPLETED and the adapter has an address) before it says **Connected**. If it can't connect it
  offers the password again or **Go back to** the network it had (its settings file is put back exactly as it was).
  The network name is never typed by hand. The password never goes in the log.
- **IP address** is only shown. **Advanced settings** is OpenPLi's adapter form for a fixed IP and DNS, without the Wi-Fi
  rows (and without "Use interface" while the connection is on), with plain names (Subnet mask, Router address).
- **Box name on the network** changes the hostname (`/etc/hostname`, `/etc/hosts`, avahi's name.local).
- Yes/no settings use Luma TV's on/off switches (`skin/menu/switch_on.png`, `switch_off.png`; `tools/make_switches.py`).
- **Fixed (static) IP:** switching off *Get the IP address automatically* keeps the address, subnet mask and router that
  work now and fills in the DNS servers (the router, then 8.8.8.8), so nothing else needs typing. If a fixed IP ever has
  no DNS servers, Luma TV puts them in at start-up and before looking for updates (`ensure_dns()`).
- **Test the connection** checks the Wi-Fi, the address, name lookups, GitHub and OpenPLi's update server, and marks
  each one OK, slow or failing.

## TV guide
- One row per channel: logo, what's on now with a progress bar and the time left, and what's next. The details of the
  chosen programme are on the right.
- **OK** watches the channel, **LEFT / RIGHT** go an hour earlier or later, **P+ / P-** (or BLUE) change country,
  **INFO** shows the full description, **EXIT** goes back. It starts on the country of the channel you're watching.

## Channels
- **Search for channels** (Luma TV settings > Channels; on a box with no channels also in the Home menu, the channel check
  and a question at start-up): on a new or reset box the tuner's dish inputs are still on "automatic", which OpenPLi counts
  as no satellite, so every scan finds nothing. Luma TV first runs OpenPLi's own satellite finder (`Screens.AutoDiseqc`:
  inputs A and B, so a dish with one LNB or two satellites on a switch) on each satellite tuner that isn't set up, then
  scans the satellites it found, each once, like OpenPLi's Automatic scan (network search, the old channels of those
  satellites replaced). It searches free channels only unless a card or CI module can open paid ones. Then it plays a
  channel and offers the channel check. On a box that is set up it offers **Search** or **Find the satellite dish again**
  (which keeps the old settings if it finds nothing). Tuners on advanced settings, motorised dishes and FBC links are
  left alone; the finder is called the way the box's OpenPLi version expects (8.3, 9.1 and 9.2/10 differ). A box with only an
  aerial or cable tuner gets OpenPLi's Automatic scan.
- **No channel playing** (a box without channels): the menus sit on the start-up screen's plain background
  (`background.mvi`, made by `tools/make_bootlogo.py`) instead of the start-up screen.
- **OpenPLi's "Last Scanned" list** (it makes one after every scan, `lib/dvb/scan.cpp`) is taken out of the list of
  lists whenever Luma TV writes its lists; after a search the channel list is on one of Luma TV's countries.
- **Channels that don't play here**: if the box starts on one (the check found it dead or with no picture, or couldn't
  receive it, or it's hidden), or would go back to one after the channel check, it goes to the first channel of the
  first list instead (`ensure_good_channel()`). If the start-up channel says it can't be received ("No data on
  transponder" comes after enigma2 has waited 20 seconds), Luma TV moves to that first channel too (`_boot_watch()`).
- **Playing a channel from Luma TV** (Countries, the guide, All free channels, start-up, after a search or the check):
  `zap_to()` opens the channel's country in the channel list and zaps from there, so P+ / P- stay in that country. It
  only ever zaps to the channel itself: if the country list can't be opened or the channel isn't in it, the channel is
  played directly. The start-up channel and the start-up list (`config.tv.lastservice` and `lastroot`) are always
  saved together - at start-up OpenPLi opens the saved list and plays whatever line has the saved channel, or else the
  first line. A start-up channel that is a whole list, or a saved list that is the list of lists, is put right before
  OpenPLi plays anything (`_fix_start_channel()` at session start).
- **Check which channels work** (Luma TV settings > Channels, and offered once after installing): the box tunes every
  channel once with the screen dark and the sound off, and records whether it plays free, is locked (paid), shows
  nothing (no picture: data channels such as DATA) or doesn't work ("service not found"), plus the language of its sound.
  Results are kept in `/etc/enigma2/lumatv_check.json`. It shows the percentage, the channel being checked and the time
  left, saves as it goes, and EXIT stops it: the next check carries on from where it stopped.
- **While you watch**, a channel that has changed is noticed within a few seconds of switching to it: a "free" channel
  that has become paid (some are only free for a while) or shows nothing leaves the lists, a paid one that has become
  free joins them.
- **Hide this channel**: MENU on a channel in the channel list. The question says where to get it back:
  **Luma TV settings > Channels > Hidden channels** (one at a time, or Show all again). A new channel check keeps them hidden
  and says how many there are.
- **Countries** are one list: Polska and English first, then the rest of Europe, then the rest of the world, each with
  its flag. Countries with up to 12 channels open straight to their channels; bigger ones have categories. They're built
  from the free channels with the rules in `plugin/countries.json` (hand-checked overrides, then a language or country
  word in the name, then known channel names, then the sound language, then the broadcaster) and written as normal
  channel lists, so P+/P- zapping works inside a country or category.
- **Hide paid channels** (on by default): paid channels disappear from the All, Satellites and Provider lists.
  Channels that don't work or show nothing are always hidden. With it off, paid channels show a padlock.
- `plugin/free_channels.txt` lists channels checked as free by hand; it's only used until the box has run its own check.

## Channel logos
- Logos don't come from the satellite. The box downloads **Luma TV's logo pack** from the `logos` branch of this repo:
  every logo sits on a tile of the same size (220 x 132, light or dark to suit the logo), so nothing is stretched and dark
  logos stay readable. It's checked against its SHA-256, then written as `<service reference>.png` in the picon folder.
  The box looks for a new pack once a week.
- The pack is built by `tools/make_logo_pack.py` from the [picons project](https://github.com/picons/picons) (GPL-3.0):
  `tools/make_logo_pack.py <picons logos folder> <picons build-source/srp.index> <output folder>`.
- **Copy logos from another box** copies them from another OpenPLi box on the network instead.

## Picture
- **Match the TV's picture size** (on by default): once per TV, the box reads what the TV supports over HDMI and offers
  the best size (4K on a 4K TV). If the picture doesn't come up and nobody answers within 20 seconds, it goes back.
- Everything Luma TV draws stays about 5% in from the edges, so TVs that zoom in (overscan) don't cut off the banner, buttons or volume.
- **Fit to screen** (Home menu) shrinks the whole picture until a frame shows on all four edges. The best fix is still the
  TV's own setting: Picture size / Aspect ratio > Just Scan, Screen Fit, Full Pixel, 1:1 or Original.

## Start-up screen
The LumaTV logo with a progress bar and what the box is doing, the version in the bottom right corner, all made by
`tools/make_bootlogo.py` (run by the build). The first two are single MPEG-2 frames that OpenPLi itself puts through
the video decoder with `showiframe`; everything after that is drawn on the menu layer (`/dev/fb0`) over the logo:

| What | Bar | Shown by |
|---|---|---|
| `/etc/enigma2/bootlogo.mvi` (`plugin/bootlogo.mvi`) | 10%, Starting the box... | OpenPLi's `bootlogo.sh`, when the box is switched on |
| `/etc/enigma2/backdrop.mvi` (`plugin/boot/backdrop.mvi`) | none: the logo | OpenPLi's `enigma2.sh`, each time enigma2 starts |
| `plugin/boot/bar.pack` (one strip a percent) | 10-100%, a percent at a time | `plugin/boot/progress.py`, on the menu layer |

- **Why the menu layer.** On the Zgemma boxes every new picture through the decoder blanks the screen for about a
  second (1.4.13's steps flashed black and stuck), and on the H9S (OpenPLi 9.2) pictures sent while enigma2 set up the
  picture left it with no picture or sound until a restart (1.4.12). The menu layer changes as often as it likes
  and never touches the decoder; Luma TV sends nothing to the decoder during start-up.
- **The strips** are rows 620-719 of a 1920 x 1080 screen as raw 32-bit BGRA, the way enigma2 keeps `/dev/fb0`,
  each zlib-compressed and all 91 in one file (a line `LUMABAR 1`, a line of `percent:offset:length`, then the data),
  so an update fetches one file, not 91. The track, the bar and the letters are solid; only the glow and soft edges are see-through, with the
  colour multiplied by the alpha as enigma2's own blending leaves it, so the bar looks the same whichever way a box
  mixes the menu layer with the picture (at worst the glow is a little fainter).
- **progress.py.** OpenPLi's `enigma2.sh` runs `/usr/bin/enigma2_pre_start.sh` just before enigma2. Luma TV puts its
  own there (one that was already there is kept as `enigma2_pre_start.lumatv-kept` and still runs first), which
  starts `progress.py` in the background with `python3` (OpenPLi 9 and 10) or `python` (8.3); the hook 1.4.13 put
  there starts `boot/progress.sh`, which now hands over to `progress.py`, so the first start after an update has the
  new bar too. It draws only if the picture `enigma2.sh` put up (its first find of `/etc/enigma2/backdrop.mvi`,
  `/etc/enigma2/bootlogo.mvi`, `/usr/share/bootlogo.mvi`) is Luma TV's logo without a bar: after installing over an
  older Luma TV by hand, that start shows the old picture alone rather than two bars. It waits for enigma2 to open
  `/dev/fb0` and set it up, then draws only while the screen is 1920 wide at 32 bits a pixel: into the display
  memory as enigma2 does (mapped), then `FBIO_BLIT`, enigma2's way of putting its drawing on the screen (the Zgemma
  boxes show nothing drawn until then). The bar carries on from the bootlogo's 10% towards 90% over the time the last
  start-up took from enigma2 starting to session start (`/etc/enigma2/lumatv_boot_time`, `cold` and `restart`, which
  Luma TV writes at each session start; else OpenPLi's `/etc/enigma2/profile`; else 25 s), slowing down near the end
  rather than stopping. Its pid is in `/tmp/lumatv_progress.pid`; a second one (enigma2 restarted after a crash)
  stops the first.
- **100% and the pause.** At session start, after every plugin is loaded and before the first channel, Luma TV
  writes `/tmp/lumatv_boot_done`; `progress.py` runs quickly to 100% "Ready" and writes `/tmp/lumatv_boot_ready`;
  Luma TV holds it 2.5 s (about 3 s from session start in all) and stops the script if it's still there. Not when the
  box starts into standby (a timer woke it). enigma2's first paint of its own screens covers the whole screen, bar and
  all (Luma TV also marks the whole desktop to be painted).
- **It never draws over enigma2.** `progress.py` stops without drawing more when enigma2 finishes starting without
  Luma TV (`/etc/enigma2/profile` is emptied as enigma2 starts and written as it finishes), when what it drew is no
  longer there (row 640 read back: enigma2 has drawn), when enigma2 stops, or after 3 minutes.
- OpenPLi looks in `/etc/enigma2` before `/usr/share`, so none of its own files change (1.4.11 and older replaced
  `/usr/share/bootlogo.mvi`; 1.4.12 put OpenPLi's back from `bootlogo.mvi.openpli`). A picture something else had put
  in `/etc/enigma2` is kept as `*.lumatv-kept` and put back; `lumatv_boot.json` records Luma TV's own, so only those
  are ever removed.
- OpenPLi's spinning wheel (`/usr/share/enigma2/skin_default/spinner/wait*.png`, drawn whenever enigma2 is busy for
  2 s, so all through start-up) would sit on top of the bar: its pictures are moved to `spinner/openpli` and replaced
  by one see-through dot, and `setSpinnerOnOff(0)` switches it off straight away. That hides the wheel at other times
  too. After an OpenPLi update brings the wheel back, Luma TV swaps it again at the next start.
- The plain background (`background.mvi`) goes up only when no channel is playing at all.
- **Luma TV settings > Screen and look > Luma TV start-up screen** switched off puts all of OpenPLi's back.

## Updates
- When the box starts, when it's switched on from standby, and every 6 hours while it's on, it reads `version.json`
  from this repo. If there's a newer version it asks **Update now / Not now / Skip this version**, once live TV is
  showing (not over a menu). Nothing updates without asking.
- **An update always goes straight to the newest version**, however many the box has missed: `version.json` lists
  every file of the latest Luma TV, and the question lists the versions it brings (from `history`).
- The box asks GitHub's API for the newest commit on `main` and reads `version.json` and every file from that exact
  commit. (`raw.githubusercontent.com` keeps copies of files on `main` for 5 minutes or more, and a `?t=` on the
  address doesn't get round it, so boxes could be offered the previous version.) If the API can't be reached it reads
  `main` instead. Just before installing it looks once more, so a version published while the question was on screen
  is the one installed; a question that has waited over 30 minutes checks again before it's shown.
- If the box isn't online yet (Wi-Fi still connecting), it tries again after 30 s, 1, 2, 5, 10 and 30 minutes.
  "Not now" waits until the next restart or 12 hours. What happened is written to `/tmp/lumatv.log`.
- **Update now** opens the update screen: downloading, then installing, each with a progress bar (every file is checked
  before anything is written), then **Restart now / Later**. It stays on screen until the update is done. USB updates use
  the same screen.
- **What's new** (Luma TV settings, and About this box) lists every version with what changed, from `plugin/changelog.json`.
- **Update OpenPLi (the box's system)** in Luma TV settings > Updates first tests OpenPLi's update server (OpenPLi's
  own update gives up if `downloads.openpli.org` doesn't answer within 5 seconds), then starts OpenPLi's update.
- **Menu > Setup > Luma TV**: check GitHub now, update from a USB stick, or turn the start-up check off.

## Paid channels and subscriptions
- Luma TV settings > Channels > **Paid channels and subscriptions** shows whether the box has a card reader or a CI slot.
- With a subscription card or module from the broadcaster, turn on **I have a subscription** and run **Check the paid
  channels again**: encrypted channels that actually show a picture join the lists, and leave again when the
  subscription ends. Card sharing isn't supported.
- Paid channels only get time to show a picture when a CI module is ready or the card reader's card software is
  running (`decoder_ready()`); otherwise they count as paid straight away, which keeps the channel check quick.

## Releasing an update
1. Add the version to `plugin/changelog.json` (newest first, plain English).
2. Build the package: `tools/build_lumatv.py <version>` (it also makes the start-up screen, with the version on it).
   The USB download (`releases/LumaTV-USB-install.zip`) doesn't need a new copy every time: a box installed from it
   offers the newest version as soon as it's online.
3. Copy changed skin files into `skin/` and plugin files into `plugin/` (with `plugin/boot/`).
4. Run `tools/make_manifest.py <version> "<notes shown on the TV>"`. It lists every file under `skin/` and `plugin/`
   with its SHA-256 in `version.json`, plus the title of every version (`history`, from the changelog; boxes on 1.4.3
   or older show the notes instead):
   ```json
   {"src": "skin/skin.xml", "dest": "skin.xml", "base": "skin", "sha256": "..."}
   ```
   `base` is `skin` (`/usr/share/enigma2/LumaTV`) or `plugin` (the plugin's own folder).
   The box downloads and checks every file before it writes anything, and only writes inside those two folders.
5. Commit and push. Boxes ask about the update the next time they start.

## OpenPLi 8.3, 9.1, 9.2 and 10
openpli.org has 8.3, 9.1, 9.2 and the new unnumbered Scarthgap builds (OpenPLi 10, Python 3.12) for these boxes;
Luma TV was checked against the source of each (`release-8.3`, `release-9.1`, `release-9.2`, `release-10.0`). The H11S
runs 8.3 with Python 2.7, the H9S 9.2 with Python 3.9. Where they differ, Luma TV handles it:
- **Channel list row height**: 9.x reads `itemHeight` on the channel list, 8.x only `serviceItemHeight` (without it
  OpenPLi 8 uses 28-pixel rows): `skin.xml` gives both. 8.x also ignores `sidesMargin`, `itemHeightTwoLine` and
  `serviceRemainingInfoFont` (small differences only).
- **Rounded corners**: 8.x has no `cornerRadius`, so the LOCKED badge is a picture (`skin/menu/badge_locked.png`,
  drawn by `tools/make_switches.py`).
- **Redrawing the channel list**: 8.x has no `redrawServiceList`; Luma TV does what it does (`setMode` and `resetRoot`).
- **Satellite finder** (`Screens.AutoDiseqc`): 8.3 takes (tuner, inputs, voltage/tone, DiSEqC-on-change), 9.1 the same
  plus the search order, 9.2 and 10 (tuner, inputs, order); Luma TV builds the call from the names the box's one takes
  (before 1.4.12, 9.1 got 9.2's call and the finder didn't start).
- **DNS servers** for a fixed IP: 8.3 has no `iNetwork.getNameservers()`; every version has `iNetwork.nameservers`.
- **About this box**: 8.x has no `BoxInfo`; Luma TV uses what OpenPLi 8's own About screen uses.
- **Python 2 and 3**: no f-strings, `nonlocal` or keyword-only arguments; text is decoded explicitly. On Python 2,
  text read from JSON or decoded from a file is `unicode`, and enigma2's C++ side refuses it: `eServiceReference`,
  `loadPNG` and labels raise TypeError, `lookupEvent` skips the reference and lists show "<not-a-string>". So
  everything handed to enigma2 goes through `_n()` (UTF-8 bytes on Python 2): channel references through `_ref()`,
  picture paths in `icon()`, and the texts of OpenPLi's MessageBox, ChoiceBox and VirtualKeyBoard in `open_screen()`.
  (1.4.9 and 1.4.10 missed this, and on OpenPLi 8 the flags, Countries, Categories and every Luma TV zap failed.)
- Everything else Luma TV uses was checked against all four versions' source: the 111 imports, the settings it reads
  and writes, the OpenPLi functions and screens it calls (and their arguments), skin attributes, renderers,
  converters and the widget names of the screens it skins, the pictures the skin borrows from OpenPLi, the start-up
  scripts and the spinning wheel. A widget a screen doesn't have is skipped with a log line on every version. Nothing
  in the plugin was removed from or warns on Python 3.12.
- **What can't be identical on 8.3**: OpenPLi 9 rewrote how the channel list draws its rows (`listboxservice.cpp`), so
  on 8.3 the rows' spacing and the progress bars differ slightly. Everything Luma TV draws itself is the same. For a box
  to look exactly like the others, put OpenPLi 9.2 on it (the H11S uses openpli.org's "Zgemma H11" image).

## Layout
- `skin/skin.xml`: the Luma TV changes. It loads `skin_base.xml` (the full skin, inside the package) first, so anything defined here wins.
- `plugin/plugin.py`: Home menu, TV guide, channel check, countries, logos, picture, network, about, fit to screen and the
  updater (Python 2 and 3). Every screen is opened through `open_screen()`: enigma2 puts the screen underneath to sleep
  before it builds a new one, so if building fails it wakes it again instead of leaving the remote dead.
- `plugin/countries.json`: how free channels are sorted into countries and categories, and the country order.
- `plugin/changelog.json`: the version history shown in What's new.
- `plugin/bootlogo.mvi`, `plugin/background.mvi` and `plugin/boot/`: the start-up screen (pictures and bar strips
  from `tools/make_bootlogo.py`; `boot/progress.py` draws the bar while enigma2 starts).
- `releases/`: full install packages.
- `tools/`: the scripts that build the package, the icons and the logo pack.
- Branch `logos`: the logo pack (`lumatv-logos-13e.tar.gz` and `pack.json`).

## Credits
Based on PLi-FullNightHD (PLi-HD1, based on Magic_HD_Shadow_MiniTV by Vali). Fonts: Roboto (SIL Open Font License).
Channel logos: the [picons project](https://github.com/picons/picons) (GPL-3.0), placed on tiles by `tools/make_logo_pack.py`.
