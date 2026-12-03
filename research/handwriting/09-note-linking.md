# Linking related notes without a big model

Dakota's question (2026-12-03, overnight): could a small local model link notes, for instance two pages that both talk about ASCVD, without needing a "genius" model? Two pieces of work answer it:
- a hands-on test in the cloud on a synthetic clinical library (scripts and results in `linking/`);
- desk research on the Mac about medical models, vocabularies and licences.

Neither used real note text off the Mac.

## The answer

**Yes, but the useful piece is a small vocabulary, not a small model.** Linking two pages that both say "ASCVD" needs nothing clever: today's `related()` already does it by shared words. The hard part is the same concept written differently:
- "ASCVD" and "athero dz";
- "atorva" and "cholesterol meds";
- "CHF" and "HFrEF".

A general embedding model breaks clinical abbreviations into meaningless pieces, and a 10-word jotting gives it little to work with. A **concept lexicon** fixes that directly: abbreviation, synonym and brand forms all map to one concept, with parent concepts so that ASCVD also meets MI and statin notes. It costs microseconds per page and explains every link in Dakota's own words.

**Now in the tablet helper (2026-12-03, synthetic):** `helper/links.c` tags concepts and ranks related pages with these rules, with no model. It matches the Python on all 141 eval notes. With the explanation rule, 110 of 141 pages get a link and 84% are right, with no false friend shown. At the slip threshold, 63 pages get a slip and 95% of slips are right. It costs about 1.6 ms per query on x86 at 5,040 pages. The Ink app shows it as one "cf." under a cutting and as a concept page ("diabetic ketoacidosis": AG, DKA, gap, ketones, ketosis). See `helper/README.md`.

## What was measured (synthetic library, 141 notes, 122 queries, 8% recognition noise)

| Method | P@1 | MRR | Same concept, different words (hit@5) | False friends in top 3 | Pages that get a correct link at 90% precision |
|---|---|---|---|---|---|
| Plain shared words (TF-IDF, today's approach) | 0.53 | 0.65 | 0.12 | 33% | 3% |
| potion-8M static embeddings | 0.49 | 0.61 | 0.20 | 0% | 16% |
| Shared words + fuzzy + **concept lexicon** | **0.83** | 0.88 | 0.43 | 19% | 56% |
| **Lexicon + potion-8M, fused 50/50** | 0.82 | 0.88 | 0.47 | **0%** | 48% |
| granite-embedding-small-r2 (47M, int8) | 0.86 | 0.91 | 0.43 | 10% | 52% |
| **Lexicon + granite, fused** | **0.92** | **0.95** | 0.55 | 5% | **80%** |

Full table with MiniLM, bge-small, potion-32M and scispaCy vectors: `linking/results/main_n08.md`.

- **The lexicon is the big lever:** P@1 rises from 0.53 to 0.83.
- **Model size matters less:** potion's earlier 0.75 on paraphrases came from template text; on realistic shorthand it scores 0.49, below plain TF-IDF.
- **Robustness:** the lexicon hybrid holds up at 20% recognition noise (P@1 0.80).
- **Lexicon coverage matters:** dropping 30% of the concepts costs 8 points of P@1. Dropping 50% halves the pages that get a confident link. So the lexicon must be built from Dakota's own vocabulary.
- **Kinds of link:**
  - Entities (a drug, a person, a book) are a lexical job, because embeddings dilute rare names.
  - Continuations come from structure: same notebook, next page, "cont.".
  - Question → later answer worked for all 9 test questions once question lines were detected (`?`, `Q:`, "look up") and the answer had to come later.
- **False friends:** at any threshold with precision of 0.8 or better, none of the 21 false-friend pairs was shown, by any method. Examples are MI/Michigan and "shocked by the diagnosis" vs septic shock.

**Caveats:**
- About 122 queries gives roughly ±0.07 on P@1.
- The same author wrote the synthetic notes and the lexicon, which flatters the lexicon. The ablation shows by how much.
- SapBERT, BioLORD, MedCPT and NeuML's medical model2vec models could not be fetched in the cloud (huggingface.co is blocked there), so they are untested.

## The reality check from the real library

On the Mac, the simplest version was tried at once: a known clinical abbreviation can link two pages on its own. **It changed nothing.** Only 3 of the 164 generic clinical abbreviations appear anywhere in Dakota's 48 indexed pages; today those pages are mostly prose notes and to-dos. So:
- the synthetic library is far more shorthand-heavy than the real one;
- today's library is too small to tell linking methods apart;
- the real library's problem today is the one fixed in E13: rare-in-this-library but common-in-English words.

## Recommendation

1. **Now:** keep `related()` with the E13 rules. Add a common-English check for single-term links, which removes the two remaining noise pairs.
2. **When the Second Hand is built:**
   - Add concept tokens from a lexicon to each page's terms (the lexical side).
   - Optionally fuse with potion-8M vectors of the lexicon-expanded text, centred on the library mean.
   - Everything runs on the tablet: about 0.1 ms per page, about 35 MB, no network.
3. **The lexicon is the personal artefact.**
   - Claude drafts it from Dakota's own vocabulary on the Mac or desktop, with ambiguous short forms flagged.
   - Ambiguous forms count only when the page already has two clear clinical concepts, so "MI" next to "Detroit" stays Michigan.
   - Dakota approves additions.
   - Free sources: a CC-BY abbreviation inventory, MeSH and RxNorm, plus SNOMED if Dakota takes the free UMLS licence.
   - "Treatment ↔ disease" groups (statin ↔ ASCVD) are not in those hierarchies, so they are small topic groups Claude drafts and Dakota edits.
   - Cloud tagging of new pages with concepts from the lexicon would cost about $0.0002 per page.
4. **Later, if ONNX Runtime can ship on the tablet:** granite-small-r2 int8 as an overnight "second reader" while charging.
   - It costs 52 MB and about 1–3 pages per second on the A53.
   - It is the clearest quality step: 80% vs 48% of pages get a correct link at 90% precision.
   - It is a 47M-parameter model, not a large one.
5. **Distilling a personal static table on the 5080** is possible but the weakest lever. Even with the library's own pages, the student reached P@1 0.67, against 0.86 for its teacher. Revisit at thousands of pages. The recipe is in `linking/README.md`.

## How a link should appear

- **One "cf." slip per page by default**, in the outer margin beside the line that carries the shared concept, for example `cf. Cardio study p.19 — apixaban ~ Eliquis`.
  - Question pages get `answered → p.19` beside the question.
  - Continuations get a catchword at the foot of the page.
- **No explanation, no slip.** Top-1 links with a shared concept or two rare shared words were right 86–91% of the time; links without one were right only 28–46% of the time.
- **At most about one wrong slip a week.**
  - At about 25 pages a week, that means 95% precision on shown slips.
  - Scores z-scored per page calibrate better than raw cosine for the fused methods.
  - The threshold starts high; a long-press "not related" suppresses that pair for good and feeds calibration.
- **Journal ↔ clinical links are off by default.**
- **No link graph, no auto-tags on every page, no counts.**

## Beyond linking, from the same lexicon

Ranked by value for risk:
1. **A concept index in the Register**, for example "SGLT2 inhibitor: 9 pages".
2. **Open question → answer** ticks, with open questions listed under loose ends.
3. **Thread stitching** with continuation catchwords.
4. **Heads** for untitled pages.
5. **Topic timelines** in the Almanac.
6. **"Third time you've written the DKA criteria"**, which offers one consolidated card on request.
7. **Entity pages** for people and books.

## Open questions for Dakota

- Take the free UMLS licence? It unlocks SNOMED for the lexicon. Anything mined from UMLS cannot be shipped without it.
- Should concept tagging of new pages run in the cloud (Claude) or on the Mac or desktop?
- Are handwritten tags (a boxed word or `#tag`) wanted as a manual way to link pages?
- Write a probe set? 60–100 pairs of short jottings from general knowledge, no patients, for example "ASCVD on statin" vs "athero dz, LDL goal". Without it, methods cannot be compared on Dakota's real hand. The sheet and a self-grading scorer are ready in `linking/e14/` (72 prompts, about an hour of writing, no grading by hand).
