"""Ocotillo linking evaluation set: synthetic handwritten-style notes with gold link structure.

Everything here is invented. No real patients: every "case" is a teaching vignette.

Gold structure
  * cluster: notes in the same cluster are related (grade 2, "topic"). Clusters whose name starts with
    "ff_" or "solo_" are singletons and link to nothing by cluster.
  * LINKS: extra typed links (a, b, type, grade). Types:
        cont   continuation of a thread (same notebook, picks up where the last page stopped)
        qa     a question (often on a mixed to-do / bullet-journal page) and the later page that answers it
        entity same drug / person / book / place across different topics (grade 1 unless stated)
        cross  a genuine conceptual link across topics (grade 1)
    A LINKS entry between two notes of the same cluster just relabels that pair's type.
  * FALSE_FRIENDS: pairs that share a surface token (MI = Michigan, CHF = Swiss francs, lactate threshold ...)
    and are NOT related. Used for the false-link rate.
"""

NOTES = []


def N(id, nb, date, cl, text):
    NOTES.append(dict(id=id, notebook=nb, date=date, cluster=cl, text=text.strip("\n")))


# ============================================================ MEDICAL
# ---- ASCVD / lipids
N("asc1", "Cardio study", "2026-02-03", "ascvd", """
ASCVD risk est.
PCE - 10 yr risk, age 40-79
<5% low | 5-7.5 borderline | 7.5-20 intermed | >=20% high
-> intermed: discuss statin, look at risk enhancers
enhancers: FHx early CAD, LDL >=160, CKD, met syndrome, Lp(a) >=50, hsCRP >=2
""")
N("asc2", "Cardio study", "2026-02-05", "ascvd", """
Statin intensity
high: atorva 40-80, rosuva 20-40 -> LDL down >=50%
mod: atorva 10-20, rosuva 5-10, simva 20-40, prava 40-80
low: simva 10, prava 10-20
clinical athero dz, age <=75 -> high intensity
""")
N("asc3", "Wards", "2026-03-11", "ascvd", """
post MI lipid targets - teaching
LDL-C goal <70, ESC says <55 if very high risk
on max tolerated atorva & still above -> add ezetimibe 10
still above -> PCSK9 inhibitor (evolocumab q2wk SC)
recheck lipid panel 4-12 wk after change
""")
N("asc4", "Cardio study", "2026-04-02", "ascvd", """
Coronary calcium score (Agatston)
0 -> can usually hold off on cholesterol meds unless smoker / diabetic / strong family hx
1-99 -> favors starting if age >=55
>=100 or >=75th percentile -> start
best use: the uncertain middle group of 10-yr heart attack / stroke risk
""")
N("asc5", "Cardio study", "2026-05-20", "ascvd", """
lipoprotein(a)
mostly genetic, measure once in adulthood
high level = extra risk of atherosclerotic disease even when LDL is fine
no targeted drug yet - pelacarsen, olpasiran in trials
manage by being more aggressive with the other risk factors
""")
N("asc6", "BuJo", "2026-06-01", "ascvd", """
6/1 Mon
☐ pick up dry cleaning
☐ email Sam re: weekend
☐ ? statins for primary prevention in >75 - any real evidence? read
☐ renew library books
""")
N("asc7", "Cardio study", "2026-06-09", "ascvd", """
Older adults & cholesterol lowering (primary prev)
>75 y: RCT data thin, mostly subgroup analyses
STAREE + PREVENTABLE trials ongoing
guideline: reasonable to start after shared decision making; CAC can help
if already on one & tolerating -> continue
""")
N("asc8", "Wards", "2026-10-07", "ascvd", """
familial hypercholesterolemia
LDL >=190 -> think FH, tendon xanthomas, corneal arcus <45
start high-intensity therapy regardless of calculated risk
cascade screening of first degree relatives
""")
# ---- statin side effects
N("sam1", "Wards", "2026-04-15", "sams", """
muscle aches on statin
true myopathy rare; nocebo effect big (SAMSON trial)
check CK if weakness; CK >10x ULN -> stop
try: switch to rosuva or prava, lower dose, alt-day dosing
check TSH + vit D
""")
N("sam2", "Cardio study", "2026-07-08", "sams", """
SAMS approach
rechallenge after 2-4 wk washout
if intolerant of >=2 -> nonstatin: ezetimibe, bempedoic acid (CLEAR Outcomes, fewer MACE)
rhabdo: CK sky high, dark urine, AKI -> aggressive fluids
""")
# ---- heart failure
N("hf1", "Cardio study", "2026-02-17", "hf", """
HFrEF - GDMT (EF <=40%)
4 pillars:
1. ARNI (sacubitril/valsartan) > ACEi/ARB
2. beta blocker - carvedilol, metoprolol succinate, bisoprolol
3. MRA - spironolactone / eplerenone
4. SGLT2i - dapagliflozin, empagliflozin
start all early, low dose, titrate
""")
N("hf2", "Cardio study", "2026-02-19", "hf", """
GDMT cont'd
sequencing debate: start SGLT2i + BB first? rapid up-titration (STRONG-HF)
watch K and creatinine with MRA + ARNI
hold BB if decompensated & cold
loop diuretic for congestion only - no mortality benefit
""")
N("hf3", "Wards", "2026-03-24", "hf", """
reduced ejection fraction CHF admission
wet & warm -> IV furosemide 2.5x home dose
daily wts, strict I/O, BMP daily
don't stop beta-blocker unless in shock
d/c: make sure on all four drug classes before leaving
""")
N("hf4", "Cardio study", "2026-05-02", "hf", """
? eGFR cutoff for starting SGLT2i in HF
? does it matter if not diabetic
""")
N("hf5", "Cardio study", "2026-05-12", "hf", """
Gliflozins in heart failure
dapa ok to eGFR 25, empa to 20 (DAPA-HF, EMPEROR-Reduced)
benefit same with or without diabetes
expect small creat bump early - don't stop
sick day rule: hold if NPO / acutely ill (ketoacidosis risk)
""")
N("hf6", "Wards", "2026-08-14", "hf", """
systolic heart failure clinic pearls
Entresto: 36h washout from ACE inhibitor (angioedema)
ICD if EF <=35% after 3 mo optimal meds
CRT if LBBB + QRS >=150
iron IV if ferritin <100 (or <300 w/ TSAT <20%)
""")
N("hf7", "Cardio study", "2026-11-18", "hf", """
HFpEF - EF >=50%
SGLT2i reduce hospitalization (EMPEROR-Preserved, DELIVER)
diuretics for congestion
treat HTN, AF, obesity (semaglutide STEP-HFpEF)
""")
# ---- DKA
N("dka1", "Endo", "2026-01-20", "dka", """
DKA criteria
glucose >250, pH <7.3, HCO3 <18, ketones +
anion gap = Na - (Cl + HCO3), >12
precipitants: infection, missed insulin, MI, new T1DM, SGLT2i
""")
N("dka2", "Endo", "2026-01-22", "dka", """
DKA mgmt
1. fluids: NS or LR 1-1.5 L first hr
2. K first! if K <3.3 hold insulin & replete
3. insulin drip 0.1 u/kg/h (no bolus needed)
4. add D5 when BG <250
5. transition: SC basal 2 hr before stopping drip, once gap closed
""")
N("dka3", "Wards", "2026-03-02", "dka", """
case: 19F, T1DM, vomiting x2d, missed insulin
BG 512, pH 7.08, bicarb 6, AG 28, K 5.6
-> ICU, fluids, insulin infusion
lesson: K looks high but total body K is depleted
""")
N("dka4", "Wards", "2026-03-03", "dka", """
same pt day 2 (cont.)
gap closed overnight, eating breakfast
started glargine + lispro, stopped infusion 2h later
K dropped to 3.4 on insulin -> repleted
diabetes educator + sick day rules before d/c
""")
N("dka5", "Endo", "2026-05-15", "dka", """
euglycemic ketoacidosis
on SGLT2 inhibitor (empa, dapa, cana) -> glucose can be <250 with severe acidosis
easy to miss!
check ketones in any sick pt on a gliflozin
Rx same: fluids + insulin + dextrose from the start
""")
N("dka6", "Wards", "2026-02-27", "dka", """
questions for Dr Okafor
- bicarb in ketoacidosis - when?
- phosphate replacement - ever needed?
- cerebral edema risk in adults?
""")
N("dka7", "Endo", "2026-03-20", "dka", """
Bicarbonate - only if pH <6.9 (ADA)
no outcome benefit above that, may worsen hypokalemia; cerebral edema in kids
phos: replace only if <1.0 or cardiac / resp compromise
cerebral edema mostly peds / young adults - avoid too-fast osm drop
""")
# ---- sepsis
N("sep1", "ID", "2026-01-28", "sepsis", """
Sepsis-3
sepsis = infection + organ dysfunction (SOFA >=2)
qSOFA: RR >=22, altered mentation, SBP <=100
septic shock: pressors for MAP >=65 AND lactate >2 despite fluids
""")
N("sep2", "ID", "2026-01-30", "sepsis", """
Hour-1 bundle
lactate, recheck if >2
blood cultures before abx
broad abx within 1 h
30 mL/kg crystalloid for hypotension or lactate >=4
norepinephrine if MAP <65 after fluids
""")
N("sep3", "Wards", "2026-04-09", "sepsis", """
teaching - Dr Okafor
"source control is the treatment, abx buy time"
look for: line, urine, chest, abdomen, skin
de-escalate abx at 48-72h with culture data
balanced crystalloids (LR) > NS - SMART trial
""")
N("sep4", "ID", "2026-06-18", "sepsis", """
vasopressors in septic shock
1st norepi, add vasopressin at ~0.25-0.5 mcg/kg/min
steroids (hydrocortisone 50 q6) if refractory
peripheral norepi ok short-term
target MAP 65 (65 trial: lower ok in elderly)
""")
N("sep5", "Wards", "2026-09-02", "sepsis", """
old man w/ fever, low BP, confused, high lactic acid
-> treat as bacteremia with organ failure until proven otherwise
cultures x2, pip-tazo + vanc, 2 L LR
ICU consult if no response
""")
N("sep6", "ID", "2026-10-14", "sepsis", """
procalcitonin
helps stop abx early in LRTI / sepsis
NOT a reason to withhold abx in shock
trend > single value
""")
# ---- atrial fibrillation
N("af1", "Cardio study", "2026-02-24", "af", """
AF - stroke prevention
CHA2DS2-VASc: CHF, HTN, Age >=75 (2), DM, Stroke/TIA (2), Vasc dz, Age 65-74, Sex (F)
men >=2 / women >=3 -> anticoagulate
DOAC > warfarin unless mech valve / mod-severe MS
""")
N("af2", "Cardio study", "2026-02-26", "af", """
bleeding risk - HAS-BLED
HTN, abnl renal/liver, stroke, bleeding hx, labile INR, elderly >65, drugs/alcohol
high score does not mean don't anticoagulate -> fix modifiable factors
""")
N("af3", "BuJo", "2026-03-15", "af", """
3/15 Sun
☐ call plumber re: kitchen sink
☐ look up apixaban dose reduction rules (CKD?)
☐ groceries: eggs, spinach, oat milk
☐ run 8 mi Sat
""")
N("af4", "Cardio study", "2026-03-19", "af", """
Eliquis dosing
5 mg BID standard
2.5 mg BID if >=2 of: age >=80, wt <=60 kg, Cr >=1.5
rivaroxaban 15 daily if CrCl 15-50, with evening meal
dabigatran - mostly renally cleared, avoid if CrCl <30
""")
N("af5", "Wards", "2026-05-27", "af", """
irregularly irregular, HR 140s - new onset a-fib
rate control: metoprolol or dilt (not dilt if EF low)
rhythm: if <48h or TEE neg / >=3 wk anticoag -> cardioversion
EAST-AFNET 4: early rhythm control lowers CV events
""")
N("af6", "Cardio study", "2026-08-20", "af", """
LAA occlusion (Watchman)
for pts who can't take long-term blood thinners (major bleed)
non-inferior to warfarin in PROTECT-AF
still need short course of antiplatelet after
""")
N("af7", "Wards", "2026-11-05", "af", """
Afib with RVR on dilt drip, converted on its own overnight
CHADS-VASc 4 -> started apixaban 5 bid
echo: LA dilated, EF 55%
""")
# ---- PE / VTE
N("pe1", "Pulm", "2026-03-05", "vte", """
PE workup
Wells score -> low: PERC, if PERC neg stop
not low: D-dimer (age-adjusted >50: age x10)
high / positive -> CTPA
massive: hypotension -> tPA
""")
N("pe2", "Wards", "2026-06-22", "vte", """
saddle embolus case - teaching
RV strain on echo, trop up -> submassive
heparin gtt, PERT consult, considered catheter-directed lysis
transitioned to apixaban 10 bid x7d then 5 bid
""")
N("pe3", "Pulm", "2026-07-14", "vte", """
blood clot in the lung - how long to treat?
provoked (surgery, immobilization) -> 3 mo
unprovoked -> consider indefinite
cancer-assoc -> DOAC or LMWH
pregnancy -> LMWH, no warfarin
""")
N("pe4", "Pulm", "2026-09-10", "vte", """
DVT - leg swelling, Wells for DVT
compression US
distal (calf) DVT: serial US vs treat
same anticoag rules as pulmonary embolism
""")
# ---- hyperkalemia
N("hk1", "Renal/Lytes", "2026-02-10", "hyperk", """
hyperK - K >5.5
ECG: peaked T -> wide QRS -> sine wave
1. calcium gluconate 10% 10 mL (stabilize membrane)
2. shift: insulin 10u + D50, albuterol neb
3. remove: furosemide, binders (Lokelma), dialysis
""")
N("hk2", "Wards", "2026-07-30", "hyperk", """
high potassium on ACEi + spironolactone in CKD pt
K 6.4, ECG tall tented T waves
gave Ca gluconate, insulin / dextrose; watch for hypoglycemia after
stopped spiro; patiromer as outpt
""")
N("hk3", "Renal/Lytes", "2026-10-05", "hyperk", """
pseudohyperkalemia
hemolyzed sample, fist clenching, very high plt / WBC
repeat before treating if ECG normal & result unexpected
""")
# ---- AKI
N("aki1", "Renal/Lytes", "2026-02-12", "aki", """
AKI - KDIGO
Cr up >=0.3 in 48h or >=1.5x baseline in 7d, or UOP <0.5 mL/kg/h x6h
prerenal / intrinsic (ATN, AIN, GN) / postrenal
first: bladder scan, stop nephrotoxins, volume status
""")
N("aki2", "Renal/Lytes", "2026-02-14", "aki", """
FeNa = (UNa x PCr) / (PNa x UCr) x 100
<1% prerenal, >2% ATN
on diuretics -> use FeUrea (<35% prerenal)
muddy brown casts = ATN
""")
N("aki3", "Wards", "2026-04-22", "aki", """
Dr Okafor pearls - kidney injury on the wards
creatinine lags behind the injury by ~24-48h
hold metformin, NSAIDs, ACE/ARB while kidneys are failing
contrast nephropathy probably overstated
renal US if no obvious cause
""")
N("aki4", "Renal/Lytes", "2026-08-01", "aki", """
dialysis indications - AEIOU
Acidosis, Electrolytes (K), Ingestion (toxic alcohols, lithium), Overload, Uremia (pericarditis, encephalopathy)
""")
# ---- hyponatremia
N("hn1", "Renal/Lytes", "2026-03-08", "hypona", """
hypoNa approach
1. serum osm (true hypotonic?)
2. urine osm <100 -> polydipsia, tea & toast
3. urine Na: <30 hypovolemic; >30 SIADH, diuretics, adrenal, thyroid
""")
N("hn2", "BuJo", "2026-03-31", "hypona", """
3/31 Tues
◦ long shift, 2 admits
◦ Q: how fast can you safely raise sodium? ODS threshold?
◦ dinner w/ J - thai
◦ 20 min reading
""")
N("hn3", "Renal/Lytes", "2026-04-06", "hypona", """
sodium correction limits
<=8 mEq/L per 24h if high ODS risk (alcohol, malnutrition, hypoK, Na <105)
<=10-12 otherwise
overcorrecting -> D5W + DDAVP clamp
osmotic demyelination: dysarthria, quadriparesis days later
""")
N("hn4", "Wards", "2026-09-15", "hypona", """
SIADH case - small cell lung ca
euvolemic, Uosm 480, UNa 60
fluid restrict 1 L, salt tabs; tolvaptan if refractory
avoid NS alone (can worsen if Uosm high)
""")
# ---- COPD
N("copd1", "Pulm", "2026-01-14", "copd", """
AECOPD
more dyspnea, sputum volume, purulence (Anthonisen)
Rx: nebs (albuterol / ipratropium), prednisone 40 x5d (REDUCE), abx if purulent
O2 target 88-92%
BiPAP if pH <7.35 & pCO2 up
""")
N("copd2", "Pulm", "2026-05-06", "copd", """
emphysema / chronic bronchitis - maintenance
GOLD groups A/B/E
LAMA or LAMA+LABA; add ICS if eos >=300 or frequent exacerbations
pulm rehab, vaccines, quit smoking!
""")
N("copd3", "Wards", "2026-10-12", "copd", """
lung attack teaching - hypercapnia
don't over-oxygenate CO2 retainers (Haldane, V/Q)
ABG: pH 7.28 pCO2 68 -> acute on chronic
NIV started, better in 2h
""")
# ---- pneumonia
N("cap1", "ID", "2026-02-02", "cap", """
CAP - severity
CURB-65: Confusion, Urea >7 (BUN >19), RR >=30, BP <90/<=60, age >=65
0-1 outpt, 2 ward, >=3 ICU
outpt: amox or doxy; comorbid: amox-clav + macrolide
""")
N("cap2", "ID", "2026-04-28", "cap", """
pneumonia inpatient abx
ceftriaxone + azithro (or resp FQ alone)
MRSA / Pseudomonas cover only if prior isolation or recent hosp + IV abx
duration 5 days if clinically stable
steroids for severe CAP (CAPE COD)
""")
N("cap3", "Wards", "2026-11-03", "cap", """
lobar consolidation RLL on CXR, fever, rusty sputum
pneumococcal urine Ag +
narrowed to PCN G - teaching: de-escalate when you can
""")
# ---- upper GI bleed
N("gib1", "GI", "2026-03-12", "ugib", """
upper GI bleed
Glasgow-Blatchford -> <=1 can go home
2 large-bore IVs, type & cross
transfuse Hb <7 (<8 if CAD)
IV PPI 80 bolus, then bid
scope within 24h
""")
N("gib2", "GI", "2026-03-14", "ugib", """
variceal bleed (cirrhosis)
octreotide + ceftriaxone (SBP ppx)
EGD w/ banding within 12h
TIPS if refractory
avoid over-transfusing -> raises portal pressure
""")
N("gib3", "Wards", "2026-07-02", "ugib", """
melena + coffee-ground emesis, on aspirin & apixaban
held both, pantoprazole drip, Hgb 6.8 -> 1u PRBC
EGD: duodenal ulcer, clipped
restart anticoag ~day 7 after discussion
""")
# ---- anticoagulant reversal
N("rev1", "Wards", "2026-07-03", "reversal", """
anticoag reversal cheat sheet
apixaban / rivaroxaban -> andexanet alfa (or 4F-PCC)
dabigatran -> idarucizumab (Praxbind)
warfarin -> vit K 10 IV + 4F-PCC
heparin -> protamine
""")
N("rev2", "GI", "2026-07-20", "reversal", """
life-threatening bleed on a blood thinner
Kcentra dosing by INR & weight
give vitamin K too or INR rebounds
check last dose time of the DOAC
""")
# ---- stroke
N("str1", "Neuro", "2026-04-11", "stroke", """
acute ischemic stroke
LKW! NIHSS
tPA / tenecteplase within 4.5h if no contraindications
LVO -> thrombectomy up to 24h (DAWN / DEFUSE-3)
BP <185/110 before lysis
""")
N("str2", "Neuro", "2026-04-13", "stroke", """
TIA
ABCD2 score
DAPT (aspirin + clopidogrel) x21d for minor stroke / high-risk TIA (POINT, CHANCE)
workup: MRI, CTA head/neck, echo, telemetry for AF
""")
N("str3", "Wards", "2026-10-20", "stroke", """
brain attack code - 68M, L arm weakness, aphasia
CT neg for bleed, CTA: M1 occlusion
TNK given, then to IR for clot retrieval
door-to-needle 38 min
""")
# ---- delirium
N("del1", "Wards", "2026-02-25", "delirium", """
delirium - CAM: acute onset / fluctuating + inattention + (disorganized thinking or altered LOC)
causes: infection, meds (anticholinergics, benzos), retention, constipation, pain
non-pharm first: glasses, hearing aids, sleep, mobilize
""")
N("del2", "Neuro", "2026-06-05", "delirium", """
acute confusion in elderly inpatients
hypoactive form often missed
avoid restraints; low-dose haloperidol only if danger
check: urine retention, stool, Na, Ca, glucose
""")
# ---- type 2 diabetes
N("t2d1", "Endo", "2026-02-08", "t2dm", """
T2DM - A1c goal ~7 (individualize)
metformin first-line unless contraindicated
ASCVD / HF / CKD -> SGLT2i or GLP-1 RA with proven benefit regardless of A1c
""")
N("t2d2", "Endo", "2026-06-25", "t2dm", """
GLP-1 RA - semaglutide, dulaglutide, tirzepatide (GIP/GLP-1)
weight loss, fewer MACE (SUSTAIN-6, LEADER)
GI side effects; hold before surgery (aspiration)
avoid if MTC / MEN2 hx
""")
N("t2d3", "Endo", "2026-09-22", "t2dm", """
Jardiance / Farxiga in diabetes with kidney disease
slows CKD progression (CREDENCE, DAPA-CKD)
genital mycotic infections, volume depletion
weak glucose lowering if eGFR <45 but still renal / cardiac benefit
""")
# ---- anaphylaxis
N("ana1", "Wards", "2026-05-09", "anaphylaxis", """
anaphylaxis
IM epinephrine 0.5 mg (1:1000) anterolateral thigh, repeat q5-15 min
then fluids, H1/H2, steroids (don't delay epi)
biphasic rxn -> observe 4-6h
""")
N("ana2", "Wards", "2026-08-27", "anaphylaxis", """
allergic reaction to pip-tazo -> hives, wheeze, BP 80s
epi IM x2, improved
documented allergy; tryptase drawn within 2h
""")
# ---- thyroid
N("thy1", "Endo", "2026-03-26", "thyroid", """
hypothyroid
levothyroxine ~1.6 mcg/kg, start low (25-50) if elderly / CAD
recheck TSH 6 wk after dose change
take on empty stomach, away from Ca / iron
""")
N("thy2", "Endo", "2026-08-18", "thyroid", """
subclinical hypothyroidism
TSH 4.5-10 with normal T4
treat if TSH >10, symptomatic, pregnant / trying
repeat in 2-3 mo first - often transient
""")
# ---- syncope
N("syn1", "Cardio study", "2026-09-29", "syncope", """
syncope workup
orthostatics, ECG for everyone
red flags: exertional, no prodrome, structural heart dz, FHx sudden death
San Francisco rule / Canadian syncope score
""")
N("syn2", "Wards", "2026-11-10", "syncope", """
passed out at church, brief, warm & nauseated before -> vasovagal
ECG normal, orthostatics neg
reassure, hydration, counter-pressure maneuvers
""")

# ============================================================ NON-MEDICAL
# ---- Being Mortal
N("bm1", "Reading", "2026-01-10", "beingmortal", """
Being Mortal - Atul Gawande
ch 1-3
medicine treats aging as a series of fixable problems
nursing homes designed for safety, not for a life worth living
Keren Brown Wilson -> the assisted living idea
""")
N("bm2", "Reading", "2026-01-17", "beingmortal", """
Being Mortal cont. ch 4-6
Bill Thomas - Eden Alternative: plants, birds, dogs in the nursing home -> fewer meds, fewer deaths
"letting go" - hospice extends life in some studies
the hard conversations
""")
N("bm3", "Journal", "2026-01-18", "beingmortal", """
1/18
couldn't stop thinking about Gawande today.
what were the questions he says to ask when someone is dying? need to find them again
also: call grandma Sunday
""")
N("bm4", "Reading", "2026-01-24", "beingmortal", """
Gawande's questions (ch 6-7)
1. what is your understanding of where things are?
2. fears / worries?
3. goals if time is short?
4. what trade-offs are you willing / not willing to make?
-> use these in goals-of-care convos on the wards
""")
N("bm5", "Wards", "2026-06-12", "beingmortal", """
goals of care convo - family meeting
used the Being Mortal questions: understanding, fears, goals, trade-offs
pt chose comfort focus -> hospice referral
felt like the right thing
""")
# ---- Thinking, Fast and Slow
N("tfs1", "Reading", "2026-07-03", "kahneman", """
Thinking, Fast and Slow - Kahneman
System 1: fast, automatic, intuitive
System 2: slow, effortful, lazy
WYSIATI - what you see is all there is
""")
N("tfs2", "Reading", "2026-07-10", "kahneman", """
Kahneman pt 2 - heuristics
anchoring: the first number sticks
availability: recent / vivid = seems common
base rate neglect (Tom W.)
planning fallacy
""")
N("tfs3", "Wards", "2026-08-05", "dxerror", """
diagnostic error M&M
anchored on "COPD flare", missed PE
premature closure; availability (had 3 COPD pts that week)
-> always ask "what else could this be?"
""")
# ---- running
N("run1", "Running", "2026-03-07", "running", """
marathon block wk 1
long run 12 mi easy, HR ~145
tempo Tues 4 mi @ 7:30
legs heavy after nights
""")
N("run2", "Running", "2026-03-14", "running", """
wk 2
long run 14 mi, HR drifted up to 160 last 3 mi - heat? dehydrated?
intervals 6x800
right shin sore -> ice, cut mileage
""")
N("run3", "Running", "2026-03-21", "running", """
cardiac drift - HR creeps up at the same pace from dehydration, heat, rising core temp
fix: hydrate, slower start, electrolytes
lactate threshold test next wk (30 min TT, avg HR last 20)
""")
N("run4", "Running", "2026-04-04", "running", """
LT test: avg HR 172 -> zones set
Z2 easy <150
shin better; new shoes (Pegasus)
race: Tucson half in May?
""")
# ---- kitchen renovation
N("kit1", "Home", "2026-02-01", "kitchen", """
kitchen reno
quotes: Ortiz Bros $18k, HomeCraft $22k
want: quartz counters, keep cabinets, paint white
budget cap $20k
""")
N("kit2", "Home", "2026-03-01", "kitchen", """
kitchen cont.
went w/ Ortiz. start 4/6
tile: zellige backsplash vs subway - samples ordered
plumber needed to move sink 2 ft
""")
N("kit3", "Home", "2026-04-20", "kitchen", """
reno punch list
☐ backsplash grout touchup
☐ under-cabinet lights
☐ final payment to Ortiz after inspection
""")
# ---- Michigan trip
N("mi1", "Travel", "2026-05-03", "michigan", """
MI trip - July
fly into GRR, drive up to Traverse City
Sleeping Bear Dunes, Mackinac Island (no cars!)
cherries in season
""")
N("mi2", "Travel", "2026-06-15", "michigan", """
Michigan packing + plan
◦ ferry tix Mackinac 7/12
◦ cabin in Glen Arbor 3 nights
◦ dune climb early AM before the heat
""")
# ---- garden
N("gar1", "Garden", "2026-03-28", "garden", """
desert garden
ocotillo: leafs out after rain, don't overwater
prickly pear pads from neighbor - let callus 1 wk before planting
palo verde needs pruning
""")
N("gar2", "Garden", "2026-05-30", "garden", """
drip irrigation - new timer
emitters 2 gph on agaves, 1 gph cacti
run 2x/wk summer, 1x winter
check for leaks at the manifold
""")
# ---- money
N("fin1", "Money", "2026-01-05", "solo_fin1", """
2026 budget
Roth IRA max $7.5k
emergency fund 6 mo
index funds - VTI / VXUS, low expense ratio
S&P PE ratio high -> keep buying anyway, DCA
""")
N("fin2", "Money", "2026-09-08", "solo_fin2", """
Zurich conf trip expenses
hotel 3 nights 690 CHF
train from airport 7 CHF
reimbursement form due 10/1 - attach receipts
""")
# ---- journal: nights / burnout / sleep
N("j1", "Journal", "2026-02-28", "wellbeing", """
rough week of nights. feel flat, short with J.
sleep 4-5h. need to protect days off.
gratitude: sunrise drive home, good coffee
""")
N("j2", "Journal", "2026-04-26", "wellbeing", """
burnout creeping back? dreading shifts
talked to Maria - she said take the leave days
plan: no screens after 10, walk daily, therapy intake
""")
N("j3", "Journal", "2026-10-30", "wellbeing", """
better month. slept 7h most nights
therapy is helping - "you're not your productivity"
want to write more, run more
""")
# ---- Spanish
N("sp1", "Spanish", "2026-01-12", "spanish", """
Spanish - preterite vs imperfect
preterite: completed actions (ayer comí)
imperfect: background, habits (cuando era niño...)
DELE B1 goal by fall
""")
N("sp2", "Spanish", "2026-04-18", "spanish", """
vocab - medical Spanish
dolor de pecho = chest pain
falta de aire = short of breath
¿desde cuándo? = since when?
mareo = dizziness
""")
N("sp3", "Spanish", "2026-08-09", "spanish", """
subjunctive triggers - WEIRDO
wishes, emotions, impersonal expr., recommendations, doubt, ojalá
espero que vengas
""")
# ---- work admin
N("w1", "Work admin", "2026-02-09", "rota", """
residency committee mtg
plan: new night float schedule starting July
action items: survey residents, draft rota by 3/1
follow up w/ Dr Patel re: funding
""")
N("w2", "Work admin", "2026-03-02", "rota", """
rota draft v2
nights: 6 on / 8 off
swap requests via shared sheet
follow up: chief res sign-off
""")
N("w3", "Work admin", "2026-05-18", "qi", """
QI project - sepsis bundle compliance
baseline: 54% of pts got abx within 1h
intervention: ED order set + pharmacy alert
PDSA cycle 1 in June
""")
N("w4", "Work admin", "2026-06-29", "culture", """
team culture retreat notes
psych safety, speak-up culture
"no blame" M&M format
follow up: anonymous feedback form
""")

# ============================================================ FALSE FRIENDS (singletons)
N("ff_af", "Travel", "2026-09-01", "ff_af", """
flight AF 1247 CDG -> PHX dep 13:40
seat 32A, check bag
Paris layover 3h - croissant
""")
N("ff_ace", "BuJo", "2026-04-08", "ff_ace", """
4/8 Wed
◦ ACE Hardware: hose fitting, deck screws
◦ aced the practice quiz!
◦ dinner: tacos
""")
N("ff_stroke", "Running", "2026-06-20", "ff_stroke", """
swim lesson notes
freestyle stroke: high elbow catch, rotate hips
breathe every 3 strokes
10x50 drills, kick board
""")
N("ff_shock", "Journal", "2026-07-22", "ff_shock", """
shocked by the news about Aunt Rosa's diagnosis.
called mom. feel helpless being so far away.
want to visit in August.
""")
N("ff_keto", "Journal", "2026-01-26", "ff_keto", """
trying keto again - ketones on the strips 1.5 this AM
sugar cravings gone by day 4
low energy on runs though
""")
N("ff_gap", "BuJo", "2026-05-23", "ff_gap", """
5/23 Sat
☐ return jeans to Gap
☐ gap year convo w/ niece
☐ vet appt for Miso
""")
N("ff_hr", "BuJo", "2026-08-11", "ff_hr", """
8/11 Tue
☐ email HR re: parental leave form
☐ update CV
☐ book dentist
""")
N("ff_ct", "Travel", "2026-09-25", "ff_ct", """
CT weekend
Mystic, New Haven pizza (Pepe's)
visit Ana in Hartford
""")
N("ff_bleed", "Reading", "2026-10-02", "ff_bleed", """
podcast notes - "bleeding edge" AI tools for clinicians
ambient scribes, risk of automation bias
try one for notes?
""")
N("ff_failure", "Journal", "2026-11-12", "ff_failure", """
fear of failure before boards. heart racing at night.
reminded myself: prepared > perfect. 3 weeks left.
""")
N("ff_pressure", "Journal", "2026-06-08", "ff_pressure", """
lots of pressure at work this month - two people out, extra shifts.
pharmacy BP machine said 138/88 (!) - need to sleep more
""")
N("ff_delir", "Journal", "2026-05-01", "ff_delir", """
delirious after 30h awake on call - ate a whole pizza
slept 11 hours
""")

# ============================================================ SOLO distractors
N("s1", "BuJo", "2026-11-02", "solo_s1", """
11/02 Mon
◦ laundry
◦ call bank re: card
◦ 30 min yoga
◦ start "Project Hail Mary"
""")
N("s2", "BuJo", "2026-02-15", "solo_s2", """
groceries - avocados, tortillas, black beans, cilantro, limes, coffee beans, cat litter
""")
N("s3", "BuJo", "2026-11-20", "solo_s3", """
gift ideas
Mom: garden gloves
Dad: Kindle
J: pottery class
""")
N("s4", "BuJo", "2026-07-11", "solo_s4", """
to watch: Past Lives, Perfect Days, The Holdovers
""")
N("s5", "BuJo", "2026-06-14", "solo_s5", """
6/14 Sun
◦ farmers market
◦ meal prep
◦ fix bike tire
◦ call Aunt Rosa
""")
N("s6", "Home", "2026-01-31", "solo_s6", """
green chile stew
roast 8 chiles, pork shoulder, potatoes, cumin
simmer 2h
""")
N("s7", "BuJo", "2026-08-30", "solo_s7", """
Ana & Luis wedding 10/17
RSVP, book hotel in Hartford, gift registry
""")
N("s8", "Home", "2026-05-12", "solo_s8", """
car - oil change due at 45k mi, rotate tires
inspection sticker exp 7/26
""")
N("s9", "Reading", "2026-03-18", "solo_s9", """
podcast - Huberman on sleep
morning light, caffeine cutoff 2pm, cool dark room
""")
N("s10", "Reading", "2026-09-12", "solo_s10", """
books to read
Being Mortal (done)
The Emperor of All Maladies
When Breath Becomes Air
Range
""")
N("s11", "Home", "2026-06-02", "solo_s11", """
Miso vet - vaccines due, weight 11 lb
dental cleaning quote $450
""")
N("s12", "Cardio study", "2026-10-25", "solo_s12", """
boards study plan
UWorld 40 q/day
cardio + renal weak -> review lytes notes
NBME practice 12/1
""")


# ============================================================ additions
N("dka8", "Endo", "2026-04-17", "dka", """
HHS vs DKA
HHS: glucose >600, serum osm >320, little or no ketosis, older T2DM
more fluid deficit (~9 L), less insulin needed
higher mortality than DKA
""")
N("sep7", "BuJo", "2026-06-16", "sepsis", """
6/16 Tue
☐ ? when to add vasopressin, what dose
☐ dentist 3pm
☐ mail package to Ana
""")
N("hk4", "BuJo", "2026-02-11", "hyperk", """
2/11 Wed
☐ ? how do insulin + albuterol lower potassium (mechanism)
☐ bday card for Dad
☐ oil change
""")
N("hk5", "Renal/Lytes", "2026-02-13", "hyperk", """
K shift mechanism
insulin & beta-2 agonists stimulate Na/K-ATPase -> K moves into cells
onset 15-30 min, lasts 4-6h
temporary - does not remove K from the body
""")
N("wbba", "Reading", "2026-09-20", "breath", """
When Breath Becomes Air - Kalanithi
neurosurgeon with stage IV lung cancer at 36
"what makes life meaningful enough to go on living?"
echoes Being Mortal on what matters at the end
""")
N("sp4", "Spanish", "2026-10-03", "spanish", """
Spanish - at the pharmacy
receta = prescription
pastillas dos veces al día
¿tiene alergias?
""")
N("run5", "Running", "2026-05-17", "running", """
Tucson half recap
1:41:20 - PR! negative split
gels at 5 & 9 mi, cool morning
""")
N("gar3", "Garden", "2026-04-12", "garden", """
agave pups
separate in spring, let dry 3 days
gritty cactus mix, no water for a week
""")
N("j4", "Journal", "2026-11-25", "solo_j4", """
first cold morning. walked to the river.
thinking about applying for cardiology fellowship -
love the physiology, worried about the lifestyle
""")

# ============================================================ extra links
LINKS = [
    # continuation
    ("hf1", "hf2", "cont", 2), ("dka3", "dka4", "cont", 2), ("bm1", "bm2", "cont", 2), ("kit1", "kit2", "cont", 2),
    ("run1", "run2", "cont", 2), ("w1", "w2", "cont", 2),
    # question -> answer
    ("asc6", "asc7", "qa", 2), ("hf4", "hf5", "qa", 2), ("dka6", "dka7", "qa", 2), ("af3", "af4", "qa", 2),
    ("hn2", "hn3", "qa", 2), ("bm3", "bm4", "qa", 2), ("run2", "run3", "qa", 2),
    # same entity across topics (drug, person, book, place)
    ("sam1", "asc2", "entity", 1), ("sam2", "asc3", "entity", 1),            # statins, ezetimibe
    ("hf5", "dka5", "entity", 1), ("hf1", "t2d1", "entity", 1), ("hf5", "t2d3", "entity", 1),  # SGLT2i
    ("t2d3", "dka5", "entity", 1), ("hf1", "dka5", "entity", 1),
    ("af4", "pe2", "entity", 1), ("af7", "pe2", "entity", 1), ("gib3", "af4", "entity", 1),  # apixaban
    ("rev1", "af4", "entity", 1), ("rev1", "gib3", "entity", 1), ("rev2", "gib3", "entity", 1),
    ("dka6", "sep3", "entity", 1), ("dka6", "aki3", "entity", 1), ("sep3", "aki3", "entity", 1),  # Dr Okafor
    ("bm5", "bm4", "entity", 2), ("s10", "bm1", "entity", 1),                # Being Mortal
    ("ff_shock", "s5", "entity", 1),                                          # Aunt Rosa
    ("ff_ct", "s7", "entity", 1),                                             # Ana, Hartford
    ("ff_gap", "s11", "entity", 1),                                           # Miso the cat
    ("af3", "kit2", "entity", 1),                                             # plumber, kitchen sink
    # genuine cross-topic links
    ("tfs3", "tfs2", "cross", 1), ("tfs3", "pe1", "cross", 1),                # anchoring bias; missed PE
    ("w3", "sep2", "cross", 1),                                               # sepsis bundle QI project
    ("str2", "af1", "cross", 1), ("hk2", "hf2", "cross", 1), ("aki4", "hk1", "cross", 1),
    ("gib3", "af2", "cross", 1), ("t2d1", "asc1", "cross", 1), ("s9", "j1", "cross", 1),
    ("af6", "af2", "cross", 2), ("rev2", "rev1", "cross", 2),
    ("sep7", "sep4", "qa", 2), ("hk4", "hk5", "qa", 2), ("ff_ct", "sep7", "entity", 1),  # Ana
    ("wbba", "bm2", "cross", 1), ("wbba", "bm1", "cross", 1), ("wbba", "s10", "entity", 1),
    ("run4", "run5", "entity", 2),                                            # Tucson half
    ("hk4", "s8", "entity", 1),                                               # oil change
    # added after error inspection (gold was incomplete; applies to every method equally)
    ("hf7", "t2d2", "entity", 1), ("t2d1", "hf4", "entity", 1), ("t2d1", "hf5", "entity", 1),  # semaglutide, SGLT2i
    ("w3", "sep1", "cross", 1), ("af2", "rev2", "cross", 1), ("hk5", "dka4", "cross", 1),
]

# pairs that share a surface token but are unrelated
FALSE_FRIENDS = [
    ("mi1", "asc3"),        # MI = Michigan vs myocardial infarction
    ("fin2", "hf3"),        # CHF = Swiss francs
    ("fin1", "pe1"),        # PE ratio vs pulmonary embolism
    ("ff_af", "af1"),       # AF = Air France
    ("ff_ace", "hf6"),      # ACE Hardware vs ACE inhibitor
    ("run3", "sep2"),       # lactate threshold vs lactate
    ("gar2", "dka2"),       # drip irrigation vs insulin drip
    ("w4", "sep2"),         # team culture vs blood cultures
    ("w4", "sep3"),
    ("ff_stroke", "str1"),  # swim stroke vs ischemic stroke
    ("ff_shock", "sep1"),   # shocked vs septic shock
    ("ff_shock", "sep4"),
    ("ff_keto", "dka1"),    # keto diet ketones vs DKA ketones
    ("ff_gap", "dka1"),     # Gap store / gap year vs anion gap
    ("ff_hr", "af5"),       # HR department vs heart rate
    ("ff_ct", "str3"),      # Connecticut vs CT scan
    ("ff_bleed", "gib1"),   # bleeding edge vs GI bleed
    ("ff_failure", "hf6"),  # fear of failure vs heart failure
    ("ff_pressure", "sep4"),  # work pressure vs blood pressure / pressors
    ("ff_delir", "del1"),   # delirious (tired) vs delirium
    ("mi1", "dka1"),        # MI = Michigan vs MI as a DKA precipitant
]
