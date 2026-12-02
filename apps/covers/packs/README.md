# Cover packs

A cover pack is a theme for Covers: the taste, palette and drawing recipe Claude
follows, and optionally its own painted plates. Covers ships one pack,
**Southwestern field journal** (`southwest`). More packs install as their own
Vellum packages, and **Cover style** in the selection menu switches between them.
A cover keeps the pack it was made with ("Try the cover again" reuses it).

## Files on the tablet

    /home/root/.local/share/covers/packs/<id>/pack.json
    /home/root/.local/share/covers/packs/<id>/plates/        (only for "plates": "own")
    /home/root/.local/share/covers/packs/packs.json          (made by refresh-packs.sh)

## pack.json

| key | what it is |
|---|---|
| `id` | folder name, lowercase, no spaces |
| `name` | shown in the menu as "Cover style: <name>" |
| `description` | one line, for people |
| `taste` | paragraph of the system prompt: who the owner is and what this pack should feel like |
| `palette` | paragraph of the system prompt: the colours, written for Gallery 3 (large flat areas, no fine gradients) |
| `custom` | the "Draw a custom cover" recipe, a string or a list of lines; starts with `Mode: custom.` |
| `plate` | optional sentence added to the plate-mode brief |
| `variants` | optional `{"label": "cloth colour", "values": [...]}`: each document gets one value (by its id) so a grid of covers doesn't come back all the same |
| `plates` | `"shared"` (Covers' plates folder, then Nave's), `"own"` (this pack's `plates/`, with a `plates.json` made by `refresh-plates.sh <dir>`), or `"none"` (custom covers only) |

The engine supplies everything packs share: the device and home-screen size, the
bold title rules and title fitter, the SVG Tiny rules, how to read the document,
and the reply format. Keep pack text to look and feel.

## A pack package

`packages/covers-pack-<id>/`:

- `pkg.json`: `{"pkgname": "covers-pack-<id>", "pkgver": "1.0.0", "pkgrel": 0, "pkgdesc": "...", "license": "custom", "url": "...", "depends": ["covers"]}`
- `files/home/root/.local/share/covers/packs/<id>/pack.json` (and `plates/` if any)
- `post-install` and `post-upgrade`: `sh /home/root/.local/share/covers/refresh-packs.sh >/dev/null 2>&1 || true` (plus `refresh-plates.sh /home/root/.local/share/covers/packs/<id>/plates` for own plates), then `exit 0`
- `post-deinstall`: the same refresh-packs line, then `exit 0`

Try a pack before shipping it with the studio:

    python3 apps/covers/studio/make.py /tmp/studio --pack <id> --pack-dir path/to/<id> --dump /tmp/req
