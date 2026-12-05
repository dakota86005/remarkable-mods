# ocotillo-profiler

Log-only pan profiler for the reMarkable Paper Pro on firmware **3.29.1.0**.
It is the first native (below QML) piece of Ocotillo: a plain C
[xovi](https://github.com/asivery/xovi) extension that changes no behaviour and
records where time goes while a PDF is panned.

| Line | Source | Meaning |
| --- | --- | --- |
| `P t= dur= bmp= start= page= flags= pg= rep= chk= pre=` | `FPDF_RenderPageBitmap` (PDFium), hooked by xovi in `xochitl` and `xochitl_pdf_renderer` | One PDF tile raster. `dur` in ms, `page` is the full page size in pixels at the current zoom, `start` the tile offset, `pg` the low bits of the page handle (tells repeat draws of one page from draws of neighbouring pages). `rep` is the shadow repeat check: `new` (arguments differ from the previous draw), `same` (identical arguments and byte-identical pixels), `diff` (identical arguments, different pixels); PDFium always renders, the check only compares afterwards and costs `chk` ms. `pre` says whether the bitmap was one flat colour before the draw. |
| `S t= call= flags= area= mN=x,y,WxH` | `EPFramebufferAcep2::swapBuffers_impl` inside xochitl (vtable slot 23) | One screen update. `mN` is the bounding box sent in screen mode N (7 modes). |

`t` is `CLOCK_MONOTONIC` in ms, comparable across both processes. Logs go to
`/tmp/ocotillo-profiler-<xochitl|pdf>-<pid>.log` (RAM, gone on reboot, capped at
50,000 lines per process).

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
- `test/swap_test.c`: stand-in vtable; calls reach the wrapper, arguments and
  return value pass through, `S` lines show per-mode boxes; a wrong expected
  value leaves the slot untouched.
