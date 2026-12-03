# Ink (research prototype)

A small AppLoad app on top of the helper in `../helper/`, to show Ocotillo's first surfaces working end to end:

**QML** → AppLoad socket → `ocohelper serve` → Ocotillo's own index and the `.rm` files → **cuttings drawn from your own strokes**.

**Research only.** It is not in `packages/`, not installed anywhere, and has never run on the tablet.

| Page | What it shows |
|---|---|
| **Loose ends** | Rows that start with a box you drew and haven't ticked or struck through, newest notebook first. |
| **Contents** | Rows holding an underlined word, notebook by notebook, page by page. |
| **Concordance** | Every place a word was written, each cutting washed in ochre under the word. |

**Tap any written word** on any of the three pages to open its concordance. The page turns in sheets of eight, with no scrolling, for e-ink. Everything only reads: nothing is written into a notebook, and xochitl's files are never opened for writing.

| File | What it is |
|---|---|
| `ui/main.qml` | The three pages and the AppLoad client: knock until the backend answers, then one request per list and one `strip` per visible row. |
| `ui/InkStrip.qml` | Draws one row from the helper's `strip` reply on a Canvas: ochre washes under the ink, ballpoint/fineliner as ink, highlighter as a translucent wash, erasers skipped. It maps a tap back to page units to name the written word. |
| `ui/state.js` | Request bookkeeping in plain JS. xochitl's Qt drops in-place changes to objects held in a QML `property var`, so none are made there. |
| `manifest.json`, `build.sh` | Builds `dist/ocotillo-ink/`: `resources.rcc`, plus the static aarch64 helper as `backend/entry`. AppLoad starts the helper as `entry <socket>`, which runs serve mode. |
| `sim/make_xochitl.py` | Lays out the synthetic library like the tablet: index, `.metadata`, `.content`, `.rm`. |
| `sim/run.py` | Runs the app on a desktop against the real helper. It uses a stand-in for AppLoad's QML type that drives the same socket protocol. It saves screenshots, performs a real tap through the MouseArea, and refuses to run if the QML mutates a var property in place. |
| `shots/` | Screens from the run, synthetic library, 1620×2160. |

## Reproduce

```
cd ../helper && ./build.sh
cd ../app/sim
python3 make_xochitl.py <lab out dir> /tmp/xochitl          # lab out dir from lab/synth_corpus.py + lab/synth_rm.py
python3 run.py ../../helper/out/ocohelper-x86_64 /tmp/xochitl /tmp/ink-state /tmp/ink-shots attention
```

## Verified (desktop, synthetic library)

- The first screen is ready 0.5 s after start, including the helper's first snapshot and build.
- No QML warnings.
- A real tap on "alcohol" in a concordance cutting opens the concordance for "alcohol".
- The `dist/` folder builds: the rcc is 180 KB and the helper 1.6 MB.

## Before it could go on the tablet

- **Needs Dakota's go-ahead.** The test would be: copy `dist/ocotillo-ink` into AppLoad's folder, open it, and remove the folder afterwards. The helper writes only `/home/root/.local/share/ocotillo/` (a snapshot copy and its index, about 4 KB per page).
- **Unverified on the device:**
  - Canvas drawing speed on the A53 with 8 cuttings of about 40 strokes each;
  - whether AppLoad passes the socket the same way the Mods app's bridge expects;
  - the first full build time on the real library, expected to be seconds.
- **Missing:**
  - opening the source page in xochitl from a cutting (see `../08-page-view-hook.md`);
  - an icon (art brief: a single ochre ink stroke on white, like a wash under a word);
  - "carried" tasks across weeks, which need page dates.
