#!/usr/bin/env bash
# One-time setup on Fedora with an NVIDIA GPU (RTX 5080).
#   bash research/inkmemory/linux/setup.sh
# Makes .venv, installs PyTorch with CUDA, downloads BRUSH (non-commercial research use)
# to ~/hwr-data, and cuts it into words. Safe to re-run: finished steps are skipped.
set -euo pipefail
cd "$(dirname "$0")/.."
DATA_HOME="${HWR_DATA:-$HOME/hwr-data}"

echo "== GPU"
if ! command -v nvidia-smi >/dev/null; then
  echo "nvidia-smi not found. Install the NVIDIA driver first (RPM Fusion: sudo dnf install akmod-nvidia xorg-x11-drv-nvidia-cuda), reboot, re-run."; exit 1
fi
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader

echo "== Python"
PY=""
for p in python3.12 python3.13 python3.11 python3; do command -v $p >/dev/null && { PY=$p; break; }; done
[ -n "$PY" ] || { echo "Need Python 3.11+: sudo dnf install python3.12"; exit 1; }
[ -d .venv ] || $PY -m venv .venv
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q torch numpy rmscene pillow
python - <<'PYEOF'
import torch
ok = torch.cuda.is_available()
print('torch', torch.__version__, 'cuda', ok, torch.cuda.get_device_name(0) if ok else '')
if ok:
    x = torch.randn(512, 512, device='cuda'); (x @ x).sum().item()
    print('GPU works, compute capability', torch.cuda.get_device_capability(0))
else:
    raise SystemExit('CUDA not available to PyTorch: update the NVIDIA driver (5080 needs a recent one) and re-run.')
PYEOF

echo "== BRUSH"
mkdir -p "$DATA_HOME" data
if [ ! -s data/brush_words.jsonl ]; then
  if [ ! -s "$DATA_HOME/brush.zip" ]; then
    curl -L --fail -o "$DATA_HOME/brush.zip" \
      "https://drive.usercontent.google.com/download?id=1NIIXDfmpUhI6i80Dg2363PIdllY7FRVQ&export=download&confirm=t"
  fi
  [ -d "$DATA_HOME/BRUSH" ] || unzip -q "$DATA_HOME/brush.zip" -d "$DATA_HOME"
  # the folder whose subfolders (one per writer) hold *_resample20 files
  ROOT=$(python - "$DATA_HOME" <<'PYEOF'
import os, sys, collections
c = collections.Counter()
for d, _, files in os.walk(sys.argv[1]):
    if any(f.endswith('_resample20') for f in files): c[os.path.dirname(d)] += 1
print(c.most_common(1)[0][0] if c else '')
PYEOF
)
  [ -n "$ROOT" ] || { echo "Couldn't find BRUSH writer folders under $DATA_HOME"; exit 1; }
  echo "BRUSH writers in $ROOT"
  python brush_words.py --root "$ROOT" --out data/brush_words.jsonl --val data/brush_val.jsonl
else
  echo "data/brush_words.jsonl already there"
fi

echo "== Your words (copied from the Mac, never from GitHub)"
for f in mine.jsonl mine_history.jsonl copybook.jsonl; do
  if [ -s data/$f ]; then echo "  data/$f: $(wc -l < data/$f) words"; else echo "  MISSING data/$f"; fi
done
echo "If missing: tar xzf inkmemory-private-2026-12-05.tar.gz -C research/inkmemory"
echo "Setup done. Next: bash research/inkmemory/linux/run_round2.sh"
