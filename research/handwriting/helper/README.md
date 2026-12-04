# ocohelper (research prototype)

A first cut of the on-tablet helper described in `../04-architecture.md`: a static C binary with SQLite (FTS5) built in and a minimal reader for reMarkable v6 `.rm` page files. **Research only.** It is not packaged, not installed anywhere, and has never run on the tablet.

| File | What it is |
|---|---|
| `rmlines.c/.h` | Reads every pen stroke (CRDT id, points with pressure/speed/width, tool, colour) from a v6 `.rm` file, and flags strokes inside groups anchored to typed text. About 160 lines, no dependencies. |
| `pagegeom.c/.h` | Joins a page's recognised text and `wordStrokes` to its ink with the prototype's rules: word normalisation, x-height `H`, rule strokes taken back out of word boxes, written rows rebuilt from the recogniser's lines (wraps, deskewed overlap, slope from right-steps), and the writer's marks (underline, strike, rule, box, checkbox with tick state, the recogniser's ☐ glyphs). |
| `ocohelper.c` | `snapshot`, `dump`, `concordance` (straight from the sources), `build` (Ocotillo's own index), `q` (one query, as the UI would ask), `serve` (AppLoad backend). |
| `links.c/.h` | The concept lexicon and related pages, computed from the index's words after each build: where each concept was written, page vectors, `related` and `concept`. See "Concepts and related pages" below. |
| `register.c/.h` | The Register: a back-of-book index to the whole library (words, concepts, see-references, underlined headings, word pairs), rebuilt after each build and served a letter at a time. See "The Register" below. |
| `jsonl.h`, `smap.h` | The small JSON-lines string builder and result sink, and a string-to-int hash map, shared by the C files. |
| `tools/make_common_en.py` | Writes `common-en.txt`, the everyday-English word list the Register weighs words against, from the `wordfreq` wheel (CC BY-SA 4.0 data, so the list is not committed). |
| `tests/compare_derived.py` | Checks the C index against the Python prototype word by word: H, row, normalised word, ink box. Synthetic library, or real `.rm` files on the Mac (aggregate numbers only). |
| `tests/appload_sim.py` | Plays AppLoad's side of the socket: starts the helper as `backend/entry`, sends requests, checks replies. `RUNNER=qemu-aarch64` runs the tablet build. |
| `tests/scale.py` | Clones a library to thousands of pages and times builds and queries. Set `OCO_LEXICON` to time the concept layer too. |
| `tests/compare_links.py` | Checks concept tagging and `related` against a Python re-implementation on the linking eval set (`../linking`, 141 notes), then grades the slips. |
| `tests/check_register.py` | Checks the Register against the tables it was built from: order, counts, every word entry's pages and daggers recomputed, headings, concepts, see and see-also targets. `--print` typesets it as text. |
| `tests/tides_check.py` | Builds a copy of a library, adds one stroke to one page with rmscene, builds again, erases it: checks the tide marks (one new mark, one stroke, dated by the file). `RUNNER=qemu-aarch64` for the tablet build. |
| `build.sh` | Builds `out/ocohelper-x86_64` and a 1.6 MB static `out/ocohelper-aarch64` (zig cc, musl, `-mcpu=cortex_a53`). Needs the SQLite amalgamation in `sqlite/` (not committed). |

## Verified (2026-12-03, synthetic library only)

- `lab/synth_rm.py` writes the synthetic library's 28 pages as real v6 `.rm` files with rmscene 0.8.0. rmscene reads them back identically.
- `rmlines.c` reads the same 28 pages with the same stroke ids and coordinates; the aarch64 build gives identical output under qemu.
- `concordance` agrees with the Python prototype on all 75 hits for six words: same pages, same words, bounding boxes within 0.1 page units.
- Speed on x86: a page parses in about 0.14 ms; a concordance over the synthetic library takes 1.3–1.9 ms in total. Using the 6–9× A53 factor from `../bench/REPORT.md`, expect about 1 ms per page on the tablet.

## Verified on real ink (2026-12-03, copies on Dakota's Mac, read-only)

- `rmlines.c` against rmscene on all 101 inked page files of the real library: identical stroke ids, point counts and anchored flags for all 8,223 strokes (3,260 of them in text-anchored groups). The only difference is cosmetic: the count of anchored groups, which nothing uses.
- Parse time on the Mac: median 0.125 ms per page.
- `concordance` against the Python prototype: same pages and words, bounding boxes within 0.05 page units, once `norm()` was ported exactly (strip `.,;:!?()[]"'` at both ends, lowercase, fold `-ies`→`y` and a final `-s` except `-ss/-is/-us` on words longer than 4 letters). Before the port, C found 14 hits where Python found 15 on one test word.
- Only aggregate numbers left the Mac; no real text is in this repository.

## Ocotillo's own index (`build`) and the AppLoad backend (`serve`), 2026-12-03

**The index.** `ocohelper build <copy.db> <rm root> <ocotillo.db>` writes:
- `pages`: one row per page, with a hash of its text, stroke ids and `.rm` file;
- `words`: text, normalised form, written row, recogniser line, ink box and stroke-id runs;
- `rows`: box and text of each written row, and whether it is a heading (holds an underlined word);
- `marks`: underlines, strikes, rules, boxes and checkboxes, with their words, row, tick state, and whether a checkbox is done (ticked, or its row struck through);
- `vocab`: every word with its page and use counts, plus an FTS5 trigram index over it for fuzzy lookup.
- `docs`: each notebook's name and last-modified time, and each page's number and own time (`.content` `cPages.pages[].modifed`), read from xochitl's own `<doc>.metadata` and `<doc>.content` (read only, redone when those files change). Pages marked deleted in `cPages` are skipped when numbering. Results carry `title`, `n` and `modified`, so the UI can say "Wards · p. 4".

A page is redone only when its hash changes. Pages whose stroke ids mostly fail to resolve are counted as "rereading", so the UI can say a page is being re-read instead of drawing wrong boxes.

**Queries.** `q <ocotillo.db> <verb>`, and the same verbs over the socket:

| Verb | Returns, one JSON line each |
|---|---|
| `status` | pages, words, vocabulary, pages being re-read, source generation, build time |
| `concordance <word> [fuzzy]` | every occurrence: page, word, row, ink box, row box, 5 words of context each side, stroke-id runs, and the page's own date (`t`, when `.content` gives one). Words listed in the errata under this reading are found too, at `distance` 1 (`furosemide` finds `furosemlde`). |
| `search <words...> [fuzzy]` | pages holding every word, most hits first, with the first matching row's text and box |
| `page <pageId>` | a header (H, rows, status), every word with its box and stroke ids, then every mark: what a page-view overlay needs |
| `contents` | every heading row (underlined), page by page, with its text and box |
| `loose_ends [all]` | every open checkbox row (or all of them), with its text, checkbox box and row box. A task written again on later pages is one task at its latest page, with `carried` (how many other times) and `since` (the first page's date); it is done when ticked or struck there or on any later page. Same rules as the lab's `loose_ends()`, with edit distance in place of difflib; on the synthetic library both give the same 13 open tasks, carried counts and dates. |
| `strip <pageId> <row>` | the ink of one written row for drawing a cutting: its words' strokes, its checkbox, underline or strike, and loose ink lying wholly beside it. Each stroke has tool, colour, median width and points simplified with Douglas-Peucker at 0.6 units, which keeps about 1 point in 6. Needs the `.rm` files (`q --rm <root>`, or the served xochitl directory). |
| `related <pageId> [k]` | up to k pages like this one (default 3), each with its explanation, the row there that carries it (`line`, `text`), the row here (`here_line`), and `slip: true` when it is strong enough to show. See below. |
| `concept <written form...>` | a header (concept, long name, every written form with counts, rows, pages, notebooks, whether the form is ambiguous), then every row where the concept was written, with a box for each place and the page's own date (`t`). Also takes a concept id (`STATIN`). |
| `links` | counts only, never text: for every page its best explained link, how many pages have one, how many show a slip at the current cut (`$OCO_SLIP_MIN`), by explanation, and the best scores in bins of 0.04. For tuning the cut on a real library. About 1.3 ms a page on x86 (6.4 s for 5,000 pages), so about 10 ms a page on the A53. |
| `unlink <pageA> <pageB>` / `relink …` | mark two pages "not related", or take the mark back. `related` never offers a marked pair again. Kept in `yours.db` (beside the index, or `$OCO_YOURS`), the one file here that is not a cache: a new index schema leaves it alone. Returns `{"unlinked","pairs"}`. |
| `errata` | every place a word that looks misread was written: what was read, the suggested reading, why (`library` or `lexicon`), and whether it is `strong` (letters mixed with digits). |
| `unread` | pages with ink that the recogniser has not read yet (in a notebook's `.content`, with strokes in their `.rm`, absent from the index), newest notebook first. `status` also counts them. |
| `register [<letter>\|all]` | the Register. Alone: a header with entries per letter, entry kinds, notebooks with their sigla (`Wards`, `Adv’25`) and how many entries have an unsure locator. With a letter: that letter's entries in index order. `all`: the header, then every entry. An entry's `also` names up to three others and `ak` says what each opens (`c:<cid>` a concept page, `w:<key>` a word's concordance). |
| `catalog` | a catalog card for each notebook, in the Register's order: title, siglum, pages, inked pages, first and last page dates, pages not read yet, up to four subjects (each with what it opens), the first four underlined headings (with page and line, and how many there are), and up to two notebooks that share the most entries with it; then a card for each notebook not read at all. Built with the Register (`cards`), so a query is about 0.2 ms (2 ms for 5,000 pages). |
| `tides [page]` | the tide marks kept so far (see **Tide marks** below). Without a page: pages marked, marks, first and last times, and how many marks came after a page's first. With a page: its marks oldest first, `{upto, at, n}` (highest stroke counter, the file's time, strokes new since the mark before). |
| `heads [min days]` | the commonplace book's heads: the Register's words and concepts written on at least 3 (or `min days`) different days spread over two weeks or more, most days first, up to 60. A header gives the library's first and last written day; each head carries what it opens (`w:<key>` or `c:<cid>`), its days, pages, notebooks, first and last dates, and the days themselves (up to 120). Days come from each page's own date, so a library without page dates has no heads. |
| `echoes [day] [k]` | a line from each page written this week in an earlier year (within 3 days of the date, one to five years back; `day` is days since 1970, default today), nearest year first, up to `k` (3): the page's underlined heading if it has one, else its fullest line. Shaped like a cutting, with the page's date and `years`. |
| `almanac [year]` | a year (default the latest) as twelve months: pages written in each, in how many notebooks, and up to four subjects most that month's own (pages that month × √(share of all the subject's dated pages); concepts weigh 1.3, everyday words 0.4–0.7; two pages at least in a month of four or more, topped up to three from single pages). The header lists the years that have dated pages and the fullest month's count. Months by each page's own date, in local time. About 1 ms on the 28-page library, 105 ms on the dated 5,000-page stress copy (x86). |
| `refresh` (serve only) | snapshot the live index, then `build` |

**AppLoad backend.** The protocol is the same as the Mods app's bridge:
- AppLoad starts the binary as `backend/entry <socket>`, on a SOCK_SEQPACKET socket.
- A request is type 1: `"<id>\n<verb>\n<arg>..."`.
- Each result comes back as type 2: `"<id>\n<json>"`.
- The end of a request is type 3: `"<id>\n<exit code>"`. Codes: 0 ok, 2 bad request, 3 not found.

Paths come from `$OCO_XOCHITL` and `$OCO_STATE`, defaulting to the tablet's xochitl directory and `/home/root/.local/share/ocotillo/ink` (its own folder: `ocotillo/` also holds the ocotillo-screens plates). The helper writes only to the state directory. Refresh is automatic: when the live index's mtime changes, at most every 30 s, checked on each request and once a minute while idle.

### Verified (synthetic library, x86 and the aarch64 build under qemu)

- **Against the Python prototype:**
  - All 849 words on 28 pages have the same H, row, normalised form and ink box (largest difference 0.0).
  - All 51 marks match in order, type, box, row, tick state and words: 27 underlines, 19 checkboxes, 4 boxes, 1 strike.
  - Headings (27) and checkbox rows (19, of them 15 open) match too.
  - `strip` returns the same strokes as the mockups' row clipping, plus the row's own checkbox, which the mockup rule left out because it sits left of the words. A checklist row: 41 strokes, 223 of 1,272 points kept, 4.9 KB of JSON, 0.8 ms. Carrying a task across weeks needs page dates from xochitl's metadata, so that step is left to the QML side.
- **Row recovery:** with every line break removed from the recognised text, geometry alone rebuilds all 849 rows, and C and Python still agree.
- **Concordance paths agree:** the derived-index concordance and the straight-from-source one return identical hits, boxes and context for six words. Their hit counts equal the prototype's.
- **AppLoad simulator:** every verb, the error codes, `refresh` and TERMINATE behave as specified, on both builds.
- **Scale, x86 single thread, 5,040 pages:**

  | Operation | x86 | Expected on the A53 (6–9× slower) |
  |---|---|---|
  | Full build | 1.58 s | about 10–14 s |
  | Rebuild with no changes | 18 ms | about 0.1–0.2 s |
  | One page changed | 35 ms, mostly the vocabulary rebuild | about 0.2–0.3 s |
  | Concordance (900 hits) | 11 ms | |
  | Fuzzy concordance | 20 ms | |
  | Two-word search | 10 ms | |
  | Status | 1.5 ms | |

  The index is 19.7 MB, about 3.9 KB per page.

## Concepts and related pages (`links.c`), 2026-12-03

This is `../09-note-linking.md`'s recommendation, on the device side: a concept lexicon, not a model.

**At build time,** after the words are in, the helper reads the lexicon (`$OCO_LEXICON`; when serving, `<state>/lexicon.txt` first, then `lexicon.txt` beside the binary, which the Ink app ships). For every page it writes:
- `chits`: each place a lexicon term was written, by greedy longest match over the page's tokens, with its concept, written form, row and ink box. An ambiguous term (`?mi`, `?bp`) counts only on a page that already holds two or more unambiguous concepts.
- `pterms`: the page's content words, plus `C:<concept>` once per hit and `P:<parent>` once per page.
- `tdf`, `pvec`: document frequencies and vector norms (sublinear TF-IDF), redone whole after any change.

Only pages whose text changed are re-tagged, unless the lexicon file changed (its hash is kept in `meta`), when every page is. Nothing here reads ink, so a new lexicon never costs a `.rm` read.

**`related`** ranks pages by cosine and keeps a candidate only if it can say why:
- a shared concept (the rarest one is named, with the form written on each page), or
- two shared rare words (in at most 3% of pages, or 2; three or more letters; not hedges, dates or everyday verbs), or
- one rare word of four or more letters written on these two pages only (E13's rule);
- a word common in everyday English (Zipf 4.5 and up: meeting, finish, have) is never rare. The Register step writes each indexed term's Zipf to `tz` from `common-en.txt`; without the list, every word may explain;
- pages with fewer than three content words never link, and a page in the same notebook scores ×0.6;
- `slip` is true at score ≥ 0.16 (`$OCO_SLIP_MIN` overrides it);
- a pair you marked with `unlink` is never offered (from either page).

**Verified (synthetic, `tests/compare_links.py`, 141 notes with 8% simulated recognition noise, Claude's sample lexicon):**
- Concept hits match the Python re-implementation on all 141 pages (617 hits). `related`'s top 3 is identical on all 141, scores within 0.0001.
- Every page's best explained link, graded: 119 of 141 pages get one, 79% right, and no false friend is shown (MI/Michigan and the like).
- At the `slip` threshold, 68 pages get a slip and 96% of slips are right (was 63 at 95% before the everyday-English rule, which takes out wrong links that sat above the old cut); at 0.12, 79 pages and 91%.
- Without the explanation rule, 140 pages get a link but only 66% are right, and one false friend appears. That is the "no explanation, no slip" result again, now in C.
- Unfiltered P@1 is 0.79 against 0.83 in `../09-note-linking.md`, which adds a fuzzy spelling step the helper does not have yet.
- **On the 28-page synthetic library:** 46 concept hits; `concept ketones` gives "diabetic ketoacidosis" in 4 rows written 5 ways (AG, DKA, gap, ketones, ketosis); slips appear between pages sharing "creosote, ocotillo" ("storm" is everyday English now), "Advent, lamps, parable", and a task carried across two Bullet Journal pages ("coordinator", on those two pages only).
- **On Dakota's 48 real pages** (text only, from a cloud copy of the index; judged by reading both pages; counts only here): before the everyday-English and two-pages-only rules, the helper linked 1 pair. Now 6 pairs: 5 useful, 1 plausible, no noise. The words behind E13's noise ("meeting", and "have" and "like", which the helper's own word list kept) no longer explain anything. But only 1 of the 6 clears the slip threshold: real pages are short jottings (median 5 terms, against 18 in the eval set), so one shared word gives a cosine of 0.06–0.14. `OCO_SLIP_MIN=0.09` shows 5 of them (4 useful, 1 plausible) and costs the eval set (99 slips, 82% right). The fair cut for short pages wants Dakota's own judgments: `unlink` (Ink's "Not related") now records them.

**Cost, x86, 5,040 pages** (`tests/scale.py`, cloned library):

| | x86 | Expected on the A53 (6–9× slower) |
|---|---|---|
| Tagging all pages | 246 ms | 1.5–2.2 s |
| One page changed, whole build | 84 ms (was 35 ms without links: the norms pass) | 0.5–0.8 s |
| `related` | 1.6 ms | about 10–15 ms |
| `concept insulin` (541 rows) | 5 ms | about 30–45 ms |
| Index size | 24.5 MB (was 19.7 MB) | |

Under qemu, the aarch64 build passes `appload_sim.py` with both new verbs.

**Not done:** a fuller spelling step before tagging (see errata below); per-page z-scored thresholds (09 found them better calibrated for fused scores) or a cut that allows for short pages; continuations and question→answer links; using the "not related" marks (`unlink`, Ink's two-lines view) to calibrate the slip threshold on Dakota's own pages; the lexicon is Claude's 98-concept sample, not one drawn from Dakota's vocabulary.

## Errata and pages not yet read, 2026-12-03

**Errata** (`links.c`, rebuilt with the vocabulary) are the lab's `fuzzy_groups` rules with edit distance in place of difflib's ratio, plus three guards found on a stress test:
- *Library rule:* a word with letters and digits mixed (`metoprolo1`), or of 9+ letters, reads as a word written more often, within about 12% edits (one edit up to 16 letters). Without a digit, only a one-off counts, against a word written 3+ times.
- *Lexicon rule:* a one-off or mixed word of 8+ letters reads as a one-word lexicon term within about 14% edits.
- *Never an erratum:* a lexicon term; a word that only adds a final letter to the other (deliver/delivery); the same letters with different punctuation (HAS-BLED/hasbled).
- Neighbours come from shared one-letter deletions, so the cost stays small: 31 ms on x86 for a 10,505-word vocabulary (5,000 pages with 8% simulated noise), about 0.2–0.3 s on the A53.
- *Strong* errata (a digit inside a word) are also read as their suggestion when concepts are tagged; `OCO_FUZZY=0` turns that off and `OCO_FUZZY=2` uses every erratum. Pages whose readings change are re-tagged.

Verified, synthetic only:
- Linking eval set: 9 errata, all 9 suggestions right (`ep1erenone → eplerenone`, `dabigafran → dabigatran`, `pseuclohyperkalemia → pseudohyperkalemia`). Slips: unchanged with strong errata; with all errata, 87 instead of 81 pages get a slip at 90% precision, no false friend.
- Stress library: 153 errata. The 21 strong ones read right. Of the first 30 weak ones, 26 are right; the misses are real words one letter from another (dominated → nominated, resolution → revolution). A word list would stop those, which is why weak errata are shown as "perhaps" and are not used for linking by default.
- The 28-page library: `metoprolo1 → metoprolol` (strong) and `furosemlde → furosemide`; tagging now finds the beta blocker in `metoprolo1`.

**Pages not yet read** (`ocohelper.c`, `update_unread`) close the "10 of 26 inked notebooks had no rows" gap: the helper lists every notebook in the xochitl folder, not only indexed ones, and counts pages that are in `.content`, have a `.rm` with strokes, and are missing from the index. Trashed and deleted notebooks are skipped, and a notebook is re-read only when its `.metadata`, `.content` or page folder changes. Test: a copied notebook outside the index shows 1 unread page; a trashed copy and a page with no `.rm` do not count; the scan costs 0.1–0.6 ms when nothing changed.

## The Register (`register.c`), 2026-12-03

The back matter of `../03-product-concepts.md` §1, built after every build that changed something and stored one JSON line per entry (`reg`), so asking for a letter costs well under a millisecond. The rules are a human indexer's, after the lab's `register()`:

| Kind | What earns a place | Example (synthetic library) |
|---|---|---|
| word | written on 2+ pages, in a heading (one page: only a capitalised name), as an acronym (ECG), through a likely misreading, or as an unambiguous one-word lexicon term. A misreading counts as its reading and its locator carries †. | `pancreatitis, Fel 3; Wards 1, **5**, 7` |
| concept | any lexicon concept that was written, under its name, on every page any of its forms was written | `diabetic ketoacidosis, Wards 3` |
| see | a written form of a concept that is not its name. A word read as that concept on 4 pages in 5 becomes the cross-reference instead of an entry (`metoprolol` inside "metoprolol succinate" counts; `failure` inside "heart failure" does not, being ambiguous). | `ASCVD, see atherosclerotic cardiovascular disease` |
| heading | an underlined row of 2–8 words with something besides a date in it | `DKA vs HHS, Wards 3` |
| pair | two words side by side on 2+ pages that mostly occur together (Dice ≥ 0.5); a word found only inside the pair gives way to it | `prickly pear, Adv’26 6; Garden 3` |

- **Everyday English** (`common-en.txt`, optional, `$OCO_COMMON`, else beside the lexicon; also written per term to `tz` for `related`): words above Zipf 4 weigh less, Zipf 5.5 and up (think, people, today) never index alone. It also stops likely misreadings of everyday words: digits read as letters (`m0re`, `wh0`) and short words English does not know one edit from a very common one (`maay`). On the stress library that removes 1,677 noise words; on the synthetic library it removes none of the 55 real ones (an earlier, shorter list cost "frost", "lent" and "Sacks", which is why the list goes down to Zipf 3).
- **The words of to-do lists** (note, page, write, email, meeting, review, finish, send, schedule, update, follow, todo and a few more) never index: every list has them and no reader looks them up. **A common word in capitals** (Zipf 4 and up, like FLY or NOTE) is emphasis, not an acronym, so it no longer earns a place as one. On Dakota's 48 real pages (counts only) these two rules took the Register from 28 entries to 24, all four of them noise; on the synthetic library they took out 5 words (page, write, email, meeting, review).
- **See also:** up to three entries written on the same pages, most associated first (shared pages / √(pages × pages)); a concept's broader concepts come first, and a word partly read as a concept names it first.
- **Locators** are notebook siglum and page, in notebook order: bold in a heading, † where every reading on that page was a guess, at most 12 (the rest counted in `more`). Sigla are made from titles and kept unique: the first word up to 6 letters, else 3, plus a year (`Adv’25`).
- **Capped** at max(60, 3 × pages) word entries by score (sublinear TF-IDF, ×2 in a heading, × the everyday-English weight).

**Verified (synthetic only):**
- `tests/check_register.py` passes on the 28-page library (137 entries: 55 words, 24 concepts, 35 see-references, 19 headings, 4 pairs), on the 5,000-page stress library (2,954 entries) and on a copy of Dakota's 48 real pages (24 entries), recomputing every word entry's pages and daggers from the words table.
- Read as an index, the synthetic one looks like a book's: `attention, Adv’25 1; Adv’26 1, 2, 5, 7; Fel 2; Wards 4 / see also lent, Commonplace, parable`; `GDMT, see guideline-directed medical therapy`; `rain barrel, Garden 2, 3; Things 1`; `furosemide, Wards 6†`.
- Every see-also name opens the entry it names (`check_register.py` checks each `ak` against the entries, on all three libraries).
- `appload_sim.py` passes with `register` on both builds (aarch64 under qemu).
- **Cost:** 3–9 ms on the 28-page library (most of it loading the 28,500-word list), 240 ms on x86 for 5,000 pages (about 1.5–2 s on the A53, once per changed build). The stored index is about 620 KB there.

**Catalog cards** (roadmap #12) are built with the Register: for each notebook, its subjects are the entries most its own (pages there × √(share of all their pages there); a concept weighs 1.3, an everyday word 0.4–0.7; at least two pages in a notebook of four or more, else the best single-page ones), its contents note the underlined headings in page order, and its *see also* the two notebooks sharing the most entries. On the synthetic library: 7 cards and one for the notebook not read yet; Wards gets *TG, diabetes, insulin, potassium* and Garden Book *frost, harvest, creosote, ocotillo*. On a copy of Dakota's real index (counts only; no ink or `.content` in the cloud, so no headings or dates): 16 cards, 12 with subjects. Building them adds nothing measurable to the Register's 231 ms for 5,000 pages.

**Heads** (roadmap #10) are worked out on asking, from the Register and each page's terms: about 0.5 ms on the 28-page library and 47 ms on the 5,000-page stress library given random dates over two years (x86). A page's date is when it was last written on (`.content`'s `modifed`), so a page reopened much later moves its day.

**Tide marks** (2026-12-03). A v6 page keeps no clock time per stroke: rmscene 0.8 finds only CRDT ids, whose counter only grows (its `timestamp` fields are Lamport ids too). So the helper keeps its own record. Whenever `build` reads a page whose highest stroke counter has passed the page's last mark, it keeps the new highest counter, the `.rm` file's mtime and how many strokes are new. The strokes between two marks were written between the two marks' times; those up to a page's first mark were written at or before it. Using the file's time rather than the clock's keeps each band true however rarely Ink is opened (sittings between two looks share one band, and ink synced from another device is dated when it arrived). Erasing makes no mark. Marks live in `yours.db` beside the index, so a rebuilt index keeps them (a lost `yours.db` starts over as pages change). They hold page ids, counters and times only, never text. Nothing uses them yet: they start now because ink's dates cannot be recovered later, and they are what a Strata plate or the Annual would date a page's layers by. `tests/tides_check.py` adds a stroke to a copy with rmscene and takes it away again (passes on x86, under ASan/UBSan, and on the aarch64 build under qemu). Open: whether the counter is shared across a notebook's pages (then a jump inside one page marks a sitting elsewhere, even before the first mark); a counts-only check on the Mac would tell.

**Memory safety** (2026-12-03): built with AddressSanitizer and UBSan and run over every query verb on the synthetic, dated-stress, 5,000-page and real-copy libraries (108 runs), and over `build` plus every verb on an empty library. One finding: a sort was handed a null list when no page qualified (echoes on an undated library). It was harmless in practice but undefined, so every sort that can see an empty list is now skipped when it would be. Clean after the fix.

**Not done:** names are not inverted ("Gawande, Atul"); headings are not split into sub-entries; the whole Register is rebuilt on any change.

## Not yet done

- Never run on the tablet. First on-device step (needs Dakota's go-ahead): `snapshot` the live index to `/tmp`, then `concordance` against the copy and `/home/root/.local/share/remarkable/xochitl`.
- `build` and `serve` have not run on real `.rm` files yet. Next on the Mac: `tests/compare_derived.py <ocotillo.db> <copy.db> --rm <root>`.
- The vocabulary is rebuilt whole after any change. That is fine at 5k pages; at 20k it should become incremental.
- `refresh` runs inside the request loop, so a request waits behind it, about 10 s on the A53 for a first full build.
- The QML side is the Ink research app (`../app`), simulated on a desktop only.
- Mark detection depends on stroke order when strokes cluster. C uses the `.rm` file's order and rmscene uses tree order; they agree on the synthetic pages but are unchecked on real ones.
- Text-anchored strokes are flagged and skipped, not positioned.
