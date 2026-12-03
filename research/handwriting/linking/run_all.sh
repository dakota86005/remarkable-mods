#!/bin/sh
# Reproduce every table. Needs: numpy onnxruntime tokenizers safetensors model2vec rapidfuzz spacy jinja2 jax (CPU).
# Model weights: see the report (potion/minilm/bge under ../models, granite/potion32/scimd/cspell under ./models).
set -e
cd "$(dirname "$0")"
D=models/distilled
ALL=tfidf,bm25,tfidf_fuzzy,concepts,lex_full,potion8,potion8+exp,potion32,potion32+exp,scimd,minilm,minilm+exp,minilm8,bge8,bge8+exp,granite8,granite8+exp,hyb_potion8,hyb_minilm,hyb_bge8,hyb_granite8,granite8+blocks
python3 -I scripts/run_eval.py --noise 0.08 --only $ALL --json results/main_n08.json | tee results/main_n08.md
python3 -I scripts/run_eval.py --noise 0.0  --only tfidf,lex_full,potion8,potion8+exp,granite8,granite8+exp,hyb_potion8,hyb_granite8 | tee results/n00.md
python3 -I scripts/run_eval.py --noise 0.2  --only tfidf,lex_full,potion8,potion8+exp,granite8,granite8+exp,hyb_potion8,hyb_granite8 | tee results/n20.md
python3 -I scripts/run_eval.py --noise 0.08 --lexdrop 0.3 --only concepts,lex_full,hyb_potion8 | tee results/lexdrop30.md
python3 -I scripts/run_eval.py --noise 0.08 --lexdrop 0.5 --only concepts,lex_full,hyb_potion8 | tee results/lexdrop50.md
# distillation (needs dl/umls_2022_ab_cat0129.jsonl from scispaCy's S3 and ~10 min CPU)
python3 -I scripts/mine_umls.py dl/umls_2022_ab_cat0129.jsonl data/umls_mined.json
python3 -I scripts/distill.py vocab
python3 -I scripts/distill.py tokens --teacher granite8 --vocab ../models/potion/package/vocab.txt --name g_base
python3 -I scripts/distill.py tokens --teacher granite8 --vocab data/vocab_umls.txt --name g_umls
python3 -I scripts/distill.py featurize --teacher granite8
python3 -I scripts/distill.py train --init g_umls --name tl_g_umls --epochs 4
python3 -I scripts/distill.py train --init g_umls --name tl_g_umls_lib --epochs 4 --library_until 2026-06-30
python3 -I scripts/run_eval.py --noise 0.08 --extra $D/g_base,$D/g_umls,$D/tl_g_umls,$D/tl_g_umls_lib --only g_base,g_umls,tl_g_umls,tl_g_umls+exp,tl_g_umls_lib,tl_g_umls_lib+exp,hyb_tl_g_umls_lib | tee results/distill_all.md
python3 -I scripts/run_eval.py --noise 0.08 --after 2026-06-30 --extra $D/tl_g_umls,$D/tl_g_umls_lib --only lex_full,potion8,potion8+exp,granite8,granite8+exp,tl_g_umls,tl_g_umls+exp,tl_g_umls_lib,tl_g_umls_lib+exp,hyb_potion8,hyb_granite8,hyb_tl_g_umls_lib | tee results/distill_after_june.md
python3 -I scripts/calibrate.py --student $D/tl_g_umls_lib | tee results/calibration.md
python3 -I scripts/bench_cost.py | tee results/cost.md
