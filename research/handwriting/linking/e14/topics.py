"""E14: the probe set Dakota writes by hand, so linking methods can be compared on his own hand and shorthand.

Each topic is asked twice, in plain words and from two different angles, once in list A and once in list B,
so the two jottings share an idea more than they share words (the ASCVD question: "ASCVD on statin" and
"athero dz, LDL goal"). False friends are pairs of different ideas that are usually written with the same
abbreviation (MS, PT, PCP ...): one side in each list, and they should never be linked.

The prompts are general knowledge only. Nothing here asks for, or should receive, anything about a patient.
Because every jotting starts with its number, the gold links are known in advance: grading is automatic.
"""
import random

# (cluster, list A prompt, list B prompt)
TOPICS = [
    ("ascvd", "A person's ten-year heart attack and stroke risk, and when it means starting a statin",
              "Plaque in the arteries after a heart attack: the cholesterol target and what to add if it isn't reached"),
    ("hfref", "A weak heart pump: the four kinds of medicine everyone should be on",
              "Fluid overload with a low ejection fraction: what you check before sending someone home"),
    ("dka", "A high blood sugar emergency with ketones: the first hour",
            "Moving from an insulin drip to injections once the acid has cleared"),
    ("afib", "An irregularly irregular heartbeat: controlling the rate or the rhythm",
             "The stroke-risk score for that rhythm, and choosing a blood thinner"),
    ("pe", "A clot that has travelled to the lungs: how you'd confirm it",
           "Short of breath after a long flight: which score, which test"),
    ("copd", "A smoker's lung disease flaring up: steroids, antibiotics, nebulisers",
             "The inhaler ladder for chronic bronchitis and emphysema"),
    ("ckd", "Kidneys slowly failing: the stages by filtration rate",
            "Protecting the kidneys of someone with diabetes and protein in the urine"),
    ("sepsis", "An infection with low blood pressure: the first three hours",
               "A feverish, mottled patient: lactate, fluids, and when to call for pressors"),
    ("pancreatitis", "Inflammation of the pancreas: the causes worth remembering",
                     "Very high triglycerides and belly pain going through to the back"),
    ("hyperk", "Too much potassium showing on the ECG: what you give first",
               "Calcium, then insulin with glucose: what each one does"),
    ("stroke", "Sudden weakness on one side: the clot-busting window",
               "Who gets a clot pulled out mechanically, and up to how many hours"),
    ("thyroid", "An underactive thyroid: the lab pattern",
                "Starting thyroid replacement in someone frail and older"),
    ("cap", "Pneumonia caught outside hospital: antibiotics for an outpatient",
            "The severity score with confusion and urea: who needs admission"),
    ("gibleed", "Vomiting blood: the first steps",
                "Black stools and a falling hemoglobin: transfusion threshold and when to scope"),
    ("iron", "Small red cells: iron deficiency or something else",
             "Ferritin: what it means and what can make it look normal"),
    ("delirium", "Sudden confusion in an older inpatient: what to look for",
                 "Sundowning on the ward: which medicines make it worse"),
    ("cirrhosis", "A scarred liver with fluid in the belly: what to tap and send",
                  "Preventing the confusion of liver failure"),
    ("syncope", "Fainting: which causes are dangerous",
                "Passing out during exercise: what that suggests"),
    ("htn", "Blood pressure targets and the first pills to use",
            "Blood pressure that stays high on three medicines"),
    ("aki", "Kidney function falling over two days in hospital: first checks",
            "Creatinine doubling after a contrast scan"),
    ("goc", "Talking about goals of care with someone who is dying",
            "The questions to ask about what matters most when time is short"),
    ("checklist", "Why checklists reduce errors in surgery",
                  "The pause before an invasive procedure"),
    ("sleep", "Sleep debt in residency and what it does to attention",
              "Getting through a week of nights: naps, light, caffeine"),
    ("rest", "Why rest is a discipline and not a reward",
             "Keeping one day a week unhurried"),
    ("gratitude", "A practice of giving thanks at the end of the day",
                  "What changes when you write down three good things"),
    ("monsoon", "Planting before the summer rains in the desert",
                "What to sow when the July storms arrive"),
    ("rainwater", "Collecting rainwater from the roof",
                  "Sizing a cistern for a small garden"),
    ("budget", "Giving every dollar a job",
               "Setting money aside each month for irregular expenses"),
    ("advent", "Waiting in Advent: what the season is for",
               "The four candles and what each one stands for"),
    ("coffee", "How you make coffee in the morning",
               "Grind size, water temperature and brew time"),
]

# (id, list A prompt, list B prompt): the two sides are different ideas that share a usual abbreviation
FALSE_FRIENDS = [
    ("ms", "Multiple sclerosis: a relapse and how it's treated",
           "A narrowed mitral valve: the murmur and what it leads to"),
    ("pt", "Physical therapy after a hip replacement",
           "A prolonged clotting time on warfarin: what the lab shows"),
    ("pcp", "Finding a new primary care doctor after moving",
            "The opportunistic lung infection in advanced HIV and its prophylaxis"),
    ("ra", "Rheumatoid arthritis: the joints it affects and the first drug",
           "An enlarged right atrium on the echo: what causes it"),
    ("pe_exam", "The physical exam of the abdomen: what you document",
                "A pulmonary embolus on CT: when to give a thrombolytic"),
    ("dm", "Sending a direct message to a friend about weekend plans",
           "Type 2 diabetes: the first two medicines"),
]


def lists(seed=14):
    """The two numbered lists: [(number, key, side, prompt)], list A numbered from 1, list B continuing."""
    a = [(f"t:{c}", "A", pa) for c, pa, _ in TOPICS] + [(f"f:{i}", "A", pa) for i, pa, _ in FALSE_FRIENDS]
    b = [(f"t:{c}", "B", pb) for c, _, pb in TOPICS] + [(f"f:{i}", "B", pb) for i, _, pb in FALSE_FRIENDS]
    rng = random.Random(seed)
    rng.shuffle(a); rng.shuffle(b)
    # never ask the same topic last in A and first in B, so the second jotting is not written from the first
    if a[-1][0] == b[0][0]:
        b.append(b.pop(0))
    out = []
    for k, (key, side, p) in enumerate(a + b, 1):
        out.append((k, key, side, p))
    return out


def gold(items):
    """items: [(number, key, side)] -> same-topic pairs and false-friend pairs, as number pairs."""
    by = {}
    for n, key, side in items:
        by.setdefault(key, []).append(n)
    same = [tuple(v) for k, v in by.items() if k.startswith("t:") and len(v) == 2]
    ff = [tuple(v) for k, v in by.items() if k.startswith("f:") and len(v) == 2]
    return same, ff
