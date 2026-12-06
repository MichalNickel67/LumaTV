# Luma TV logo pack (Hot Bird 13°E)

This branch holds the channel logos that Luma TV boxes download. The box reads `pack.json`, downloads
`lumatv-logos-13e.tar.gz`, checks it against the SHA-256 in `pack.json`, and writes each logo as
`<service reference>.png` in the picon folder.

- `index.txt` (inside the archive) maps each channel (`SID_TSID_ONID_NAMESPACE`) to a logo name.
- `logos/<name>.png`: every logo on a 220 x 132 rounded tile, light or dark to suit the logo, so logos keep
  their shape and dark logos stay readable on Luma TV's dark screens.

Built by `tools/make_logo_pack.py` on the `main` branch:

    tools/make_logo_pack.py <picons logos folder> <picons build-source/srp.index> <output folder>

## Credits
The logos come from the [picons project](https://github.com/picons/picons), which is distributed under the
GPL-3.0 licence. Channel logos and names are trademarks of their owners.
