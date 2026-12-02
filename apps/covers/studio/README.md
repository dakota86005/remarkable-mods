# Cover studio

Makes real covers off the tablet with the tablet's own engine: the engine block of
`covers.qmd` (same prompts, request and SVG cleaning) runs against the sample
documents in `documents.json`, a local relay forwards its requests to the Claude
API, and every cover is rendered with Qt SVG at full size and at home-screen tile
size (290 px), with a contact sheet (`tiles.png`) and `index.html`.

    ANTHROPIC_API_KEY=... python3 apps/covers/studio/make.py /tmp/covers-studio --mode custom
    python3 apps/covers/studio/make.py /tmp/covers-studio --mock --mode both   # no API, harness samples

Options: `--mode custom|plate|both`, `--only garden,birds`, `--model`, `--effort`,
`--pack <id>` and `--pack-dir <folder>` (try a pack under development), `--timeout <s>`,
`--dump <dir>` (write each request out instead of calling the API) and `--replies <dir>`
(answer each request with `<dir>/<doc>-<mode>/reply.json`).
Requests and raw responses are kept in `<out>/requests/`. Plates are placeholders.
