# E14: linking on Dakota's own hand

The experiment in `../../06-limitations-and-future-experiments.md` (E14), made ready to run. The real library has too few clinical abbreviations to compare linking methods, so Dakota writes a small notebook of jottings for the purpose, and the numbers on the lines do the grading.

| File | What it is |
|---|---|
| `topics.py` | 30 topics, each asked twice in plain words from two angles (once in list A, once in list B), and 6 false friends: different ideas usually written with the same abbreviation (MS, PT, PCP, RA, PE, DM), one side in each list. Mostly general medicine, some of the library's other subjects (garden, rest, Advent, budgeting). General knowledge only. |
| `make_sheet.py` → `sheet.md` | The prompt sheet: instructions and the two numbered lists (72 prompts, list B shuffled). |
| `score.py` | Reads a copy of `rm-search-index.db` (read-only), finds the notebook with the numbered jottings, splits each page's text at the numbers (the longest increasing run per page, so a number inside a jotting is ignored), and scores TF-IDF, concepts only and TF-IDF + lexicon (plus a spelling step where its dictionaries are present). Counts and metrics only; `--show` prints the jottings for Dakota's own screen. |
| `synth.py` | A synthetic run: Claude's shorthand answers to every prompt, as numbered lines on six pages of a made-up index, with recognition noise and a decoy notebook. |

**Why it grades itself:** each jotting starts with its number, and the number says which prompt it answers. The two jottings of a topic belong together; the two sides of a false friend must never be linked. No judging by hand.

**The synthetic run** (`../results/e14_synthetic.md`) shows the pipeline works (72 of 72 jottings found, the decoy notebook ignored) and that the set is hard on purpose: every topic pair shares at most one word. TF-IDF finds the partner first 8% of the time and puts every false friend in its top three. The concept lexicon alone finds it 23% of the time and never confuses a false friend, but Claude's 98-concept sample knows only 39 of the 72 jottings. That is the gap Dakota's own jottings would measure, and what a lexicon drawn from his vocabulary would close.

**To run it:** Dakota writes the sheet into a notebook called "E14 probe". After it syncs, with his go-ahead, copy the index the way the dry run does (`ocohelper snapshot`), then `python3 -I score.py <copy>`.
