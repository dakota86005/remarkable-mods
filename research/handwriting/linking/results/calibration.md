141 pages, 122 have at least one gold link, 19 have none

| scoring | target precision | threshold | pages with a correct slip | slips shown per 100 pages | wrong slips per 100 pages | false-friend pairs shown |
|---|---|---|---|---|---|---|
| lexicon tf-idf, raw cosine | 0.8 | 0.127 | 79% | 156 | 31.2 | 0/21 |
| lexicon tf-idf, raw cosine | 0.9 | 0.204 | 56% | 83 | 7.8 | 0/21 |
| lexicon tf-idf, raw cosine | 0.95 | 0.226 | 49% | 63 | 2.8 | 0/21 |
| lexicon tf-idf, z-scored per page | 0.8 | 6.471 | 20% | 23 | 4.3 | 0/21 |
| lexicon tf-idf, z-scored per page | 0.9 | 7.752 | 18% | 17 | 1.4 | 0/21 |
| lexicon tf-idf, z-scored per page | 0.95 | 8.404 | 13% | 11 | 0.0 | 0/21 |
| hybrid lex+potion8, raw cosine | 0.8 | 0.236 | 76% | 152 | 30.5 | 0/21 |
| hybrid lex+potion8, raw cosine | 0.9 | 0.320 | 48% | 72 | 7.1 | 0/21 |
| hybrid lex+potion8, raw cosine | 0.95 | 0.358 | 34% | 48 | 2.1 | 0/21 |
| hybrid lex+potion8, z-scored per page | 0.8 | 2.900 | 84% | 157 | 31.2 | 0/21 |
| hybrid lex+potion8, z-scored per page | 0.9 | 3.680 | 49% | 57 | 5.7 | 0/21 |
| hybrid lex+potion8, z-scored per page | 0.95 | 3.868 | 39% | 38 | 1.4 | 0/21 |
| hybrid lex+granite8, raw cosine | 0.8 | 0.182 | 94% | 211 | 41.8 | 0/21 |
| hybrid lex+granite8, raw cosine | 0.9 | 0.232 | 80% | 152 | 14.9 | 0/21 |
| hybrid lex+granite8, raw cosine | 0.95 | 0.297 | 57% | 90 | 4.3 | 0/21 |
| hybrid lex+granite8, z-scored per page | 0.8 | 2.924 | 93% | 196 | 39.0 | 0/21 |
| hybrid lex+granite8, z-scored per page | 0.9 | 3.596 | 83% | 124 | 12.1 | 0/21 |
| hybrid lex+granite8, z-scored per page | 0.95 | 3.786 | 70% | 87 | 4.3 | 0/21 |
| hybrid lex+tl_g_umls_lib, raw cosine | 0.8 | 0.245 | 82% | 179 | 35.5 | 0/21 |
| hybrid lex+tl_g_umls_lib, raw cosine | 0.9 | 0.395 | 43% | 64 | 6.4 | 0/21 |
| hybrid lex+tl_g_umls_lib, raw cosine | 0.95 | 0.512 | 7% | 6 | 0.0 | 0/21 |
| hybrid lex+tl_g_umls_lib, z-scored per page | 0.8 | 2.903 | 85% | 179 | 35.5 | 0/21 |
| hybrid lex+tl_g_umls_lib, z-scored per page | 0.9 | 3.494 | 70% | 101 | 9.9 | 0/21 |
| hybrid lex+tl_g_umls_lib, z-scored per page | 0.95 | 3.890 | 49% | 62 | 2.8 | 0/21 |

Explanations (shared concepts first, then shared rare words):
  asc4   -> asc7   score 0.28  gold=yes  both mention: agatston/coronary calcium ~ cac, cholesterol meds ~ cholesterol lowering
  hf4    -> hf5    score 0.42  gold=yes  both mention: egfr ~ creat/egfr, sglt2i ~ dapa/dapa hf/empa/emperor reduced/gliflozins, hf ~ heart failure
  af3    -> af4    score 0.19  gold=yes  both mention: apixaban ~ dabigatran/eliquis/rivaroxaban, ckd ~ cr/crcl
  dka5   -> dka1   score 0.39  gold=yes  both mention: euglycemic ketoacidosis/ketones ~ dka/gap/hco3, cana/dapa/empa/gliflozin/sglt2 inhibitor ~ sglt2i, glucose ~ glucose/t1dm
  bm3    -> bm4    score 0.33  gold=yes  both mention: dying ~ goals of care
  sep5   -> sep2   score 0.30  gold=yes  both mention: cultures/fever ~ blood cultures, bacteremia/lactic acid ~ 30 ml kg/hour 1 bundle/lactate/map, pip tazo/vanc ~ broad abx
  tfs3   -> copd2  score 0.23  gold=NO   both mention: copd/copd flare ~ emphysema/gold groups/laba/lama
  mi1    -> mi2    score 0.30  gold=yes  similar wording (no shared terms)

Concept timeline (pages per concept per quarter, top 8 concepts):
  diabetes                                 Q1:6  Q2:6  Q3:1  Q4:0   total 13
  infection                                Q1:5  Q2:3  Q3:2  Q4:2   total 12
  insulin                                  Q1:7  Q2:2  Q3:2  Q4:1   total 12
  chronic kidney disease                   Q1:5  Q2:3  Q3:2  Q4:0   total 10
  iv fluids                                Q1:4  Q2:3  Q3:3  Q4:0   total 10
  diabetic ketoacidosis                    Q1:7  Q2:3  Q3:0  Q4:0   total 10
  anticoagulation                          Q1:2  Q2:2  Q3:6  Q4:0   total 10
  sglt2 inhibitor                          Q1:4  Q2:3  Q3:1  Q4:1   total 9

Open questions and their likely answers (question lines = '?' or 'Q:' or 'look up'):
  asc6   '☐ ? statins far primary prevention in 75 - any real evidence' -> asc7 (2026-06-09, score 0.26, gold=yes)
  hf4    '? EGFR cutoff for starting SGLT2i in HF' -> hf5 (2026-05-12, score 0.42, gold=yes)
  dka6   'questions for Dr Okafor' -> dka7 (2026-03-20, score 0.34, gold=yes)
  af3    '☐ look up apixaban dose reduction rules (CKD?)' -> af4 (2026-03-19, score 0.19, gold=yes)
  hn2    '◦ Q: how fast can you safely raise sodium? ODS threshold?' -> hn3 (2026-04-06, score 0.35, gold=yes)
  bm3    'whot were the questions he says to ask when someone is dying' -> bm4 (2026-01-24, score 0.33, gold=yes)
  bm4    'Gawande's questions (ch 6-7)' -> bm5 (2026-06-12, score 0.49, gold=yes)
  bm5    'used the Being Mortal questions: understanding, fears, goals' -> wbba (2026-09-20, score 0.17, gold=no)
  sep7   '☐ ? when to add vasopressin, what dose' -> sep4 (2026-06-18, score 0.33, gold=yes)
  hk4    '☐ ? how do insulin + albuterol lower potassium (mechanism)' -> hk5 (2026-02-13, score 0.38, gold=yes)
