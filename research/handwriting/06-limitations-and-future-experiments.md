# Limitations, open questions and future experiments

What this research could not settle, and the experiment that would settle each item. Each experiment is sized so it can run without installing anything permanent on the tablet.

## Limitations of this research

1. **Mockups use synthetic data.** Every screen in `mockups/` is drawn from a made-up library rendered in a Hershey single-stroke font. Real handwriting is denser, more slanted, and full of overlaps, so the ink cuttings will look busier on real pages. The real-ink proof images confirm the word boxes fit, but nobody has seen a real-ink concordance yet. Dakota should see one before we commit (experiment E1).
2. **Recognition quality was not measured on a ground truth.** We have Dakota's HWR Lab page as the only shareable real sample. Accuracy on medical vocabulary, abbreviations and lists is inferred from the spread of suspicious tokens in the real index, not from a labelled set (E3).
3. **Benchmarks are emulated.** No code ran on the tablet. A53 numbers come from an aarch64 build under QEMU (for correctness) and from scaling x86 timings by published A53/x86 ratios (for speed). They are estimates with a margin of about 2×. See `04-architecture.md`.
4. **Mark detection is heuristic and tuned on few pages.** Underlines, rules, boxes, checkboxes and ticks are found by geometry rules that were rewritten after one round on real ink. They have not been tested on a second person's hand, on the Paper Pro's colour highlighter, or on pages written with the calligraphy pen.
5. **Text-anchored ink is skipped.** Ink anchored to typed text (pages mixing a keyboard paragraph and handwriting) needs xochitl's text layout to place it. We count it and leave it out. It is a minority of pages in Dakota's library.
6. **Nothing here has touched xochitl's page view.** Opening a page with words washed in ochre, or a margin slip, needs a QML hook into the reader. We know where the page view lives (see `xochitl-qml-api` notes) but have not tried to draw on it.

## Open questions

| Question | Why it matters | How to answer |
|---|---|---|
| How long after writing is a page searchable? | Decides whether Ocotillo can rely on the cloud index or needs its own recognition. | E2 measured about 11 minutes, but a xochitl restart happened in between. E4 repeats it without one. |
| Does an erased word disappear from `handwrittenText` and `wordStrokes`, or linger? | Stale stroke ids would point at ink that no longer exists. | E4 on the HWR Lab notebook. |
| Does duplicating a page copy its index row, or re-recognise it? | Decides how we key pages (by id or by content). | E4. |
| Do renames and moves change any column? | `title` is in the schema but empty in every row seen. | E4. |
| Does `requestUpdate()` from QML make the index fetch now? | An on-demand refresh would remove most of the latency problem. | E5, needs a QML probe, so ask Dakota first. |
| Can we get per-word alternates? | The cloud index stores one reading per word. Convert-to-text (JIIX) can return candidates, which would make fuzzy search and the errata leaf much better. | E6. |
| Is a derived index safe while xochitl writes the native db? | We read with `immutable=1` on a snapshot copy. We need to confirm that copying during a write can't produce a torn file. | E7. |
| How much does an overnight indexing pass cost in battery? | Decides whether to index only while charging. | E8. |

## Future experiments

| # | Experiment | Effort | Needs the tablet? |
|---|---|---|---|
| **E1** | **Real-ink concordance on the Mac.** Run the concordance and ink cutting code against the real collected library, render 3 strips for one word Dakota chooses, show them to Dakota only (never commit). Decides whether the signature feature looks as good in real ink. | 1 hour | No (Mac copy) |
| **E2** | **Index latency.** Done: HWR Lab, last stroke 04:41:30Z, searchable by 04:54Z (see `01` §1). Repeat once without a restart. | Done | Read-only |
| **E3** | **Recognition accuracy.** Dakota writes one page of known text: 40 medical terms, 20 abbreviations, a numbered list, a two-column layout, and a few words in print vs cursive. Compare word by word. | 30 min of writing | Read-only |
| **E4** | **Edits.** After HWR Lab is indexed: erase one word, move one line, duplicate a page, rename the notebook, move it to another folder. Snapshot the db after each sync and diff the rows. | 1 hour | Read-only |
| **E5** | **On-demand refresh.** A throwaway AppLoad QML page with one button calling `SearchIndexStatus.requestUpdate()`, showing `status` and `progress.percent`. No xochitl restart needed if loaded through AppLoad. | 2 hours | Yes, ask first |
| **E6** | **JIIX candidates.** Capture what Convert-to-text returns for the HWR Lab page (the conversion Dakota already uses). Check whether word candidates and per-word bounding boxes are in the response. | 2 hours | Yes, ask first |
| **E7** | **Snapshot safety.** Copy the db in a loop while the index downloads; verify every copy with `PRAGMA integrity_check`. If any fail, copy only when `generation` is stable across two reads. | 1 hour | Read-only |
| **E8** | **Battery.** Run the derived-index build on the tablet for a full library, on battery, and read `/sys/class/power_supply` before and after. | 1 hour | Yes, ask first |
| **E9** | **Mark detection on more pages.** Ask Dakota for permission to run the detector over the whole real library on the Mac and review the proof images together for 15 minutes. Tune thresholds. | 2 hours | No |
| **E10** | **Word-spotting.** For the 20 errata words, compute a simple shape descriptor (resampled stroke direction histogram) and see if the same word written elsewhere ranks in the top 5. | 1 day | No |
| **E11** | **On-device recogniser (armrest).** Done 2026-12-03 on the Mac (M4), stock 2023 model, time rebuilt from pen speed. Word by word: 19 of 45, 1 of 10 and 31 of 52 words exact on the three HWR Lab pages (CER 0.36 / 0.65 / 0.44). Whole lines: CER 0.54–0.88; long lines collapse into repeated letters and spaces are dropped. Short neat words are read well; abbreviations, digits and capitals (Rx, BID, LVEF, 500mg) are not. Timing guesses at 0.5×–2× move CER only ±5 points. 15 ms per call on the M4 (estimated 75–150 ms on the tablet), about 50 MB RAM. **Verdict: a credible base for fine-tuning, not usable as-is.** It must be fed words or short phrases. | Done | No |
| **E11b** | **Vocabulary model.** Done. armrest's beam search with a word list: HWR Lab 51 → 65 of 107 words exact, but that list contained the test words. With the document's own words held out it gives 47 of 107, and no gain across the library (CER 0.393 either way). The real gains came only from the 166-entry medical list (Metformin, BID read correctly). **A word list helps for known domain terms, not as a general fix.** | Done | No |
| **E12** | **Learn Dakota's hand (first try).** Done on the Mac CPU in 9.6 minutes: armrest ported to PyTorch (matches the TFLite model to 7e-5), fine-tuned on 328 cloud-labelled words of Dakota's ink, 111 held-out validation words, HWR Lab as the untouched test. HWR Lab: 51 → 52 of 107 words exact, CER 0.427 → 0.354; gains are partial (CHF → ctF, LVEF → LiEt), not new exact words. Validation was flat from epoch 1 and overfit after epoch 11. The fine-tuned weights drop back into the original 1.8 MB `.tflite` file unchanged in size. **Verdict: the pipeline works end to end; 328 words is far too little.** Capitals, digits and abbreviations stay weak. | Done | No |
| **E12b** | **More, better data, on the 5080.** (1) A one-off *calibration notebook*: Dakota copies a printed sheet of capitals, digits, doses and the abbreviations they actually use, a few times. Labels are exact (no cloud errors), and it targets the weak spots. (2) Pretrain on a public online-handwriting corpus or on synthetic ink, then fine-tune on Dakota's words. (3) Add ☐ ◦ → ⇐ as output classes once there are enough examples. Measure on HWR Lab as before. | 1–2 days + 30 min of writing | No |
| **E13** | **Margin links on the real library.** Done on the Mac: `related()` over 48 real pages, 65 pairs judged by reading both pages. Before the fix: 11 useful, 14 plausible, 40 noise (62%). Every noise pair shared exactly one term; short scribble pages, recogniser junk tokens and hedge words caused it. Rule now in `related()`: two shared terms, or one rare specific term; pages under 5 content words never link. On the judged set the two-term rule alone removes all 40 noise pairs and keeps 6 useful and 3 plausible. Re-judged: with a 5-word floor, 8 pairs, 7 useful, 1 plausible, 0 noise, but 6 earlier useful links between short clinical jottings were lost. The floor is now 3 content words and a single rare term may have 4 letters; re-check pending. | Done | No |
