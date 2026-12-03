# E14 on Claude's own synthetic jottings (pipeline check and baseline)

`python3 -I synth.py idx.db --noise 0.08 && python3 -I score.py idx.db` (no spelling step in the cloud: its dictionaries are not committed)

```
notebook e14-prob…: 6 pages, 72 of 72 jottings found
30 topic pairs (30 of them share at most one word), 6 false-friend pairs

(no spelling step: FileNotFoundError; pass --models to add it)

| method | P@1 | R@5 | MRR | hit@5, pairs sharing ≤1 word | false friend in top 3 ↓ | coverage at precision .9 |
|---|---|---|---|---|---|---|
| TF-IDF | 0.08 | 0.17 | 0.14 | 0.17 | 1.00 | 0.00 |
| concepts only | 0.23 | 0.30 | 0.29 | 0.30 | 0.00 | 0.00 |
| TF-IDF + lexicon | 0.22 | 0.37 | 0.31 | 0.37 | 0.83 | 0.00 |

lexicon: 39 of 72 jottings name at least one concept it knows
```

Without recognition noise (`--noise 0`):

```
| method | P@1 | R@5 | MRR | hit@5, pairs sharing ≤1 word | false friend in top 3 ↓ | coverage at precision .9 |
|---|---|---|---|---|---|---|
| TF-IDF | 0.12 | 0.27 | 0.20 | 0.27 | 1.00 | 0.00 |
| concepts only | 0.32 | 0.43 | 0.38 | 0.43 | 0.00 | 0.03 |
| TF-IDF + lexicon | 0.32 | 0.53 | 0.43 | 0.53 | 0.83 | 0.03 |

lexicon: 42 of 72 jottings name at least one concept it knows
```
