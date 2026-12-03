# linking/ — note-linking experiment (synthetic data only)

Code, the synthetic eval set and results behind `../09-note-linking.md`. Everything here ran in the cloud on a made-up clinical library. No real note text is in it.

| Path | What it is |
|---|---|
| `scripts/evalset.py` | 141 synthetic notes (clinical shorthand, bullet journal, reading notes) with gold links by kind (concept, entity, cross-topic, question → answer, continuation) and 21 "false friend" pairs. Six gold links were added after looking at errors; they are marked and apply to every method. |
| `scripts/common.py` | Recognition noise, tokeniser, lexicon loading with the context gate for ambiguous terms, and metrics. |
| `scripts/methods.py` | TF-IDF, BM25, fuzzy, concepts, potion, MiniLM, bge, granite, scispaCy, the fused hybrids and distilled students. |
| `scripts/run_eval.py` | The evaluation: P@k, R@k, MRR, nDCG, hit@5 by link kind, false friends, coverage at fixed precision. |
| `scripts/calibrate.py`, `explain_filter.py` | Thresholds for about one wrong slip a week, z-scoring, and the "no explanation, no slip" filter. |
| `scripts/bench_cost.py` | x86 per-page costs, the basis for the A53 estimates. |
| `scripts/mine_umls.py`, `distill.py` | Distillation experiment: a model2vec-style token table plus tokenlearn-style regression, using ONNX Runtime and JAX on CPU. |
| `data/lexicon.txt` | Hand-written stand-in lexicon: 98 concepts, 817 terms, with parents and `?` marks on ambiguous terms. Written by Claude for the eval; not derived from UMLS. |
| `results/` | Every table in the write-up. |
| `run_all.sh` | Reproduces the tables. |
| `e14/` | E14, ready to run: the prompt sheet Dakota writes by hand, and a scorer that grades itself from the line numbers. |

**Not committed** (see `.gitignore`):
- model weights:
  - potion-8M/32M (MIT);
  - granite-embedding-small-english-r2 int8 ONNX (Apache-2.0);
  - MiniLM and bge-small;
  - scispaCy `en_core_sci_md`;
- UMLS-derived files (`umls_mined.json`, `vocab_umls.txt`), which need a UMLS licence to share;
- `@cspell/dict-medicalterms` (GPL-3, used in the eval only);
- the granite feature cache;
- the distilled student tables.

## Recipe for a personal static model on the desktop (5080), if ever wanted

Under an hour of GPU time.

1. **Pick the teacher on Dakota's own data:** this eval set plus about 300 real page pairs labelled by Claude. Candidates:
   - granite-r2 small and base;
   - EmbeddingGemma-300M, Qwen3-Embedding-0.6B;
   - NeuML pubmedbert-base-embeddings, MedEmbed, BioLORD-2023, MedCPT.

   Also test NeuML's published medical model2vec students (2M, 8M) first with `run_eval.py --extra`.
2. **Vocabulary:** base WordPiece, plus about 20k frequent UMLS words, plus the library's own words, plus the lexicon's abbreviations.
3. **Featurise about 1M texts with the teacher:**
   - Dakota's pages, whole and in line chunks;
   - 50–200k synthetic shorthand notes written by Claude;
   - about 500k medical sentences and 500k general sentences.
4. **Train with tokenlearn** (or `scripts/distill.py train`), then a contrastive pass on Claude-labelled pairs with hard false-friend negatives, keeping the regression loss as an anchor.
5. **Package:** PCA to 256 dimensions, SIF weighting, int8. About 13 MB for a 50k vocabulary.
6. **Accept only if** the hybrid with the new student beats the potion hybrid on coverage at 95% precision. Otherwise let the desktop or the tablet (overnight) run granite itself.
