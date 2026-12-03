#!/bin/sh
# Reproduce every number in REPORT.md (x86 dev box). ~15-25 min. Needs: python3 numpy scipy yake tokenizers onnxruntime
# safetensors sqlite-vec ziglang; models under ../models (see README); llama.cpp build under ../dl/llama.cpp (optional).
set -e
cd "$(dirname "$0")"
WORK=${WORK:-$(pwd)/work}; mkdir -p "$WORK" results
lscpu | grep -E "Model name|^CPU\(s\)|MHz" > results/cpu.txt || true
for n in 500 5000 20000; do [ -f corpus_$n.db ] || python3 gen_corpus.py --pages $n --seed 42 --out corpus_$n.db; done
[ -x c/out/ftsbench-x86_64 ] || c/build.sh
for n in 500 5000 20000; do
  c/out/ftsbench-x86_64 all corpus_$n.db "$WORK/derived_$n.db" pages 25 > results/x86_ftsbench_$n.tsv
  c/out/ftsbench-x86_64 snapshot corpus_$n.db "$WORK/snap_$n.db" | grep -v '^#' >> results/x86_ftsbench_$n.tsv
  python3 -c "import sqlite3,sys;d=sqlite3.connect(sys.argv[1]);[print('dbstat',k,v,sep='\t') for k,v in d.execute('select name,sum(pgsize) from dbstat group by name order by 2 desc')]" corpus_$n.db >> results/x86_ftsbench_$n.tsv
  python3 -c "import sqlite3,sys;d=sqlite3.connect(sys.argv[1]);[print('dbstat_derived',k,v,sep='\t') for k,v in d.execute('select name,sum(pgsize) from dbstat group by name order by 2 desc')]" "$WORK/derived_$n.db" >> results/x86_ftsbench_$n.tsv
done
FTSBENCH_IMMUTABLE=1 c/out/ftsbench-x86_64 query corpus_20000.db pages 25 > results/x86_ftsbench_20000_immutable.tsv
# correctness of the aarch64 static binary under qemu-user (timings meaningless)
command -v qemu-aarch64 >/dev/null && qemu-aarch64 c/out/ftsbench-aarch64 all corpus_500.db "$WORK/d500_arm.db" pages 3 > results/qemu_aarch64_500_correctness.tsv || true
for n in 500 5000 20000; do python3 bench_nlp.py corpus_$n.db --json results/nlp_$n.json > /dev/null; done
python3 bench_embed.py --db corpus_5000.db --all --sample 200 > results/embed_run.log 2>&1
L=../dl/llama.cpp/build/bin; M=../models/Qwen3-0.6B-Q4_K_M.gguf
if [ -x $L/llama-bench ] && [ -f $M ]; then
  for t in 1 4; do $L/llama-bench -m $M -t $t -p 256 -n 64 -r 3 -o md; done > results/llama_bench_x86.md 2>/dev/null
  python3 llm_spotcheck.py --llama $L/llama-completion --model $M --coherent --out results/llm_spotcheck_coherent.json > /dev/null 2>&1
  python3 llm_spotcheck.py --llama $L/llama-completion --model $M --db corpus_500.db --out results/llm_spotcheck_template.json > /dev/null 2>&1
fi
echo ALL DONE
