# ocotillo-profiler

Pan profiler and PDF repeat cache for the reMarkable Paper Pro on firmware
**3.29.1.0**. It is the first native (below QML) piece of Ocotillo: a plain C
[xovi](https://github.com/asivery/xovi) extension that records where time goes
while a PDF is panned. By default it changes no behaviour. With the switch file
`cache-on` it also skips PDF draws that are provably repeats (see below).

| Line | Source | Meaning |
| --- | --- | --- |
| `P t= dur= bmp= start= page= flags= pg= idx= mut= fp= rep= chk= pre=` | `FPDF_RenderPageBitmap` (PDFium), hooked by xovi in `xochitl` and `xochitl_pdf_renderer` | One PDF draw. `dur` in ms, `page` is the full page size in pixels at the current zoom, `start` the offset, `pg` the low bits of the page handle, `idx` the page number (-1 when untracked), `mut=f/m/j` the fill, move and jpeg edits since the previous draw, `fp` the low bits of the page-state fingerprint. `rep`: `new` (not a repeat), `same` (repeat, drawn anyway, pixels byte-identical), `same:verify` (same, as one of the cache's own checks), `diff` (repeat, drawn anyway, pixels differ: turns the cache off), `hit` (repeat, served from the cache, PDFium not called), `skip:<why>` (not eligible: `notrack`, `nopage`, `poison`, `prefill`, `size`). `chk` is the ms spent comparing/saving. `pre` is the bitmap's colour before the draw (`flat` or `mixed`). |
| `S t= call= flags= area= mN=x,y,WxH` | `EPFramebufferAcep2::swapBuffers_impl` inside xochitl (vtable slot 23) | One screen update. `mN` is the bounding box sent in screen mode N (7 modes). |

`t` is `CLOCK_MONOTONIC` in ms, comparable across both processes. Logs go to
`/tmp/ocotillo-profiler-<xochitl|pdf>-<pid>.log` (RAM, gone on reboot, capped at
50,000 lines per process).

## Repeat cache

Stock xochitl asks the renderer for the identical picture again and again while
a zoomed PDF is panned (38 of 51 draws in the stock baseline). The cache keeps
the last two drawn bitmaps and copies one when a request is provably the same:

- same document, page number, arguments, bitmap size, stride and format;
- the bitmap held the same single flat colour before the draw;
- the page is in the same edited state.

The last point matters because the stock renderer edits the page before every
draw (seen in tablet run 5 and in its code at `0x9310`..`0xa460`):

- `FPDFPageObj_SetFillColor(obj, 0, 0, 0, alpha)` on a list of objects;
- on two-layer pages, after the first draw, `FPDFPageObj_Transform(obj,
  1,0,0,1, +1e6, 0)` on some objects, a second draw onto a transparent bitmap,
  then the same call with `-1e6`;
- `FPDFImageObj_LoadJpegFile` on some images right after `FPDF_LoadPage`.

Each edit is tracked per object and folded into a fingerprint of the page's
state, which is part of the cache key: the last fill colour set; "moved away or
not" plus "ever moved" for the exact +1e6/-1e6 pair (in 32-bit floats the first
round trip may round a coordinate to 1/16, later ones are exact); a global
counter for jpeg loads. Any other transform, a move out of sequence, or an edit
to an object the tracker never saw poisons the page until it is loaded again
(`skip:poison`). Objects are named by their place in the page, so the
fingerprint survives a close and reload.

Tracking replaces eight entries in the renderer's own import table
(`FPDF_LoadPage`, `FPDF_ClosePage`, `FPDF_CloseDocument`, `FPDFPage_GetObject`,
`FPDFFormObj_GetObject` and the three editing functions). Each is one pointer
write, made only if all eight slots hold the real PDFium functions; otherwise
none are written and the cache stays off.

Self-check: with the cache on, the first 8 repeats in each renderer process and
every 16th after that are still drawn by PDFium and compared
(`rep=same:verify`). One mismatch turns the cache off and writes
`exthome/ocotillo-profiler/cache-mismatch`, which keeps it off until removed.

Switch (read when a renderer starts, so reopen the PDF or restart xovi):

    ssh root@10.11.99.1 'touch /home/root/xovi/exthome/ocotillo-profiler/cache-on'
    ssh root@10.11.99.1 'rm -f /home/root/xovi/exthome/ocotillo-profiler/cache-on'

Without the file every draw goes to PDFium and repeats are only compared
(`rep=same`). The log header says `# repeat cache ON` or `off`.

## Safety

- Loads only in `xochitl` and `xochitl_pdf_renderer`, and only when the build ID
  is the 3.29.1.0 one. Anywhere else xovi skips it.
- Self-disarm: xochitl writes `exthome/ocotillo-profiler/starting` at start and
  removes it after 30 s. If the marker is still there at the next start, the
  extension writes `disabled` and never loads again until both files are removed.
- The display hook is a single pointer write into a vtable slot, made only when
  the slot holds exactly the stock function. No instructions are patched by us.
- Nothing is written outside `/tmp` and `exthome/ocotillo-profiler/`.

## Build (on the Mac, zig only)

    XOVI_REPO=~/Developer/ocotillo-native/vendor/xovi ./build.sh

## Install / remove (Dakota runs these; tablet on USB)

    scp build/ocotillo-profiler.so root@10.11.99.1:/home/root/xovi/extensions.d/
    ssh root@10.11.99.1 'md5sum /home/root/xovi/extensions.d/ocotillo-profiler.so && /home/root/xovi/start'

    ssh root@10.11.99.1 'rm -f /home/root/xovi/extensions.d/ocotillo-profiler.so && /home/root/xovi/start'

Read the result (read-only):

    ssh root@10.11.99.1 'cat /tmp/ocotillo-profiler-*.log'

## Where the 3.29.1.0 constants come from

xochitl is stripped and has the display engine compiled in (the separate
`libqsgepaper.so` is not loaded by xochitl). The class layout was taken from
`libqsgepaper.so` in the same image, which keeps its symbols:

- `_ZTV18EPFramebufferAcep2` there has 25 slots; slot 23 is `swapBuffers_impl`.
- In xochitl, the typeinfo name `18EPFramebufferAcep2` leads to the same 25-slot
  vtable at VA `0x1800ab0`; slot 23 (`0x1800b68`) holds `0x86a9f0`, whose code
  matches the library's `swapBuffers_impl` (same argument use, same loop over
  7 `QRegion`s of the mode map).
- Build IDs: xochitl `7f2e34d3...`, renderer `0a05c804...`.

## Tests (cloud, qemu-aarch64 with the firmware's own libraries)

- Real `xochitl` from the firmware image starts with xovi + this extension:
  build ID accepted, slot check passes, `display hook installed`, xochitl goes on
  into `main` (then stops for lack of a screen).
- Second start with the marker left behind disarms; third start stays disabled.
- Real `xochitl_pdf_renderer` loads it; an unrelated binary is refused.
- `test/pdf_test.c`: 10 tiles through the tablet's libpdfium from two threads,
  pixel-identical with and without the hook, 10 `P` lines.
- `test/cache_test.c` via `test/run_cache_test.sh`: 36 draws that copy the
  stock edit pattern (fill to black before each draw, two-layer move away and
  back), plus other page, other document, reload, a different fill, unknown
  transforms and out-of-sequence moves. Checksums are equal without xovi, with
  the shadow check and with `cache-on`; no `diff`; `hit` appears only where
  the shadow run shows `same`. A build with `-DOCO_TEST_CORRUPT` (saved
  picture damaged on purpose) is caught on the first repeat and the cache
  turns itself off. The real renderer logs `import hooks installed (8)`.
- `test/swap_test.c`: stand-in vtable; calls reach the wrapper, arguments and
  return value pass through, `S` lines show per-mode boxes; a wrong expected
  value leaves the slot untouched.
