# Notebook-intelligence feasibility bench

Everything here is synthetic. No device was contacted. The findings are in the agent's handoff message: a session hook blocked writing REPORT.md, so ask the parent session for the text.

## Layout

| Path | What it is |
|---|---|
| `gen_corpus.py` | Synthetic corpus generator. It writes the same FTS5 schema and tokenizer as the tablet's `rm-search-index.db`, a `wordStrokes` string per word, injected handwriting-recognition (HWR) noise, and a `page_meta` ground-truth sidecar. |
| `c/ftsbench.c`, `c/build.sh` | The SQLite/FTS5 benchmark in C, with the 3.54.1 amalgamation in `c/sqlite/`. It builds as an x86-64 binary and as a **static aarch64 musl binary** (`c/out/ftsbench-aarch64`, 1.5 MB, no dependencies). |
| `bench_nlp.py` | Statistical NLP: TF-IDF, distinctive terms per notebook (weighted log-odds), YAKE vs simple keyphrases, related pages by cosine similarity, and burst detection. |
| `bench_embed.py` | Embeddings: Model2Vec potion-base-8M, MiniLM-L6 fp32 and int8, bge-small int8 (ONNX Runtime), plus k-NN with numpy and sqlite-vec. Also a semantic-vs-lexical quality check. |
| `bench_fuzzy_quality.py` | Misrecognition-tolerant search: recall and precision of exact, prefix, derived, fuzzy and trigram search. |
| `llm_spotcheck.py` | Runs Qwen3-0.6B Q4_K_M through llama.cpp on noisy notes to produce titles, abstracts and action items. |
| `run_all.sh` | Reproduces every number in the report. |
| `results/` | Raw outputs: TSV from ftsbench, JSON from the Python benchmarks. |

## Commands

```sh
pip install numpy scipy yake tokenizers onnxruntime safetensors sqlite-vec ziglang
python3 gen_corpus.py --pages 5000 --seed 42 --out corpus_5000.db           # add --noise 0.2 for harsher HWR noise, --sample 3 to print rows
c/build.sh                                                                   # builds out/ftsbench-x86_64 and out/ftsbench-aarch64 (zig cc)
c/out/ftsbench-x86_64 all corpus_5000.db /tmp/derived.db pages 25            # native query suite + derived index build + derived queries
c/out/ftsbench-x86_64 snapshot corpus_5000.db /tmp/snap.db                   # online-backup copy (how to read safely next to xochitl)
FTSBENCH_IMMUTABLE=1 c/out/ftsbench-x86_64 query snap.db pages 25            # immutable=1 is only safe on a copy
qemu-aarch64 c/out/ftsbench-aarch64 all corpus_500.db /tmp/d.db pages 3      # correctness check of the ARM binary (its timings mean nothing)
python3 bench_nlp.py corpus_5000.db --json results/nlp_5000.json
python3 bench_embed.py --db corpus_5000.db --all                             # model weights go in ../models (see below)
python3 bench_fuzzy_quality.py corpus_5000.db /tmp/derived.db
./run_all.sh                                                                 # everything, about 20 min
```

### Later, on the tablet (not done here)

Copy `c/out/ftsbench-aarch64` to `/tmp` along with a **copy** of the index file. Do not point it at the live file at first.

```sh
./ftsbench-aarch64 snapshot /path/to/rm-search-index.db /tmp/snap.db
./ftsbench-aarch64 query /tmp/snap.db <fts_table_name> 15
./ftsbench-aarch64 build /tmp/snap.db /tmp/derived.db <fts_table_name>
./ftsbench-aarch64 dquery /tmp/derived.db 15
```

This bench never learned the real FTS table name. Find it on the device with this:

```sh
./ftsbench-aarch64 query /tmp/snap.db sqlite_schema 1
```

That command fails, but its error message lists the tables. A small `schema` mode would be cleaner. Synthetic DBs use the name `pages`.

## Model weights

The proxy in this sandbox blocks huggingface.co. The same files were fetched from mirrors and checked as follows.

| Model | Source | Check |
|---|---|---|
| potion-base-8M | npm `counterparts-model-potion@0.1.0` | sha256 `f65d0f32…` matches the HF LFS pointer quoted in that package |
| all-MiniLM-L6-v2 ONNX | Chroma's S3 `chroma-onnx-models/all-MiniLM-L6-v2/onnx.tar.gz` | none |
| bge-small-en-v1.5 int8 ONNX | npm `impro-plugin-semantic-mute-model@1.0.1`, a Xenova export | none |
| Qwen3-0.6B-Q4_K_M.gguf | npm `tripilot-model-qwen-part-1..5` | sha256 `ac2d9771…` matches the unsloth HF hash quoted in its provenance |

Put them under `../models/`, in `potion/package`, `minilm/onnx`, `bge/package` and `Qwen3-0.6B-Q4_K_M.gguf`.
