# ocohelper (research prototype)

A first cut of the on-tablet helper described in `../04-architecture.md`: a static C binary with SQLite (FTS5) built in and a minimal reader for reMarkable v6 `.rm` page files. **Research only.** It is not packaged, not installed anywhere, and has never run on the tablet.

| File | What it is |
|---|---|
| `rmlines.c/.h` | Reads every pen stroke (CRDT id, points with pressure/speed/width, tool, colour) from a v6 `.rm` file, and flags strokes inside groups anchored to typed text. About 160 lines, no dependencies. |
| `ocohelper.c` | `snapshot` (backup-API copy of the live index in small steps), `dump` (stroke counts for a page), `concordance` (every place a word was written, with ink and line bounding boxes and stroke ids, as JSON lines). |
| `build.sh` | Builds `out/ocohelper-x86_64` and a 1.5 MB static `out/ocohelper-aarch64` (zig cc, musl, `-mcpu=cortex_a53`). Needs the SQLite amalgamation in `sqlite/` (not committed). |

## Verified (2026-12-03, synthetic library only)

- `lab/synth_rm.py` writes the synthetic library's 28 pages as real v6 `.rm` files with rmscene 0.8.0. rmscene reads them back identically.
- `rmlines.c` reads the same 28 pages with the same stroke ids and coordinates; the aarch64 build gives identical output under qemu.
- `concordance` agrees with the Python prototype on all 75 hits for six words: same pages, same words, bounding boxes within 0.1 page units.
- Speed on x86: a page parses in about 0.14 ms; a concordance over the synthetic library takes 1.3–1.9 ms in total. Using the 6–9× A53 factor from `../bench/REPORT.md`, expect about 1 ms per page on the tablet.

## Verified on real ink (2026-12-03, copies on Dakota's Mac, read-only)

- `rmlines.c` against rmscene on all 101 inked page files of the real library: identical stroke ids, point counts and anchored flags for all 8,223 strokes (3,260 of them in text-anchored groups). The only difference is cosmetic: the count of anchored groups, which nothing uses.
- Parse time on the Mac: median 0.125 ms per page.
- `concordance` against the Python prototype: same pages and words, bounding boxes within 0.05 page units, once `norm()` was ported exactly (strip `.,;:!?()[]"'` at both ends, lowercase, fold `-ies`→`y` and a final `-s` except `-ss/-is/-us` on words longer than 4 letters). Before the port, C found 14 hits where Python found 15 on one test word.
- Only aggregate numbers left the Mac; no real text is in this repository.

## Not yet done

- Never run on the tablet. First on-device step (needs Dakota's go-ahead): `snapshot` the live index to `/tmp`, then `concordance` against the copy and `/home/root/.local/share/remarkable/xochitl`.
- No derived index yet (clean tokens, fuzzy vocabulary): see `../bench/c/ftsbench.c` for that part.
- No AppLoad socket protocol yet.
- Text-anchored strokes are flagged and skipped, not positioned.
