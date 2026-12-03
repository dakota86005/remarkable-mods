"""Mine the scispaCy UMLS KB (2022AB, categories 0,1,2,9) for (a) clinical definitions -> distillation corpus,
(b) abbreviation <-> long-form alias pairs -> contrastive pairs, (c) frequent clinical words -> student vocabulary.
Automatic: nothing here is written by hand, so it does not leak the eval set's wording."""
import json, re, sys, random, collections
src, out = sys.argv[1], sys.argv[2]
CORE = set("T047 T121 T184 T046 T061 T060 T059 T033 T200 T191 T048 T037 T034 T201".split())
CLIN = set("T047 T121 T184 T061 T060 T059 T033 T046 T048 T037 T200 T019 T191 T034 T201 T074 T109 T116 T125 T126 T129 T195 T042 T039 T040 T041 T190 T020 T049 T050 T031 T023 T029 T030 T005 T007 T204 T197 T130 T131 T122 T123".split())
ABBR = re.compile(r"^[A-Za-z][A-Za-z0-9\-/]{1,7}$")
defs, pairs, words = [], [], collections.Counter()
n = 0
for line in open(src, encoding="utf-8"):
    d = json.loads(line); n += 1
    if not CLIN & set(d.get("types", [])):
        continue
    name = d["canonical_name"]; al = [a for a in d.get("aliases", []) if len(a) < 80]
    if len(al) > 40: al = al[:40]
    cui = int(d["concept_id"][1:]); core = bool(CORE & set(d["types"]))
    if d.get("definition") and 40 < len(d["definition"]) < 600:
        defs.append((cui if core else cui + 10**8, name + ": " + d["definition"]))
    longs = [a for a in [name] + al if " " in a and len(a) > 8 and not re.search(r"[\[\]\(\),;:]|NOS|\bby\b", a)]
    shorts = [a for a in al if ABBR.match(a) and a.upper() == a and sum(c.isalpha() for c in a) >= 2]
    if longs:
        for s_ in shorts[:3]:
            pairs.append((cui if core else cui + 10**8, s_, random.choice(longs[:5])))
        if len(longs) >= 2:
            a, b = random.sample(longs[:8], 2)
            if a.lower() != b.lower():
                pairs.append((cui if core else cui + 10**8, a, b))
    for a in [name] + al[:10]:
        for w in re.findall(r"[a-z][a-z\-]+", a.lower()):
            words[w] += 1
random.seed(0); random.shuffle(defs); random.shuffle(pairs); defs = [t for c, t in sorted(defs, key=lambda x: x[0] >= 10**8)]; pairs = [(a, b) for c, a, b in sorted(pairs, key=lambda x: x[0] >= 10**8) if not re.search(r"\d", a + b)]
json.dump({"defs": defs, "pairs": pairs, "words": words.most_common(60000)}, open(out, "w"))
print(n, "concepts;", len(defs), "clinical defs;", len(pairs), "pairs;", len(words), "distinct words")
print(pairs[:15]); print(defs[:3])
