# Architecture: how Ocotillo could understand the notebooks

This compares the ways to build the features in `03` and `05`, measured against what the Paper Pro can actually do. Timings come from `bench/REPORT.md` (x86 measured, A53 estimated at 6–9× slower) and from the real-data checks in `01`. Nothing here is a commitment to build; it is the map for deciding.

## 1. The shape of the problem

```
 pen ──► .rm v6 scene (strokes, CRDT ids)          ◄── authoritative: the ink
              │ synced
              ▼
     reMarkable cloud recogniser (Connect)
              │ delta, ~11 min after the last stroke (measured once)
              ▼
     rm-search-index.db  (FTS5; text + wordStrokes per page)   ◄── xochitl owns it, we only read it
              │ snapshot copy
              ▼
     Ocotillo derived index  (clean tokens, fuzzy vocabulary, marks, statistics, vectors)
              │
              ▼
     QML surfaces: Register, concordance, contents, loose ends, margin, almanac
```

Three facts from `01` shape every option:

1. **The text arrives from the cloud, late and imperfect.** About 11 minutes in the one measurement, with no confidence scores and no alternative readings. Any design must show "not yet read" honestly and tolerate misreadings.
2. **The ink is the truth, and it is fully reachable.** 98–100% of `wordStrokes` ids resolve to strokes in the `.rm` files, so every result can be drawn as the writer's own ink and opened at the exact word.
3. **Ids are not stable.** A lasso move deletes and re-creates strokes with new ids, a partial erase splits strokes, and a duplicated page reuses the *same* ids under a new `pageId`. Keys are always `(pageId, strokeId)`, and missing ids are normal until the next re-index.

## 2. The hardware budget

| Resource | What we have | What the work needs |
|---|---|---|
| CPU | 4 × Cortex-A53, about 1.8 GHz, no `sdot` | Search: milliseconds. Nightly derived index: seconds. |
| RAM | about 1.2 GB free beside xochitl (measured) | 10–60 MB for the helper, including a static embedding model |
| Disk | about 45 GB free | 30–100 MB derived index plus a snapshot of the native db |
| Battery | about 19.4 Wh | < 0.1% for a nightly pass; LLM work only while charging |
| Network | Wi-Fi, often asleep; DNS not ready for a few seconds after wake (seen in the journal) | Nothing in the core design needs it |

## 3. Options compared

Latencies are estimated for the A53 at a 20k-page library. Dakota's library today is about 50 indexed pages, so real latencies are far lower.

| Option | Query latency | Offline | Battery | Storage | Firmware risk | Privacy | Verdict |
|---|---|---|---|---|---|---|---|
| **A. Query the native FTS directly** | 2–40 ms; 160–250 ms for 2-letter prefixes | Yes | ~0 | 0 | Schema drift; read locks can block xochitl's writes | Local | Fine for a probe, wrong for a product: punctuation-sticky tokens, no fuzziness, and lock contention with xochitl |
| **B. Snapshot + derived index** | 2–11 ms, fuzzy included | Yes | ~0 | 30–90 MB | Low: everything rebuilds in about 30 s | Local | **The foundation.** Fixes tokenisation, adds fuzzy recall (0.87 → 0.98 at 20% noise) |
| **C. Local statistics** (TF-IDF, log-odds, bursts, collocations) | ≤ 50 ms | Yes | ~0 | < 10 MB | None | Local | **Powers the Register, heads, fingerprints and echoes** |
| **D0. Concept lexicon** (abbreviations, synonyms, brands → concepts with parents) | < 0.1 ms per page | Yes | ~0 | < 1 MB | None | Local | **The main lever for linking** (`09`): P@1 0.53 → 0.83 on synthetic clinical shorthand, and every link explains itself |
| **D1. Static embeddings (potion-base-8M)** | 7–15 ms | Yes | ~0 | 15–40 MB | None | Local | **Worth adding beside the lexicon**: alone it scored below TF-IDF on realistic shorthand (0.49), but fused with the lexicon it keeps P@1 0.82 with no false friends |
| D2. Transformer embeddings on device (granite-small-r2, MiniLM, bge) | 0.3–1 s per page, overnight on the charger | Yes | about 0.1% a night incremental | +52 MB + ONNX Runtime | ONNX build to maintain | Local | Later, as an overnight "second reader": lexicon + granite is the best measured (P@1 0.92; 80% vs 48% of pages linked at 90% precision) |
| D3. Embeddings on a companion server | 50–300 ms round trip | Partly | Wi-Fi | Vectors only | Server to run | Leaves the tablet | Only if transformer-quality semantic search is wanted; the droplet is acceptable |
| E1. Small LLM on device (0.5–0.6B) | 20–35 s per page | Yes | 4–7% per 50 pages | 0.5 GB | llama.cpp to maintain | Local | **No.** Measured quality is poor: summaries were meta-commentary and task extraction returned nothing |
| E2. Claude API for questions, local retrieval | 2–10 s | No | Wi-Fi | 0 | API versions | Third party (Dakota approved cloud use, 2026-12-03) | **The right path for the Reference Desk and for titles/abstracts**, under a cent per question |
| E3. Home server with a 3–8B model | 5–30 s | LAN only | Wi-Fi | 0 | You run it | Your hardware | The private path for the Reference Desk, if it is ever wanted |
| F. Own recognition via Convert-to-text (JIIX) | n/a (batch) | No | Wi-Fi | Small | Private endpoint, may change | Same cloud as today | **Fallback** if the index stays stale; JIIX also carries per-word candidates |

## 4. Recommended stack

**One small native helper, run by AppLoad, plus QML surfaces.**

1. **The helper** is a static aarch64 C binary (SQLite amalgamation with FTS5, musl, built with `zig cc`). The benchmark version is 1.5 MB and returned identical results to x86 under qemu. A production helper is expected to stay under 3 MB and 20–60 MB of RAM. It does not use the tablet's libsqlite or glibc, so firmware updates cannot break it.
2. **Read the native db safely.**
   - Never hold a transaction on the live file. Copy it with the SQLite backup API in 256-page steps into `/home/root/.local/share/ocotillo/`. Each step holds a read lock for a few milliseconds, and the copy restarts itself if xochitl writes mid-way.
   - Trigger a snapshot when the file's mtime or the `generation` value changes, debounced, and at most every few minutes.
   - Discover table and column names from `sqlite_schema`, since firmware may change them.
   - Open our own copy with `immutable=1`. It is ours, so there is nothing to lock.
3. **Build the derived index incrementally**, keyed by `(pageId, hash(handwrittenText))`. A changed page costs about 1–2 ms. Contents:
   - a clean word index (`unicode61 remove_diacritics 2`, punctuation stripped), contentless;
   - a vocabulary table with a trigram index, for fuzzy expansion;
   - per page: word boxes, line structure and marks (underline, rule, checkbox, box, strike), computed from the `.rm` files with the rules verified in `01` §3;
   - statistics for the Register, heads, fingerprints and echoes;
   - later, concept tokens from the lexicon and potion vectors (`09`).
4. **Read geometry straight from the `.rm` files** at render time, for ink cuttings and the ochre wash. The helper parses v6 scenes. A C reader now exists in `helper/` (about 160 lines): it matches rmscene exactly on all 8,223 strokes of the real library and the Python prototype on every concordance hit, and parses a page in about 0.13 ms on the Mac. Missing ids are skipped quietly, and a page whose ids mostly fail to resolve is marked "being re-read".
5. **QML surfaces** talk to the helper over AppLoad's socket with newline-delimited JSON: `search`, `concordance`, `register`, `marks`, `page_geometry`, `status`. A working prototype of this backend is in `helper/`: `ocohelper` builds the derived index (words, written rows, ink boxes, vocabulary with a trigram index) and answers `status`, `concordance`, `search`, `page`, `contents`, `loose_ends` and `refresh` over the same SEQPACKET protocol as the Mods app's bridge. It also finds the writer's marks (underlines, strikes, boxes, checkboxes with tick state). On the synthetic library it matches the Python prototype word for word and mark for mark. At 5,040 pages a full build takes 1.6 s on x86 (about 10–14 s expected on the A53), a no-change check 18 ms, and queries 2–20 ms. All surfaces are typeset pages that open the source page; none of them edits a notebook.
6. **When to work:** on snapshot change, a few seconds at most. Anything longer (a full rebuild, the yearly Annual) waits for charging, read from `/sys/class/power_supply/*/status`.

### Word-to-stroke highlighting

Verified feasible. xochitl itself uses `wordStrokes` to highlight search hits inside a document (`PageSearchResultOverlayItem`), so the data is meant for exactly this. For our own surfaces (concordance strips, contents, loose ends), we draw the strokes ourselves from the `.rm` file, which is already proven in the mockups and on real ink. **Washing words on xochitl's own page view** is mapped in `08-page-view-hook.md`. xochitl already draws search highlights from `wordStrokes`, and its overlay has a colour mode, so the cheapest route is to recolour the stock highlight ochre and drive the stock per-page search when one of our surfaces opens a page. A custom overlay is needed only for washing one chosen occurrence or a whole line.

### Freshness

| Situation | What Ocotillo shows |
|---|---|
| Page written, not yet in the index | A small open circle ("not yet read") in the Register and on catalog cards. Search still finds the notebook by title. |
| Page edited after indexing | Words whose ids no longer resolve are left out of cuttings. If more than a quarter are missing, the page is marked "being re-read". |
| Index stale for days | The status page says so plainly, with the time of the last update decoded from `generation`. A "Read now" action can call `SearchIndexStatus.requestUpdate()` (experiment E5) once verified. |

## 5. Privacy and integrity

- **The native database and the notebooks are never written.** The helper opens the native db read-only and copies it; it writes only under its own folder. Deleting that folder removes Ocotillo's index completely, and every notebook behaves exactly as stock.
- **Nothing in the recommended stack leaves the tablet.** Recognised text already passes through reMarkable's cloud today; we add no new processor.
- **Every result is traceable to ink.** Every surface shows the writer's own strokes and opens the page at that word. Recognised text is only a finding aid and is never shown alone as if it were the note.
- **Cloud language models are acceptable.** Dakota confirmed (2026-12-03) that the tablet holds no HIPAA or patient data and that cloud processing is fine. The Reference Desk can therefore use the Claude API: local retrieval picks the pages, only those pages are sent, and the answer comes back as citations to ink. It stays an action Dakota takes, never something that runs by itself.

## 6. Maintenance across firmware updates

| Dependency | Risk | Mitigation |
|---|---|---|
| `rm-search-index.db` schema | Medium: columns or table name could change | Read the schema at startup; degrade to "index unavailable" rather than crash |
| `wordStrokes` encoding | Low–medium | Parser tolerates unknown runs; verified against real data on each firmware jump |
| `.rm` v6 format | Low (stable since 3.0) | Version check in the header; refuse unknown versions politely |
| xochitl QML for page-view highlights | High | Keep it a separate optional qmldiff; every other surface works without it |
| Cloud recognition (Connect) | Medium: subscription or protocol change | Ocotillo keeps working on whatever is already indexed; JIIX fallback (option F) |
| Our state | None | Lives in `/home/root/.local/share/ocotillo/`, survives updates, rebuilds in about 30 s |
