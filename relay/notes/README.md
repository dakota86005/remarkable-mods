# Paper Notes: ask Claude about your reMarkable notes

A small read-only server on the droplet. Claude (claude.ai, the phone app,
the Mac app) adds it as a custom connector and can then search and read:

- **your handwriting**, using the text reMarkable's own cloud recognised (the
  same text the tablet's handwriting search uses);
- **the printed text of PDFs and ebooks**, read once with `pdftotext`;
- **what you highlighted** in them (from the `.rm` pages, with rmscene).

## Where the text comes from

reMarkable recognises handwriting in its cloud and sends the results only to
the tablet: an ordinary app login is refused by the search service
(`/search/v1/delta` answers 403; probe of 2026-12-04). So the **tablet sends
its own index** (`rm-search-index.db`, about 2 KB a page) to this server when
it changes. Every row carries the notebook and page ids, and the server matches
them to titles, folders and page numbers from the cloud library.

PDFs are downloaded one at a time into a temp folder, turned into text and
deleted. Only text is kept (`/var/lib/paper-notes/notes.db`). Nothing is ever
written to the reMarkable account.

## Asking from the tablet

The `paper-notes` package adds an **Ask** app to the tablet. It posts the
question to `POST /notes/ask` (same key as uploads) and the server runs Claude
(`claude-opus-5-5`, adaptive thinking, medium effort) over the read-only tools
below, then returns the answer and the documents it read. It needs a Claude API
key on the server: `bash relay/notes/deploy/set-claude-key.sh`. A question
usually costs a few cents to about 15 cents, more when Claude reads long PDFs.

## Tools Claude gets

| Tool | What it does |
|---|---|
| `search_notes` | Full-text search over handwriting, PDF text and highlights, plus title matches |
| `list_documents` | Filter by title words, folder, kind (notebook/pdf/epub) and how recent |
| `read_document` | A document page by page: printed text, your highlights, your handwriting on it |
| `recent_notes` | Handwriting written or changed in the last N days |
| `index_status` | What's indexed and when the tablet and cloud were last read |

## Install (droplet)

After this is on `main`:

```
cd /opt/paper-inbox && git pull --ff-only && bash relay/notes/deploy/install.sh
```

It installs `poppler-utils` and Caddy, reuses the inbox relay's reMarkable
login, makes an upload key and a secret connector path, opens ports 80/443 for
HTTPS on `<ip>.sslip.io`, and prints the connector URL and the tablet's key
(also kept in `/root/paper-notes.txt`). Highlights need the Daybook's rmscene
wheels (`relay/inbox/daybook/deploy/install.sh` installs them).

The connector URL contains a long random secret: anyone with the URL can read
the notes, so don't share it. To change it, edit `MCP_SECRET` in
`/etc/paper-notes/env` and `systemctl restart paper-notes`.

## HTTP

- `POST /notes/ingest` with `Authorization: Bearer <INGEST_KEY>`, body = the
  tablet's `rm-search-index.db` (optionally gzipped). The upload is a full
  snapshot: pages missing from it are dropped. Base64 of the gzip is accepted
  too (BusyBox wget, on the tablet, can't post binary).
- `POST /notes/ask` with the same key, JSON `{"question": "..."}` ->
  `{"answer", "sources": [{"document", "from", "to"}]}`.
- `POST /notes/mcp/<MCP_SECRET>`: MCP over Streamable HTTP (stateless, JSON).
- `GET /notes/health`.

## Tests

`npm test` (synthetic data only; uses `pdftotext` and `rmscene` when present).
