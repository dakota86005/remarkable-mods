# Cover studio

Makes real covers off the tablet with the tablet's own engine: the engine block of
`covers.qmd` (same prompts, request and SVG cleaning) runs against the sample
documents in `documents.json`, a local relay forwards its requests to the Claude
API, and every cover is rendered with Qt SVG at full size and at home-screen tile
size (290 px), with a contact sheet (`tiles.png`) and `index.html`.

    ANTHROPIC_API_KEY=... python3 apps/covers/studio/make.py /tmp/covers-studio            # 2.0: dealt covers, Claude draws
    python3 apps/covers/studio/make.py /tmp/covers-studio --mode quick                     # 2.0: dealt covers, built-in motifs, no API
    python3 apps/covers/studio/make.py /tmp/covers-studio --mock --mode both   # no API, harness samples

Options: `--mode draw|quick|custom|plate|both` (custom and plate are the 1.x whole-cover modes), `--layout` and `--style` to fix
the layout or drawing style, `--only garden,birds`, `--model`, `--effort`,
`--pack <id>` and `--pack-dir <folder>` (try a pack under development), `--timeout <s>`,
`--dump <dir>` (write each request out instead of calling the API) and `--replies <dir>`
(answer each request with `<dir>/<doc>-<mode>/reply.json`; a draw reply is `{title, subject, note, svg}` with the drawing on a 1000 x 1100 canvas).
Requests and raw responses are kept in `<out>/requests/`. Plates are placeholders.
