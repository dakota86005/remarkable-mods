# Ink memory — a from-scratch handwriting reader for one hand

Research only. Nothing here runs on the tablet. Real ink, exports, checkpoints and reports stay
on Dakota's machines (`data/` and `runs/` are git-ignored); never commit note text.

## The idea

Most recognizers try to read everyone's handwriting. This one only has to read Dakota's, and
it reads by **recall**: a new word is compared with every word Dakota has written before.

reMarkable's search index already pairs every recognized word with the strokes that make it up
(`wordStrokes`), so each page written becomes labelled training data in Dakota's own hand.

```
ink --InkEncoder--> frames --CTC head--> letters             (reader for never-seen words)
                      \--attention pool--> ink vector  ┐
text --TextEncoder-------------------->   text vector ┘  one shared space
```

* `model.py`: one ink encoder (2 strided convs + 4-layer Transformer over arc-length-resampled
  points; no timing, because `.rm` v6 has none) with a CTC letters head and a pooled 128-d vector.
  A small text encoder maps words into the same space. Loss = CTC + supervised contrastive
  (ink↔text and ink↔ink of the same word), so two writings of "bid" sit together, next to "bid".
* `memory.py`: the reader. Candidates come from recall (nearest past writings), the lexicon
  (nearest known words in text space) and the letters head. Each is scored by
  recall similarity + text similarity + CTC likelihood of the ink; weights are fitted on
  held-out pages. A recalled answer remembers where it was last written.
* `evaluate.py`: chronological test. Oldest 70% of pages = memory, next 10% tune, newest 20%
  test. Reports letters-only vs memory, split into words seen before vs new, and accuracy as the
  memory grows (0/25/50/100%). This is the "does it get better as you write" curve.

Round 2 (2026-12-05, from IDEAS.md): words are sized by their page line, not their own box
(`ink.line_frame`, `assign_lines` in the exporters); lines are read whole with a phrase model
of your own writing (`memory.PhraseLM`); look-alike pairs (`lexicon/confusables.txt`) are hard
negatives in training and get an "unsure" flag when the margin is small; reader weights are
fitted leave-one-page-out over the history; `tools/forger_lite.py` splices new words from your
own letters; `copybook/` adds prompted pages with exact labels.

Later (Dakota's pick, 2026-12-05): **the Forger**, a model that writes in Dakota's hand, used as
a second opinion on new words (analysis by synthesis).

## Data

| Source | What | Licence |
|---|---|---|
| Your notebooks | `export_rm.py` on the Mac: index text + wordStrokes + `.rm` points (x, y, pressure) | yours, local only |
| BRUSH | 27.6k sentences, 170 writers, per-point character labels; `brush_words.py` cuts words | non-commercial research |
| `lexicon/medical.txt` | generic clinical abbreviations and drugs (no note-derived words) | ours |
| `tools/toy_ink.py` | fake ink for smoke tests in the cloud | ours |

IAM-OnDB (needs a free registration) can be added later the same way as BRUSH.

## Running it on the desktop (RTX 5080)

```bash
pip install torch numpy rmscene          # torch with CUDA 12.8+ for the 5080
# 1. your words (on the Mac, then copy data/mine.jsonl over)
python export_rm.py --db ~/Developer/hwr-research/rm-search-index.db \
   --rm ~/Developer/hwr-research/allrm ~/Developer/hwr-research/docs \
   --meta ~/Developer/hwr-research/allmeta --out data/mine.jsonl
# 2. public words
python brush_words.py --root ~/data/BRUSH --out data/brush_words.jsonl --val data/brush_val.jsonl
# 3. pretrain on everyone, then lean towards you (the history split only; see evaluate.py)
python train.py --train data/brush_words.jsonl --val data/brush_val.jsonl --out runs/base --epochs 40
python tools/split_history.py data/mine.jsonl     # writes data/mine_history.jsonl
python train.py --init runs/base/model.pt --train data/mine_history.jsonl*8 data/brush_words.jsonl \
   --val data/brush_val.jsonl --out runs/mine --epochs 15 --lr 2e-4
# 4. the test that matters
python evaluate.py --model runs/mine/model.pt --words data/mine.jsonl \
   --lexicon lexicon/medical.txt --out runs/mine/report.json
```

`train.py` prepares batches in `--workers` background processes (default: CPU cores minus 2;
`--workers 0` runs in-process). Each worker loads the jsonl itself. On an M4 (mps) this made
pretraining about 25% faster; `--batch 256 --lr 7e-4` runs fine there.

## Running on the Fedora PC (RTX 5080)

Your words never go through GitHub. They travel from the Mac as one file,
`~/Developer/inkmemory-private-2026-12-05.tar.gz` (copy it over with scp or a USB stick).

```bash
git clone https://github.com/dakota86005/remarkable-mods.git && cd remarkable-mods
git checkout claude/project-thread-lzse3t
tar xzf ~/inkmemory-private-2026-12-05.tar.gz -C research/inkmemory   # your words
bash research/inkmemory/linux/setup.sh        # driver check, .venv + CUDA PyTorch, BRUSH (~570 MB)
bash research/inkmemory/linux/run_round2.sh   # runs in the background; resumes if stopped
tail -f research/inkmemory/runs/round2.log
```

At the end it prints `runs/round2-summary.md`, a table with numbers only, safe to paste back.
`EPOCHS=60 BATCH=512 bash linux/run_round2.sh` changes the pretraining run.

## Smoke test (cloud, fake ink only)

`toy_ink.py` 6k words / 40 fake writers, 6 CPU epochs, then a 1,500-word fake "own hand" with
60 pages. Letters only: 70% words right (CER 12.9%). With memory: 89% (lexicon only), 97% (25%
memory), 98% (50%), 99.7% (100%). Fake ink with a 93-word vocabulary is far easier than real
handwriting: this only shows the pipeline learns and memory is wired correctly.
