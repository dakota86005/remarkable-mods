#!/usr/bin/env python3
"""Quality/latency spot check of a ~0.6B local LLM (Qwen3-0.6B Q4_K_M via llama.cpp) on noisy synthetic pages.
  python3 llm_spotcheck.py --llama ../dl/llama.cpp/build/bin/llama-completion --model ../models/Qwen3-0.6B-Q4_K_M.gguf --db corpus_500.db
Tasks: title (<=6 words), one-sentence abstract, action items. Threads=4 and 1. Prints outputs + llama.cpp timings."""
import argparse, json, re, sqlite3, subprocess, time
TASKS = {
 "title": "Give a short title (max 6 words) for this handwritten note. The text has handwriting-recognition errors. Reply with the title only.",
 "abstract": "Summarise this handwritten note in one sentence. The text has handwriting-recognition errors; fix obvious misspellings. Reply with the sentence only.",
 "tasks": "List the action items / to-dos in this handwritten note as a JSON array of short strings. The text has handwriting-recognition errors. Reply with JSON only; [] if none.",
}
ap = argparse.ArgumentParser(); ap.add_argument("--llama", required=True); ap.add_argument("--model", required=True)
ap.add_argument("--db", help="corpus DB (template pages are bag-of-words; harsh test)")
ap.add_argument("--coherent", action="store_true", help="use 4 hand-written coherent synthetic notes with injected HWR noise"); ap.add_argument("--threads", type=int, default=4); ap.add_argument("--out")
a = ap.parse_args()
COHERENT = [
 ("clinical", "Ward round 3/12. Mr AB 74M bed 12, admitted with NSTEMI. Trop rising 54 -> 210. ECG: ST depression V4-V6. "
  "On aspirin, ticagrelor, fondaparinux. Echo booked. Plan: d/w cardiology re angio tomorrow, check K+ and Mg, "
  "restart bisoprolol 2.5mg if HR > 70, chase lipid profile. Family updated by phone."),
 ("meeting", "Audit meeting with Priya and Dr Lee. Sepsis 6 compliance only 62% on AMU. Agreed: re-audit in March, "
  "new sticker for notes, teaching session at Thursday handover. Actions: Priya to collect 30 sets of notes, "
  "I will draft the poster, Dr Lee to email governance lead."),
 ("todo", "To do this week: renew passport, book dentist for Tues, email Sarah about rota swap, finish ALS certificate, "
  "pick up prescription, buy birthday card for Tom, back up laptop before Friday."),
 ("journal", "Long night shift. Two arrests, one ROSC. Felt calm in the moment but shaky after. Talked to Kate on the way home "
  "which helped. Want to sleep properly this week and get back to running. Grateful for the team tonight."),
]
pages = []
if a.coherent:
    import random, sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gen_corpus import hwr_noise
    rng = random.Random(7)
    pages = [(" ".join(hwr_noise(w, rng, 0.08) for w in t.split()), k) for k, t in COHERENT]
else:
  db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
  for topic in ("clin:cardio", "meet:app", "todo", "journal", "read:stoicism"):
      r = db.execute("SELECT p.handwrittenText, m.topic FROM pages p JOIN page_meta m USING(pageId) WHERE m.topic=? AND m.word_count BETWEEN 60 AND 140 LIMIT 1", (topic,)).fetchone()
      pages.append(r)
res = []
for text, topic in pages:
    for task, instr in TASKS.items():
        prompt = f"<|im_start|>user\n{instr}\n\nNote:\n{text}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        t = time.time()
        p = subprocess.run([a.llama, "-m", a.model, "-p", prompt, "-n", "80", "-t", str(a.threads), "--temp", "0", "-c", "1024",
                            "-no-cnv", "--no-display-prompt"], capture_output=True, text=True)
        out = p.stdout.strip(); err = p.stderr
        pe = re.search(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens", err); ev = re.search(r"\beval time =\s*([\d.]+) ms /\s*(\d+) runs", err)
        res.append(dict(topic=topic, task=task, out=out[:400], wall_s=round(time.time() - t, 2),
                        prompt_tokens=int(pe.group(2)) if pe else None, prompt_ms=float(pe.group(1)) if pe else None,
                        gen_tokens=int(ev.group(2)) if ev else None, gen_ms=float(ev.group(1)) if ev else None))
        print(json.dumps(res[-1]), flush=True)
if a.out: json.dump(dict(pages=[p[0] for p in pages], results=res), open(a.out, "w"), indent=1)
