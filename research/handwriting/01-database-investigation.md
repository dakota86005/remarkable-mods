# rm-search-index.db: database investigation

The investigation was read-only. Device: reMarkable Paper Pro, firmware 3.29.1.0, investigated 2026-12-03.

**Method.** All data came from copies:
- `scp` snapshots of the database and of every notebook's `.content`, `.metadata` and `.rm` files,
  taken over USB;
- `journalctl` reads;
- the xochitl binary's strings and its 632 extracted QML files on Dakota's Mac.

Nothing on the tablet was opened for writing, and xochitl was never restarted for this work. Real
note text never left Dakota's Mac. Only aggregate numbers are reported here.

Each finding is tagged **[V]** verified, **[I]** inferred (strong evidence, not directly observed) or
**[?]** unknown.

---

## 1. Where the data comes from

**The headline finding: the tablet does not recognise handwriting for search. reMarkable's cloud
does, and the tablet downloads the results.**

- **[V]** xochitl contains a cloud search-index client. Its source paths are
  `src/xofm/libs/search/cloud/{index_settings,index_retriever,index_retrieval_worker,sqlite_search_system}.cpp`,
  and it talks to endpoints `/search/v1/settings`, `/search/v1/error` and `/search/v1/…/delta`
  (host `eu.tectonic.remarkable.com`).
- **[V]** The protocol works by generations and deltas. The client stores a `generation` (table
  `generation`, a nanosecond timestamp), asks for `{base}/delta`, and gets a queue of *changes*. Each
  change is a page (`documentId`, `pageId`, `handwritten`, `authorMap`, `wordStrokes`), a document,
  a collection or a deletion. It applies them through `IndexUpdater::handlePageChange`,
  `handleDocumentChange`, `handleCollectionChange` and `handleDeletion`. These are log strings such as
  "received delta", "finished queue of delta w/latest=true (we're done)" and "already have latest
  generation".
- **[V]** It is gated on the Connect subscription:
  - Status enum `Ineligible / Eligible / InProgress / Completed / UpToDate / NotEnoughDiskSpace / Error`.
  - The Settings panel shows only when `UserInfo.isSubscribed`.
  - Without Connect, the search "Handwriting" filter shows a "noConnectHWS" empty state.
  - `xochitl.conf [Search]` has `HWS_Connect=true`. Dakota confirmed they pay for Connect.
- **[V]** There is no handwriting engine on the device for the index. The separate **Convert to text**
  feature (`RecognitionJob` → `POST /convert/v1/handwriting`, MyScript JIIX: `configuration.export.jiix.*`)
  is also a cloud call, made on demand. Note Links already uses it through
  `Recognizer.startSelectionToolJob()`.
- **[V]** In the *library* search, stock xochitl uses this table only to find **which documents and
  pages** match (`SELECT entryId, pageId, wordStrokes, locate_matching_tokens(...) ... WHERE search MATCH :ftsQuery`).
  Inside a document, it uses `wordStrokes` to **highlight the matching words on the page**
  (`accumulateHandwrittenHighlights`, `PageSearchResultOverlayItem`, log "Hws search yielded {} highlightable matches").
  `locate_matching_tokens` is a custom SQL function registered inside xochitl. It is not available to
  other readers.

### Recognition and indexing latency
- **[V]** On every start, xochitl sends an IndexSettings `Check` about 20 s in. That check failed in
  **every** instance in the 7-day journal (29 lines):
  - mostly `Network error 10` (an unspecified Qt network error);
  - otherwise `Host not found`, `Connecting timeout` or an abort.
  After the `searchIndexEnableTimer` fires, "IndexSettings got enabled" is logged regardless.
- **[V]** All three logged delta fetches failed with `Host not found`, each within about 50 ms to 5 s
  of Wi-Fi reassociating after sleep. The fetch runs on wake, before DNS is configured. Dakota's network
  is not blocking anything: `/etc/hosts` is stock, and the host resolves and answers ping in 28 ms.
- **[I]** Successful fetches are not logged at all, so the absence of success lines is not proof of
  failure. But the database file was unchanged across the whole observation window, and its 48 rows
  cover only 16 of 26 documents that contain ink.
- **[V] Measured latency: about 11 minutes.** The HWR Lab timeline (UTC, 2026-12-03):
  | Time | Event |
  |---|---|
  | 04:41:30 | Last stroke saved; the doc worker exits. |
  | 04:45:00 | Poll: 0 HWR Lab rows; `generation` and file mtime still from 03:52. |
  | 04:48:21 | xochitl stopped and started (systemd, by another task; not by this research). |
  | 04:49:15 | IndexSettings `Check` fails with error 10, as always; "got enabled" at 04:49:36. |
  | 04:51:33 | Time encoded by the new `generation` (ns): the server-side snapshot time. |
  | 04:52:34 | db rewritten in place: 80 KB → 90 KB, 48 → 51 rows, still no `-wal` file. |
  | 04:54:08 | Poll: all 3 pages indexed (197, 43 and 220 characters). |

  The text became searchable about **11 minutes after the last stroke and 4 minutes after a
  xochitl restart**. The restart is a confound: it may be what triggered the fetch. A successful
  delta fetch is **not logged** even here, so silence in the journal means nothing. The edit
  experiment (E4 in `06`) repeats the measurement without a restart.
- **[I]** The `generation` value is a nanosecond timestamp of the server's snapshot, so
  `generation` alone tells us how fresh the index is. The 48 rows before the experiment covered
  only 16 of 26 inked documents, so a large part of the library has never been indexed, or was
  indexed before ink was added.
- **[V] Can indexing be triggered on demand?** Partly. The QML type `SearchIndexStatus` (`import xofm.libs.search.ui`)
  exposes `requestUpdate()`, `requestReset()`, `forceUpToDate()`, `status`, `progress.percent` and
  `initialIndexCompleted`. The stock Settings › "Handwriting search" › Reset button calls
  `requestReset(); requestUpdate()`. An Ocotillo qmldiff could call `requestUpdate()` after Sync now
  (sync-now mod), or on a long-press of the Register's "waiting" box. **[?]** We can only ask for the
  delta; we can't make the cloud recognise a page sooner.

## 2. Schema

```sql
CREATE VIRTUAL TABLE search USING fts5(
  entryId, pageId, handwrittenText, authorMap UNINDEXED, wordStrokes UNINDEXED,
  digitalText, title, tags, type,
  tokenize="unicode61 categories 'L* M* N* Cf Co P* S*'");
-- shadow tables: search_data, search_idx, search_content (c0..c8), search_docsize, search_config(version=4)
CREATE TABLE generation (id INTEGER PRIMARY KEY, value INTEGER);   -- (42, 1796232654437241655)
CREATE TABLE version    (id INTEGER PRIMARY KEY, value INTEGER);   -- (42, 9)
```
- **[V]** `journal_mode=delete` (rollback journal, no WAL). Page size 4096 and 20 pages: 80 KB for 48
  pages. No other indexes or relationships. Keys are plain text UUIDs.
- **[V]** The tokenizer keeps punctuation and symbols as tokens (`P*`, `S*`). So `→`, `<`, `>` and
  `+` are searchable, and `K+` is a token.
- **[V]** Row types seen in the binary's SQL:
  - page rows: `entryId, pageId, handwrittenText, authorMap, wordStrokes, digitalText, tags, type`;
  - document/title rows: `entryId, title, tags, type`;
  - page-tag rows: `entryId, pageId, tags, type`.
  On this tablet, all 48 rows are `type=1` page rows, and `title` is always NULL.
- **[V]** Delete patterns: `DELETE FROM search WHERE entryId=:entryId AND pageId=:pageId AND type=:type`
  (page), and `... AND NOT type=:type` (a document's other rows). Page tags are preserved across page
  rewrites (`removePageButPreservePageTagsStr`).
- **[V]** Counts: 48 rows, 16 documents, 756 words; 7 rows also have `digitalText` (typed text on the page).

## 3. Mapping text to documents, pages, words and ink

- **[V]** One row per page. `entryId` is the document UUID (the name of the `.metadata`/`.content`
  file). `pageId` is the page UUID, which is the name of the page's `.rm` file and its id in
  `.content cPages.pages[].id`. To get a **page number**, look the page up in `.content cPages.pages`
  in `idx` order.
- **[V]** `handwrittenText` is plain UTF-8 **with line breaks preserved**, in the recogniser's reading
  order. Words are separated by single spaces.
- **[V]** `wordStrokes` has exactly one `|`-terminated entry per whitespace-separated word, **for all
  48 pages**. Each entry is a list of runs, `author:counter;count,`, so `1:20;6,` means strokes
  `(1,20)…(1,25)`.
- **[V]** These are the CRDT item ids of `Line` items in the page's `.rm` v6 scene, the same ids
  rmscene reports as `CrdtId(part1, part2)`. Join results on real files:
  - 4,459 of 4,552 referenced stroke ids (98.0%) exist in the current `.rm` files;
  - 738 of 756 words (97.6%) have every stroke present;
  - only one page falls short (57%), consistent with ink edited after the page was indexed.
- **[V]** Each word's box sits tightly on the handwritten word in reading order (checked visually on
  real pages, locally only). This is enough for **exact source highlighting and navigation**: draw the
  wash under exactly those strokes, scroll to the box, crop a strip. The mockups' ink cuttings are made
  this way.
- **[V] Known distortions in the recogniser's grouping:**
  1. Heading underlines and long rules are often folded into a nearby word, which inflates that
     word's box to the width of the rule.
  2. On a hand-drawn table, the vertical column lines were assigned to a word.
  3. A few marginal words stay unassigned.

  The prototype pulls rule-like strokes back out of words and treats them as marks. The test that
  works on real ink is: *long* (width > 4H, where H is the page's median word height), *flat relative
  to its own length* (height < max(0.5H, 0.2 × width), because hand-drawn rules drift), and *nearly
  straight* (ink length < 1.3 × width, so a cursive word never qualifies). The same test rotated finds
  vertical table rules.
- **[V] Mark detection on real pages** (48 pages, aggregates only, after three rounds of fixes):
  - a to-do page with 6 hand-drawn squares: all 6 found and correctly open (they are `☐` word tokens);
  - a hand-drawn table: 3 vertical rules and the header rule found, and the word boxes become tight;
  - a pen-test swatch page: no false checkboxes (earlier versions found up to 7);
  - totals across the library: 9 rules, 3 vrules, 3 underlines, 1 overline, 7 checkboxes.
  - **Still wrong:** one large empty drawn rectangle counts as a checkbox (needs a size cap); closed
    frames, lasso circles and curved arrows are still absorbed into word boxes.
- **[V] Rule of thumb from the rounds above:** a horizontal rule with words directly above *and*
  below, or one more than 3× wider than the words it covers, is a divider, not an underline.
- **[V]** Ink in **groups anchored to typed text** (pages that mix typing and handwriting) is
  positioned relative to the text layout. A plain reader that ignores anchors collapses it onto one
  spot. Geometry for those pages needs the text layout. The verifier skips them and counts them:
  **8 of 48 pages, 1,699 strokes**, which is a large share of the ink. Applying each group's
  `anchor_origin_x` and the `RootTextBlock` line positions should recover them (next fix).
- **[V]** `authorMap` was empty on every row. The `.rm` files do carry an `AuthorIdsBlock`:
  - 41 pages have one author;
  - 7 pages have 2–5 authors (pages that came from other devices or were copied).
  The author index is the `part1` of each CRDT id.

### Spatial reconstruction
- **[V]** Word → box works. **Text lines are not ink rows:** on real pages the recogniser often
  returns several written rows as one text line (a 6-item checklist came back as a single line), so
  cutting a strip by text line cuts a whole paragraph. Rows must be rebuilt from geometry: start a new
  row on a jump back to the left or when a word barely overlaps the previous word vertically
  (`assign_rows` in `lab/ocotillo_index.py`). Strongly slanted writing is still imperfect.
- **[V]** Page coordinates are centred: x = 0 is the page's middle (real ink spans about −790…740),
  and a page can extend beyond one screen. Renderers must size the canvas from the ink.
- **[V]** **Writing order is recoverable.** `part2` counters increase as you write. Words whose
  counters are far above their neighbours' were added later, for example margin notes and insertions.
  Order inversions against reading order show up on most multi-line pages.
- **[V]** Each point stores x, y, speed, direction, width and **pressure**. On Dakota's HWR Lab pages,
  pressure takes about 190–237 distinct values per page; fineliner width is constant. Tools in use
  across indexed pages: ballpoint 2,324 strokes, fineliner 1,163, marker 178, mechanical pencil 128,
  plus calligraphy, pencil, shader, highlighter and paintbrush.
- **[I]** Paragraphs and regions can be derived from line gaps and x-extent clusters (columns,
  margins). Nothing in the table encodes them.
- **[V] No per-stroke timestamps.** Time is per page: `.content cPages.pages[].modifed` (sic), in ms,
  plus document `lastModified` and `lastOpened` in `.metadata`.

## 4. Recognition quality

- **[V]** On real pages (aggregates only), the recogniser handles printed prose well. Symbols such as
  `→ ↳ ↓ < >` come through as Unicode tokens.
- **[V] HWR Lab results** (Dakota's test notebook, 3 pages, 107 words, 602 stroke ids, **100%
  of ids resolve to ink**):
  - *Clinical shorthand* came through almost intact: `Rx Metformin` / `500mg BID` / `CHF w/ LVEF of 561 .`
    The only error is `56%` read as `561`: a digit/percent confusion exactly where it matters.
  - *Mixed styles* (page 1, the same sentence in several hands) degrade badly. Cursive produced
    `Custer quite born`, `MY burry` and stray quote marks. Neat print is read well.
  - *Drawn symbols become tokens.* The recogniser emits `◦` for a drawn bullet, `☐` for a drawn box,
    and `→`, `⇐` for arrows. A drawn checkbox is therefore a **word**, not an orphan stroke. That
    makes checkbox detection much easier: a `☐` token plus the ink inside its box decides ticked or open.
  - *Layout:* one word broken across a line (`borin` / `g`), list items joined into one line
    (`◦ clean litter box ◦ take out trash ◦ …`), and a two-column table read row by row.
  - *Casual text* (`HI Claude !`, `Chat GPT`) is read correctly, including spacing around punctuation.
- **[I]** For search, the practical rules are: index print-like writing with confidence; expect
  cursive pages to need fuzzy matching or the errata leaf; treat digits next to `%`, `1`, `l` and
  `I` as uncertain; never trust a dose or a percentage from the index without showing the ink.
- **[V]** The index contains **no per-word confidence and no alternative readings**, only the best
  string. The Convert-to-text API's JIIX format *does* support candidates (`configuration.export.jiix.text.words`).
  That is a path to probabilistic indexing (see `04-architecture.md`).

## 5. Edits, erasures, moves, duplicates, renames, deletes

Measured on HWR Lab (2026-12-03, edits made 04:58–05:00 UTC, files compared before and after).
- **[V] Duplicate a page.** The copy gets a new `pageId`, but its `.rm` is byte-for-byte the same:
  the **same CRDT stroke ids** (1:16–1:69) and identical coordinates. So stroke ids are unique only
  *within* a page, and a key must always be `(pageId, strokeId)`. It also means the original page's
  `wordStrokes` would resolve correctly on the copy.
- **[V] Move ink with the lasso.** This is **delete and re-create, not a coordinate change.** 11
  strokes (1:81–1:91) were removed and 11 identical shapes with new ids (1:258–1:268) appeared,
  shifted by (+17, +297). Until the page is re-indexed, `wordStrokes` points at ids that no longer
  exist, and the moved words have no ink. *Consumers must tolerate missing ids.* Ids are not stable
  across moves.
- **[V] Erase.** Erased strokes vanish from the scene. A partial erase **splits a stroke into new
  ids** (two new ids with no removed counterpart appeared). The same tolerance rule applies.
- **[V] Rename and move to a folder** change only `.metadata` (`visibleName`, `parent`). The
  document id is unchanged, and `title` in the index is NULL, so neither touches the index. Read
  names and folders from `.metadata` at query time.
- **[V] Add a page.** An empty page gets a `.rm` with no strokes. Whether it gets an index row is
  pending.
- **[?] Index response.** Pending: when, and whether, the edited pages are re-indexed, and
  whether the old text lingers. Result will be added here.
- **[I] Delete a document.** A `handleDeletion` change removes its rows. Trashed documents live in
  `.metadata parent="trash"`, so filter them at read time.

## 6. Other recognition data in xochitl

- **[V]** `Recognizer` and `RecognitionJob` (QML-visible) provide on-demand cloud conversion of a
  selection or page. Note Links' tag suggestions already use it. `PageSearchDetails(pageNumber, wordStrokes, typedSpans)`
  exists for in-document search.
- **[V]** `HandwritingLanguageModel`, `handwritingConversionLanguage` and `hwsLanguage` are settings,
  not models.
- **[V]** The Sudoku mod's on-device CNN (digits only) proves native inference runs fine in an AppLoad
  helper.
- **[V]** `.cache/remarkable/xochitl/.eventcache.db` (+WAL) is an analytics or event cache, not
  recognition. `.searchablepages` is a string in the binary; **[?]** its role is unexamined.

## 7. Performance, size, memory, concurrency

- **[V]** Size: 80 KB for 48 pages, about 1.7 KB per page including FTS overhead. Extrapolated,
  10,000 pages ≈ 17 MB.
- **[V]** On the Mac, the whole pipeline took:
  - parse all 48 pages' `.rm` files with rmscene in Python: 521 ms;
  - build the register: 18 ms;
  - find loose ends: 1 ms;
  - an FTS5 MATCH query: 0.04 ms.
  On-device estimates are in `bench/REPORT.md`.
- **[V]** The device has 2 GB of RAM, of which xochitl uses about 499 MB RSS; about 1.2 GB was
  available. `/home` has 45 GB free.
- **[V]** Concurrency: xochitl owns the file and uses a rollback journal. A reader holding a shared
  lock could make an xochitl write fail with `SQLITE_BUSY`, and xochitl's error handling there is
  unknown. **Rule:** never read the live file in place for long. Either copy it (cp is atomic enough at
  80 KB; check `PRAGMA integrity_check` on the copy and retry if it fails), or open with
  `?mode=ro&immutable=1` only on a copy. Never open it writable. Never attach it to our own database.

## 8. Ways to use the infrastructure beyond the stock UI

1. **Read the index** from a snapshot, for anything lexical: the Register, concordance, heads, loose
   ends, related pages.
2. **Exact ink geometry** through `wordStrokes` → `.rm` → per-word boxes. This gives highlighting,
   cropping (ink strips), "lit" navigation and spatial layout.
3. **Ink typography** from the strokes that belong to no word: underlines, boxes, checkboxes, ticks,
   strike-throughs and rules.
4. **Writing order** from CRDT counters: later additions and margin notes.
5. **On-demand refresh** with `SearchIndexStatus.requestUpdate()` from a qmldiff.
6. **A second recognition path** with `Recognizer` / `/convert/v1/handwriting` (JIIX, with
   candidates) for pages the index hasn't reached, or for a whole page on demand. It needs care: it
   is a cloud call, it is metered by reMarkable, and the stock convert handler must be silenced as
   Note Links does.
7. **In-document highlight overlay.** Stock xochitl already has `PageSearchResultOverlayItem`, so an
   Ocotillo "lit word" might reuse it rather than drawing its own. **[?]** Not yet probed.
