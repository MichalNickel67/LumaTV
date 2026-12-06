# Install Luma TV from a USB stick

Luma TV works on satellite boxes running **OpenPLi 8 or 9** (for example Zgemma H9S, H11S, H9 Combo, Vu+).
It adds the Luma TV look, the Home menu (MENU button), the TV guide, the channel check, countries with flags,
channel logos and updates from GitHub.

## What you need
- The box, connected to the TV and the satellite dish.
- A USB stick formatted as **FAT32** (most sticks are).
- The Luma TV package, one file ending in `.ipk`:
  https://github.com/MichalNickel67/LumaTV/raw/main/releases/lumatv_1.4.3_all.ipk
  (or the zip with these instructions: https://github.com/MichalNickel67/LumaTV/raw/main/releases/LumaTV-USB-install.zip)
  It can be a version or two behind. That's fine: once the box is online it offers the newest version and goes
  straight to it.
- **OpenPLi 8 only:** OpenPLi's free **Software management** plugin. OpenPLi 9 can install from a stick by itself;
  OpenPLi 8 needs this plugin for it, and a new or reset box doesn't have it. See the next section.

## OpenPLi 8 only: add Software management first (once per box)
To see which OpenPLi the box has: **Menu > Information > About**, the *Image* line (for example *Openpli 8.3-release*).
On OpenPLi 9 skip this section. On OpenPLi 8, without this plugin the box says *"No displayable files on this medium
found!"*, however the stick is set up.
1. Connect the box to the internet. A network cable is easiest, especially on a box whose only USB port holds the
   Wi-Fi adapter.
2. **Menu > Plugins > GREEN (Download plugins)**. Wait for the list.
3. Open **systemplugins**, choose **softwaremanager**, press **OK** and answer **Yes**.
4. When it's done, press **EXIT** to leave the list. It works straight away, no restart needed.

## Steps
1. **Put the package on the stick, at the top level.** Save or copy the `.ipk` file straight onto the USB stick: not
   inside a folder, and not inside the zip. (If you downloaded the zip, unzip it on your computer and copy just the
   `.ipk` file. Windows' *Extract All* puts it in a folder: copy the file, not the folder.) Don't rename it.
2. **Plug the stick into the box** while it is showing TV. OpenPLi shows *"... connected successfully. The following
   files were found"*: choose **Install extensions**.
   If nothing appears: **Menu > Plugins > Media scanner**, choose the USB stick, then **Install extensions**.
   If the box says *"No displayable files on this medium found!"*:
   - On OpenPLi 8, add **Software management** first (section above).
   - Otherwise the box can't see the `.ipk`: it's in a folder or still in the zip. Move the `.ipk` file to the top
     level of the stick (or rename its folder to `ipk`) and try again.
3. **Install it.** In the list, select the Luma TV package, press **OK** to tick it, then **GREEN (Install)**.
   Wait until it says *Done*, then press **EXIT**.
4. **Restart the TV interface:** **Menu > Standby / restart > Restart GUI** (on some boxes it's called *Restart enigma*).
5. **Switch to the Luma TV look.** About half a minute after the restart the box asks *"Switch to the Luma TV look
   now?"*: choose **Yes**. The picture restarts once more.
   (You can also do it yourself: **Menu > Setup > System > GUI settings > Skin > LumaTV**.)
6. **Done.** Press **MENU** for the Luma TV Home menu. The box offers to **check which channels work**: say yes. It
   tunes each channel once (about a second each), hides the ones that don't play, and sorts the rest into countries.
   **A new or reset box with no channels** offers to **search for channels** instead: say yes. It finds which satellite
   the dish points at, searches it (a few minutes), then offers the check. Any time later: **Luma TV settings > Channels >
   Search for channels**. (Luma TV can update itself to the version with this once the box is online.)

The start-up picture shows the Luma TV version in the bottom right corner.

## Updates
- When a new version is on GitHub, the box asks **Update now / Not now / Skip this version** after it starts, once TV
  is showing. Nothing updates without asking. You can also check: **Luma TV settings > Updates > Check for updates now**.
- An update always goes straight to the newest version, however many you've missed - one update, not one per version.
- Without the internet: copy a newer `.ipk` onto a stick and use **Luma TV settings > Updates > Update from USB stick**.

## Good to know
- Luma TV adds its own country lists; your existing channel lists stay. Channels that don't play are hidden, not
  deleted: **Luma TV settings > Channels > Hide paid channels** and **Hidden channels** bring them back.
- To go back to the old look: **Menu > Setup > System > GUI settings > Skin** and pick the old skin.
- To remove Luma TV completely: **Menu > Plugins > RED (Remove plugins)**, find `enigma2-plugin-skins-lumatv`,
  and remove it. Pick another skin first.
- Paid channels need a subscription from the broadcaster (a card or CI module, if your box has a card reader or CI
  slot). **Luma TV settings > Channels > Paid channels and subscriptions** shows what your box has. Luma TV doesn't
  support card sharing.

## For the curious: installing over the network
If you use FTP and SSH: copy the `.ipk` to `/tmp` on the box, then run
`opkg install /tmp/lumatv_<version>_all.ipk` and restart the TV interface (`init 4; init 3`).
