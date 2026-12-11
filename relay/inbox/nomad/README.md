# Paper Nomad

Keeps a **Nomad** folder on the reMarkable in step with the notebooks on a
Supernote Nomad. The Nomad syncs to Supernote Cloud as usual; this service on
the droplet looks there every few minutes and writes changed notebooks into the
reMarkable cloud as **real reMarkable ink**, not PDFs. Converted pages can be
erased, selected and searched like anything written on the Paper Pro, and they
show up in Paper Notes / Ask.

Each page has two layers:

- **Nomad**: the Nomad's strokes. Replaced when the notebook changes on the Nomad.
- **Mine**: empty and selected, so whatever you write on the reMarkable lands
  here and is never touched by an update. Any other layer you add is kept too.

New Nomad notebooks become new reMarkable notebooks with the same name, in
`Nomad/` with the Nomad's subfolders mirrored. New pages are added at the end.
Renames, moves and deletes on the reMarkable are left alone, and a notebook in
the reMarkable trash is no longer updated. Nothing is deleted on either side.
Only Nomad (N6) notebooks are converted.

TOTALPATH is append-only: lasso-deleted, cleared and erased strokes stay in it.
The Nomad also stores a picture of each layer, and that picture is what the page
really shows, so a stroke point is kept only where the picture has ink (grown
by 6 px). Pages without a readable picture fall back to replaying the erasers.

| file | what |
| --- | --- |
| `note.js` | reads the `.note` container: pages, TOTALPATH, RECOGNTEXT, layer pictures |
| `bitmap.js` | decodes a layer's RATTA_RLE picture into an ink mask |
| `strokes.js` | decodes TOTALPATH strokes (pens, lasso paths, title boxes, shapes); keeps what the page picture still shows, or bakes the mask erasers when there's no picture |
| `page.js` | builds the v6 page (Nomad writing at 1.25x real size, centred; Nomad + Mine layers; titles as gray shading under the writing; per-pen widths), `mergePage` swaps the Nomad layer |
| `toc.js` | Nomad headings → betterToc entries in `<doc>/toc.rm` (only `toc:nomad-…` entries are ours; the rest is left alone) |
| `convert.js` | `.note` → pages with stable ids (uuid5 of file id + page id) |
| `supernote.js` | small Supernote Cloud client (unofficial web API) |
| `sync.js` | one pass: list, download changed, write to the reMarkable cloud |
| `main.js` | the service loop (every `POLL_MINUTES`, backs off on errors) |
| `deploy/install.sh` | asks for the Supernote login, writes `/etc/paper-nomad/env`, starts `paper-nomad` |

The Nomad's own recognised text is kept per notebook in
`/var/lib/paper-nomad/text/` for later use (search, training labels).

Install or change the Supernote login (on the droplet, as root):

    bash /opt/paper-inbox/relay/inbox/nomad/deploy/install.sh

Logs: `journalctl -u paper-nomad -f`. Tests: `node --test test/nomad.test.mjs`.

`relay/nomad/` holds the first Python prototype (same output, byte for byte).
