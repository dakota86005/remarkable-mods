# Feature scorecard

Every candidate from the catalog (`02`) and the concepts (`03`), scored against Dakota's eight criteria. Scores run 1 (poor) to 5 (excellent). Higher is always better, so a 5 under Battery means "costs almost nothing" and a 5 under Maintenance means "survives firmware updates with little work".

| Column | Question asked |
|---|---|
| **Use** | Would Dakota reach for it in an ordinary week? |
| **Nov** | Does it exist anywhere else, on any device? |
| **Beau** | Can it look like a page from a good book on e-paper? |
| **Int** | Does it fit into the library, the Nave, Daybook and the page itself without a new app? |
| **Feas** | Can we build it with what we have verified (db, `.rm` files, A53, 2 GB)? |
| **Off** | Does it work with no network at all? |
| **Batt** | How little power does it cost? |
| **Maint** | How well does it survive firmware updates (it depends on stable files, not on private xochitl QML or the cloud protocol)? |

The scores are judgments, grounded in the database findings (`01`), the prototype (`lab/`) and the benchmarks (`04`). Feasibility is the score with the most evidence behind it.

## Quick wins (weeks; depend only on the db and `.rm` files)

| Feature | Use | Nov | Beau | Int | Feas | Off | Batt | Maint | Notes |
|---|---|---|---|---|---|---|---|---|---|
| **Ink concordance** (every place a word was written, as strips of your own hand, word washed in ochre) | 4 | 5 | 5 | 4 | 5 | 5 | 5 | 4 | The signature feature. It needs only `wordStrokes` and the `.rm` files, and is verified on real ink (98% of stroke ids resolve). |
| **Search that lands on the word** (open the page with the hit washed) | 5 | 3 | 4 | 5 | 4 | 5 | 5 | 3 | Highest everyday use. Needs a hook into the page view, which is the fragile part. |
| **Contents from headings** (large or underlined lines become the notebook's contents page) | 4 | 3 | 5 | 4 | 4 | 5 | 5 | 4 | Underline detection works on real pages after the rule-absorption fix. |
| **Errata leaf** ("p. 14, l. 3: for *hearl* read *heart*?", with the ink) | 3 | 5 | 5 | 3 | 4 | 5 | 5 | 4 | Makes recognition failure visible and kind. Also the cheapest path to better search (it feeds a confusion table). |
| **Unread pages marker** (pages not yet recognised wear a small open circle) | 3 | 3 | 4 | 4 | 5 | 5 | 5 | 4 | Essential honesty, given the index is often hours behind. |
| **Abbreviation-aware search** (MI ↔ myocardial infarction, from a local list Dakota curates) | 4 | 2 | 3 | 5 | 5 | 5 | 5 | 5 | Plain synonym expansion at query time. Medical notes make it valuable. |
| **What I underlined / boxed** (the marked passages, as ink) | 4 | 4 | 5 | 4 | 4 | 5 | 5 | 4 | Shown in mockup 07. Box detection needs the real-ink re-check (see `01` §3). |

## Substantial features (one to three months each)

| Feature | Use | Nov | Beau | Int | Feas | Off | Batt | Maint | Notes |
|---|---|---|---|---|---|---|---|---|---|
| **The Register** (a typeset back-of-book index for the whole library, with locators that open the page) | 4 | 4 | 5 | 4 | 4 | 5 | 4 | 4 | The prototype builds a readable one from synthetic data. Term selection on real notes is the open question. |
| **Loose ends** (boxes you drew and never ticked, gathered and carried forward) | 5 | 5 | 4 | 5 | 3 | 5 | 5 | 4 | Most useful of all if checkbox detection holds up on real pages. Tie it to the Daybook. |
| **Heads** (a commonplace book that keeps itself: lines on "rest" from every notebook, gathered under one head) | 4 | 4 | 5 | 4 | 4 | 5 | 4 | 4 | Lexical plus a small synonym table is enough to start. Embeddings would help recall later. |
| **Resolved handwritten cross-references** ("see p. 42", "cf. Wards Feb 11" become live) | 3 | 5 | 5 | 4 | 3 | 5 | 5 | 4 | Delightful and very rare. Needs a parser for Dakota's own reference habits. |
| **Echoes / This week, other years** (one line from a year ago, on the Daybook page) | 3 | 3 | 5 | 5 | 5 | 5 | 5 | 4 | Small, quiet, and easy. Needs per-page dates from `.content`, which are verified. |
| **The Second Hand** (at most one typeset "cf." slip in the margin when a page is opened) | 3 | 5 | 5 | 3 | 3 | 5 | 4 | 2 | The most novel and the most fragile. It needs an overlay on the page view, and its relevance must be very good or it becomes noise. |
| **Catalog cards / notebook fingerprint** (5–7 words that make this notebook unlike the rest) | 3 | 4 | 5 | 4 | 5 | 5 | 5 | 4 | Shown in mockup 08. Cheap keyness statistics. |
| **Contact-sheet search** (thumbnails with dots where the word sits) | 4 | 3 | 4 | 4 | 4 | 5 | 4 | 4 | A good answer for "which page was it on?". Thumbnails come from xochitl's own cache. |
| **Ink-weight and colour emphasis** (heavy pressure or a chosen colour counts as loud) | 2 | 4 | 3 | 3 | 4 | 5 | 5 | 4 | Pressure is real on Paper Pro. Worth it only as a ranking signal. |
| **Drug and eponym register** | 3 | 3 | 4 | 3 | 4 | 5 | 5 | 4 | A useful special case of the Register. Patient-identifying text must never be indexed into a separate store that syncs. |

## Long-term research

| Feature | Use | Nov | Beau | Int | Feas | Off | Batt | Maint | Notes |
|---|---|---|---|---|---|---|---|---|---|
| **Word-spotting for unrecognised ink** (find the same ink shape elsewhere) | 3 | 5 | 4 | 3 | 2 | 5 | 3 | 4 | Research-grade. Worth one experiment on the errata words. |
| **Own recognition via Convert-to-text (JIIX)** | 4 | 2 | 3 | 3 | 3 | 1 | 4 | 2 | The fallback if the cloud index stays stale. Online-only and uses a private endpoint. |
| **Semantic related pages (embeddings)** | 3 | 2 | 4 | 3 | 3 | 5 | 3 | 4 | See `04` for timings. A small model works overnight while charging. It is not needed for the first features. |
| **Strata (palimpsest replay of writing order)** | 2 | 5 | 5 | 2 | 4 | 5 | 5 | 4 | Beautiful, rarely needed. A good Annual plate. |
| **The Annual / Colophon** (a printed year-end volume) | 3 | 4 | 5 | 3 | 4 | 5 | 5 | 4 | Builds on the Register and Heads. Do it once those exist. |
| **The Reference Desk** (write a question by hand, get an answer of cited ink) | 3 | 3 | 4 | 3 | 2 | 2 | 3 | 2 | Shown in mockup 17. It only works well with a large model on a server, and with medical notes that is a privacy cost Dakota should choose knowingly. |
| **Hand query, ink answer** (the asynchronous version of the Desk) | 3 | 4 | 5 | 3 | 2 | 2 | 4 | 2 | Same caveats, but calmer: the answer arrives overnight as a page. |

## Sounds impressive, would not help

| Idea | Why not |
|---|---|
| A chat box over your notes | The tablet becomes a computer that talks. It cannot show the ink it read, and it competes with the page. Built as the Reference Desk instead, if at all. |
| Automatic summaries of every page | You wrote the page. A summary is a worse copy of it, and it is wrong in ways you cannot see. |
| Knowledge graph view | Pretty on a monitor, an illegible hairball on e-paper, and it answers no question you have. |
| Auto-tagging every page | Tags nobody chose are clutter. Heads work because you choose them, or accept them one at a time. |
| Real-time suggestions while writing | Breaks the one thing paper does best. Nothing in this research appears while the pen is down. |
| Streaks, "you wrote 12 days in a row", word counts | Gamification. Ruled out by Dakota's taste. |
| Spaced-repetition flashcards from notes | Productivity plumbing with a quota. Self-examination slips (idea 52) are the gentle, opt-in version. |
