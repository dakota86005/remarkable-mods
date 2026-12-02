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
| `id` | the folder name, which is what counts: lowercase letters, digits, `-`, `_` or `.` (other folders are skipped) |
| `name` | shown in the menu as "Cover style: <name>" |
| `description` | one line, for people |
| `taste` | paragraph of the system prompt: who the owner is and what this pack should feel like |
| `palette` | paragraph of the system prompt: the colours, written for Gallery 3 (large flat areas, no fine gradients) |
| `custom` | the "Draw a custom cover" recipe, a string or a list of lines; starts with `Mode: custom.` A pack needs `taste` or `custom`, or it is not listed |
| `plate` | optional sentence added to the plate-mode brief |
| `variants` | optional `{"label": "cloth colour", "values": [...]}`: each document gets one value (by its id) so a grid of covers doesn't come back all the same; custom covers only |
| `plates` | `"shared"` (Covers' plates folder, then Nave's), `"own"` (this pack's `plates/`, with a `plates.json` made by `refresh-plates.sh <dir>`), or `"none"` (custom covers only) |

The engine supplies everything packs share: the device and home-screen size, the
bold title rules and title fitter, the SVG Tiny rules, how to read the document,
and the reply format. Keep pack text to look and feel.

If the chosen pack is missing or its pack.json does not parse, Covers falls back to
`southwest`, then to any other installed pack, and logs it in `log.txt`.

## A pack package

`packages/covers-pack-<id>/`:

- `pkg.json`: `{"pkgname": "covers-pack-<id>", "pkgver": "1.0.0", "pkgrel": 0, "pkgdesc": "...", "license": "custom", "url": "...", "depends": ["covers>=1.3.0"]}`
- `files/home/root/.local/share/covers/packs/<id>/pack.json` (and `plates/` if any)
- `post-install` and `post-upgrade`: `sh /home/root/.local/share/covers/refresh-packs.sh >/dev/null 2>&1 || true` (plus `refresh-plates.sh /home/root/.local/share/covers/packs/<id>/plates` for own plates), then `@RESTART@` and `exit 0`
- `post-deinstall`: the same refresh-packs line, then `@RESTART@` and `exit 0`

Try a pack before shipping it with the studio:

    python3 apps/covers/studio/make.py /tmp/studio --pack <id> --pack-dir path/to/<id> --dump /tmp/req

## Worked example

`examples/spring/pack.json` is a complete Spring garden pack (pressed Sonoran wildflowers on a soft board,
no plates). To ship it: copy it to `packages/covers-pack-spring/files/home/root/.local/share/covers/packs/spring/`,
add `pkg.json` (`"depends": ["covers>=1.3.0"]`) and the scripts above, test it in the studio, then sign only it:

    python3 build_repo.py --key /mnt/project-files/vellum-repo-signing/dakota-mods.rsa --only covers-pack-spring
    python3 verify_repo.py

Checklist (from the Southwestern studio rounds): a plain light title label with exact geometry; 8 to 15 soft
named colours; `variants` so a grid isn't all one colour; concrete subjects and the clichés to avoid; main shapes
readable at 290 px and no small text; `tiles.png` in the studio reads at a glance.

Longer guide: https://claude.ai/artifact/SmJtn64oE6HYQ4DpVWxQwt
