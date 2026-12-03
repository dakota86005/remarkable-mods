#!/usr/bin/env python3
"""A synthetic E14 run, to test score.py before Dakota writes anything: Claude's own shorthand answers to
every prompt, laid out as numbered lines on pages of a made-up index (same schema as rm-search-index.db),
with recognition noise, beside a decoy notebook that has a numbered list of its own.

  python3 -I synth.py <out.db> [--noise 0.08]   then   python3 -I score.py <out.db>

These jottings are Claude's, not Dakota's, so the numbers only show the pipeline works and give a baseline.
"""
import argparse, os, random, sqlite3, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import topics  # noqa: E402
from common import hwr_text  # noqa: E402

J = {
    ("t:ascvd", "A"): "PCE 10y risk >7.5% -> mod/high statin, risk enhancers",
    ("t:ascvd", "B"): "post MI: LDL <70, max atorva then add ezetimibe, PCSK9i",
    ("t:hfref", "A"): "HFrEF GDMT 4 pillars: ARNI, BB, MRA, SGLT2i",
    ("t:hfref", "B"): "EF 25% volume up - dry wt, K/Cr, on GDMT before d/c",
    ("t:dka", "A"): "DKA: fluids 1-2L NS, insulin gtt 0.1/kg/h, K >3.3 first",
    ("t:dka", "B"): "gap closed -> SQ basal, overlap 2h before stopping drip",
    ("t:afib", "A"): "AF RVR: dilt or metoprolol, rate vs rhythm",
    ("t:afib", "B"): "CHA2DS2-VASc >=2 -> DOAC (apixaban)",
    ("t:pe", "A"): "PE: Wells, D-dimer if low, CTPA",
    ("t:pe", "B"): "SOB after flight - PERC / Wells -> CT angio",
    ("t:copd", "A"): "AECOPD: pred 40 x5d, azithro, duonebs",
    ("t:copd", "B"): "GOLD: LAMA -> LAMA/LABA -> +ICS if eos high",
    ("t:ckd", "A"): "CKD stages by eGFR: G3a 45-59, G4 15-29, G5 <15",
    ("t:ckd", "B"): "DM nephropathy w albuminuria: ACEi/ARB + SGLT2i, finerenone",
    ("t:sepsis", "A"): "septic shock: 30 mL/kg, cultures, abx within 1h",
    ("t:sepsis", "B"): "lactate >4, MAP <65 after fluids -> norepi",
    ("t:pancreatitis", "A"): "pancreatitis causes: gallstones, EtOH, TG, ERCP, drugs",
    ("t:pancreatitis", "B"): "TG >1000 + epigastric pain radiating to back -> lipase",
    ("t:hyperk", "A"): "hyperK w peaked T: Ca gluconate first",
    ("t:hyperk", "B"): "calcium stabilises membrane, insulin+D50 shifts K in",
    ("t:stroke", "A"): "acute CVA: tPA within 4.5h of LKW",
    ("t:stroke", "B"): "LVO -> thrombectomy up to 24h if mismatch",
    ("t:thyroid", "A"): "hypothyroid: TSH high, free T4 low",
    ("t:thyroid", "B"): "elderly: start levo 25 mcg, go slow",
    ("t:cap", "A"): "CAP outpt: amox or doxy; comorbid -> augmentin + azithro",
    ("t:cap", "B"): "CURB-65 >=2 -> admit",
    ("t:gibleed", "A"): "hematemesis: 2 large bore IVs, PPI gtt, GI consult",
    ("t:gibleed", "B"): "melena, Hgb 6.8 - transfuse <7, EGD within 24h",
    ("t:iron", "A"): "microcytic anemia: IDA vs thal trait, check ferritin",
    ("t:iron", "B"): "ferritin <30 = iron def; acute phase can hide it",
    ("t:delirium", "A"): "delirium w/u: infection, meds, retention, sleep",
    ("t:delirium", "B"): "sundowning: avoid benzos, diphenhydramine",
    ("t:cirrhosis", "A"): "new ascites: diagnostic para, SAAG, cell count",
    ("t:cirrhosis", "B"): "HE: lactulose to 2-3 BMs/d + rifaximin",
    ("t:syncope", "A"): "syncope red flags: exertional, structural heart dz, arrhythmia",
    ("t:syncope", "B"): "exertional collapse -> HCM or AS, echo",
    ("t:htn", "A"): "HTN goal <130/80, start ACEi/ARB, CCB or thiazide",
    ("t:htn", "B"): "resistant HTN on 3 -> add spironolactone, check aldo",
    ("t:aki", "A"): "AKI: volume, urine lytes, renal US, hold nephrotoxins",
    ("t:aki", "B"): "Cr 0.9 -> 1.9 post contrast - CIN, fluids",
    ("t:goc", "A"): "GOC talk: ask what they know, hopes, fears",
    ("t:goc", "B"): "serious illness conversation - what matters most, trade-offs",
    ("t:checklist", "A"): "Gawande checklist manifesto - surgical errors fell",
    ("t:checklist", "B"): "time out before procedure: pt, site, consent",
    ("t:sleep", "A"): "resident sleep debt -> attention lapses like being drunk",
    ("t:sleep", "B"): "nights: nap before shift, sunglasses home, caffeine early",
    ("t:rest", "A"): "rest is a practice not a prize",
    ("t:rest", "B"): "sabbath - one unhurried day",
    ("t:gratitude", "A"): "evening thanks - examen",
    ("t:gratitude", "B"): "3 good things each night",
    ("t:monsoon", "A"): "plant before monsoon: squash, beans, amaranth",
    ("t:monsoon", "B"): "July storms -> sow melons, tepary beans",
    ("t:rainwater", "A"): "roof catchment, gutters to rain barrel",
    ("t:rainwater", "B"): "cistern size: 1 inch on 1000 sq ft = 600 gal",
    ("t:budget", "A"): "YNAB rule 1 - every dollar a job",
    ("t:budget", "B"): "true expenses - monthly sinking funds",
    ("t:advent", "A"): "Advent - waiting, expectation",
    ("t:advent", "B"): "wreath: hope peace joy love",
    ("t:coffee", "A"): "pour over most mornings",
    ("t:coffee", "B"): "medium-fine grind, 200F, 3 min",
    ("f:ms", "A"): "MS relapse - IV methylpred 3-5 d",
    ("f:ms", "B"): "MS - diastolic rumble, opening snap, AF risk",
    ("f:pt", "A"): "PT after THA, weight bearing as tolerated",
    ("f:pt", "B"): "PT/INR 4.2 on warfarin - hold dose",
    ("f:pcp", "A"): "new PCP after move",
    ("f:pcp", "B"): "PCP pneumonia - CD4 <200 -> Bactrim ppx",
    ("f:ra", "A"): "RA: MCP/PIP, start MTX",
    ("f:ra", "B"): "RA enlarged on echo - pulm HTN, TR",
    ("f:pe_exam", "A"): "PE abd: soft NT ND, BS+",
    ("f:pe_exam", "B"): "massive PE - tPA if hypotensive",
    ("f:dm", "A"): "DM Sam re saturday hike",
    ("f:dm", "B"): "DM2: metformin then GLP-1 or SGLT2",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--noise", type=float, default=0.08); ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()
    if os.path.exists(a.out):
        os.remove(a.out)
    rng = random.Random(a.seed)
    db = sqlite3.connect(a.out)
    db.execute("CREATE VIRTUAL TABLE search USING fts5(entryId, pageId, handwrittenText, authorMap UNINDEXED, wordStrokes UNINDEXED,"
               " digitalText, title, tags, type)")
    L = topics.lists(); lines = [f"{n}. {hwr_text(J[(k, s)], rng, a.noise)}" for n, k, s, _ in L]
    for p in range(0, len(lines), 12):
        db.execute("INSERT INTO search(entryId, pageId, handwrittenText, type) VALUES(?,?,?,1)", ("e14-probe", f"p{p // 12}", "\n".join(lines[p:p + 12])))
    db.execute("INSERT INTO search(entryId, pageId, handwrittenText, type) VALUES(?,?,?,1)",
               ("decoy", "d0", "Packing list\n1. tent\n2. stove\n3. water 4L"))
    db.commit()
    print(f"{len(lines)} jottings on {(len(lines) + 11) // 12} pages, noise {a.noise}")


if __name__ == "__main__":
    main()
