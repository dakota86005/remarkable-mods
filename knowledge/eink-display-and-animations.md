# E-ink display and animations

Paper Pro, firmware 3.29.1.0, measured 2026-12-06. Source: the "Add smooth system
animations" experiment (Ink sweep, then zoom rectangles), abandoned after tablet
tests because the result did not look good. Everything below was observed on the
tablet unless marked as a guess.

## How xochitl chooses screen modes

- QML can ask for a screen mode for any region with an `Epaper.ScreenModeItem`
  (`import xofm.libs.epaper as Epaper`). While the item is visible, its area is drawn
  in that mode:

  ```qml
  Epaper.ScreenModeItem {
      anchors.fill: parent
      mode: Epaper.ScreenModeItem.Animation   // fast black-and-white mode
      visible: moving
  }
  ```

- Modes: Pen, Mono, Animation, UI, Content, Sleep, Overlay. These are the seven
  regions of the display engine's `EPScreenModeMap`, which the native profiler and
  the pdf-cache extension log as `m0`..`m6` (Animation = `m2`, UI = `m3`, Content = `m4`).
- Stock uses Animation mode for library scrolling (visible while flicking, plus a 1 s
  timer afterwards), the recents drawer background, the on-screen keyboard and text input.
- `EPFramebuffer.scheduleGhostRemoval()` requests a clean full refresh from QML. Stock
  calls it when the tablet sleeps or wakes.
- To avoid an `IMPORT` version mismatch in a qmldiff patch, create the item at runtime:
  `Qt.createQmlObject('import QtQuick; import xofm.libs.epaper as Epaper; Epaper.ScreenModeItem { ... }', parent)`.
  A failure then only logs; it cannot break the file being patched.

## Where the document/home switch happens

- `/qml/device/view/main/MainView.qml` (qmldiff hash 2328484894988065446). Not
  `LegacyMainWindow.qml`, which was the first guess and did not match.
- Inside `Background > FocusScope#rootItem > FocusScope#viewRoot`:
  `Navigator#navigator` (home) has `visible: !documentView.item?.documentLoaded`, and
  `Loader#documentView` holds the `DocumentView`.
- `DocumentView.close()` clears the page, sets `document = null` (so
  `documentLoaded` turns false), then emits `documentClosed`. The X button, the swipe and
  the keyboard shortcut all go through `close()`.
- An item inserted after `Loader#documentView` in `viewRoot` with `z: 50` draws on top
  of home. Confirmed with a black-square probe.
- Home grid cells expose the document id as `entityId` (`ContentGridItem`, which Nave
  uses) or `entry.id` (`ContentEntriesGridItem`). A depth-first search of
  `navigator.children` finds a document's cell, and `mapToItem` gives its position.

## What the panel can actually show

Measured from the display hook's update log (call time, flags, area and modes per update)
plus what Dakota saw on the tablet.

| Test | Sent to the screen | Seen |
| --- | --- | --- |
| Stock close to home | one full-screen flashing update (flags 0x1, UI mode) | home appears with a flash |
| Sweep, 15 fast frames in 0.35 s | all 15 logged, 4-12 ms each | nothing moved, home just appeared |
| Sweep, 11 frames 70 ms apart | all logged | only the first frame, then home |
| Zoom rectangles, 10 full-screen frames 75 ms apart | all logged | nothing |
| Probe: black square, then jumps 0.4 s apart in fast mode | all logged | square and jumps visible; the last jump, cleared 0.44 s later, was lost |
| Zoom rectangles, 5 outlines added 120 ms apart, never moved | all logged | visible, but looked bad |

Rules that follow:

- **Overlapping updates less than a few hundred ms apart cancel each other.** Only the
  last state reaches the glass. The log shows every frame being sent, so the update
  log alone cannot tell you whether a frame was seen.
- **About 0.4 s between overlapping frames is enough.** The exact minimum was not
  measured. This means at most 2-3 visible steps a second, so phone-like or Kindle-like
  motion is not possible from QML on this panel.
- **Hold the last frame at least 0.6 s** before anything redraws the same area, or it is lost.
- **An update covers the bounding box of the old and new positions** of whatever changed.
  You do not need tricks to make it redraw the area an item just left.
- **Turning a ScreenModeItem on redraws its whole area in that mode.** Do it before the
  first animation frame, not with it, or that redraw swallows the frame.
- The update log's clock (`wall`/`mono_ms` header) can be 0-0.9 s off the journal,
  and the offset changes per run. Align them by matching update areas to what the code drew.

## Why the animation idea was dropped

The panel shows motion as a few separate steps with ghosting, and Dakota judged the
best version "looks like trash". Do not re-propose close/open transition animations
unless Dakota asks. Small one-off feedback (a single mark that appears and stays) still
works, since one frame plus a long hold is within what the panel shows.

The code of the attempts (`ocotillo-sweep` 0.1.0-0.1.4, `ocotillo-zoom` 0.1.0-0.2.0 and
the black-square probe) is in the history of the pull request that added this file.

## Tools that helped

- Build qmldiff from source (`cargo build --release`), place extracted QML blobs at
  their real paths, then run `qmldiff create-hashtab <root>` and
  `qmldiff apply-diffs --hashtab ... <root> <out> mod.qmd` to check that a patch applies
  before touching the tablet. Run PySide6's `qmlformat` on the result to check that it parses.
- An offscreen PySide6 stand-in (stubbed `documentView`, `navigator`) runs the inserted
  JavaScript and timers.
- The display hook in `native/ocotillo-pdf-cache` writes one `S` line per screen
  update to `/tmp/ocotillo-pdf-cache-xochitl-<pid>.log`.
