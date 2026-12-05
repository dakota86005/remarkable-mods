# Ways to raise accuracy (2026-12-05)

Baseline (first real run, M4): Dakota's newest 141 words, 64% read exactly right, 17% character error.
Fine-tuned on 391 history words. Memory got zero weight; only 32 words were available to tune it.

Ranked by expected gain for the effort. ★ = not how recognizers are usually built.

1. **Copybook ink with exact labels** (`copybook/`). 12 pages, 723 words, about 2.5x the current
   training ink. Prompts are known, so labels are exact even where MyScript misreads.
2. **Line-aware scale** ★(for us). Each word is currently scaled to its own height, which throws away
   whether a letter is tall or short ("o" vs "O", "c" vs "C", "no" vs "ho"). Scale every word by its
   line's x-height instead, using the neighbouring words on the same page line from the export.
3. **Your phrase memory** ★. Read a whole line, not isolated words: beam-search each word's candidates
   with a small n-gram model built from everything you have written ("f/u in 2 wk", "call with
   labs"), plus generic clinical phrases. Abbreviations are short and ambiguous alone, obvious in context.
4. **Forger-lite: words you never wrote, in your hand** ★. Use the CTC alignment to cut your own ink
   into letters (a glyph bank of your hand), then splice new words (drug names, the medical lexicon)
   for training. The earlier armrest experiment got 35% to 26% character error from a cruder version.
   It's also the first step towards the Forger.
5. **A fair test of memory**. Fit the reader's weights by leave-one-page-out over all history
   instead of 32 words, and report memory vs letters per word frequency (written 1x, 2-4x, 5x+).
6. **Know when it's unsure** ★ (physician safety). Hard-negative training on confusable pairs
   (bid/tid, mg/mcg, qd/qid, hypo/hyper) and a margin score, so the reader flags "bid or tid?"
   rather than guessing. Score: accuracy on the words it is confident about, plus how often it says
   it isn't sure.
7. **Cheap ensemble tricks**. Test-time augmentation (read each word under 8 small distortions and vote),
   and averaging the last few fine-tune checkpoints.
8. **Fine-tune sweep**, scored on held-out own words, not BRUSH: epochs 5/10/15/25,
   learning rate 1e-4 or 3e-4, own:BRUSH mix 4x or 8x. Run it after 1-2, when there are enough words to judge by.

Test set stays your real notes (newest pages), never copybook ink.
