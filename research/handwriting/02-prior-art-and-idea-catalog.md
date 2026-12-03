# Ocotillo: prior art and a catalog of ideas

### How a notebook could understand what is written in it without turning into a computer

*Research memo, December 2026. It covers the reMarkable Paper Pro (1620×2160, 229 ppi, Cortex-A53, 2 GB RAM). Raw material: the local SQLite FTS5 index of handwriting recognition, which holds one row of plain text per page plus a mapping from each recognized word to its ink strokes. Recognition is done in the cloud, arrives hours late, and can be wrong.*

Conventions: when a claim comes from a source, the URL follows it inline. Claims with no URL are my own synthesis or general knowledge. I flag them where it matters. Scores are gut feel on a 1–5 scale: **N** = novelty, **U** = everyday usefulness for this owner.

---

## 0. The short version: ten principles the research keeps pointing to

1. **The page is the document, and recognized text is only a finding aid.** Every surface Ocotillo makes should lead back to ink. It should show cropped handwriting, not machine text, wherever it can. The professional indexers' case against "search instead of an index" ([PTG Indexers](https://www.ptg-indexers.org.uk/about/searchvsindex.htm)) and the probabilistic-indexing work on historical handwriting ([Vidal et al.](https://kups.ub.uni-koeln.de/7783/1/07_vidal.pdf)) agree that a transcript is a means of finding things and never the authority.
2. **Back matter beats chatbots.** Over 800 years, books developed a quiet, highly evolved set of finding aids: index, concordance, table of contents, running heads, catchwords, errata, colophon. Each one is a typographic answer to a retrieval problem. Ocotillo can *typeset* its intelligence instead of *speaking* it.
3. **Keep the cost of ignoring low.** Rhodes's Margin Notes, a just-in-time retrieval agent, puts suggestions in the margin with a "ramping interface". There, "no user thought or action is required to display the suggestion box", and each further reveal costs effort in proportion to the information it gives ([Rhodes](https://web.media.mit.edu/~lieber/IUI/Rhodes/Rhodes.html)). This is the template for any proactive surface.
4. **Calm means using the periphery.** Weiser and Brown say "technologies encalm as they empower our periphery" ([calmtech.com](https://calmtech.com/papers/designing-calm-technology)). Amber Case adds "Technology can communicate, but doesn't need to speak" and "should work even when it fails" ([O'Reilly](https://oreilly.com/content/principles-calm-technology-we-are-not-bad-at-technology-technology-is-bad-at-us)).
5. **Slowness is a feature.** Hallnäs and Redström: "When we use a thing as an efficient tool, time disappears". Accepting "an invitation for reflection" makes "time appear" ([philosophy of slow technology](https://acta.sapientia.ro/content/docs/on-the-philosophy-of-slow-technology.pdf)). Overnight batch processing, done while the tablet charges, fits this ethic as well as the hardware.
6. **Avoid premature organization.** The NoteCards team found that forcing users to title and file ideas early broke down, and that experienced users fell back on piles ([Halasz](https://www.ics.uci.edu/~redmiles/ics227-SQ04/papers/Hypertext/Secondary/p836-halasz.pdf)). Ocotillo should derive structure afterward and never ask for it up front.
7. **Recognition will fail, so make the failure visible and pleasant.** The Inkbase authors found that recognition failures "leave the user feeling powerless and mystified". They recommend transparent, inspectable heuristics and recognition the user invites rather than recognition everywhere ([Ink & Switch, Inkbase](https://www.inkandswitch.com/inkbase/)). Early modern print solved the same problem with the **errata leaf** ([Folger](https://www.folger.edu/blogs/collation/correcting-mistakes)).
8. **Select, don't hoard.** Drexel (1638): "It is a vice to excerpt everything" ([Blair 2004](https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf)). Luhmann's keyword register deliberately gave only 1–3 locations per term and let cross-references do the rest ([Schmidt, Luhmann-Archiv](https://www.uni-bielefeld.de/fakultaeten/soziologie/forschung/luhmann-archiv/pdf/jschmidt_zettelkasten-als-uberraschungsgenerator.pdf)).
9. **Surprise should be designed in.** Luhmann called his box a "Überraschungsgenerator" (surprise generator) and a communication partner (same source). Gwern's "anti-spaced repetition" deliberately brings items back *after* you have forgotten them, as a "serendipity generator" ([gwern.net](https://gwern.net/anti-spaced-repetition)).
10. **Design for e-ink: paginate, keep layouts stable, avoid animation.** Typical guidance is to paginate instead of scrolling, keep layouts stable so partial refresh works, avoid motion, and use the display's persistence ([EI2030 notes](https://hackmd.io/@EI2030/HkvJEvsKu)). A printed page is the natural unit of display.

---

## 1. Historical practices and what each teaches

### 1.1 Commonplace books, loci communes, and Locke's index (1685/1706)
- **What it is:** Renaissance readers copied passages under topical "heads" (loci communes) for later reuse. Ann Blair separates two forms. **Adversaria** are notes "generally presented in the order of the text from which they were produced". **Commonplaces** are passages "copied and sorted under a thematic or topical heading to facilitate retrieval". Bacon judged commonplaces "of far more profit, and use" ([Blair 2004](https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf)).
- **Locke's method:** a two-page index at the front of the notebook. Each initial letter is paired with the first vowel that follows it, so EPISTOLA goes under "E·i". Each letter-vowel cell points to a page. Many heads share a page, which saves paper compared with preassigning pages to letters ([Public Domain Review](https://publicdomainreview.org/collection/john-lockes-method-for-common-place-books-1685)). In the 19th century John Todd turned this into the printed *Index Rerum*: an index of *pointers* into books the owner already had, not copied extracts. Surviving copies were used unevenly. Some fell silent after an early burst and one was taken up again decades later. Owners included physicians and ministers ([jmcvey.net essay](https://jmcvey.net/rerum/essay.htm)).
- **Lessons for Ocotillo:**
  - The index can be a **page with a layout**, not a query box.
  - "Heads" are chosen by the owner. The machine's job is the drudgery of locators.
  - Uneven, bursty use is normal. The system should welcome a return after a long gap rather than nag.
  - The owner's "Adversaria" notebook is, by the classic definition, *text-ordered* notes waiting to be digested into commonplaces. That is a precise job description for Ocotillo.

### 1.2 Drexel, Sacchini, and early modern note-taking manuals
- Drexel's *Aurifodina* (1638) recommends three kinds of notes: lemmata (bibliographic pointers under heads), adversaria (copied passages), and historica/exempla (anecdotes). Each kind is indexed "in a separate octavo-sized notebook" arranged alphabetically. Bacon: "the bare Note itself is nothing so much worth, as the suggestion it gives the Reader" ([Blair 2004](https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf)).
- Blair also records a manuscript of medical remedies made from slips cut and pasted under disease headings, mixing reading notes, personal observations and printed passages ([Harvard Gazette](https://news.harvard.edu/gazette/story/2010/12/ye-old-information-overload/)). This is the early modern ancestor of a physician's personal case file.
- **Lesson:** the value of a note is "the suggestion it gives". Resurfacing should aim at *provocation*, not recall drills.

### 1.3 Hypomnemata
- Foucault's reading of the Greek hypomnemata: notebooks as "an accumulated treasure for rereading and later meditation" that "must be reread from time to time so as to reactualize their contents". He contrasts them with confessional diaries ([Wikipedia: Hypomnema](https://en.wikipedia.org/wiki/Hypomnema)).
- **Lesson:** rereading is the practice and storage is only the substrate. A notebook that "understands itself" should make *rereading* graceful, and that is all.

### 1.4 Marginalia (H. J. Jackson)
- Jackson's periodization: before 1700 annotators argued with texts and with each other. From 1700 to 1820 they were more inclined to circulate and share their notes. After 1820 annotation became private self-expression. Marginalia often imply an audience, made "in the presence of silent witnesses". Coleridge's friends asked him to annotate their books ([NYRB review](https://www.nybooks.com/articles/2001/11/29/the-reader-strikes-back/)).
- Gabriel Harvey annotated with a reusable **catalog of symbols** (a Mars-like sign beside passages about war) and cross-referenced his books into a web. The Archaeology of Reading project logged more than 1,000 people, 100 places and 350 books he mentions. Grafton and Jardine called this "reading for action" ([JHU Hub](https://hub.jhu.edu/magazine/2016/winter/marginalia-archaeology-of-reading)). See also [Annotated Books Online](https://www.annotatedbooksonline.com/).
- **Lessons:**
  - The owner's *private symbol system* (stars, arrows, boxes, manicules) is itself data.
  - The margin is a place for a second voice. Ocotillo can be a quiet second annotator, like Harvey's typeset descendant, but always visually distinct from the owner's hand.

### 1.5 Florilegia and concordances (Hugh of St Cher, Conrad of Halberstadt, Cruden)
- The first Bible concordance was compiled in Paris in 1230–39 under the Dominican Hugh of St Cher, reportedly with up to 500 friars. Verses did not exist yet, so each chapter was split into seven parts labelled A–G. The first version listed only *locations* and was of limited use. Around 1250–52, English Dominicans added full quotations. Conrad of Halberstadt (1310) cut those quotations to key words, and that version became very popular ([historyofinformation.com](https://historyofinformation.com/detail.php?entryid=2310)).
- Alexander Cruden compiled his 1737 concordance alone, added each verse's surrounding sentence, and later styled himself "Alexander the Corrector" ([Wikipedia](https://en.wikipedia.org/wiki/Alexander_Cruden)).
- **Lessons:**
  - A bare list of locators is weak. The *keyword shown in a short context* is what made concordances useful.
  - For Ocotillo, the "short context" can be **the handwriting itself**: a cropped strip of ink around the word. Nobody has a concordance of their own hand.
  - The A–G sub-chapter trick maps onto a handwritten page: locate by page plus a coarse region (upper, middle or lower third) when exact word geometry is uncertain.

### 1.6 KWIC (Luhn, 1958; Crestadoro, 1856)
- Luhn introduced KWIC in November 1958 and produced the conference program's KWIC indexes on his own equipment. The idea goes back to the librarian Andrea Crestadoro (1856–64) ([historyofinformation.com](https://www.historyofinformation.com/detail.php?id=2065)).
- Luhn's 1958 auto-abstract used word frequency with high and low cutoffs, then scored clusters of significant words. A gap of "four or five non-significant words" ended a cluster, and the score was (significant words)² / span length ([Luhn 1958 PDF](https://courses.ischool.berkeley.edu/i256/f06/papers/luhn58.pdf)).
- **Lesson:** KWIC is a *visual alignment*. Every occurrence of a word is lined up in a central column. Rendered with ink snippets, this is a striking, typographic, e-ink-friendly display. Luhn's simple significance math is ideal for an A53.

### 1.7 Back-of-book indexing craft (Society of Indexers, Chicago)
- An index is not a concordance. It is "selective" and "interpretive". Search fails in three ways:
  - **The real subject:** "farm waste pollution" and "agricultural runoff" share no words.
  - **Subdividing:** Newton appears 138 times. An index breaks the topic into subentries with no more than about three locators each.
  - **Vocabulary control:** synonyms, figurative language.

  The best approach is to search the text *and* search a good index ([PTG Indexers](https://www.ptg-indexers.org.uk/about/searchvsindex.htm); see also the [Society of Indexers on good indexes](https://www.indexers.org.uk/posts/qualities-of-a-good-index/) and [Chicago Manual ch. on Indexes](https://www.chicagomanualofstyle.org/book/ed18/part3/ch15/toc.html)).
- Dennis Duncan's history notes that early printed indexes stirred anxiety that people would read the back instead of the book. Indexers sometimes used the form for mischief ([complete-review on Duncan](https://www.complete-review.com/reviews/books/duncand.htm)).
- **Lessons:**
  - Use **"see" and "see also"** as the grammar of cross-reference.
  - Cap locators per subentry.
  - **The owner is the indexer and Ocotillo is the indexer's assistant.** It proposes, the owner confirms with a pen stroke.

### 1.8 Zettelkasten (Luhmann)
- Fixed numbers such as 1,1, then 1,1a between 1,1 and 1,2, then 1,1a1, allow endless internal branching. The register has about 3,200 entries in the second collection but usually only 1–3 locations per term. The person index has about 300 names. Luhmann: "Eine Notiz, die an dieses Netz nicht angeschlossen ist, geht im Zettelkasten verloren" (a note not connected to this network is lost in the Zettelkasten). The box is a "Kombination von Unordnung und Ordnung" (combination of disorder and order) ([Schmidt](https://www.uni-bielefeld.de/fakultaeten/soziologie/forschung/luhmann-archiv/pdf/jschmidt_zettelkasten-als-uberraschungsgenerator.pdf)).
- **Lessons:**
  - Give **stable, human-writable addresses** to pages, so the owner can *write* a cross-reference by hand ("→ Adv 3/14") and have it resolve.
  - The sparse register is a model for the index: entry points, not exhaustive lists.

### 1.9 Index cards and catalogs (Linnaeus, Cutter)
- Linnaeus moved to uniform 7.5×13 cm slips around 1767–73, because bound notes could not take insertions or be rearranged ([Müller-Wille & Charmantier, PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC3878424)).
- Cutter's *Rules for a Dictionary Catalogue* (1876) set out the catalog's "objects": to let someone find a book by author, title or subject, and to show what the library holds on a subject ([Project Gutenberg](https://gutenberg.org/files/59215/59215-h/59215-h.htm)). This is from memory. The page did not load in my session.
- **Lesson:** a **catalog card** is a perfect, small, typeset summary unit for a notebook or a page. It has a title, dates, extent, subject "tracings" and see-also references. It is dense, fixed-layout and lovely on e-ink.

### 1.10 Memex trails (Bush, 1945)
- "The human mind … operates by association." When a user builds a trail, "he names it, inserts the name in his code book". Bush predicted "Wholly new forms of encyclopedias … with a mesh of associative trails running through them" ([As We May Think](https://www2.cs.sfu.ca/~cameron/Teaching/470/vbush.html)).
- **Lesson:** trails are *authored sequences* with names. They are not automatic graphs. A trail through one's own pages, such as "everything that led to my view on X", is a gift to one's future self.

### 1.11 Transclusion and visible links (Nelson, Xanadu)
- The Xanadu patterns include visible links that show destination context, parallel documents side by side, transpointing windows, and bidirectional links ([Maggie Appleton](https://www.maggieappleton.com/xanadu-patterns)).
- **Lesson:** a cross-reference should show *a fragment of the destination* (a strip of ink), not a bare pointer. Nelson's "parallel documents" fits a two-page spread on a 1620×2160 portrait screen poorly. A **half-height parallel view** (top: this page, bottom: the cited page) is the e-ink version.

### 1.12 Catchwords, running heads, errata, cancels
- **Catchwords:** the first word of the next page, printed at the foot of the current page to help binders and readers ([Wikipedia: Catchword](https://en.wikipedia.org/wiki/Catchword)).
- **Errata:** errata lists that readers were expected to fix by hand, cancel slips pasted over errors (a 1613 Bible has "Jesus" pasted over "Judas"), and readers who follow some corrections but ignore others ([Folger](https://www.folger.edu/blogs/collation/correcting-mistakes); [Folger on cancel slips](https://folger.edu/blogs/collation/correcting-with-cancel-slips)).
- **Lessons:**
  - Catchwords become **threading cues** between pages and notebooks.
  - Errata are the honest, beautiful format for *recognition uncertainty*. The original stays untouched and corrections live in a separate leaf.

### 1.13 Glossed pages (Glossa Ordinaria)
- In a 12th-century glossed Bible, the text sits in a central column and the gloss surrounds it in smaller script, sometimes between the lines. The layout "helped to assure that the interpretation at hand was apt and approved" ([Harvard Take Note](https://takenote.library.harvard.edu/62-guiding-reader.md); [Yale guide](https://guides.library.yale.edu/history_bible/glossa-ordinaria)).
- **Lesson:** this is a 900-year-old UI for "related material shown around the primary text without displacing it". PARC's *Fluid Documents* rediscovered it digitally: glosses expand in place beside the text while the surrounding typography makes room ([Stanford HCI abstract](https://hci.stanford.edu/seminar/abstracts/98-99/990409-zellweger.html)).

### 1.14 Library date-due slips
- Adam Smyth reads date stamps as a book's biography. One book sat 37 years between two stamps, "a life of two moments". Stamps show bursts and "lean years". Most of a book's life is non-use, and that stillness is moving ([Smyth](https://adamsmyth.substack.com/p/library-stamps)).
- **Lesson:** a **revisit ledger** on each page, recording the dates it was reopened, is calm, true and poignant. It is the opposite of a "views" counter.

### 1.15 Almanacs and books of hours
- Early American almanacs were sold **interleaved** with blank leaves, one facing each month's calendar page. People such as Washington ("Where & How my time is Spent") kept terse daily records in them ([Commonplace](https://commonplace.online/article/redeeming-the-almanac/?print=pdf)).
- Books of hours open with a liturgical calendar that marks feasts, then the hours ([Met essay](https://www.metmuseum.org/en/essays/the-book-of-hours-in-medieval-christianity); [Harvard structure](https://library.harvard.edu/collections/picturingprayer/structure.html)).
- **Lesson:** a *calendar that recurs* is a scaffold for resurfacing. The owner's sermon and gospel reflections can be keyed to the liturgical and lectionary cycle, so that past reflections return when the same passage comes around again. That is resurfacing with a reason older than any algorithm.

### 1.16 Lab notebooks
- Bound books, numbered pages, no removed pages, dated entries, a table of contents kept at the front, errors struck through rather than erased ([NCI guide](https://techtransfer.cancer.gov/intellectualproperty/inventions/inventor-guidance/guide-keeping-laboratory-records-dos-dont); [Reed College](https://www.reed.edu/writing/writing_across_disciplines/lab_notebook.html)).
- **Lessons:** strike-through rather than erasure keeps the record (palimpsest ethics). A front-matter **table of contents** is a convention the owner already knows from bullet journaling.

### 1.17 Bullet journal: index and threading
- In threading, the next or previous page number of a collection is written beside the current page number, so a collection can be followed without going back to the index ([bulletjournal.com](https://bulletjournal.com/blogs/bulletjournalist/threading)).
- **Lesson:** threading is manual catchwords. Ocotillo can *propose* threads and draw them in a typographic, non-ink style.

### 1.18 Wunderkammer and palimpsest
- Cabinets of curiosity grouped objects by the collector's intuition and *juxtaposition*, not by system. The risk is loss of context ([The Appendix](https://theappendix.net/posts/2012/11/cabinets-of-curiosity-the-web-as-wunderkammer)).
- The Archimedes palimpsest's erased undertext was recovered with multispectral imaging ([RIT](https://www.rit.edu/news/finding-hidden-text-historical-documents)).
- **Lesson:** juxtaposition is a legitimate serendipity engine *if each item carries provenance* (date, notebook, page). A palimpsest view shows the *order of strokes* on a page as strata.

### 1.19 Commonplace culture's failure mode
- Blair notes that notes often *substituted* for sources and that "the vast majority of notes are designed for short-term use and do not survive at all" ([Blair 2004](https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf)).
- **Lesson:** do not pretend every page deserves resurfacing. Most pages are scaffolding. Weighting signals such as underlines, revisits and owner marks matter more than raw text similarity.

---

## 2. IR and text-mining techniques for a small, noisy personal corpus

The corpus is probably thousands of pages, not millions. Text is noisy, recognition arrives late, and the CPU is a Cortex-A53 with 2 GB of RAM. The practical consequence: **classical lexical statistics are the backbone**, run in batch while the tablet is charging. Embeddings are optional. An LLM is optional and never on the critical path.

| Technique | What it gives Ocotillo | Fit to hardware and noise |
|---|---|---|
| **BM25 via FTS5** (`bm25()` built in) | Ranked search and "more like this page" | Native to the existing index ([SQLite FTS5](https://sqlite.org/fts5.html)) |
| **FTS5 trigram tokenizer** | Substring and fuzzy matches that survive one-character misrecognitions | Native. A second shadow table over the same text ([SQLite FTS5](https://sqlite.org/fts5.html)) |
| **spellfix1 + editdist3 cost tables** | "Did you write…" candidate words from *your own vocabulary*. A cost table can encode *your* HWR confusions (rn↔m, cl↔d, u↔n) | Native loadable extension. Supports per-character costs and a phonetic hash ([SQLite spellfix1](https://sqlite.org/spellfix1.html)) |
| **OCR-robust retrieval** | On corrupted text, fused substring candidates plus context bigrams beat plain search. Small candidate sets (2–5) work best, and too many cause drift ([Georgetown, Soo et al.](https://ir.cs.georgetown.edu/downloads/jason-soo-EI-2016.pdf)) | Directly applicable |
| **Probabilistic indexing** | Keep *alternatives with confidence* instead of the single best transcript. A tunable threshold trades precision for recall. Usefulness is claimed even at AP≈0.5 compared with paging by hand ([Vidal et al.](https://kups.ub.uni-koeln.de/7783/1/07_vidal.pdf)) | Only if reMarkable's index exposes alternatives or confidences. If not, approximate with spellfix candidates |
| **Luhn significance / TF-IDF** | Distinctive words per page, running heads, auto-abstract sentences | Trivial cost ([Luhn 1958](https://courses.ischool.berkeley.edu/i256/f06/papers/luhn58.pdf)) |
| **Keyness (log-likelihood, log-odds)** | "What makes *this notebook / month* different from the rest of my writing" | Trivial cost ([Rayson & Potts](https://eprints.lancs.ac.uk/157063/1/06_Rayson_Potts_18jun19_clean.pdf); [Brown keyness slides](https://browndw.github.io/textstat_docs/lectures/slides/lec_keyness.html)) |
| **YAKE** | Unsupervised keyphrases from a single document, with no corpus needed ([YAKE GitHub](https://github.com/LIAAD/yake)) | Light |
| **TextRank** | Keyword graph over a co-occurrence window ([Mihalcea & Tarau 2004](https://web.eecs.umich.edu/%7Emihalcea/papers/mihalcea.emnlp04.pdf)) | Light |
| **Co-occurrence / PMI graph** | Candidate "see also" pairs | Light |
| **Kleinberg burst detection** | "Seasons of attention": when a term went from background to burst. On email, bursts lined up with deadlines and events ([Kleinberg KDD 2002 summary](https://cs.cmu.edu/~wcohen/10-802/fixed/Kleinberg%2C_KDD_2002.html)) | A dynamic program over daily counts. Light |
| **Novelty / first-story detection** | "First time this term appears in your hand" | Light ([TDT, Allan et al.](https://ciir-publications.cs.umass.edu/pub/web/getpdf.php?id=201)) |
| **Topic models** | Long-run themes. Blevins's study of Martha Ballard's diary found a seasonal "cold weather" topic, a rising housework trend and an emotional spike in 1803–04. Caveats: abbreviations and misspellings, and labels are human interpretations ([Blevins](https://cblevins.github.io/posts/topic-modeling-martha-ballards-diary/)) | Medium. Run monthly. Use for *annual* artifacts, not daily UI |
| **MMR** | Pick related items that are not redundant with one another ([Carbonell & Goldstein](https://www.cs.cmu.edu/~jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)) | Trivial |
| **Serendipity research** | Serendipity is relevance + novelty + unexpectedness ([Kotkov et al. survey](https://link.springer.com/article/10.1007/s13042-017-0762-9); [interview study](https://arxiv.org/pdf/2505.15440)) | Guides scoring |
| **Readwise-style resurfacing** | Chance proportional to a source's share of highlights. "Each time a highlight is shown, its probability of resurfacing is significantly decreased". A quality filter drops fragments ([Readwise docs](https://docs.readwise.io/readwise/docs/faqs/reviewing-highlights)) | Trivial |
| **Anti-spaced repetition** | 1–4 lifetime reviews at geometrically growing intervals. Upvote or downvote changes the ratio ([Gwern](https://gwern.net/anti-spaced-repetition)) | Trivial. The best fit for a commonplace book |
| **Local medical abbreviation handling** | Abbreviations are ambiguous (DOA means date of admission *or* dead on arrival). 4.7% of MedMarx errors were attributed to abbreviations ([StatPearls/NCBI](https://www.ncbi.nlm.nih.gov/books/NBK519006/)). UMLS lexical resources can disambiguate ([PubMed](https://pubmed.ncbi.nlm.nih.gov/22195128/)). scispaCy has an abbreviation detector ([arXiv](https://arxiv.org/pdf/1902.07669)) | Use a small curated local list for *query expansion only*. Never rewrite the owner's text |
| **Embeddings (optional)** | Semantic "see also" that bridges different wording ("farm waste" vs "agricultural runoff") | A local vector extension exists for SQLite ([sqlite-vec / Mozilla Builders](https://builders.mozilla.org/project/sqlite-vec/)). A small sentence-embedding model run nightly over a few thousand pages is *plausible* on an A53. That is my estimate and should be benchmarked. Lexical statistics should work first |

**Uncertainty doctrine.** Proactive surfaces (margin slips, catchwords) favor **precision**: one excellent suggestion or nothing. On-demand surfaces (the concordance, search) favor **recall**, split into "Found" and a quieter "Possibly also" section that shows the ink snippet so the owner's eye does the final recognition. This follows the precision/recall threshold logic in probabilistic indexing ([Vidal et al.](https://kups.ub.uni-koeln.de/7783/1/07_vidal.pdf)) and in confidence-pruned word spotting ([arXiv 1903.10930](https://ar5iv.arxiv.org/html/1903.10930)).

---

## 3. Experimental HCI, pen computing, and the market

### 3.1 Research precedents
- **InkSeine** (Hinckley et al., CHI 2007): in-situ search from ink. You lasso handwriting to query it. An incomplete lasso leaves a **breadcrumb**, "a visible and persistent representation of a query", that can be moved like ink. The design "maintains the primacy of inking above all other tasks". Users wanted results *beside* their notes, not in big lists ([paper PDF](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/chi2007-inkseine.pdf)). *The single most relevant precedent for Ocotillo's query interaction.*
- **XLibris (FX Palo Alto):** freeform digital ink annotations on documents. It derived links from **matching ink shapes** ("many-to-many links based on matching ink shapes") and from statistical similarity ([Golovchinsky, Spatial Hypertext](https://people.engr.tamu.edu/shipman/SpatialHypertext/SH1/golovchinsky.htm)). The companion paper is "From Reading to Retrieval: Freeform Ink Annotations as Queries" (SIGIR 1999) ([webis anthology](https://ir.webis.de/anthology/1999.sigirconf_conference-99.4/)). *Precedent for "what did I underline" and owner-defined sigla.*
- **Remembrance Agent / Margin Notes** (Rhodes, MIT): just-in-time retrieval from your own files, shown in the margin. There is a relevance threshold, a ramping interface, five explanatory keywords on demand, and a bar instead of a number ([Rhodes](https://web.media.mit.edu/~lieber/IUI/Rhodes/Rhodes.html); [thesis](https://dspace.mit.edu/handle/1721.1/9022)). *The template for see-also slips.*
- **Fluid Documents** (PARC): glosses that expand in place beside the text, with typographic negotiation ([Stanford abstract](https://hci.stanford.edu/seminar/abstracts/98-99/990409-zellweger.html)).
- **NoteCards** (PARC): seven issues, including search/query, virtual structures defined by query, computation, and *premature organization* ([Halasz](https://www.ics.uci.edu/~redmiles/ics227-SQ04/papers/Hypertext/Secondary/p836-halasz.pdf)).
- **Lifestreams** (Freeman & Gelernter): a single time-ordered stream with a **future** section where reminders are deposited, substreams as live queries, and a "summarize" operation ([Yale](https://www.cs.yale.edu/homes/freeman/ericchi96.html)). *Precedent for time-capsule pages.*
- **Ink & Switch:**
  - *Inkbase*: programmable ink. Spatial queries were natural, but recognition was unreliable and messy real-world ink broke the queries. They suggest the fidelity of a tool "should match the maturity of the idea" ([Inkbase](https://www.inkandswitch.com/inkbase/)).
  - *Muse*: "Avoid toolbars, buttons, or other administrative debris". Users valued PDF overview grids and first-class excerpts that link back to their source ([Muse](https://www.inkandswitch.com/muse/)).
  - *Local-first*: you own your data, in spite of the cloud ([essay](https://inkandswitch.com/local-first/)).
  - *Crosscut* and *Potluck* (gradual enrichment of plain text with live structure) are also relevant ([Potluck](https://inkandswitch.com/potluck)).
- **Microsoft Research pen work:** *As We May Ink?* (Riche, Henry Riche, Hinckley et al., CHI 2017). A diary study (26 participants, 493 entries) found 8 analog pen activities and 9 pen affordances, validated with a 1,633-person survey ([project](https://www.microsoft.com/en-us/research/project/as-we-may-ink/)). Also *WritLarge*, *Pen + Touch = New Tools*, and *Informal Information Gathering Techniques for Active Reading* ([MSR publications](https://www.microsoft.com/en-us/research/project/pen-touch-interaction/publications/)).
- **Anoto / Livescribe and paper-digital research:** digital pen on dot-pattern paper, PaperProof proof editing, the Stanford PaperToolkit ([PaperProof](https://hxi.ucsd.edu/publication/2008-weibel-chi-paperproof/); [PaperToolkit](https://swap.stanford.edu/was/20151211033644mp_/http://hci.stanford.edu/publications/2008/papertoolkit-uist2008.pdf)). The lesson: *proofreaders' marks* are a mature pen-command grammar.
- **Dynabook and Dynamicland:** Kay's 1972 vision ([PDF](https://worrydream.com/refs/Kay_1972_-_A_Personal_Computer_for_Children_of_All_Ages.pdf)). Bret Victor: "the paper doesn't really care what kind of marks you make on it", and "your hands are your only dynamic instrument" ([Humane Representation of Thought](https://dynamicland.org/2014/The_Humane_Representation_of_Thought/)).
- **Calm and slow technology:** Weiser & Brown ([calmtech](https://calmtech.com/papers/designing-calm-technology)), Amber Case's principles ([O'Reilly](https://oreilly.com/content/principles-calm-technology-we-are-not-bad-at-technology-technology-is-bad-at-us)), Hallnäs & Redström ([philosophy of slow tech](https://acta.sapientia.ro/content/docs/on-the-philosophy-of-slow-technology.pdf)). Rich Gold's PARC-era ubicomp provocations (e.g. ["The Plenitude"](https://www.cs.cmu.edu/~pausch/temp/ThePlenitude.pdf)) are worth reading for tone. I did not verify specific claims from them.

### 3.2 What the market ships, and what feels wrong
- **Kindle Scribe:** Summarize and Refine (tidy handwriting into text). Engadget: "Refine isn't always accurate, and its generated result isn't editable". Writing neatly for the AI "seemed to defeat the purpose". Active Canvas "can sometimes be triggered even when you're just trying to underline something" ([Engadget](https://www.engadget.com/mobile/tablets/kindle-scribe-2-review-in-progress-is-slightly-useful-ai-worth-the-extra-cash-140018638.html)). An "Ask Notebooks" Q&A also exists ([Amazon help](https://digprjsurvey.amazon.com/csad/help/node/T9oKtYK0hUpVzcYRQ6)). *Lesson: generated text that replaces ink, and features triggered by ordinary pen marks, both violate "ink is authoritative".*
- **Supernote:** "Digest", where you lasso handwriting or text and "Recognize as Digest" into a categorized excerpt hub ([Supernote support](https://support.supernote.com/en_US/what-is-digest-and-what-does-it-do)). *Owner-initiated excerpting is good, but it is a separate app silo.*
- **reMarkable:** handwriting search arrived as a 3.22 beta. It needs cloud connectivity and a Connect subscription, rolled out in stages, and some users waited weeks for indexing. Matches are highlighted in the document ([Medium, 3.22 beta](https://medium.com/@ragnarh/remarkables-v3-22-beta-finally-delivers-what-we-ve-been-waiting-for-handwriting-search-11c552ad0ce3)). Recent updates added "circle to capture" and more pen colors ([Android Authority](https://androidauthority.com/remarkable-circle-to-capture-3707908)). A community developer built a "Tom Riddle diary" on developer mode: you write a question, then the tablet erases your ink and animates a reply ([Gadget Flow](https://thegadgetflow.com/blog/developer-turns-remarkable-paper-pro-into-a-tom-riddle-style-ai-diary/)). There is an active hacking ecosystem (xovi, rm-hacks, toltec) ([awesome-reMarkable](https://github.com/reHackable/awesome-reMarkable); [rm-hacks](https://github.com/mb1986/rm-hacks/wiki/rM-Hacks-Documentation-0.0.8)). *The Riddle demo is delightful theatre, and it is exactly the inverse of the owner's brief because it erases the owner's ink.*
- **Goodnotes / Apple Notes:** handwriting search is now table stakes ([Goodnotes search](https://goodnotes-team.notion.site/Search-Handwriting-and-Math-Recognition-26fb740273d281b5beb8e60130afb556)). Goodnotes users ask for better handwriting-search accuracy ([feedback](https://feedback.goodnotes.com/forums/191274-customer-suggestions-for-goodnotes-apple/suggestions/45755023-improved-accuracy-of-handwriting-search)).
- **Mem and related-notes tools:** the win is fuzzy recall that turns up "two adjacent ones you'd forgotten". The failure: "when the AI is confidently wrong about what you meant, you can't always tell", and checking citations "quietly erodes the time savings" ([DEV review](https://dev.to/pickuma/mem-review-ai-organized-notes-one-year-on-4h83)). Matuschak's critique of Readwise: its real aim is to keep ideas resurfacing so readers notice connections, and its book-centric organization makes synthesis hard ([Matuschak](https://notes.andymatuschak.org/z2ewMN8Hzd8gt4qyfQV1ognJ5PQs3CXxDfCJ)).

---

## 4. Digital humanities

- **Distant reading:** Moretti's *Graphs, Maps, Trees* models literary history abstractly ([Verso](https://www.versobooks.com/products/1939-graphs-maps-trees)). Applied to one person's notebooks, it becomes "distant reading of oneself". It suits annual artifacts, not daily UI.
- **Topic modeling a diary** (Martha Ballard, about 10,000 entries): short, focused entries gave cohesive topics, and the model revealed trends close reading missed ([Blevins](https://cblevins.github.io/posts/topic-modeling-martha-ballards-diary/)). A bullet journal and daybook are structurally similar: short, dated, formulaic.
- **Marginalia databases:** Annotated Books Online and the Archaeology of Reading encoded underlining, brackets and symbols alongside transcriptions, in a viewer that shows the page image next to them ([ABO](https://www.annotatedbooksonline.com/); [JHU](https://hub.jhu.edu/magazine/2016/winter/marginalia-archaeology-of-reading)). *Their data model (mark type + anchor + transcription + image) is close to what Ocotillo needs.*
- **"Reading the archive":** Farge describes the archive as a "forest without clearings" that you slowly learn to see, notes that an archive "contains what it rejects", and stresses the ethics of real people in records ([LARB](https://lareviewofbooks.org/article/une-affaire-damour-and-dust)). *For a physician's notes, the ethics of patients appearing in the record matter. See the anti-ideas.*
- **Personal data as artifact:** Feltron's annual reports (2005–2014) turned a year of logged life into a printed report ([Wikipedia](https://en.wikipedia.org/wiki/Nicholas_Felton_(graphic_designer))). Wolfram's decades of personal analytics ([Wolfram](https://writings.stephenwolfram.com/2012/03/the-personal-analytics-of-my-life/)). *Dear Data* (Lupi & Posavec) offers hand-drawn data postcards as "data humanism" ([Pentagram](https://www.pentagram.com/work/dear-data/story)). *The lesson for Ocotillo is that the year-end artifact should be closer to Dear Data and a printed annual than to a dashboard.*
- **Handwriting-as-signal research** (pressure and speed for emotion, e.g. the EMOTHAW database ([IP Paris](https://researchportal.ip-paris.fr/en/publications/emothaw-a-novel-database-for-emotional-state-recognition-from-han/))) exists. I include it mainly as a cautionary item (§6).

---

## 5. The idea catalog (56 ideas)

Format: **Name** — one-line description. *Precedent* · *Why e-ink + handwriting* · *Tech* (L = lexical only, S = statistics, G = stroke geometry, E = embeddings, LLM) · **N/U** scores.

### A. Back matter: the index family

1. **The Hand Concordance.** For any word, show a KWIC page where every occurrence is a **cropped strip of your own handwriting**, aligned on the keyword in a center column and sorted by date. *Precedent:* Hugh of St Cher, Cruden, Luhn's KWIC. *Why:* only this device has the word→stroke map, and the aligned ink column is calm and typographic. Misrecognitions are obvious to the eye. *Tech:* L+G. **N5 / U4.**
2. **Index Rerum (the living index).** The owner circles or boxes a word and taps "head", or writes it on a dedicated Index page. Ocotillo collects the locators across notebooks and typesets a classic back-of-book index, with subentries capped at about 3 locators and "see also" lines. *Precedent:* Locke, Todd, Society of Indexers, Luhmann's sparse register. *Why:* the owner chooses heads and the machine does the locator drudgery. *Tech:* L+S. **N3 / U5.**
3. **Locke's Grid.** An alternative index page laid out as Locke's letter × vowel table. Each cell lists the heads filed there, so it is a stable physical map that the eye learns over time. *Precedent:* Locke 1685. *Why:* fixed layout, no scrolling, memorizable. *Tech:* L. **N4 / U2.**
4. **See / See also grammar.** Index entries gain computed "see also" candidates from co-occurrence or PMI (and optionally embeddings). They appear in grey until the owner ticks them, then turn black. *Precedent:* indexing conventions, Halasz's virtual structures. *Tech:* S (+E). **N3 / U4.**
5. **Index Locorum (scripture register).** Detects references such as "Jn 3:16", "Mt 5", "Romans 8" in sermon and gospel notebooks and builds an index of passages, ordered canonically (book → chapter → verse). *Precedent:* biblical concordances, classical *index locorum*. *Why:* this owner writes sermon reflections, and canonical order is a natural, non-algorithmic ordering. *Tech:* L (regex + book-name list with spelling variants). **N4 / U4.**
6. **Register of Names.** Authors, thinkers and people, kept separately from subjects, as Luhmann did (about 300 names). Patient identifiers are explicitly excluded (see §6). *Tech:* L + capitalized-token heuristics + owner confirmation. **N2 / U3.**
7. **Table of Abbreviations (front matter).** Collects every abbreviation the owner actually uses, with its first appearance and the expansion the owner confirms. It drives search expansion only and never alters a page. *Precedent:* front matter of medical texts, ambiguity data ([NCBI](https://www.ncbi.nlm.nih.gov/books/NBK519006/)). *Tech:* L. **N3 / U4.**
8. **Notebook fingerprint (spine label).** The 5–7 words that most distinguish this notebook from the rest of your writing (keyness), set as a spine or cover label in the library view. *Precedent:* keyness, running heads. *Why:* a glanceable, static label. *Tech:* S. **N4 / U4.**
9. **Catalog cards for notebooks.** The file browser can switch to a "card catalog" drawer: one 3×5-proportioned card per notebook with title, date span, extent ("142 pp."), subject tracings (top heads) and "see also" other notebooks. *Precedent:* Cutter, Linnaeus's slips. *Tech:* S. **N4 / U4.**
10. **Automatic Table of Contents from handwriting size.** Lines written noticeably larger, boxed, or at the top of the page become ToC entries, shown as typeset dotted leaders to page numbers. *Precedent:* lab notebook front ToC, BuJo index. *Why:* uses stroke geometry, not just text, and keeps the owner's own titles. *Tech:* G+L. **N3 / U5.**

### B. The margin: a quiet second hand

11. **See-also slip.** When a page is opened (never while writing), at most **one** small typeset slip may sit in the outer margin: "cf. *Adversaria*, p. 31 · Mar 2025", with a strip of that page's ink. It appears only above a high threshold. Tapping it opens a half-height parallel view, and a stroke through it dismisses it permanently. *Precedent:* Rhodes's Margin Notes, Fluid Documents, Xanadu's visible links. *Why:* periphery, not center, so ignoring it costs nothing. *Tech:* S (+E). **N4 / U5.**
12. **Glossa view.** On demand, the current page is shrunk to a central column and up to six related ink fragments are laid around it like a glossed Bible. Each fragment is captioned with notebook, page and date. *Precedent:* Glossa Ordinaria. *Why:* a large static layout that suits a single e-ink refresh. *Tech:* S (+E), MMR for diversity. **N5 / U3.**
13. **Catchwords.** At the foot of the *last page written on a topic*, a small catchword in small caps points to where the same thread resumes: "→ *Daybook* 14 Oct" or "→ Nb. *Cardiology* p. 7". *Precedent:* catchwords, BuJo threading. *Tech:* S (term overlap across successive pages in time order). **N4 / U4.**
14. **Resolved handwritten cross-references.** The owner writes "see p. 42", "cf. Adv 3/14" or "→ Bjork" by hand, and Ocotillo makes that ink tappable and draws a faint underline. Nothing is added to the page. *Precedent:* Luhmann's numbering, BuJo threading, InkSeine breadcrumbs. *Why:* the pen stays the input. *Tech:* L (pattern on recognized text) + G. **N4 / U5.**
15. **Stable page addresses.** Every page gets a short, human-writable address (e.g. `ADV·3·14`, with Luhmann-style 14a for an inserted page). It shows in the running foot so it can be copied by hand. *Precedent:* Luhmann. *Tech:* none (metadata). **N3 / U4.**
16. **The answered question.** Detects question lines ("?" at line end, "Q:", "why does…") and later pages that substantially answer them. It marks the question with a tiny "answ. p. 88" and the answer with "q. p. 12". *Precedent:* concordance cross-referencing, TDT "linking". *Why:* the notebook notices its own dialogue across time. *Tech:* S (+E). An LLM can optionally verify the pair offline. **N5 / U4.**
17. **Running heads.** Thumbnail and overview grids get an auto running head per page (its 2–3 most significant words, per Luhn), so leafing through a notebook works like flipping a printed book. *Precedent:* running heads, Muse's PDF overview grids. *Tech:* S. **N3 / U4.**

### C. Ink as matter: geometry, emphasis, marks

18. **What did I underline.** Classifies strokes that sit under a recognized word's bounding box (underline), around it (circle or box), or as stars and asterisks beside it. It collects an **Underlinings** anthology of ink crops, and underlined words carry extra weight in every ranking. *Precedent:* XLibris, "ink annotations as queries", Harvey's marks. *Why:* only possible with word→stroke geometry. *Tech:* G. **N4 / U5.**
19. **Sigla (your symbol lexicon).** The owner teaches Ocotillo a personal mark (a manicule ☞, a triangle meaning "teach this", a cross meaning "pray about this") by drawing it three times on a Sigla page. Ocotillo then gathers every occurrence into a collection. *Precedent:* Harvey's symbol catalog, XLibris ink-shape links. *Why:* the pen, not menus, becomes the tagging language. *Tech:* G (stroke-shape matching, e.g. resampled-point template matching). **N5 / U4.**
20. **Ink-weight emphasis.** Words written with heavier pressure, a thicker tool, retracing, or a different color count as "loud". The month's "loudest words" appear on a quiet page. *Precedent:* rubrication, emphasis in manuscripts. *Why:* the record holds information typed text never has. *Tech:* G. **N5 / U3.**
21. **Colour semantics.** If the owner uses Paper Pro colors consistently (red for questions, blue for scripture), collections by color appear automatically, with a key the owner writes. *Precedent:* rubrics (red letters). *Tech:* G. **N3 / U4.**
22. **Marginal zone indexing.** Words written in the page's outer zones count as *marginalia*, and these become a separate stream: "what I said *about* my notes". *Precedent:* Jackson's marginalia. *Tech:* G. **N4 / U3.**
23. **Strata (palimpsest replay).** For any page, a static "strata" plate renders strokes in time-of-writing order as 3–5 grey levels (earliest pale, latest dark), showing which annotations came weeks later. *Precedent:* palimpsest, multispectral imaging. *Why:* this depends on stroke ordering or timestamps, if the file format exposes them (verify). *Tech:* G. **N5 / U2.**
24. **Struck-through words.** Index what the owner crossed out, separately and searchable only on purpose ("what I retracted"). *Precedent:* lab notebook strike-through rule, palimpsest. *Tech:* G (a horizontal stroke through a word's bbox). **N4 / U2.**
25. **Word-spotting for the unrecognized.** Where recognition failed or gave nonsense, find other places where the *same ink shape* appears (a personal abbreviation or a drug name the recognizer cannot read). *Precedent:* word spotting in historical HTR, XLibris ink-shape links. *Tech:* G, heavy (shape descriptors). It could run off-device. **N5 / U3.**
26. **Unchecked boxes ledger (migration).** Detect hand-drawn checkboxes and whether they are ticked. At month's end a typeset **Migration** leaf lists open items with their ink strips and source pages. No alerts. *Precedent:* BuJo migration. *Tech:* G+L. **N3 / U5.**

### D. Errata: honest uncertainty

27. **The Errata leaf.** Each notebook gets a typeset errata page in the back: "p. 14, l. 3: for *hearl* read *heart*?" with the ink strip. The owner corrects by writing above it or ticking it. Corrections update the **index only**. The page itself is never touched. *Precedent:* errata lists, cancel slips. *Why:* it turns recognition errors from a bug into an editorial ritual. *Tech:* L (spellfix candidates, low-frequency tokens, dictionary misses). **N5 / U4.**
28. **Personal confusion table.** Errata corrections teach an `editdist3` cost table of *your* hand's typical confusions, which improves fuzzy search invisibly over time. *Precedent:* OCR-robust IR. *Tech:* L. **N3 / U5 (invisible).**
29. **"Possibly also."** Search and concordance results are split into *Found* and a lighter *Possibly also* section of fuzzy matches. The owner's eye on the ink strip does the final recognition. *Precedent:* probabilistic indexing thresholds. *Tech:* L. **N3 / U5.**
30. **Unread pages marker.** Pages still awaiting cloud recognition are marked in the index and catalog with a small open circle ("not yet read"). The delay is honest, quiet and expected. *Tech:* metadata. **N2 / U3.**

### E. Time: the notebook remembers when

31. **Date-due ledger.** A small strip on each page's back (or on a long-press) lists the dates you returned to it, like library stamps: "a life of two moments". *Precedent:* Smyth on library stamps. *Why:* a calm record, with no counts and no streaks. *Tech:* open-event logging. **N4 / U3.**
32. **Frontispiece (anti-spaced resurfacing).** The daybook's page for today may carry one *old* page or ink crop as a frontispiece, chosen by anti-spaced-repetition. Items come back after you've forgotten them, at most 1–4 times in their lives, and are weighted by underlines and sigla. A tick means "sooner", a stroke means "later", a cross means "never". *Precedent:* Gwern's anti-SR, Readwise's decay, hypomnemata rereading. *Tech:* S. **N3 / U4.**
33. **Time-capsule page.** Write "OPEN 2027-06" at the top of a page and it disappears from browsing. On that date it appears once, as the daybook's frontispiece. *Precedent:* Lifestreams' future stream. *Tech:* L (recognition of the seal formula). **N3 / U3.**
34. **Seasons of attention.** A printed chronology in the style of a liturgical calendar, showing which terms *burst* when (Kleinberg), with bars like illuminated calendar bands. *Precedent:* burst detection, book of hours. *Tech:* S. **N4 / U3.**
35. **First recorded use.** OED-style: for any word, show the date and page where it first appeared in your hand. Monthly, list the words you wrote for the first time ever, in effect your neologisms and new vocabulary (e.g. new drugs and eponyms learned). *Precedent:* OED citations, novelty detection. *Tech:* L. **N4 / U3.**
36. **Fallow fields.** Terms that were once bursty and have been silent for more than 6 months are listed quietly on the index's last page. They are never pushed. *Precedent:* burst detection, Todd's dormant copies revived. *Tech:* S. **N4 / U2.**
37. **Where & how my time is spent.** On each daybook or calendar day, a colophon line lists which notebook pages were written that day, using page modification times. *Precedent:* Washington's interleaved almanac. *Tech:* metadata. **N3 / U5.**
38. **Lectionary return.** When the church calendar or lectionary comes back to a passage, the owner's past reflections on that passage appear as the frontispiece of that week's daybook or sermon page. *Precedent:* book of hours, almanac, Index Locorum. *Why:* resurfacing for a reason the owner already lives by, not by an algorithm. *Tech:* L plus a local lectionary table. **N5 / U4 (for this owner).**
39. **This week, other years.** The almanac margin of the calendar notebook shows a single line per previous year for this week. *Precedent:* almanac. *Tech:* metadata. **N2 / U3.**

### F. Printed artifacts: publishing your own notebooks

40. **The Annual.** A year-end volume, generated as a fixed-layout PDF on the device and printable, with:
    - a title page and contents
    - the year's index and Index Locorum
    - the seasons of attention
    - first recorded uses
    - the most-revisited pages as facsimile plates
    - underlinings
    - errata
    - a colophon

    *Precedent:* Feltron annual reports, Dear Data, almanacs. *Why:* an annual ritual, not a daily feed, and a beautiful object. *Tech:* S + typesetting. **N4 / U3 (high delight).**
41. **Colophon.** When a notebook is finished, a final typeset colophon page records the dates, pages, distinctive words, most-returned-to page and number of crossings-out. *Precedent:* printers' colophons. *Tech:* S. **N4 / U2.**
42. **Quire (monthly).** A small "gathering" printed at month's end: open tasks, new words, one underlining per week, questions still unanswered. *Precedent:* quires, almanac months. *Tech:* S+G. **N3 / U3.**
43. **Florilegium.** Detects quotations (quote marks, "— Author", "p. 112") and builds an anthology of the owner's collected quotations, arranged under the owner's heads. *Precedent:* florilegia, commonplace books. *Tech:* L+G. **N3 / U4.**
44. **Trails.** The owner names a trail by writing "TRAIL: Grace & medicine" on a page, then taps pages to add them. The result is a printed reading course with a title page, each stop captioned. *Precedent:* Memex trails. *Tech:* none (authored). **N3 / U3.**

### G. Adversaria to commonplace: the digestion cycle

45. **Digest the Adversaria.** Monthly, Ocotillo lists Adversaria entries not yet assigned to any head and *proposes* heads from the owner's existing ones (by similarity). The owner files by ticking, or writes a new head. Unfiled entries are fine, since piles before structure avoids premature organization. *Precedent:* Blair's adversaria vs. commonplaces, Drexel's separate index notebook, Halasz. *Tech:* S (+E). **N4 / U4.**
46. **Wunderkammer drawer.** One plate of six ink fragments from far-apart dates that share one rare word or underline. Each has full provenance, with no explanation. *Precedent:* cabinets of curiosity, Luhmann's surprise generator. *Tech:* S (rare shared terms, MMR for spread). **N4 / U2.**
47. **Reading-notes anchor.** Adversaria are ordered by the text they came from, so link reading notes to the PDF or EPUB *on the same device* when the owner writes "p. 112", opening a side-by-side parallel view. *Precedent:* Xanadu's parallel documents, Muse's excerpts linking to source. *Tech:* L. **N3 / U4.**
48. **Hand query, ink answer.** A dedicated *Inquiry* page: write a question by hand ("what have I written about grief?"). Hours later, or at once if already recognized, the facing side fills with **ink citations only**: strips of your own pages with dates, ranked by BM25 + MMR. No generated prose. *Precedent:* InkSeine, a reference librarian, Mem's "two adjacent notes you'd forgotten". *Why:* the answer is your own handwriting, so it cannot hallucinate. *Tech:* L/S (+E). An optional LLM may only *rerank*. **N4 / U4.**
49. **Breadcrumb lasso.** Lasso any handwritten word to query it, and leave a tiny breadcrumb glyph in the margin that reopens the results later. *Precedent:* InkSeine. *Tech:* L+G. **N3 / U5.**

### H. Medicine-specific

50. **Abbreviation-aware search.** Searching "MI" also finds "myocardial infarction", and vice versa, using a small *local*, owner-curated table. Ambiguous ones (MS, DOA) ask once in the Table of Abbreviations rather than guessing. *Precedent:* UMLS-based disambiguation, Joint Commission "Do Not Use" rationale. *Tech:* L. **N2 / U5.**
51. **Drug and eponym register.** Index drug names and eponyms using a local list (generic and brand variants). Drug names are exactly what handwriting recognition mangles, so this pairs with errata and fuzzy matching. *Tech:* L. **N3 / U4.**
52. **Self-examination slips.** Lines the owner writes as "Q: … / A: …", or a boxed word, become handwritten recall prompts. The question ink is shown with the answer ink masked by a paper flap, and revealed by a tap. Scheduling uses spaced repetition, opt-in per notebook. *Precedent:* SRS, Matuschak's caution about cloze prompts. *Why:* prompts in your own hand. *Tech:* G+L. **N3 / U4.**
53. **Case-shape register (de-identified).** Detects case-presentation shapes ("54M with…", "CC:") and lists them by *presentation and diagnosis words only*. It deliberately suppresses names, dates of birth and MRN-like numbers in every surface. *Precedent:* teaching files, the cut-and-paste remedies manuscript. *Tech:* L. **N3 / U4.** (Privacy design is mandatory. See §6.)

### I. Bullet journal and daybook

54. **The Future Log meets Lifestreams.** Dates written in future form ("3/14 – call Dr. K", "next Tue") on any page are gathered onto that day's calendar page as a quiet line with a back-reference. There is no alarm. *Precedent:* Lifestreams' future, BuJo future log. *Tech:* L (date parsing). **N3 / U5.**
55. **Collections stitched.** Automatic threading proposals: "this looks like *Reading list*, continued from p. 12". It is drawn as a page-number pair beside the folio, the way BuJo threading would be, and accepted with a tick. *Tech:* S. **N3 / U4.**
56. **Commonplace heads for the bullet journal.** Collections that recur across many monthly journals ("Books to read", "Prayer list") are unified virtually under one head across notebooks, as a "virtual structure defined by query" in Halasz's terms. *Tech:* L+S. **N3 / U4.**

### Quick ranking (my top 12 by N+U, weighted toward feasibility)
1. Hand Concordance (1)
2. What did I underline (18)
3. Errata leaf (27, with 28 and 29)
4. See-also slip (11)
5. Resolved handwritten cross-references (14, with 15)
6. Answered question (16)
7. Sigla (19)
8. Lectionary return + Index Locorum (38, 5)
9. Index Rerum (2)
10. Hand query, ink answer (48)
11. Auto ToC from handwriting size (10)
12. The Annual (40)

---

## 6. Ideas that sound impressive but would make the tablet worse

| Idea | Why it would hurt |
|---|---|
| **Chat with your notebook / AI assistant panel** | It recreates ChatGPT, puts attention in the center, and generates prose that competes with the owner's voice. Mem's experience: "confidently wrong… you can't always tell", and verification erodes the savings ([DEV](https://dev.to/pickuma/mem-review-ai-organized-notes-one-year-on-4h83)) |
| **AI summaries replacing pages** | Summaries are generated text in the notebook. Blair's history shows notes substituting for sources ([Blair](https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf)), and a summary would substitute for one's own thinking. Kindle reviewers found them "not groundbreaking" ([Engadget](https://www.engadget.com/mobile/tablets/kindle-scribe-2-review-in-progress-is-slightly-useful-ai-worth-the-extra-cash-140018638.html)) |
| **"Refine" / handwriting beautification / replacing ink** | It breaks "ink is authoritative". The Riddle demo erases user ink. Kindle's Refine output "isn't always accurate" and "isn't editable" |
| **Features triggered by ordinary pen marks while writing** | Kindle Active Canvas fires on underlining. Nothing should react *during* writing. Compute after the fact, show on reopen |
| **Mood or emotion detection from pressure and speed** | Pseudo-psychology, intrusive and unfalsifiable. It turns a private hand into surveillance, and for a physician-in-training under stress it is actively harmful |
| **Streaks, word counts, "you wrote 12% more this week"** | Gamification. It converts a contemplative instrument into a performance tracker |
| **Daily digest notifications / badges** | Violates calm technology. Everything Ocotillo shows should wait to be found, on pages the owner already opens |
| **Graph view hairball of all links** | Looks impressive and has low utility. It needs pan and zoom (bad on e-ink) and invites gardening the graph instead of writing |
| **Auto-tagging every page** | Premature organization at scale. Tags nobody chose become noise. Luhmann's register was deliberately sparse |
| **Always-on related-notes sidebar** | Constant peripheral motion on e-ink costs refreshes and attention. A single threshold-gated slip on open is better |
| **Auto-corrected text shown as truth** | Erases the uncertainty the owner needs to see. Errata keeps it honest |
| **Cloud LLM over all notes by default** | The notes contain medical material, possibly patient details. Sending them to third-party models is a privacy, ethics and possibly regulatory problem. Default to local lexical methods. Any cloud step should be explicit, scoped and de-identified |
| **Real-time recognition overlays (text under ink)** | Visual clutter, and it makes the machine reading the focus instead of the writing |
| **Animated transitions, live typing effects** | E-ink ghosting and refresh cost. Prefer static plates ([EI2030](https://hackmd.io/@EI2030/HkvJEvsKu)) |
| **AI-generated "insights about you"** | Unverifiable psychological narratives about the owner. Feltron-style *descriptive* facts are fine. *Interpretive* claims are not |
| **Infinite canvas / zoomable everything** | Muse made it work on a 120 fps iPad. On e-ink, pan and zoom is painful. Fixed pages are the medium's strength |

---

## 7. Synthesis: three experiences worth building

Given "3 genuinely novel beautiful experiences rather than 10 conventional AI features", the catalog clusters naturally into three objects, each with a strong historical form:

1. **The Concordance of the Hand (back matter).** Ideas 1, 2, 10, 18, 27–29 and 49. One "book end" surface per notebook and one for the whole library: index, concordance in ink strips, table of contents, underlinings, errata. Mostly lexical and geometric, so it is fully local and robust to the recognition delay. The errata leaf turns the system's weakness into a ritual.
2. **The Second Hand in the Margin.** Ideas 11, 13, 14, 16 and 19. A typeset voice, visually distinct from the owner's ink, that appears only when a page is opened. It offers at most one slip, a catchword, an "answered on p. X", and resolved handwritten cross-references. Built on Rhodes's ramping interface, the Glossa Ordinaria and Luhmann's numbering.
3. **The Almanac (time).** Ideas 31–38 and 40. The daybook becomes an interleaved almanac: a frontispiece of a forgotten page, date-due stamps, time capsules, the lectionary returning past reflections, the seasons of attention, and a printed Annual at year's end.

**Technical substrate shared by all three:**
- Derived tables built nightly while charging, from the FTS5 text and the word→stroke map:
  - tokens with page, bbox and line
  - a trigram shadow index
  - a spellfix vocabulary of the owner's own words
  - per-page Luhn and keyness scores
  - co-occurrence and PMI
  - daily term counts → burst states
  - geometry features (underline, box, circle, strike, size, color, margin zone)
  - an event log of page opens
- All of this is lexical, statistical or geometric, so it fits the A53 and works offline.
- Embeddings are an optional upgrade for see-also.
- An LLM is optional, off-device, and limited to *reranking or verifying*. It never writes into the notebook.

**Open technical questions to verify on the device:**
- Does the recognition index expose per-word confidence or alternatives? This would enable true probabilistic indexing.
- Does the .rm format keep per-stroke timestamps or order, plus pressure and width? Strata (23) and ink weight (20) depend on it. *Answered 2026-12-03:* order, pressure, width and speed, yes; clock time, no (CRDT counters only). The helper now keeps its own **tide marks** from its first run, so strata can carry real dates from install day on (`helper/README.md`).
- How are recognition updates written? Errata corrections must survive re-sync without being overwritten by later cloud results.
- Where can typeset overlays be drawn without modifying the user's .rm files? Ocotillo's marks should live in a sidecar layer, never in the owner's ink.

---

## 8. Source list (all cited above)

- Locke's method: https://publicdomainreview.org/collection/john-lockes-method-for-common-place-books-1685
- Todd's Index Rerum: https://jmcvey.net/rerum/essay.htm
- Blair 2004 (note-taking): https://dash.harvard.edu/bitstream/handle/1/3226475/blair%202004.pdf ; Harvard Gazette: https://news.harvard.edu/gazette/story/2010/12/ye-old-information-overload/
- Hypomnema: https://en.wikipedia.org/wiki/Hypomnema
- Jackson/marginalia (NYRB): https://www.nybooks.com/articles/2001/11/29/the-reader-strikes-back/
- Archaeology of Reading: https://hub.jhu.edu/magazine/2016/winter/marginalia-archaeology-of-reading ; ABO: https://www.annotatedbooksonline.com/
- Concordances: https://historyofinformation.com/detail.php?entryid=2310 ; Cruden: https://en.wikipedia.org/wiki/Alexander_Cruden
- KWIC: https://www.historyofinformation.com/detail.php?id=2065 ; Luhn 1958: https://courses.ischool.berkeley.edu/i256/f06/papers/luhn58.pdf
- Index vs search: https://www.ptg-indexers.org.uk/about/searchvsindex.htm ; Society of Indexers: https://www.indexers.org.uk/posts/qualities-of-a-good-index/ ; Duncan review: https://www.complete-review.com/reviews/books/duncand.htm
- Luhmann (Schmidt): https://www.uni-bielefeld.de/fakultaeten/soziologie/forschung/luhmann-archiv/pdf/jschmidt_zettelkasten-als-uberraschungsgenerator.pdf
- Linnaeus slips: https://pmc.ncbi.nlm.nih.gov/articles/PMC3878424 ; Cutter: https://gutenberg.org/files/59215/59215-h/59215-h.htm
- Bush: https://www2.cs.sfu.ca/~cameron/Teaching/470/vbush.html ; Xanadu patterns: https://www.maggieappleton.com/xanadu-patterns
- Catchword: https://en.wikipedia.org/wiki/Catchword ; Errata: https://www.folger.edu/blogs/collation/correcting-mistakes , https://folger.edu/blogs/collation/correcting-with-cancel-slips
- Glossa: https://takenote.library.harvard.edu/62-guiding-reader.md , https://guides.library.yale.edu/history_bible/glossa-ordinaria
- Library stamps: https://adamsmyth.substack.com/p/library-stamps
- Almanacs: https://commonplace.online/article/redeeming-the-almanac/?print=pdf ; Book of hours: https://www.metmuseum.org/en/essays/the-book-of-hours-in-medieval-christianity , https://library.harvard.edu/collections/picturingprayer/structure.html
- Lab notebooks: https://techtransfer.cancer.gov/intellectualproperty/inventions/inventor-guidance/guide-keeping-laboratory-records-dos-dont , https://www.reed.edu/writing/writing_across_disciplines/lab_notebook.html
- BuJo threading: https://bulletjournal.com/blogs/bulletjournalist/threading
- Wunderkammer: https://theappendix.net/posts/2012/11/cabinets-of-curiosity-the-web-as-wunderkammer ; Palimpsest: https://www.rit.edu/news/finding-hidden-text-historical-documents
- SQLite FTS5: https://sqlite.org/fts5.html ; spellfix1: https://sqlite.org/spellfix1.html ; sqlite-vec: https://builders.mozilla.org/project/sqlite-vec/
- OCR IR: https://ir.cs.georgetown.edu/downloads/jason-soo-EI-2016.pdf ; probabilistic indexing: https://kups.ub.uni-koeln.de/7783/1/07_vidal.pdf ; word-spotting confidence: https://ar5iv.arxiv.org/html/1903.10930
- Keyness: https://eprints.lancs.ac.uk/157063/1/06_Rayson_Potts_18jun19_clean.pdf , https://browndw.github.io/textstat_docs/lectures/slides/lec_keyness.html
- YAKE: https://github.com/LIAAD/yake ; TextRank: https://web.eecs.umich.edu/%7Emihalcea/papers/mihalcea.emnlp04.pdf
- Kleinberg: https://cs.cmu.edu/~wcohen/10-802/fixed/Kleinberg%2C_KDD_2002.html ; TDT: https://ciir-publications.cs.umass.edu/pub/web/getpdf.php?id=201
- MMR: https://www.cs.cmu.edu/~jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf
- Serendipity: https://link.springer.com/article/10.1007/s13042-017-0762-9 , https://arxiv.org/pdf/2505.15440
- Readwise: https://docs.readwise.io/readwise/docs/faqs/reviewing-highlights ; Matuschak on Readwise: https://notes.andymatuschak.org/z2ewMN8Hzd8gt4qyfQV1ognJ5PQs3CXxDfCJ
- Anti-spaced repetition: https://gwern.net/anti-spaced-repetition
- Medical abbreviations: https://www.ncbi.nlm.nih.gov/books/NBK519006/ , https://pubmed.ncbi.nlm.nih.gov/22195128/ , https://arxiv.org/pdf/1902.07669
- InkSeine: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/chi2007-inkseine.pdf
- XLibris / ink annotations as queries: https://people.engr.tamu.edu/shipman/SpatialHypertext/SH1/golovchinsky.htm , https://ir.webis.de/anthology/1999.sigirconf_conference-99.4/
- Remembrance Agent / Margin Notes: https://web.media.mit.edu/~lieber/IUI/Rhodes/Rhodes.html , https://dspace.mit.edu/handle/1721.1/9022
- Fluid Documents: https://hci.stanford.edu/seminar/abstracts/98-99/990409-zellweger.html
- NoteCards: https://www.ics.uci.edu/~redmiles/ics227-SQ04/papers/Hypertext/Secondary/p836-halasz.pdf
- Lifestreams: https://www.cs.yale.edu/homes/freeman/ericchi96.html
- Ink & Switch: https://www.inkandswitch.com/inkbase/ , https://www.inkandswitch.com/muse/ , https://inkandswitch.com/local-first/ , https://inkandswitch.com/potluck
- MSR pen: https://www.microsoft.com/en-us/research/project/as-we-may-ink/ , https://www.microsoft.com/en-us/research/project/pen-touch-interaction/publications/
- Paper-digital: https://hxi.ucsd.edu/publication/2008-weibel-chi-paperproof/ , https://swap.stanford.edu/was/20151211033644mp_/http://hci.stanford.edu/publications/2008/papertoolkit-uist2008.pdf
- Kay: https://worrydream.com/refs/Kay_1972_-_A_Personal_Computer_for_Children_of_All_Ages.pdf ; Victor: https://dynamicland.org/2014/The_Humane_Representation_of_Thought/
- Calm/slow: https://calmtech.com/papers/designing-calm-technology , https://oreilly.com/content/principles-calm-technology-we-are-not-bad-at-technology-technology-is-bad-at-us , https://acta.sapientia.ro/content/docs/on-the-philosophy-of-slow-technology.pdf ; Rich Gold: https://www.cs.cmu.edu/~pausch/temp/ThePlenitude.pdf
- Kindle Scribe: https://www.engadget.com/mobile/tablets/kindle-scribe-2-review-in-progress-is-slightly-useful-ai-worth-the-extra-cash-140018638.html , https://digprjsurvey.amazon.com/csad/help/node/T9oKtYK0hUpVzcYRQ6
- Supernote Digest: https://support.supernote.com/en_US/what-is-digest-and-what-does-it-do
- reMarkable: https://medium.com/@ragnarh/remarkables-v3-22-beta-finally-delivers-what-we-ve-been-waiting-for-handwriting-search-11c552ad0ce3 , https://androidauthority.com/remarkable-circle-to-capture-3707908 , https://thegadgetflow.com/blog/developer-turns-remarkable-paper-pro-into-a-tom-riddle-style-ai-diary/ , https://github.com/reHackable/awesome-reMarkable , https://github.com/mb1986/rm-hacks/wiki/rM-Hacks-Documentation-0.0.8
- Goodnotes: https://goodnotes-team.notion.site/Search-Handwriting-and-Math-Recognition-26fb740273d281b5beb8e60130afb556 , https://feedback.goodnotes.com/forums/191274-customer-suggestions-for-goodnotes-apple/suggestions/45755023-improved-accuracy-of-handwriting-search
- Mem review: https://dev.to/pickuma/mem-review-ai-organized-notes-one-year-on-4h83
- Blevins: https://cblevins.github.io/posts/topic-modeling-martha-ballards-diary/ ; Moretti: https://www.versobooks.com/products/1939-graphs-maps-trees ; Farge: https://lareviewofbooks.org/article/une-affaire-damour-and-dust
- Feltron: https://en.wikipedia.org/wiki/Nicholas_Felton_(graphic_designer) ; Wolfram: https://writings.stephenwolfram.com/2012/03/the-personal-analytics-of-my-life/ ; Dear Data: https://www.pentagram.com/work/dear-data/story
- EMOTHAW: https://researchportal.ip-paris.fr/en/publications/emothaw-a-novel-database-for-emotional-state-recognition-from-han/
- E-ink UI: https://hackmd.io/@EI2030/HkvJEvsKu
