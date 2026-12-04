# Ink (research prototype)

A small AppLoad app on top of the helper in `../helper/`, to show Ocotillo's first surfaces working end to end:

**QML** → AppLoad socket → `ocohelper serve` → Ocotillo's own index and the `.rm` files → **cuttings drawn from your own strokes**.

**Research only.** It is not in `packages/`, not installed anywhere, and has never run on the tablet.

| Page | What it shows |
|---|---|
| **Index** (opens first) | The Register: a back-of-book index to everything written, typeset in two columns like a book's, with letter headings and a thumb index cut into the right edge. `pancreatitis, Fel 3; Wards 1, **5**, 7`: notebook sigla and pages, bold where the word sits in a heading, runs of three pages as a range, a † where the reader was unsure (the ink decides). Concepts stand under their names, their other written forms point to them (*ASCVD, see atherosclerotic cardiovascular disease*), and *see also* names what shares the pages. Tap a word for its concordance, a concept or a see-reference for the concept page, an underlined heading or a word pair (*prickly pear*) for its cuttings, a name in a *see also* line for that entry. The foot spells out the sigla on the sheet. A library of up to 1,500 entries flows from letter to letter and a letter tab turns to its sheet; a larger one is served a letter at a time. |
| **Loose ends** | Rows that start with a box you drew and haven't ticked or struck through, newest page first. A task written again on a later page appears once, at its latest page, with *carried since Jan 4*; ticking it on any later page closes it. |
| **Contents** | Rows holding an underlined word, notebook by notebook, page by page. |
| **Concordance** | Every place a word was written, each cutting washed in ochre under the word. When the word belongs to a concept in the lexicon, a line under the summary offers the same idea under its other written forms: *Also under "diabetic ketoacidosis": AG, DKA, gap, ketosis ›*. |
| **Heads** | The commonplace book's heads, kept for you: the words and ideas you came back to, written on three or more days at least two weeks apart (on two or more when fewer than six reach three, as in a young library), most days first. Each head has its days drawn as ink ticks on one scale running from your first dated page to your latest, over an ochre wash from its first day to its last, so a year-long subject and a summer's one look different at a glance. Tap a head for every line on it, oldest first, each cutting dated. From the helper's `heads` verb (roadmap #10). Under the list, when a page is old enough: *A year ago this week*, one line from a page written within three days of today's date in an earlier year (its heading if it has one), in its own ink, from the helper's `echoes` verb (roadmap #11's Echoes, tried here before the Daybook). Needs page dates, which `.content` gives on the tablet. |
| **Almanac** | A year as twelve months, three to a row, like an almanac's calendar pages: each month's name and up to four subjects most that month's own (a summer of *creosote* and *monsoon*, a winter of *Advent*). No page counts or bars: how much you wrote is not the point (`../07`: no writing stats). Tap a subject for its concordance or concept page; the turner below goes from year to year. From the helper's `almanac` verb. Needs page dates. |
| **Errata** | Words the reader may have misread, each cutting washed under the word, with the printed errata formula beside it: *for metoprolo1 read metoprolol*. Weaker guesses say *perhaps*. Nothing is corrected in the notebook. |
| **Catalog** | A card for each notebook, typeset like a library's: the call number (its siglum) in the margin, the title, an ochre rule, the dates and extent (`Mar 8 – Dec 1, 2026.  7 pp.`), a *Contents* note of the lines you underlined, *See also* the notebooks that share the most with it, and the tracings at the foot (`1. Frost.  2. Harvest.  …  I. Title.`), with the hole for the drawer's rod. Six to a sheet. Tap a subject for its concordance or concept page, a heading for its cutting, a *see also* to turn to that card. A notebook not read yet gets an honest card of its own (`Not yet read: 1 page.`). From the helper's `catalog` verb (roadmap #12). |
| **Concept** | Every place an idea was written, in any of its forms, each form washed. Reached from that line or from a cf. slip. This is the abbreviation-aware search of the roadmap (#6), from the helper's `concept` verb. |

**A cf. slip** sits under a cutting's page number when the helper's `related` verb finds a page elsewhere that shares this row's idea, can say why (a shared concept, two rare words, or one specific word found on those two pages only), and clears the slip threshold. It only appears beside the row that carries the shared idea, at most one per page. Tapping it opens the two lines together, this one and the other page's, with the shared words washed and the reason underneath ("Two pages that share “creosote” and “ocotillo”", or for a concept "One idea on two pages: written “ASCVD” here and “atherosclerotic disease” there"). Each line's words tap through to their concordance as usual. Under the two lines, a quiet *Not related* tells the helper the link is wrong: the pair is never offered again (from either page), and *Undo* takes it back. The mark lives in the helper's `yours.db`, the only thing Ink writes, and stays out of the notebooks.

**Turn to page N.** When Ink's start-up probe finds xochitl's `Library` and a `windowNavigator` (see `../08-page-view-hook.md`), each cutting's locator reads *turn to page 6* in ink, and a tap opens that notebook at that page, the way our note-links mod does. Ink keeps its place and closes, so the page is not hidden behind it; reopened within half an hour it comes back to the same screen and sheet. A notebook that is only in the cloud says *Download "…" to this tablet first*. Without the probe's yes, the locator stays a grey *page 6* and does nothing.

**Tap any written word** on any page to open its concordance. The page turns in sheets of eight, with no scrolling, for e-ink. Nothing is written into a notebook, and xochitl's files are never opened for writing. What Ink does write stays in its own state folder: its index, and any "Not related" marks.

| File | What it is |
|---|---|
| `ui/main.qml` | The pages and the AppLoad client: knock until the backend answers, then one request per list, and one `strip` and one `related` per visible row (each page asked once). |
| `ui/InkStrip.qml` | Draws one row from the helper's `strip` reply on a Canvas: ochre washes under the ink, ballpoint/fineliner as ink, highlighter as a translucent wash, erasers skipped. It maps a tap back to page units to name the written word. |
| `ui/state.js` | Request bookkeeping in plain JS. xochitl's Qt drops in-place changes to objects held in a QML `property var`, so none are made there. |
| `try-on-tablet.sh` | From the Mac over USB, with Dakota's go-ahead only: `dry-run` (helper in `/tmp`, counts and timings, then deleted), `install`, `uninstall`. |
| `manifest.json`, `icon.png`, `build.sh` | Builds `dist/ocotillo-ink/`: `resources.rcc`, the icon (Claude's placeholder: *Ink* in italic over an ochre wash), plus the static aarch64 helper as `backend/entry`, Claude's sample concept lexicon as `backend/lexicon.txt`, and the everyday-English list as `backend/common-en.txt` when it has been made (`../helper/tools/make_common_en.py`; CC BY-SA 4.0 data, so not committed). AppLoad starts the helper as `entry <socket>`, which runs serve mode. A lexicon in the helper's state directory wins over the shipped one. |
| `sim/make_xochitl.py` | Lays out the synthetic library like the tablet: index, `.metadata`, `.content`, `.rm`. |
| `sim/run.py` | Runs the app on a desktop against the real helper. It uses a stand-in for AppLoad's QML type that drives the same socket protocol. It saves screenshots, performs real taps through the MouseAreas (a written word, the "Also under" line, a cf. slip, a letter tab, index entries of each kind), checks every sheet of the index for overflow, and refuses to run if the QML mutates a var property in place. `INK_INDEX_ONLY=1` runs the index part alone, for a library without ink. Stand-ins for xochitl's `Library` and a `windowNavigator` let it tap *turn to page N*; `INK_XOCHITL=none` leaves them out, `INK_OPEN_ONLY=1` stops after that check. |
| `shots/` | Screens from the run, synthetic library plus one notebook outside the index, 1620×2160: 01–04 the first pages and a tap; 05 "Also under"; 06 the concept page; 07 cf. slips; 08 after following one (the two lines together); 08b the same view for a concept, drawn from a slip built by hand from two real DKA rows, since no concept slip clears the threshold on this small library; 09 the Errata tab; 10 the Index; 11 after tapping a letter tab; 12 a word pair's cuttings; 13 and 13b the Catalog's two sheets; 14 a heading tapped on a card; 02b the second sheet of Contents with *turn to page N*; 15 Heads; 16 one head, oldest first; 17 the Almanac for 2026, 17b turned back to 2025. The footer says how many pages are read and how many are not read yet. |

## Reproduce

```
cd ../helper && ./build.sh
cd ../app/sim
python3 make_xochitl.py <lab out dir> /tmp/xochitl          # lab out dir from lab/synth_corpus.py + lab/synth_rm.py
python3 run.py ../../helper/out/ocohelper-x86_64 /tmp/xochitl /tmp/ink-state /tmp/ink-shots attention
```

## Verified (desktop, synthetic library)

- The first screen is ready about 1 s after start, including the helper's first snapshot, build and concept tagging.
- No QML warnings.
- A real tap on "alcohol" in a concordance cutting opens the concordance for "alcohol".
- In the concordance for "ketones", a real tap on *Also under "diabetic ketoacidosis"* opens the concept page: 4 rows, written AG, DKA, gap, ketones and ketosis.
- A real tap on the Errata pill lists `metoprolo1` and `furosemlde`, with their ink. The footer reads "28 pages read, 1 not read yet".
- In the concordance for "creosote", the Adversaria cutting carries *cf. Garden Book, p. 2*; a real tap opens the two lines together ("creosote, ocotillo", both words washed). A real tap on *Not related* stops the helper offering the pair; *Undo* brings it back (checked against the helper's own `related` output after each tap). No concept-explained slip clears the threshold on the 28-page library, so the simulator draws that view from a hand-built slip (two real DKA rows, "AG" and "ketosis", each washed).
- **Index:** a real tap on the Index pill shows 137 entries on 4 sheets; a tap on a letter tab turns to its sheet; taps on `ACGME` (a word), `A1c, see diabetes` and `prickly pear` open the concordance, the diabetes concept page and the pair's two cuttings; taps on *see also* names open a concept page (*cardiovascular risk*, under the ASCVD entry) and a word's concordance (*parable*, under Advent); back returns to the same sheet. Every sheet of every letter fits its columns (tallest 1,387 of 1,400 px).
- **Catalog:** a real tap on the Catalog pill shows 8 cards on 2 sheets (one for the notebook not read yet), no note clipped on any card; real taps on a subject (*Parable*), a contents heading (*Advent, first week*) and a *see also* open the concordance, the heading's cutting, and mark the other notebook's card. On the 5,000-page stress library: 125 cards on 21 sheets, none clipped (notebooks without a title are named by their siglum).
- **Index at scale:** on the 5,000-page stress library (2,954 entries, served a letter at a time) all 139 sheets fit (tallest 1,392 of 1,400 px), with no QML warnings.
- **Heads:** a real tap on the Heads pill lists 9 heads on 2 sheets (*attention* on 7 days in 4 notebooks, then *rain*, *pancreatitis*, …); all 30 ticks on the first sheet land on their strips. A real tap on *Attention* opens its 8 lines oldest first (Nov 30, 2025 to Dec 1, 2026), each dated, the word washed; back returns to Heads. Under them, with the date set to Dec 3, 2026, *A year ago this week* shows *Advent, first week* in its ink (Adversaria — 2025, Nov 30, 2025). The tablet build answers the same 9 heads and 1 echo under emulation.
- **Almanac:** a real tap on the Almanac pill draws 2026's twelve months, all with subjects (26 pages); a real tap on a subject (*Gawande*) opens its concordance, back returns to 2026, and a real tap on the year turner goes to 2025 (2 pages in 2 months). Both builds answer the same under emulation.
- **Turn to page N**, against stand-ins for xochitl (a `Library` singleton, and an item elsewhere in the window carrying `windowNavigator`, as the home sidebar does): the probe finds both (the walk reaches it 6 items in); on the second sheet of Contents a real tap on *turn to page 6* in an archived notebook only shows the Download line; in a present one it calls `open("legacydevice/window/main", …)` with the notebook's id and page index 5, and Ink closes; reopened, Ink is back on Contents, sheet 2. With `INK_XOCHITL=none` every locator is a plain *page N*, none tappable.
- The `dist/` folder builds: the rcc is about 220 KB and the helper 1.7 MB.

## Before it could go on the tablet

- **Needs Dakota's go-ahead.** `try-on-tablet.sh` (run on the Mac, tablet on USB) has three steps:
  - `dry-run`: the helper alone in `/tmp` on the tablet. It snapshots the live index, builds Ocotillo's index, prints counts and timings only (no note text), and deletes everything it copied. No restart, nothing installed. Rehearsed here against the synthetic library with the x86 build.
  - `install`: copies `dist/ocotillo-ink` into `/home/root/xovi/exthome/appload/`. Then open AppLoad, tap Reload, tap Ink. No restart happens. The helper writes only `/home/root/.local/share/ocotillo/ink/` (a snapshot copy and its index, about 5 KB per page; its own folder, because `ocotillo/` also holds the ocotillo-screens plates, which `uninstall` must not remove).
  - `uninstall`: removes both folders.
- **Unverified on the device:**
  - "turn to page N": whether Ink's probe finds xochitl's `Library` and a `windowNavigator` from inside AppLoad (`try-on-tablet.sh probe` prints the line). If not, every locator stays a plain grey "page N" and nothing else changes (see `../08-page-view-hook.md`);
  - Canvas drawing speed on the A53 with 8 cuttings of about 40 strokes each;
  - whether AppLoad passes the socket the same way the Mods app's bridge expects;
  - the first full build time on the real library, expected to be seconds.
- **Missing:**
  - the real icon (`icon.png` is a placeholder; art brief: a single ochre ink stroke on white, like a wash under a word, 200×200, in the family of the YNAB and Sudoku icons);
  - a check of "carried" tasks on real notebooks: they date a page by its "modifed" time in `.content`, else by the notebook's, and whether real pages carry that time is unverified;
  - a lexicon drawn from Dakota's own vocabulary (see `../09-note-linking.md`);
  - a slip threshold tuned on real pages: the dry run's `links` counts and Dakota's own "Not related" marks are what it waits for.
