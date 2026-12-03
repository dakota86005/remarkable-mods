#!/usr/bin/env python3
"""Synthetic handwritten-notebook corpus generator.

Produces a SQLite DB whose FTS5 table mirrors the reMarkable native schema (rm-search-index.db, fw 3.x):

  CREATE VIRTUAL TABLE <table> USING fts5(entryId, pageId, handwrittenText,
      wordStrokes, digitalText, title, tags, type,
      tokenize="unicode61 categories 'L* M* N* Cf Co P* S*' separators '-'")

plus a sidecar table `page_meta` (NOT part of the native schema) with the ground
truth needed for evaluation: creation time, topic label, clean text before
HWR noise, notebook name.

All content is synthetic. Clinical pages are template-generated with invented
initials/ages and contain no real patient data.

Usage:
  python3 gen_corpus.py --pages 5000 --seed 42 --out corpus_5000.db [--table pages]
"""
import argparse, json, math, os, random, sqlite3, time, uuid

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------
CLIN_TOPICS = {
    # topic: (synonym groups used interchangeably -> semantic test material, extra terms)
    "cardio": dict(
        syn=["MI", "myocardial infarction", "heart attack", "NSTEMI", "STEMI", "ACS", "acute coronary syndrome"],
        terms=["troponin", "ECG", "ST elevation", "chest pain", "aspirin 300mg", "clopidogrel", "cath lab",
               "echo", "EF 45%", "BNP", "statin", "atorvastatin 80mg", "HTN", "AF", "apixaban", "SOB on exertion",
               "palpitations", "radiating to L arm", "diaphoretic", "GTN", "beta blocker", "bisoprolol"]),
    "diabetes": dict(
        syn=["T2DM", "type 2 diabetes", "diabetes mellitus", "DM2", "high blood sugar", "hyperglycaemia"],
        terms=["HbA1c 64", "metformin 1g BD", "gliclazide", "insulin glargine", "hypo", "BM 14.2", "polyuria",
               "polydipsia", "foot check", "retinopathy screen", "eGFR", "SGLT2i", "empagliflozin", "DKA",
               "ketones", "diet review", "BMI 31", "neuropathy"]),
    "resp": dict(
        syn=["COPD", "chronic obstructive pulmonary disease", "emphysema", "exacerbation", "chest infection", "LRTI"],
        terms=["SpO2 91% RA", "wheeze", "crackles L base", "CXR", "salbutamol nebs", "ipratropium", "pred 30mg",
               "doxycycline", "sputum MC&S", "ABG", "pCO2", "NIV", "inhaler technique", "spirometry", "FEV1",
               "smoking cessation", "pack years", "RR 24"]),
    "renal": dict(
        syn=["AKI", "acute kidney injury", "renal failure", "kidney function decline", "CKD"],
        terms=["creatinine 182", "urea", "K+ 5.9", "fluid balance", "IV fluids", "catheter", "urine output",
               "nephrotoxic meds", "stop NSAIDs", "hold ACEi", "USS KUB", "dialysis", "Na 131", "dehydrated",
               "UO 20ml/h", "eGFR 28"]),
    "psych": dict(
        syn=["low mood", "depression", "depressive episode", "anhedonia", "MDD", "feeling down"],
        terms=["PHQ-9 18", "GAD-7", "sertraline 50mg", "CBT referral", "sleep poor", "appetite reduced",
               "no SI", "safety plan", "risk assessment", "collateral hx", "mirtazapine", "psychotherapy",
               "social support", "insight intact", "MSE", "follow up 2/52"]),
    "ortho": dict(
        syn=["NOF fracture", "hip fracture", "broken hip", "fractured neck of femur", "#NOF"],
        terms=["shortened and externally rotated", "XR pelvis", "analgesia", "fascia iliaca block", "ortho review",
               "DHS", "hemiarthroplasty", "VTE prophylaxis", "enoxaparin", "mobilise POD1", "physio", "falls risk",
               "delirium screen", "4AT", "Hb 98", "group and save"]),
}

READ_TOPICS = {
    "stoicism": dict(
        syn=["stoicism", "stoic philosophy", "Marcus Aurelius", "Seneca", "Epictetus", "dichotomy of control"],
        terms=["virtue", "Meditations", "letters", "impermanence", "negative visualisation", "amor fati",
               "reason", "passions", "equanimity", "memento mori", "inner citadel", "the obstacle is the way"]),
    "ml": dict(
        syn=["machine learning", "neural networks", "deep learning", "transformers", "language models", "ML"],
        terms=["gradient descent", "attention", "embeddings", "overfitting", "regularisation", "backprop",
               "loss curve", "fine-tuning", "tokenizer", "benchmark", "dataset shift", "evaluation", "RLHF"]),
    "history": dict(
        syn=["Roman empire", "Rome", "the Republic", "Caesar", "Augustus", "late antiquity"],
        terms=["legions", "senate", "Gibbon", "decline", "provinces", "Byzantium", "plague", "Constantine",
               "aqueducts", "taxation", "frontier", "Hadrian's wall", "inflation", "coinage"]),
    "habits": dict(
        syn=["habits", "habit formation", "behaviour change", "routines", "atomic habits", "willpower"],
        terms=["cue", "craving", "reward", "identity", "environment design", "1% better", "streak", "tracking",
               "friction", "implementation intention", "habit stacking", "systems not goals"]),
}

MEET_TOPICS = {
    "rota": dict(syn=["rota", "on-call schedule", "shift pattern", "staffing", "night shifts"],
                 terms=["swap", "annual leave", "gaps", "locum", "handover", "weekend cover", "bank holiday"]),
    "audit": dict(syn=["audit", "quality improvement", "QI project", "re-audit", "service evaluation"],
                  terms=["data collection", "standards", "NICE guideline", "PDSA cycle", "baseline", "poster",
                         "sample size", "compliance 62%", "governance"]),
    "app": dict(syn=["app launch", "product release", "beta", "MVP", "rollout"],
                terms=["roadmap", "sprint", "bug triage", "QA", "onboarding", "retention", "pricing", "backlog",
                       "deadline", "stakeholders", "Jira", "design review"]),
}

TODO_ITEMS = ["buy milk", "call mum", "book dentist", "renew passport", "pay council tax", "email Sarah re audit",
              "finish ALS cert", "submit expenses", "car MOT", "fix bike tyre", "order printer ink",
              "read ch 4", "update CV", "return library books", "gym 3x", "plan holiday", "pick up prescription",
              "reply to rota coordinator", "book flights", "clean fridge", "write reflective entry",
              "revise for exam", "back up laptop", "birthday card for Tom", "sort pension", "cancel subscription"]

JOURNAL = ["Felt tired after the long shift", "Grateful for a quiet evening", "Walked by the river at sunset",
           "Hard conversation with family today", "Slept badly again", "Good run this morning, 5k",
           "Thinking about whether to apply for training", "Anxious about the exam", "Lovely dinner with friends",
           "Need to set better boundaries at work", "Rain all day, stayed in and read", "Proud of how I handled the arrest",
           "Missing home", "Noticed I'm more patient lately", "Weekend away helped a lot", "Coffee with an old friend",
           "Spent too much time on my phone", "Small win: finished the audit slides", "Reflecting on a difficult case",
           "Want to cook more", "Meditated ten minutes", "Argued about money, resolved later"]

FILLER = ("the a and of to in for on with at by from up about into over after before under again then once here "
          "there when where why how all any both each few more most other some such no nor not only own same so "
          "than too very can will just should now also still maybe probably really need want think seems "
          "plan check review discuss note follow consider ensure start stop continue increase reduce repeat "
          "today tomorrow yesterday later soon morning evening week month next last early late good bad better "
          "worse stable improving unclear likely possible important key main overall").split()

FIRST = ["J", "M", "A", "R", "S", "K", "D", "L", "P", "T", "E", "C", "H", "B", "N", "G"]
PEOPLE = ["Sarah", "Tom", "Priya", "Ahmed", "Jess", "Dr Okafor", "Dr Lee", "Mark", "Chen", "Ella", "Ravi", "Kate"]

# real rows written by xochitl use type 1 (page) - see rmfakecloud issue #518
TYPES = {"clinical": "1", "reading": "1", "todo": "1", "journal": "1", "meeting": "1"}

# ---------------------------------------------------------------------------
# HWR noise model
# ---------------------------------------------------------------------------
CONFUSIONS = [("rn", "m"), ("m", "rn"), ("cl", "d"), ("d", "cl"), ("l", "1"), ("1", "l"), ("o", "0"), ("0", "o"),
              ("a", "o"), ("o", "a"), ("e", "c"), ("c", "e"), ("u", "v"), ("v", "u"), ("n", "h"), ("h", "n"),
              ("i", "l"), ("t", "f"), ("g", "q"), ("s", "5"), ("I", "l"), ("w", "vv"), ("ii", "u"), ("B", "13")]


def hwr_noise(word, rng, rate):
    """Return a possibly misrecognised version of word."""
    if len(word) < 2 or rng.random() > rate:
        return word
    r = rng.random()
    w = word
    if r < 0.55:  # visual confusion
        cands = [(a, b) for a, b in CONFUSIONS if a in w]
        if cands:
            a, b = rng.choice(cands)
            i = [k for k in range(len(w)) if w.startswith(a, k)]
            k = rng.choice(i)
            w = w[:k] + b + w[k + len(a):]
            return w
    if r < 0.75:  # drop a letter
        k = rng.randrange(len(w))
        return w[:k] + w[k + 1:]
    if r < 0.85:  # duplicate a letter
        k = rng.randrange(len(w))
        return w[:k] + w[k] + w[k:]
    if r < 0.93:  # case flip on first letter
        return w[0].swapcase() + w[1:]
    return w + rng.choice([".", ",", "'", "-"])  # stray punctuation


def word_strokes(words, rng, author=1, start=None):
    """Per word: '|'-terminated list of runs 'author:counter;count,'. Mirrors e.g. '1:20;6,|1:26;3,|'."""
    counter = start if start is not None else rng.randint(1, 50)
    out = []
    for w in words:
        n = max(1, int(round(len(w) * rng.uniform(0.25, 0.8))))
        runs = []
        if n > 3 and rng.random() < 0.12:  # split run (pen lifted, other stroke in between)
            a = rng.randint(1, n - 1)
            runs.append(f"{author}:{counter};{a},")
            counter += a + rng.randint(1, 3)
            runs.append(f"{author}:{counter};{n - a},")
            counter += n - a
        else:
            runs.append(f"{author}:{counter};{n},")
            counter += n
        out.append("".join(runs) + "|")
    return "".join(out)


# ---------------------------------------------------------------------------
# Page builders. Each returns (title, clean_text, topic_label)
# ---------------------------------------------------------------------------

def pick(rng, xs, k):
    return rng.sample(xs, min(k, len(xs)))


def sentence_from(rng, terms, syn, n_fill=(2, 7)):
    parts = []
    if rng.random() < 0.6:
        parts.append(rng.choice(syn))
    parts += pick(rng, terms, rng.randint(1, 3))
    parts += pick(rng, FILLER, rng.randint(*n_fill))
    rng.shuffle(parts)
    return " ".join(parts)


def clinical_page(rng, target_words, topic=None):
    topic = topic or rng.choice(list(CLIN_TOPICS))
    t = CLIN_TOPICS[topic]
    age = rng.randint(19, 96)
    sex = rng.choice(["M", "F"])
    pt = f"{rng.choice(FIRST)}{rng.choice(FIRST)}"
    bed = f"bed {rng.randint(1, 30)}"
    hdr = f"{pt} {age}{sex} {bed} PC: {rng.choice(t['syn'])}"
    lines = [hdr]
    sections = ["HPC", "PMH", "DH", "O/E", "Ix", "Imp", "Plan"]
    while sum(len(l.split()) for l in lines) < target_words:
        sec = rng.choice(sections)
        body = sentence_from(rng, t["terms"], t["syn"])
        extra = rng.choice(["", f" obs: HR {rng.randint(55,130)} BP {rng.randint(90,170)}/{rng.randint(50,100)} T {rng.uniform(36,39):.1f}",
                            f" r/v {rng.randint(1,4)}/7", " d/w reg", " NKDA", " for review by SpR", " escalate if worse"])
        lines.append(f"{sec}: {body}{extra}")
    return f"{pt} {topic}", " ".join(lines), f"clin:{topic}"


def reading_page(rng, target_words, topic=None):
    topic = topic or rng.choice(list(READ_TOPICS))
    t = READ_TOPICS[topic]
    lines = [f"Notes on {rng.choice(t['syn'])} p.{rng.randint(1, 400)}"]
    while sum(len(l.split()) for l in lines) < target_words:
        s = sentence_from(rng, t["terms"], t["syn"], (4, 10))
        if rng.random() < 0.2:
            s = '"' + s + '"'
        if rng.random() < 0.2:
            s = "Q: " + s + "?"
        lines.append(s)
    return f"Reading: {topic}", ". ".join(lines), f"read:{topic}"


def meeting_page(rng, target_words, topic=None):
    topic = topic or rng.choice(list(MEET_TOPICS))
    t = MEET_TOPICS[topic]
    att = ", ".join(pick(rng, PEOPLE, rng.randint(2, 5)))
    lines = [f"Meeting {rng.choice(t['syn'])} attendees {att}"]
    while sum(len(l.split()) for l in lines) < target_words:
        pre = rng.choice(["- ", "Action: ", "Decision: ", "AP ", "* "])
        s = pre + sentence_from(rng, t["terms"], t["syn"], (3, 8))
        if pre.startswith("Action") or pre == "AP ":
            s += f" ({rng.choice(PEOPLE)} by {rng.randint(1, 28)}/{rng.randint(1, 12)})"
        lines.append(s)
    return f"Mtg {topic}", " ".join(lines), f"meet:{topic}"


def todo_page(rng, target_words, topic=None):
    items = []
    while sum(len(i.split()) for i in items) < target_words:
        it = rng.choice(TODO_ITEMS)
        if rng.random() < 0.3:
            it += " " + " ".join(pick(rng, FILLER, rng.randint(1, 4)))
        items.append(rng.choice(["[ ] ", "[x] ", "- ", "o "]) + it)
    return "TODO", " ".join(items), "todo"


def journal_page(rng, target_words, topic=None):
    lines = [rng.choice(["Dear diary", "Evening thoughts", "Journal", "Reflection"])]
    while sum(len(l.split()) for l in lines) < target_words:
        s = rng.choice(JOURNAL)
        s += " " + " ".join(pick(rng, FILLER, rng.randint(3, 12)))
        lines.append(s)
    return "Journal", ". ".join(lines), "journal"


BUILDERS = {"clinical": clinical_page, "reading": reading_page, "meeting": meeting_page,
            "todo": todo_page, "journal": journal_page}
MIX = [("clinical", 0.40), ("reading", 0.15), ("meeting", 0.15), ("todo", 0.15), ("journal", 0.15)]

# Bursts: (kind, topic, start_frac, end_frac, boost) - topic is much more frequent in that window.
BURSTS = [("clinical", "resp", 0.30, 0.36, 6.0),   # "winter COPD season"
          ("reading", "stoicism", 0.62, 0.66, 8.0),
          ("meeting", "audit", 0.80, 0.86, 6.0)]


def page_length(rng):
    # log-normal, median ~110 words, clipped to 20..400
    return int(min(400, max(20, rng.lognormvariate(math.log(110), 0.6))))


def choose_kind_topic(rng, frac):
    for kind, topic, a, b, boost in BURSTS:
        if a <= frac <= b and rng.random() < (boost - 1) / (boost + 4):
            return kind, topic
    r = rng.random()
    acc = 0
    for kind, p in MIX:
        acc += p
        if r <= acc:
            return kind, None
    return MIX[-1][0], None


SCHEMA_FTS = """CREATE VIRTUAL TABLE {t} USING fts5(entryId, pageId, handwrittenText, wordStrokes, digitalText,
 title, tags, type, tokenize="unicode61 categories 'L* M* N* Cf Co P* S*' separators '-'")"""
SCHEMA_META = """CREATE TABLE page_meta(pageId TEXT PRIMARY KEY, entryId TEXT, notebook TEXT, created_ts INTEGER,
 topic TEXT, clean_text TEXT, word_count INTEGER)"""


def generate(n_pages, seed, out, table="pages", noise=0.08, years=3.0, pages_per_nb=(15, 80)):
    rng = random.Random(seed)
    if os.path.exists(out):
        os.remove(out)
    db = sqlite3.connect(out)
    db.execute("PRAGMA journal_mode=DELETE")  # match xochitl's rollback journal
    db.execute(SCHEMA_FTS.format(t=table))
    db.execute(SCHEMA_META)
    t_end = int(time.mktime((2026, 11, 30, 0, 0, 0, 0, 0, -1)))
    t0 = t_end - int(years * 365 * 86400)
    # Notebooks: each notebook holds one kind of content; several notebooks are "open" at once so pages from
    # different notebooks interleave in time, as in real use. entryId is a UUID per notebook.
    open_nb = {}   # kind -> dict(id, name, topic, left)
    n_nb = 0
    rows, metas = [], []
    for i in range(n_pages):
        frac = i / max(1, n_pages - 1)
        kind, btopic = choose_kind_topic(rng, frac)
        nb = open_nb.get(kind)
        if nb is None or nb["left"] <= 0:
            n_nb += 1
            pool = {"clinical": CLIN_TOPICS, "reading": READ_TOPICS, "meeting": MEET_TOPICS}.get(kind)
            nb = dict(id=str(uuid.UUID(int=rng.getrandbits(128))), name=f"{kind.title()} {n_nb}",
                      topic=rng.choice(list(pool)) if pool else None,
                      left=rng.randint(*pages_per_nb) if kind != "todo" else rng.randint(5, 30))
            open_nb[kind] = nb
        nb["left"] -= 1
        if btopic:
            topic = btopic
        elif nb["topic"] is None:
            topic = None
        else:
            topic = nb["topic"] if rng.random() < 0.7 else None
        nb_id, nb_name = nb["id"], nb["name"]
        if True:
            title, clean, label = BUILDERS[kind](rng, page_length(rng), topic)
            words = clean.split()
            noisy = [hwr_noise(w, rng, noise) for w in words]
            # occasional merged / split words
            j = 0
            merged = []
            while j < len(noisy):
                if j + 1 < len(noisy) and rng.random() < noise * 0.15:
                    merged.append(noisy[j] + noisy[j + 1]); j += 2
                else:
                    merged.append(noisy[j]); j += 1
            hw = " ".join(merged)
            strokes = word_strokes(merged, rng)
            page_id = str(uuid.UUID(int=rng.getrandbits(128)))
            ts = t0 + int(frac * (t_end - t0)) + rng.randint(-86400, 86400)
            digital = "" if rng.random() < 0.9 else " ".join(pick(rng, FILLER, rng.randint(3, 10)))
            tags = ",".join(pick(rng, ["work", "personal", "important", "followup", "ideas", "exam"], rng.randint(0, 2)))
            rows.append((nb_id, page_id, hw, strokes, digital, title, tags, TYPES[kind]))
            metas.append((page_id, nb_id, nb_name, ts, label, clean, len(merged)))
    db.executemany(f"INSERT INTO {table} VALUES (?,?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO page_meta VALUES (?,?,?,?,?,?,?)", metas)
    db.commit()
    db.execute(f"INSERT INTO {table}({table}) VALUES('optimize')")
    db.commit()
    db.execute("VACUUM")
    db.close()
    return len(rows), n_nb


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None)
    ap.add_argument("--table", default="pages", help="FTS table name (set to the native table name if known)")
    ap.add_argument("--noise", type=float, default=0.08, help="per-word HWR error probability")
    ap.add_argument("--sample", type=int, default=0, help="print N sample rows and exit")
    a = ap.parse_args()
    out = a.out or f"corpus_{a.pages}.db"
    t = time.time()
    n, nb = generate(a.pages, a.seed, out, a.table, a.noise)
    print(f"wrote {n} pages in {nb} notebooks to {out} ({os.path.getsize(out)/1e6:.2f} MB) in {time.time()-t:.1f}s")
    if a.sample:
        db = sqlite3.connect(out)
        for r in db.execute(f"SELECT p.title, p.handwrittenText, substr(p.wordStrokes,1,80), m.topic FROM {a.table} p "
                            f"JOIN page_meta m ON m.pageId=p.pageId ORDER BY random() LIMIT ?", (a.sample,)):
            print(json.dumps(r)[:700])
