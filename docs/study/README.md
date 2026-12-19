# Wide Margin

A free web page that turns cramped two-column papers into one readable column
with a wide dotted, lined or grid margin for handwritten notes, sized for
reMarkable, Kindle Scribe, Supernote, Boox or paper.

Served by GitHub Pages at `https://dakota86005.github.io/remarkable-mods/study/`.

- Everything runs in the browser. There is no server and nothing is uploaded.
- Output is vector: each slice is the original page drawn under a clip (one
  Form XObject per source page), so text stays sharp and selectable and the file
  stays about the size of the original.
- Columns, wide figures and tables, running headers and page numbers are found
  from pdf.js text positions plus a small render of each page (for figures and
  drawings). Scanned pages with no text layer are read from the render alone.
- The PDF's bookmarks are carried over.

Files:

| File | What |
|---|---|
| `study-core.js` | The converter. Runs in the browser and in Node (the mail relay's `#study` tag uses it too). |
| `app.js`, `index.html`, `style.css` | The page. |
| `vendor/` | pdf.js 6.5.438 (Apache-2.0) and pdf-lib 1.17.1 (MIT), copied from npm so the page loads nothing from other sites. |

Try it locally: `python3 -m http.server -d docs` and open `http://localhost:8000/study/`.
