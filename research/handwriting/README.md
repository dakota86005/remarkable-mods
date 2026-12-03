# Handwriting intelligence for Ocotillo (research)

Research, experiments and design for turning the Paper Pro into *a notebook that understands what has been written inside it*. Started 2026-12-03. Nothing here is installed on the tablet or merged into a package.

**Start with `07-roadmap-and-recommendation.md`.**

| File | What it holds |
|---|---|
| `01-database-investigation.md` | What `rm-search-index.db` is, how text maps to words and strokes, latency, edits, recognition quality. Every finding is tagged verified, inferred or unknown. |
| `02-prior-art-and-idea-catalog.md` | Prior art (commonplace books, Luhmann, back matter, calm tech, HCI) and 56 feature ideas with sources. |
| `03-product-concepts.md` | Three experiences in detail (the Register, the Second Hand, Heads and the Almanac) plus the long-term Reference Desk. |
| `04-architecture.md` | Options compared (direct FTS, derived index, statistics, embeddings, LLMs, server, JIIX), the recommended stack, privacy and firmware maintenance. |
| `05-feature-scorecard.md` | Every candidate scored on usefulness, novelty, beauty, integration, feasibility, offline, battery and maintenance. |
| `06-limitations-and-future-experiments.md` | What this research could not settle, and ten sized experiments. |
| `07-roadmap-and-recommendation.md` | What to build first, what needs more experiments, what not to build. |
| `08-page-view-hook.md` | Where xochitl draws search highlights on a page, and three ways Ocotillo could light words there. |
| `09-note-linking.md` | Linking related notes (the ASCVD question): a concept lexicon beats a small model; measured results, the real-library check, how a link should appear. |
| `helper/` | C prototype of the on-tablet helper: v6 `.rm` reader, Ocotillo's own index (words, rows, marks, notebook names), queries, an AppLoad backend, a concept layer (where each idea was written; explained related pages), errata, and the Register (a back-of-book index). Matches the Python prototype word for word, mark for mark and link for link. |
| `app/` | **Ink**, a research AppLoad app on the helper: the Register (a typeset index with a thumb index), loose ends, contents, Heads (with an echo from a year ago), the Almanac, errata, a catalog card per notebook, concordance and concept pages, drawn from your strokes, with explained "cf." slips; tap any written word, or "turn to page N" when xochitl lets Ink open it. Desktop-rendered screens in `app/shots/`. Not installed. |
| `mockups/` | `Mock.qml` (21 screens) and `render.py`; rendered shots in `mockups/shots/` at 1620×2160. |
| `lab/` | Synthetic library generator, the prototype index (`ocotillo_index.py`), the real-ink verifier and page debugger. |
| `linking/` | Synthetic eval set, scripts and results for `09`. |
| `bench/` | Feasibility benchmarks and `REPORT.md`: FTS, fuzzy search, statistics, embeddings, LLMs, energy, and the static aarch64 helper source. |

## Ground rules followed

- The native database and the notebooks were only ever read. The edit experiments used a disposable notebook Dakota wrote for the purpose.
- No real note text is in this directory. Every mockup and test uses a synthetic library shaped like the real schema. Real-ink checks printed aggregate numbers only; their proof images stayed on Dakota's Mac.

## Reproducing the mockups

```
cd lab
python3 synth_corpus.py out            # synthetic library + FTS db + page renders
python3 export_mock_data.py out ../mockups/assets
cd ../mockups && python3 render.py     # needs PySide6; writes shots/
```
