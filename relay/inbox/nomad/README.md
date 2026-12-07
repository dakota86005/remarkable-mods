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

| file | what |
| --- | --- |
| `note.js` | reads the `.note` container: pages, TOTALPATH, RECOGNTEXT |
| `strokes.js` | decodes TOTALPATH strokes, bakes the Nomad's mask erasers |
| `page.js` | builds the v6 page (Nomad + Mine layers), `mergePage` swaps the Nomad layer |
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
