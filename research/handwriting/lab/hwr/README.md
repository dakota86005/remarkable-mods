# hwr/ — on-device recogniser experiments and lab tools

Code only. The real library, its renders, results and model weights stay on the research Mac
(`~/Developer/hwr-research/`, never committed). Paths below default to that layout.

| File | What it does |
|---|---|
| `run_armrest.py` | Runs armrest's `english_ascii.tflite` (bkirwi/armrest, Apache-2.0) on indexed pages, in line or word mode. A Python port of armrest's ink preprocessing (normalise, smooth, min-distance, Douglas-Peucker), greedy and 64-wide beam CTC decoding, and armrest's `Dict` language model. Reports CER and exact words against the cloud index. Env: `ENTRY` (entryId or `ALL`), `LM=1`, `LM_HOLDOUT=1` (drop the document's own words from the vocabulary), `MED_FILE`, `QUIET=1` (numbers only). `.rm` files store no timestamps; time is rebuilt from pen speed (median 360 px/s). |
| `ft/prep.py` | The same preprocessing as an importable module. |
| `ft/model.py` | PyTorch twin of the armrest network: 5 bidirectional LSTMs (64) + dense 96, with the TFLite LSTM's ±10 cell clip (needed for parity: max diff 7e-5). Loads weights from the .tflite and writes trained weights back into a copy of the original flatbuffer, in place. |
| `ft/train.py` | Fine-tunes on cloud-labelled words from the library (CTC, augmentation), validates on held-out pages, tests on the HWR Lab notebook, exports a .tflite. |
| `medical_abbrev.txt` | Generic clinical abbreviations and drug names for the vocabulary LM (no note-derived words). |
| `render_real.py` | Renders concordance strips, a contents page, loose ends and washed source pages from the real library (local only). |
| `debug_page.py`, `inspect_rm.py` | Per-page word/stroke and .rm block inspection. |
| `diffsnap.py`, `poll.sh`, `poll2.sh` | Read-only polling of the tablet's index generation and diffing of snapshot copies (HWR Lab rows only). |
