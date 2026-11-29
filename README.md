# Luma TV

A modern TV-style interface for OpenPLi satellite boxes (Zgemma H9S / H11S), with a built-in updater.

## Install
- **From GitHub (box on the network):** in OpenWebif, or with `opkg install`, install
  `https://raw.githubusercontent.com/MichalNickel67/LumaTV/main/releases/lumatv_1.3.2_all.ipk`
- **From a USB stick:** copy the `.ipk` file from `releases/` onto the stick as it is (don't unzip it), plug it in, then
  **Menu > Setup > Luma TV > Update from USB stick** (or `opkg install /media/usb/<file>.ipk` the first time).
- Switch it on: **Menu > Setup > System > GUI Settings > GUI Skin > LumaTV**.

## Menus
- **MENU** opens the Luma TV Home menu: Channels, TV guide, Recordings, Timers, Luma TV settings, Fit to screen, All settings, Standby / restart. Press MENU again for the full OpenPLi menu.
- **Channel list colour buttons**: Red Countries, Green All + flags, Yellow show/hide paid channels, Blue Favourites.
- **Luma TV settings** are split into Channels, Screen and look, Updates and About.

## Channels
- **Check which channels work** (Luma TV settings > Channels, and offered once after installing): the box tunes every
  channel once with the screen dark and the sound off, and records whether it plays free, is locked (paid) or doesn't
  work ("service not found"), plus the language of its sound. Results are kept in `/etc/enigma2/lumatv_check.json`.
  It shows the percentage, the channel being checked and the time left, takes about a second a channel,
  saves as it goes, and EXIT stops it: the next check carries on from where it stopped. Until it has been
  done once, the box offers it after start-up (at most once a day).
- **Countries and categories** are built from the free channels with the rules in `plugin/countries.json`:
  hand-checked overrides, then a language or country word in the name, then known channel names, then the sound
  language, then the broadcaster. Small language groups go into Other countries, split by language. They're written as
  normal channel lists, so P+/P- zapping works inside a country or category.
- **Hide paid channels** (on by default): paid channels disappear from the All, Satellites and Provider lists.
  Channels that don't work are always hidden. With it off, paid channels show a padlock.
- **Channel logos** don't come from the satellite. After the channel check, the box downloads logos for the channels in its
  lists from the [picons project](https://github.com/picons/picons) (`plugin/logos_13e.txt` maps each Hot Bird channel to
  its logo file), then checks for new ones once a week. **Download channel logos** does the same on request, and
  **Copy logos from another box** copies them from another OpenPLi box on the network instead.
- `plugin/free_channels.txt` lists channels checked as free by hand; it's only used until the box has run its own check.

## Start-up picture
- Luma TV replaces OpenPLi's start-up picture (`/usr/share/bootlogo.mvi`) with its own. The original is kept as
  `bootlogo.mvi.openpli` and put back if **Luma TV settings > Screen and look > Luma TV start-up picture** is switched off.

## Screen
- Everything Luma TV draws stays about 5% in from the edges, so TVs that zoom in (overscan) don't cut off the banner, buttons or volume.
- **Fit to screen** (Home menu) shrinks the whole picture until a frame shows on all four edges. The best fix is still the
  TV's own setting: Picture size / Aspect ratio > Just Scan, Screen Fit, Full Pixel, 1:1 or Original.

## Updates
- When the box starts, when it's switched on from standby, and every 6 hours while it's on, it reads `version.json`
  from this repo. If there's a newer version it asks **Update now / Not now / Skip this version**, once live TV is
  showing (not over a menu). Nothing updates without asking.
- If the box isn't online yet (Wi-Fi still connecting), it tries again after 30 s, 1, 2, 5, 10 and 30 minutes.
  "Not now" waits until the next restart or 12 hours. What happened is written to `/tmp/lumatv.log`.
- **Menu > Setup > Luma TV**: check GitHub now, update from a USB stick, or turn the start-up check off.

## Releasing an update
1. Build the package: `tools/build_lumatv.py <version>` and put it in `releases/`.
2. Copy changed skin files into `skin/` and plugin files into `plugin/`.
3. Run `tools/make_manifest.py <version> "<notes shown on the TV>"`. It lists every file under `skin/` and `plugin/`
   with its SHA-256 in `version.json`:
   ```json
   {"src": "skin/skin.xml", "dest": "skin.xml", "base": "skin", "sha256": "..."}
   ```
   `base` is `skin` (`/usr/share/enigma2/LumaTV`) or `plugin` (the plugin's own folder).
   The box downloads and checks every file before it writes anything, and only writes inside those two folders.
4. Commit and push. Boxes ask about the update the next time they start.

## Layout
- `skin/skin.xml`: the Luma TV changes. It loads `skin_base.xml` (the full skin, inside the package) first, so anything defined here wins.
- `plugin/plugin.py`: Home menu, channel check, countries, logos, fit to screen and the updater (Python 2 and 3).
- `plugin/countries.json`: how free channels are sorted into countries and categories.
- `releases/`: full install packages.
- `tools/`: the scripts that build the package.

## Credits
Based on PLi-FullNightHD (PLi-HD1, based on Magic_HD_Shadow_MiniTV by Vali). Fonts: Roboto (SIL Open Font License).
