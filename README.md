# Luma TV

A modern TV-style interface for OpenPLi satellite boxes (Zgemma H9S / H11S), with a built-in updater.

## Install
- **From GitHub (box on the network):** in OpenWebif, or with `opkg install`, install
  `https://raw.githubusercontent.com/MichalNickel67/LumaTV/main/releases/lumatv_1.2.0_all.ipk`
- **From a USB stick:** copy the `.ipk` file from `releases/` onto the stick as it is (don't unzip it), plug it in, then
  **Menu > Setup > Luma TV > Update from USB stick** (or `opkg install /media/usb/<file>.ipk` the first time).
- Switch it on: **Menu > Setup > System > GUI Settings > GUI Skin > LumaTV**.

## Menus
- **MENU** opens the Luma TV Home menu: Channels, TV guide, Recordings, Timers, Luma TV settings, All settings, Standby / restart. Press MENU again for the full OpenPLi menu.
- **Channel list colour buttons**: Red Countries, Green All, Yellow show/hide paid channels, Blue Favourites.
- **Luma TV settings** are split into Channels, Updates and About.

## Channels
- **Countries and categories** come from `plugin/catalog.json` (each channel checked as free on this dish). They're built as normal channel lists, so P+/P- zapping works inside a category.
- **Hide locked (paid) channels** (on by default): locked channels disappear from the All, Satellites and Provider lists. Switch it in **Menu > Setup > Luma TV**. With it off, locked channels show a padlock in the list.
- `plugin/free_channels.txt` lists channels checked as free on this dish, so they're never hidden.

## Updates
- When the box starts it reads `version.json` from this repo. If there's a newer version it asks
  **Update now / Not now / Skip this version**. Nothing updates without asking.
- **Menu > Setup > Luma TV**: check GitHub now, update from a USB stick, or turn the start-up check off.

## Releasing an update
1. Commit the changed files, for example `skin/skin.xml`.
2. Bump `version` in `version.json` and list every changed file with its SHA-256:
   ```json
   {"src": "skin/skin.xml", "dest": "skin.xml", "base": "skin", "sha256": "..."}
   ```
   `base` is `skin` (`/usr/share/enigma2/LumaTV`) or `plugin` (the updater's own folder).
   The box downloads and checks every file before it writes anything, and only writes inside those two folders.
3. For big changes, build a new package with `tools/build_lumatv.py <version>` and add it to `releases/`.

## Layout
- `skin/skin.xml`: the Luma TV changes. It loads `skin_base.xml` (the full skin, inside the package) first, so anything defined here wins.
- `plugin/plugin.py`: the updater (Python 2 and 3).
- `releases/`: full install packages.
- `tools/`: the scripts that build the package.

## Credits
Based on PLi-FullNightHD (PLi-HD1, based on Magic_HD_Shadow_MiniTV by Vali). Fonts: Roboto (SIL Open Font License).
