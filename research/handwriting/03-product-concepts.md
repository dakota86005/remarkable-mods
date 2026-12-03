# Product concepts: a notebook that understands what is written in it

The concepts below came out of three inputs: the database investigation (`01-database-investigation.md`),
the prior-art memo and its 56-idea catalog (`02-prior-art-and-idea-catalog.md`), and building a working
prototype index (`lab/ocotillo_index.py`) over a synthetic library shaped like the real one.

They are grouped into **three experiences** plus one long-term project. The grouping is deliberate.
Each experience borrows a form that books and notebooks refined over centuries:

1. **The Register.** Back matter: the index, concordance, contents and errata.
2. **The Second Hand.** The margin: cross-references, catchwords and the slip tucked into a page.
3. **Heads and the Almanac.** Time: the commonplace book, the year's calendar, and what is carried forward.
4. **The Reference Desk** (long-term). Ask a question in your own hand and get a reply on paper, with citations.

Each surface follows the same five rules:

- **Ink is authoritative.** Every result is shown as a *cutting of your own handwriting*. That cutting
  is rendered from the word's own stroke ids, so it is exact. Machine transcription is a finding aid.
  It appears only in small grey italic, if at all.
- **Nothing is written into the notebooks.** All of Ocotillo's derived data lives in its own files.
  Highlights are drawn *under* your strokes on screen and are never saved into the `.rm` file.
- **Waits to be found.** No notifications, badges, counts or streaks. Intelligence appears on pages
  you already open, and only after a page has been read.
- **Honest about reading.** Recognition is late and sometimes wrong. Pages still waiting are shown
  as "not yet read". Doubtful words go on an errata leaf instead of being silently "fixed".
- **Typeset, not spoken.** Intelligence takes the form of an index, a contents page, a slip or a
  catchword. It never takes the form of a chat bubble.

Mockups: `mockups/shots/NN-name.png` (1620×2160, Paper Pro portrait). Source: `mockups/Mock.qml`.
The data in every mockup is the real output of the prototype index, run over the synthetic library
(`lab/library_text.py`). Every ink cutting is cut by stroke id from a synthetic page, exactly as it
would be from a real `.rm` file.

---

## 1. The Register (back matter)

> *A good index is a finding aid with taste.*
> (Paraphrasing the professional indexers' case against "just search".)

### What it is
A **library-wide back-of-book index** to everything you have written. It is typeset like the index of
a good book:
- headwords, with locators such as `Wards 1; Adv 26 5` (bold where the word is a page heading);
- multi-word entries taken from your own headings ("DKA vs HHS", "Atul Gawande, Being Mortal");
- collocations ("prickly pear");
- *see also* references computed from co-occurrence.

Tap a headword and you get its **hand concordance**: every place you wrote that word, as a strip cut
from the page with the word lit in ochre, sorted by date. Tap a strip and the page opens with the word
lit, plus a one-line slip at the foot of the page ("‹ Register · pancreatitis · 2 of 4 ‹ ›").

Three back-matter pages live in the same family:
- **Contents** (per notebook). Every page's underlined heading, *in your hand*, with dot leaders to
  the page number. It opens from the notebook like front matter.
- **Errata.** "Wards p. 1, l. 4: *for* fenofibrale *read* fenofibrate". The word's ink is shown beside
  the suggestion, with a box to tick. A correction fixes only how the Register finds the word. Your
  ink never changes.
- **What you marked.** Lines you boxed or underlined, gathered from every notebook. Your own emphasis,
  found by its *shape*.

### Why it is new
No other notebook can do a **concordance in ink**, because none keeps a map from each recognized word
to its strokes. That map is what xochitl's `wordStrokes` column is. A concordance of your own hand puts
the evidence and the reading side by side: you see what you wrote, not what a model guessed. The
Register also turns two weaknesses into rituals. The recognition delay becomes "2 pages still with the
reader". Misreadings become the errata leaf.

### Screens
| # | Screen | Shows |
|---|---|---|
| 01 | `home` | Entry: a **Register** pill beside Inbox and Today on Nave's home. (Echo on the plate: see §3.) |
| 02 | `register` | The printed index, with thumb-index letter tabs cut into the page edge. † marks a locator where the reader was unsure. |
| 03 | `concordance` | "pancreatitis": four ink strips, the word lit. One "read as" line shows the transcription is secondary. |
| 04 | `source` | Back to the source: the page with the word lit under the ink, and a slip pill for previous/next occurrence and return. |
| 05 | `contents` | A notebook's contents from your headings, in your hand. |
| 06 | `errata` | The errata leaf for three misreadings. |
| 07 | `marked` | Boxed passages from four notebooks. |
| 08 | `cards` | **Alternative**: the Register as a card-catalogue drawer, one ruled card per subject. |
| 09 | `contact` | **Alternative**: search results as a contact sheet of page thumbnails, with ochre marks where the hits sit, plus a second shelf of concept matches. |

### Alternatives considered
- **Printed index (recommended).** It is the densest and calmest form. It paginates naturally, works
  with partial e-ink refresh, and is instantly legible to anyone who has used a book.
- **Card catalogue.** Charming, and better for browsing a few subjects deeply. It is less dense: six
  subjects per screen against about 40. It could be the Register's "turn the card over" view rather
  than a separate mode.
- **Contact sheet.** The right shape for *search* rather than an index. It shows *where on the page*
  a hit lies, which matters for handwriting because you remember layout. Recommended as the search
  results view, not the Register itself.

### Integration
- **Nave.** A pill on the home page. On a notebook's first page, a quiet "Contents" link.
- **Note Links.** Register locators and Note Link backlinks share one "Back" slip. A Note Link's
  spot-tag becomes a Register headword automatically.
- **Stock search.** Untouched. The Register is a different object: a finding aid you browse, not a
  query box.

### States
- **Empty** (`18-state-empty`): "Nothing has been read yet", with what to switch on.
- **Reading** (`19-state-reading`): a box listing pages still with the reader and the last fetch time.
  The rest of the Register works as usual below it.
- **Unread page** (`21-state-unread`): when you open the margin of a page that hasn't been read yet,
  a pencil bracket shows "not yet read". It disappears once the page has been read.
- **Offline:** everything in the Register works offline. It is built from local files.

### How it works (summary; details in `04-architecture.md`)
- **Text and locators.** These come from a *snapshot copy* of `rm-search-index.db`, opened immutable.
- **Ink strips.** Built from the `.rm` v6 files. `wordStrokes` gives each word's CRDT stroke ids; we
  draw exactly those strokes, plus marks that sit wholly inside the strip.
- **Headings, boxes, underlines and checkboxes.** Found from stroke geometry: strokes that belong to
  no word (`lab/ocotillo_index.py: detect_marks`).
- **Terms.** Weighted by TF-IDF, with a ×1.6 boost for ink emphasis and ×2 for headings.
- **Errata.** A domain lexicon plus your own vocabulary: a word you have written correctly elsewhere
  outvotes a one-off misreading.

All of this is lexical, statistical and geometric. It runs on the tablet. Rebuilding the index for
50 pages took 60–300 ms on a laptop, so expect well under 2 s on the A53 (see the benchmarks).

---

## 2. The Second Hand (the margin)

> A typeset voice, visibly not yours, that speaks only in the margin and only when you open a page.

### What it is
When you open a page that has been read, small ochre **cf. marks** may sit in the outer margin, beside
the lines that connect elsewhere. There are at most three per page, and only above a high similarity
threshold. Tap one and a **slip** tucks in from the margin. Like a paper slip left in a book, it lists
up to three passages from other notebooks as ink strips, each with its source and the words it
shares. Hold a cf. mark to say "not related"; it never returns.

The same hand resolves **cross-references you wrote yourself**. "→ link back to TG page in Feb" gets
a faint dotted ochre rule under *your* ink. Tap it and a slip shows the February page it most likely
means: matched on the date words plus the shared terms. "Not this page" teaches it.

### Why it is new
Related-notes panels exist elsewhere, as an always-on sidebar of titles. This is the opposite:
- It shows **the passage**, in ink, not a title.
- It appears **on the line** that connects, not as page-level noise.
- It never moves while you write. It is computed after the page has been read and shown on the next
  open.

Rhodes's "Margin Notes" agent at the MIT Media Lab found that this ramping, cheap-to-ignore design is
what makes proactive suggestions tolerable. Resolving the owner's own handwritten "see …" notes is
something no stock app does, and it rewards a habit people already have.

### Screens
| # | Screen | Shows |
|---|---|---|
| 10 | `margin` | A page with three cf. marks and the see-also slip open. |
| 11 | `xref` | Your own "→ link back to…" line resolved to the February page. |

### Integration
- **Note Links.** Accepting a slip suggestion can create a real Note Link (stored in the notebook's
  `notelinks.rm`, as today). The Second Hand proposes; Note Links records.
- **The Register.** A see-also slip and an index entry's *see also* come from the same co-occurrence
  table.

### Risks
- **Over-suggestion.** Mitigation: three marks at most, a high threshold, per-page "not related"
  memory, and a single global off switch in suite settings.
- **Drawing inside the document view** needs a qmldiff overlay on the stock page view (the same layer
  Note Links already uses for its badges). Feasible, and the area of the code with the most
  firmware-upgrade risk.

---

## 3. Heads and the Almanac (time)

### 3a. Heads: a commonplace book that keeps itself
Locke indexed his commonplace book by *heads* (subjects), each filed by its first letter and vowel.
With **Heads**, you name a subject once by writing it with the Marker on the Heads page. Passages
gather under it from every notebook, as ink cuttings with their sources. Nothing is moved or copied.
Each cutting is a window onto the original page.

- **Gathering.** A head gathers by its own words plus "kin": related words, from a small thesaurus
  you can extend by writing in the margin, and later from embeddings. Strike a passage to leave it out.
- **Screens:** `12-heads` (the shelf of heads, including a freshly written empty head) and `13-head`
  ("Rest": twelve passages from four notebooks, where the wards' "Sleep debt impairs attention" sits
  beside Adversaria's "rest has to be chosen").
- **Why it's new:** Notion and Obsidian collections need you to tag and file ahead of time. Heads
  inverts that: you write normally, and the commonplace book assembles itself afterwards, in your hand.
  This is the NoteCards lesson about premature organization, applied.
- **Prototyped in Ink (2026-12-03, synthetic data):** heads found without naming them first, as the
  Register's words and ideas written on three or more days at least two weeks apart, each with a strip
  of those days; a head opens every line on it, oldest first, dated. Naming a head with the Marker, and
  kin words, are still to come.

### 3b. Echoes
On about one day in five, Nave's watercolor plate gives way to one line you wrote about a year ago
this week (`01-home`, left column). It is always a line you wrote, never generated text, and there is
no prompt to act. Gwern's "anti-spaced repetition" is the model: bring something back *after* it has
been forgotten, once or twice in its life.
*Tried in Ink first:* under Heads, "A year ago this week" shows one line, in its own ink, from a page
written within three days of today's date in an earlier year (its underlined heading if it has one).

### 3c. Loose ends, carried forward
- **Detection.** Open tasks are found by **shape, not wording**: a small square you drew at the start
  of a line. A tick inside it, or a line struck through the words, closes it.
- **Carried tasks.** The same task copied to a later week counts as *carried*. This is Bullet
  Journal migration, made visible.
- **The list.** `14-loose` lists them as ink strips with their source and "carried since 4 Jan".
- **Daybook.** Daybook already reprints today's page every morning, so it can carry them forward:
  `15-daybook` shows a printed **Carried forward** box in the day's outer margin.
- **Closing a task.** Ticking a box on the Daybook page closes the original. The server matches the
  tick to the source line; it never edits the source notebook.

### 3d. The Almanac
`16-almanac` shows the year by month, in the words that first became frequent that month. This uses
burst detection over your own vocabulary, with no counts. It is printed once a year as the front
matter of an **Annual**: a typeset volume with that year's index, errata, marked passages and facsimile
plates of your most-revisited pages.
*Prototyped in Ink:* twelve months, three to a row, each with up to four subjects most that month's own
(written then more than at any other time; a simpler cousin of burst detection), no counts; tap a
subject for its ink, turn by year.

---

## 4. The Reference Desk (long-term)

Write a question on an **inquiry slip**, by hand. When the tablet is next online, the question is
answered as a typeset **reply** with numbered citations. Each citation is the ink strip it came from;
tap the number to open the page.

The answer is built from local retrieval: the Register's index plus, later, embeddings. Only the 3–8
passages it needs are sent to an LLM, as text. Whole notebooks are never sent. Medical content means
this must be opt-in, scoped, and shown honestly on the reply: "Answered from the 3 passages shown".

- `17-desk` shows the reply page.
- `20-state-offline` shows the inquiry held until the tablet is online, while the Register's offline
  results are offered meanwhile.

**Why it's last:** it is the most impressive feature and the least necessary one. Most of its
everyday value, "where did I write about X, and what did I say", is already delivered by the
Register and Heads, offline and without a model. Its unique value is *synthesis across passages*.
That is real, but it should be built on top of a Register that already works.

---

## What we deliberately did not design
- **Chat with your notes.** It recreates ChatGPT and puts generated prose at the centre.
- **AI summaries and abstracts written into notebooks.** They substitute for your own words.
  Suggested *titles* are fine as an index entry. A summary page is not.
- **Always-on related-notes sidebars, a links "graph" hairball, auto-tagging every page.**
- **Any reaction while writing.** Nothing moves until the page has been read and reopened.
- **Mood or "insights about you" from pressure and speed.**
