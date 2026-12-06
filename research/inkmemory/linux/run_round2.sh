#!/usr/bin/env bash
# Round 2 on the 5080: pretrain, three fine-tunes (ablation), Forger-lite, evaluation, summary.
#   bash research/inkmemory/linux/run_round2.sh            # whole thing, in the background
#   tail -f research/inkmemory/runs/round2.log             # watch it
# Each step is skipped if its output already exists, so it resumes after a stop.
set -euo pipefail
cd "$(dirname "$0")/.."
. .venv/bin/activate
if [ "${1:-}" != "--fg" ]; then
  mkdir -p runs
  nohup bash linux/run_round2.sh --fg > runs/round2.log 2>&1 &
  echo "Started (pid $!). Watch: tail -f $(pwd)/runs/round2.log"; exit 0
fi
EPOCHS=${EPOCHS:-40}; BATCH=${BATCH:-256}; LR=${LR:-7e-4}
# each data worker holds its own copy of BRUSH (~4 GB RAM): 22 workers ran a 32 GB PC out of memory
WORKERS=${WORKERS:-4}
B="data/brush_words.jsonl"; V="--val data/brush_val.jsonl"
step() { echo; echo "== $(date +%H:%M) $*"; }
train() { local out=$1; shift; [ -s runs/$out/model.pt ] && [ -s runs/$out/.done ] && { echo "skip $out"; return; }
          python -W ignore train.py --workers $WORKERS --out runs/$out "$@"; touch runs/$out/.done; }

for f in data/mine.jsonl data/copybook.jsonl $B; do [ -s $f ] || { echo "missing $f (run setup.sh / unpack the Mac data)"; exit 1; }; done
[ -s data/mine_history.jsonl ] || python tools/split_history.py data/mine.jsonl

step "pretrain on BRUSH ($EPOCHS epochs)"
train r2_base --train $B $V --epochs $EPOCHS --batch $BATCH --lr $LR
step "fine-tune A: your history only"
train r2_hist --init runs/r2_base/model.pt --train "data/mine_history.jsonl*8" $B $V --epochs 15 --lr 2e-4
step "fine-tune B: + copybook"
train r2_cb --init runs/r2_base/model.pt --train "data/mine_history.jsonl*8" "data/copybook.jsonl*4" $B $V --epochs 15 --lr 2e-4
step "Forger-lite: splice new words from your letters"
[ -s data/forger.jsonl ] || python -W ignore tools/forger_lite.py --model runs/r2_cb/model.pt \
   --words data/mine_history.jsonl data/copybook.jsonl --vocab lexicon/medical.txt copybook/prompts.txt \
   --per_word 4 --out data/forger.jsonl
python tools/preview.py data/forger.jsonl data/copybook.jsonl runs/forger_preview.png || true
step "fine-tune C: + Forger words"
train r2_forger --init runs/r2_cb/model.pt --train "data/mine_history.jsonl*8" "data/copybook.jsonl*4" data/forger.jsonl $B $V --epochs 10 --lr 1e-4
for r in r2_hist r2_cb r2_forger; do
  step "evaluate $r"
  [ -s runs/$r/report.json ] || python -W ignore evaluate.py --model runs/$r/model.pt --words data/mine.jsonl \
     --lexicon lexicon/medical.txt --out runs/$r/report.json
done
step "summary"
python tools/summarize.py runs/r2_hist runs/r2_cb runs/r2_forger --baseline data/old_baseline.json --out runs/round2-summary.md
cat runs/round2-summary.md
echo; echo "== $(date +%H:%M) done. Paste runs/round2-summary.md back to Claude (numbers only, no note text)."
