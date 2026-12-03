# Roadmap and recommendation

## The recommendation in one paragraph

Build **back matter, not a chatbot.** The tablet already holds something no other device has: a map from every recognised word to the exact strokes that wrote it. The first thing to build is a quiet set of typeset pages, starting with **the ink concordance**: every place you wrote a word, as strips of your own handwriting with the word washed in ochre. Then add **contents**, an **errata leaf**, and honest **"not yet read"** markers. Next, the two features that use your own marks as meaning: **loose ends** (boxes you drew and never ticked) and **what I underlined**. Then **the Register** and **heads**, a back-of-book index and commonplace book that keep themselves. **The Second Hand** (one "cf." slip in the margin) is the most original idea here, but it needs more experiments before it is trusted. **Do not build chat, summaries or a local LLM:** they turn the notebook into a computer that talks, and the measured quality on this hardware is poor anyway.

## Build first (quick wins, weeks)

All of these need only the snapshot, the derived index and the `.rm` files. All work offline, cost nothing in battery, and never touch a notebook.

**Prototypes now exist (synthetic data, desktop and qemu only):** the helper with its derived index covers #1, and the research app `app/` ("Ink") draws #2, #3 and #7 from your strokes, with tap-a-word into the concordance. The helper's concept layer adds #6 (a concept page: every place an idea was written, in any form) and an explained "cf." slip, the Second Hand's core, inside Ink's cuttings. #4 and #5 exist too: a count of inked pages not read yet, and an errata page ("for metoprolo1 read metoprolol"). #9, the Register, is now Ink's first page: a typeset back-of-book index with a thumb index, concepts with their see-references ("ASCVD, see atherosclerotic cardiovascular disease"), underlined headings and word pairs, weighed against everyday English so "think" and "today" stay out. None of it has run on the tablet yet. See `helper/README.md` and `app/README.md`.

| # | Feature | Why first |
|---|---|---|
| 1 | **The helper + derived index** (snapshot, clean tokens, fuzzy vocabulary, marks) | Everything else stands on it. About 30 s to rebuild, milliseconds to query. |
| 2 | **Ink concordance** | The signature: novel, beautiful, and verified on real ink. Mockup 03. |
| 3 | **Contents from headings** | Immediately useful in long notebooks such as the wards book. Mockup 05. |
| 4 | **Not-yet-read markers + index status** | Honesty about the ~11-minute lag (and about pages never indexed: 10 of 26 inked notebooks had no rows). Mockups 19–21. |
| 5 | **Errata leaf** | Makes recognition failure visible and kind, and feeds fuzzy search with your own confusions. Mockup 06. |
| 6 | **Abbreviation-aware search** | Small local list you curate (MI ↔ myocardial infarction). High value for medical notes. |

## Build next (substantial, one to three months each)

| # | Feature | Depends on |
|---|---|---|
| 7 | **Loose ends** (open drawn boxes, carried forward to the Daybook) | Checkbox detection, now working on your real to-do page (6 of 6) |
| 8 | **What I underlined / boxed** | Underline and box detection; closed frames still need work |
| 9 | **The Register** | Term selection tuned on your real notes (only on the tablet or Mac, never committed) |
| 10 | **Heads** (commonplace book) | The Register plus a small synonym table; potion embeddings later. Prototyped in Ink's Heads tab (synthetic data): subjects written on 3+ days, dated |
| 11 | **Echoes on the Daybook page** | Per-page dates from `.content`; very little code. The helper's `echoes` verb is tried under Ink's Heads (*A year ago this week*, synthetic data); the Daybook lives on the droplet, so it would need the index there |
| 12 | **Catalog cards / notebook fingerprint** | Statistics from the derived index. Prototyped in Ink's Catalog tab (synthetic data) |

## Experiment more before building

| Idea | What must be true first | Experiment |
|---|---|---|
| **The Second Hand** (margin "cf." slip) | Relevance good enough that one wrong slip a week is the worst case; a safe hook into the page view | Done on the Mac (E13): after two rule changes, 10 of 14 links useful, 2 plausible, 2 noise. Next: a common-English check on single-term links, then Dakota judges 20 slips; prototype the page-view hook in isolation. For concept links (ASCVD ~ athero dz), a lexicon built from Dakota's vocabulary (`09`), tested on a probe set Dakota writes (E14). The helper now computes these links on the device side (`helper/links.c`, identical to the Python on the eval set) |
| **Washing hits on xochitl's own page** | Mapped (`08`): recolour the stock highlight, drive the stock per-page search | One-property qmldiff on the device |
| **On-demand re-index** | `requestUpdate()` really fetches | E5 |
| **Own recognition via JIIX** | Only if the cloud index proves unreliable | E6 |
| **Word-spotting for unrecognised ink** | Research-grade | E10 |
| **Resolved handwritten cross-references** | A parser for how Dakota actually writes references | Look at real habits first |

## Sounds impressive, would not help

- **Chat over your notes.** It cannot show the ink it read, and it makes the tablet demand attention.
- **Automatic summaries.** A worse copy of a page you wrote. Tested off the tablet (Qwen3-0.6B on x86; tablet speed estimated only): it produced meta-commentary 7 times out of 9.
- **A local LLM for tasks.** It found no tasks even in an explicit list. Your drawn boxes already say what is a task.
- **Knowledge-graph views, auto-tags, streaks, writing stats.** Clutter or gamification.
- **Real-time suggestions while writing.** Nothing should appear while the pen is down.
- **A "small model" as the way to link notes.** The vocabulary does the work: a concept lexicon lifted linking far more than any small model (`09`). A transformer may come later as an overnight second reader, beside the lexicon, not instead of it.

## Long-term (research, or once the base exists)

- **On-device recognition** (bkirwi/armrest's 1.8 MB TFLite LSTM): instant, offline reading of new ink and of the notebooks the cloud never indexed. Being tested on the Mac against HWR Lab; unmaintained since 2023 and built for the older tablets, so only its recogniser would be reused.

- The **Reference Desk**: write a question by hand, receive a typeset page of cited ink. Cloud use is approved (no patient data on the tablet), so this can use the Claude API with local retrieval. It moves up once the derived index exists, because retrieval is the hard part.
- **The Annual and colophons**: a printed year-end volume built from the Register, heads and strata. Its calendar pages are prototyped as Ink's Almanac (twelve months, the subjects most each month's own; synthetic data).
- **Strata**: writing-order replay as grey levels, for the Annual. Pages keep no clock time per stroke, so the helper keeps its own tide marks from its first run (which strokes were new since it last looked, by file time): strata from install day on can say *added in March*, not only *added later*.

## Order of work, if we start

1. On-device check (with Dakota's go-ahead): run `bench/` helper on a copy of the real db to replace every estimate here with a measurement.
2. Helper skeleton under AppLoad: snapshot, derived index, `status` and `search`.
3. Concordance surface, then contents, errata and status.
4. Loose ends with the Daybook, then the Register.
5. Revisit the Second Hand with real-library experiments.
