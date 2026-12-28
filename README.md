# remarkable-mods

Dakota's personal mods for the reMarkable Paper Pro (firmware 3.29), packaged as
a small [Vellum](https://github.com/vellum-dev/vellum)-compatible apk repository.
They install, update and uninstall through Vellum, so they show up in reManager's
**Installed** and **Updates** lists next to the official mods.

This is a personal repository. It is not part of the official Vellum package index.

| Package | Version | What it does |
|---|---|---|
| `nave` | 4.2.1 | Two-column home screen for My files and every folder in it: a folder aisle, progress bars, a random watercolor plate and an Inbox page for mailed PDFs and EPUBs |
| `field-weather` | 4.0.0 | Current weather in the home screen header |
| `note-links` | 2.0.1 | Links and spot tags between notebook pages, with backlinks and a links graph |
| `hide-home-logo` | 2.0.0 | Hides the reMarkable wordmark in the home header |
| `system-info` | 1.0.0 | System panel in the home menu |
| `up-next` | 1.0.0 | Your next calendar event in the home header, from an .ics link, with a saved copy for offline |
| `covers` | 2.1.0 | Covers for your documents in the file grid: the tablet deals each one a layout, a colour and a subject and sets the title; Claude draws the picture when you ask |
| `sync-now` | 1.0.0 | **Sync now** row in the swipe-down control center: tap it to sync with the cloud right away |
| `mod-updater` | 1.0.0 | **Mods**, an AppLoad app to browse, install, update and remove mods on the tablet (this repo and the official Vellum repo) |
| `ynab` | 1.5.0 | YNAB app for AppLoad: your plan as a paper ledger; assign, move money, add (splits too), approve, reconcile and schedule from the tablet, offline too, with five yearly reports and a painted month cover |
| `sudoku` | 1.2.1 | Sudoku app for AppLoad: puzzles made on the tablet, handwriting read on the device |
| `paper-notes` | 1.0.2 | **Ask**, an AppLoad app: ask Claude about your handwriting, PDFs and highlights, answered with the pages it read (needs your Paper Notes server) |
| `ocotillo-screens` | 1.0.0 | Ocotillo branding for the powered off, restarting, out of battery and loading screens, without touching the system partition |
| `ocotillo-split` | 0.2.5 | **Test build.** Split screen: a tab on the right edge opens the document you had open before beside the one you're in (side by side in landscape, stacked in portrait); the x on the divider goes back to one |
| `ocotillo-smooth-pan` | 0.2.0 | Smoother PDF panning: new tiles reach the screen 8x more often while you pan, smaller PDF tiles, a short glide after a two-finger pan, and a native cache (`native/ocotillo-pdf-cache`) that serves repeat PDF draws from memory. The native part loads only on firmware 3.29.1.0 |

The home screen and notebook mods depend on `qt-resource-rebuilder` from the official Vellum repo, and are limited to
`remarkable-os>=3.29 <3.30`. After an install, upgrade or removal, the reMarkable UI restarts once by itself.

`sudoku` and `ynab` are different: they are AppLoad apps, not patches, so they need AppLoad, are not tied to a
firmware version, and are not part of `setup.sh`. Install one with `vellum add sudoku@dakota` (or `ynab@dakota`, or
from the Mods app), then open AppLoad and tap **Reload**. No restart happens on install. `vellum purge sudoku` also
deletes the saved puzzle; `vellum purge ynab` also deletes the YNAB token and the saved copy of your plan.

## One-time setup on the tablet

1. In reManager, open **Settings › Connection** and turn **Download through reManager** off.
   reManager's download mode only fetches from the official server, so updates to these mods
   would fail with it on. Your tablet then downloads over its own Wi-Fi.
2. Open reManager's terminal (or SSH into the tablet) and run:

   ```sh
   wget -qO- https://dakota86005.github.io/remarkable-mods/setup.sh | sh
   ```

   This adds the repo and its signing key to Vellum, then installs all five mods.
   Mods you had copied in by hand are replaced by the packaged copies in the same place.
   Use `sh setup.sh --repo-only` to add the repo without installing anything.

From then on:
- **Update:** reManager › Updates, like any other mod.
- **Remove:** reManager › Installed › the mod › Uninstall (or `vellum del nave`).
  `vellum purge <mod>` also removes the mod's saved data (weather reading, Nave progress choices,
  System info settings, the noteLinks index). Links stored inside your notebooks are never removed.
- **Add one later:** `vellum add <name>@dakota`.

These mods don't appear on reManager's Discover or Search pages, which show only the official catalog.

The `@dakota` tag pins them to this repo, so an official package with the same name can't replace them.

## Mods app (no terminal needed after this)

Install it once from reManager's terminal, then open AppLoad, tap **Reload** and tap **Mods**:

```sh
vellum add mod-updater@dakota
```

- **Installed** lists everything Vellum installed, with the ones that have updates first. *Update all* runs `vellum upgrade`.
- **Discover** lists every mod in this repo and in the official Vellum repo that isn't installed yet. Mods made for other
  reMarkable versions are hidden (tap *Show … for other versions* at the bottom to see them).
- Tap a mod for details, *Install*, *Update*, *Remove* or *Remove with data* (`vellum purge`).
- *Check now* runs `vellum update` and refreshes both lists. Mods checks by itself when the lists are more than 6 hours old.

Changes run as their own systemd unit, not inside the reMarkable UI, so when a mod restarts the UI after installing
(which closes Mods), the install still finishes. Open Mods again to see how it went. The app's source is in
`apps/mod-updater/` (`build.sh` rebuilds it into `packages/mod-updater/`).

## Ocotillo screens

`ocotillo-screens` swaps the stock reMarkable screens for Ocotillo plates. Nothing on the system partition is written:

- **Powered off, restarting, out of battery:** each time xovi starts (`/home/root/xovi/start`, which tripletap runs),
  `scripts/pre-start/ocotillo-screens.sh` copies the plates from `/home/root/.local/share/ocotillo/screens/` into RAM
  (`/run/ocotillo-screens`) and bind-mounts each one over its file in `/usr/share/remarkable/`. Without xovi running
  (stock mode, or a fresh boot before you triple-press) you see the stock screens.
- **Loading screen:** `ocotilloScreens.qmd` points xochitl's boot splash (`BootSplashProgressWindow.qml`) at our
  `starting.png`. It only shows when xochitl starts with xovi, so not on a cold boot (tripletap starts xovi by hand).
- **Not changed:** the first seconds after power on, which are drawn by the signed bootloader, and the sleep screen,
  which `randomSleepScreen` already rotates from `/home/root/sleepScreens/` (drop an Ocotillo plate in there).

New art is a package update with new PNGs (1620 x 2160). `sh /home/root/.local/share/ocotillo/screens/bind.sh off`
puts the stock screens back until the next xovi start; uninstalling does the same for good.

## Nave (home screen)

`nave` turns My files (portrait, grid view) into two columns. On the left, the **aisle**: the weekday and date,
your top-level folders with their counts, and a watercolor plate with its caption. On the right, the documents as
three columns of covers with serif titles and an optional progress bar (select documents, then **More › Progress
bar**).

- **Every folder** gets the same page. The aisle stays put and marks the folder you are in; the path
  (MY FILES › … › HERE) runs over the grid and each step takes you back to its level; the folder's own subfolders
  sit on a shelf above its documents; *‹ back* beside the pills goes up one level.
- **Inbox.** When a folder named *Inbox* exists, an Inbox pill sits beside the stock search/+ pill. It opens
  *The Post*: each arrival as a slip with three suggested folders (learned on the tablet from where you filed
  before), and the aisle becomes a *File to* list. Mail arrives there from [Paper Inbox](#paper-inbox-email-to-the-tablet).
- **Manage a folder from the aisle:** at My files, long-press a folder on the left to select it (it turns white on
  ink); the stock selection bar then deletes, renames, moves, favourites or tags it.
- Favorites, Tags, Trash, list view and landscape stay stock.
- Plates: 420 × 720 PNGs on white in `/home/root/.local/share/homescreen/plates/` (a `name.txt` beside each sets
  its caption), then `sh /home/root/.local/share/homescreen/refresh-plates.sh`.

## YNAB (AppLoad app)

`ynab` shows your YNAB plan as a paper ledger: assign and move money, add, approve, clear and reconcile
transactions, scheduled transactions and targets, five reports for the year (Rain and river, Strata, Canal map,
Twelve petals, A year of days), and a month cover painted from your own plates
(`/home/root/.local/share/ynab/plates/01.png` … `12.png`, 1620 × 910, optional `captions.json`). Changes made
offline wait in an outbox and go out when Wi-Fi is back. Details and setup: [apps/ynab/README.md](apps/ynab/README.md).

## Up Next (calendar)

`up-next` puts the next event from one or more calendar feeds (.ics or webcal:// links) in the home header, to the
right of Field Weather. Tap it for its menu: the next few events, *Show in the header* (every day or weekdays only),
*Look ahead* (today, 3 days, a week), all-day events on or off, and the list of calendars. Add a link in the menu, or
append links, one per line, to `/home/root/.local/share/upnext/links.txt` (read and emptied the next time the menu
opens). The feed is read in a background thread and the next two months are saved in `cache.json`, so it keeps
showing your events without Wi-Fi. Links stay on the tablet. `vellum purge up-next` also deletes the saved links and copy.

## Covers (Claude-made document covers)

`covers` adds **Cover…** and *Original cover* to the selection bar's **More** menu in My files. The cover shows on
the document's tile in the grid in every folder; the document itself is never changed.

The tablet builds each cover itself. A dealer gives every document a **layout** (field journal, folio, banded, block
print, pattern cloth or quarter bound), a **cloth colour**, a **drawing style** and a **subject**, choosing what the
shelf has seen least so that neighbours never match, and it sets the title in EB Garamond as large as it fits. Claude
only draws the picture, and only when asked.

**Cover…** opens the cover desk: the cover as it will be, with the layout, colour and drawing style beside it. Tap a
choice to fix it (tap again to hand it back to the dealer), *Deal again* to reshuffle the rest.

- *Set this cover* needs no request and no Wi-Fi. It uses a built-in motif, one of your painted plates, or the drawing
  the cover already has, so changing layout or colour later is instant and free.
- *Draw it* asks Claude for a drawing (pen and wash on the paper layouts, cut paper anywhere). The last three drawings
  for a document are kept; *Earlier drawing* steps back through them.
- *Use for this whole folder* makes the choices the folder's look: new covers in it and in its subfolders keep that
  layout and stay in that colour's family.

While a drawing is on its way the tile is veiled and says so. Without Wi-Fi the request waits and goes out by itself
later; after 3 failed tries the tile stays as it was. Covers made by 1.x stay as they are until you cover them again.

Looks come in **cover packs**. Covers ships *Southwestern field journal* (about 80 Sonoran subjects); more packs
install as `covers-pack-<id>` packages and the desk switches between them. Pack format:
[apps/covers/packs/README.md](apps/covers/packs/README.md). Try covers off the tablet with the studio in
`apps/covers/studio/`. The built-in motifs are stand-ins until real plates replace them.

It calls the Claude API with your own key (subscription logins can't be used by a mod). Add it once:

```sh
echo 'sk-ant-...' > /home/root/.local/share/covers/api-key && chmod 600 /home/root/.local/share/covers/api-key
```

Sent to Claude, only when you tap *Draw it*: the document's name, kind, page count, author/title metadata, folder
name, what recent covers show, and the stock thumbnails of its first 3 pages. Plates: put portrait PNG/JPGs (optionally a
`name.txt` caption beside each) in `/home/root/.local/share/covers/plates/` and run `sh
/home/root/.local/share/covers/refresh-plates.sh`; with none there it uses Nave's plates. `settings.json` sets the
model (default `claude-opus-5-5`, effort `medium`, and `drawEffort` `high` for drawings since 2.1; `claude-sonnet-5-5` is cheaper). Covers are saved as
`<document id>.svg` next to `index.json` (drawings as `.a0` to `.a2`, folder looks in `series.json`); `log.txt` keeps the last errors. `vellum purge covers` deletes covers, key and
settings but keeps your plates. Test harness: `python3 apps/covers/harness/run.py /tmp/covers` (needs PySide6).

## Sync now (control center)

`sync-now` adds a **Sync now** row to the control center (swipe down from the top right), right under the Wi-Fi row.
Tap it and the tablet syncs with the reMarkable cloud straight away, using the same call as **Settings › Cloud ›
Check sync**: it checks the connection, waits for a full sync, then shows the result (for example *Sync completed*)
until you close the panel. The icon turns into the rotating arrow while it works. Install it with
`vellum add sync-now@dakota` or from the Mods app; the UI restarts once.

## Ask (Claude reads your notes)

`paper-notes` adds **Ask** to AppLoad: type a question ("what did I write about potassium?", "summarize the
AAFP depression article") and Claude answers from your own documents, naming the pages it used. It also keeps
your Paper Notes server up to date: every couple of minutes it checks the tablet's handwriting search index
(reMarkable's own recognised text, a small SQLite file) and sends it when it changed. Only text leaves the
tablet. The server side, which also gives Claude on your phone and Mac the same notes as a connector, is
[relay/notes](relay/notes/README.md). Uploader by hand: `sh /home/root/.local/share/paper-notes/upload.sh now`.
Updating the package follows a server move: if the tablet still points at an `sslip.io` address and that server
names a healthy `*.ts.net` replacement at `/notes/moved`, only the address in `config` changes. Network failures are
tried again for about a minute. Ask shows the last outcome under its suggestions; all of them are in
`/home/root/.local/share/paper-notes/move-result`.
Test harness: `python3 apps/ask/harness/run.py /tmp/ask` (needs PySide6).

## Paper Inbox (email to the tablet)

Email a PDF or EPUB to your `+paper` Gmail address and it lands in an **Inbox** folder on the tablet, ready to
file from Nave's Inbox page. The mail half is a small Node service on your own server that watches Gmail over
IMAP and uploads to the reMarkable cloud: see [relay/inbox/server/README.md](relay/inbox/server/README.md).
(An older Google Apps Script edition is still in [`relay/inbox`](relay/inbox/README.md), but reMarkable's cloud
refuses Google's servers, so use the server edition.) The tablet half is part of `nave`.

## Undo the setup
```sh
vellum del nave field-weather note-links hide-home-logo system-info   # plus any you added later, e.g. covers up-next ynab
sed -i '/dakota86005.github.io/d' /home/root/.vellum/etc/apk/repositories
rm /home/root/.vellum/etc/apk/keys/dakota-mods.rsa.pub
```

Reinstalling Vellum itself rewrites its repository list. If that happens, run the setup command again.

## Releasing a new version (maintainer)

1. Replace the file under `packages/<name>/files/...` and bump `pkgver` in `packages/<name>/pkg.json`
   (or `pkgrel` for a packaging-only change).
2. `python3 build_repo.py --key /path/to/dakota-mods.rsa --only <name>` rebuilds that package, keeps the others,
   and re-signs the index in `docs/aarch64/` (leave out `--only` to rebuild everything).
3. `python3 verify_repo.py` checks signatures, checksums and scripts.
4. Commit and push. GitHub Pages serves `docs/`.

The private signing key is never committed (`*.rsa` is in `.gitignore`).
`build_repo.py` needs Python 3 and the `cryptography` package and nothing else.

## Ocotillo split (test build)

`ocotillo-split` 0.2.5 is a test of split screen, to learn whether the stock document view can run twice.
Install with `vellum add ocotillo-split@dakota`; the UI restarts once.

1. Open a PDF, close it, then open a notebook. A small tab with two pages on it appears on the right edge.
2. Tap the tab. The PDF opens beside the notebook (side by side in landscape, stacked in portrait).
3. Write in both panes. A small pill floats on the divider: tap it for pen, eraser, select, undo, redo, rotate (stacked or side by side) and close split. A tool applies to both panes; undo and redo act on the pane you last wrote in or tapped. Drag the pill to move it.
4. Closing either document, or the x on the pill, goes back to one pane and the normal toolbar.

In 0.1.2 only the main pane's toolbar has tools; the beside pane's toolbar is left empty, because two stock toolbars sharing one tool list stalled the UI in 0.1.1.
Since 0.1.3 the toolbar moves to the top edge while stacked (left edge while side by side) so it keeps a length the stock toolbar is built for, and goes back when split ends. Rotating the tablet ends split.
If the UI stalls anyway, split mode exits by itself.

It logs every step with `[ocoSplit]`: `journalctl -u xochitl --since "10 min ago" | grep ocoSplit`.
Remove with `vellum del ocotillo-split`.
