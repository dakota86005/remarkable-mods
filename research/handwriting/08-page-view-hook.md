# Lighting words on xochitl's own page view

How Ocotillo could open a page with a word washed in ochre, or put a slip in the margin, inside the stock document view. Read from the extracted 3.29.1.0 QML and from type and log strings in the xochitl binary on Dakota's Mac. **Nothing was written to the tablet.** Component names are shown in plain form here; a real `.qmd` must use the hashed identifiers from the 3.29.1.0 hashtab.

## What xochitl already does

When you open a page from library search, xochitl highlights the matching handwritten words, using the same `wordStrokes` ids we parse.

| Piece | Where | What it does |
|---|---|---|
| `PageSearchResultOverlayItem` | `DocumentView.qml` (blob_00fa358e), inside `_uiContainer`, just before the search bar | Draws the highlight rectangles over the page. Properties: `visibleResults`, `activeResultIndex`, `tileManager`, `highlightMode` (`ColorHighlights` or `InvertAndGrayHighlights`), `highlightColor`, `activeResultColor`. |
| `SearchResultsHeader` | blob_00fabe40 | Owns a `DocumentSearchController`; exposes `filteredResults`, `filteredResultIndex`, signals `openPage(int)` and `updateViewFromSearchResult(rect)`. |
| `DocumentSearchController` (C++) | | `search(searchTerm, page, pageOnly)`, `forwardHighlightDetails(page, HighlightDetails)`, result navigation, `resultLocation`. |
| `accumulateHandwrittenHighlights` (C++) | | Turns `wordStrokes` into scene line items, then bounding rects. Logs "didn't find scene nodes corresponding to wordStrokes" when ids are stale, which is exactly the post-move case in `01` §5. |
| `SceneTileManager` | | `sceneToView(rect)` / `viewToScene(rect)`, `zoomFactor`, `viewOffset`; `SceneView` emits `viewportChanged`. |

Stock highlights use `InvertAndGrayHighlights`, which is why search hits appear inverted.

## Three ways in, cheapest first

1. **Recolour the stock highlight (one property).** A qmldiff on the overlay: `highlightMode: ColorHighlights`, `highlightColor: "#ecd193"`, `activeResultColor: "#d9b25f"`. Every stock handwriting search would then show an ochre wash. Unknown until tried on the device: whether `ColorHighlights` paints under the ink or over it.
2. **Let xochitl do the work for our surfaces.** When the concordance or Register opens a page, open the document at that page and run the stock `DocumentSearchController.search(word, page, pageOnly=true)` through `SearchResultsHeader`. xochitl then resolves the strokes and draws the highlight itself. No geometry crosses from our helper, and no coordinates need to match. **This is the recommended first attempt.** Its limit: it highlights every match of the word on that page, not one chosen occurrence.
3. **Our own overlay for exact stroke ids.** Insert an `Item` after the stock overlay, same parent, full size. It holds rectangles in scene coordinates for the current `(document.id, sceneView.pageId)`, maps them with `tileManager.sceneToView`, and refreshes on `viewportChanged`. The rectangles come from the helper (`ocohelper` reads the `.rm` file), through the AppLoad backend or a file. Needed for washing one specific occurrence, a whole line, or loose-end boxes. A plain `Rectangle` draws over the ink, so it must be translucent (about 0.45 opacity ochre keeps black ink legible), unless option 1 shows `ColorHighlights` can draw beneath.

The **margin slip** (the Second Hand) goes in the same place: an item anchored to the right edge, whose y position comes from `sceneToView(Qt.point(702, lineY))`, so it scrolls and zooms with the page.

## To verify on the device (needs Dakota's go-ahead)

- Option 1 as a temporary qmldiff: does `ColorHighlights` draw under or over the ink, and how does it look on Gallery 3 colour e-ink?
- Option 2: can the controller be driven from outside `SearchResultsHeader` without showing the search bar, or should the bar show (it gives "1 of 3" navigation for free)?
- Option 3: do scene units equal `.rm` units (x centred on 0)? Expected yes, since stock highlighting works straight from `wordStrokes`.

## Opening a page from Ink (2026-12-03, cloud, nothing run on the tablet)

Ink is an AppLoad app, so it runs inside xochitl's QML engine, but AppLoad documents only its own type (`net.asivery.AppLoad`: `applicationID`, `sendMessage`, `messageReceived`, `terminate`) and says nothing about reaching xochitl ([rm-appload README](https://github.com/asivery/rm-appload)). Our own note-links mod already opens another notebook at a page, from inside the document view:

- `Library.entryForId(docId)` (from `import com.remarkable; import xofm.libs.library`) gives the entry, with `archived` and `visibleName`;
- `navigator.requestOpenDocumentOnPage(entry, pageIndex)` opens it, `navigator` being an object of the document view (module `device.view.navigator`); its graph view uses `windowNavigator.open("legacydevice/window/main", { documentId, page })` instead;
- `PageThumbnail` (`device.view.navigator`, `device.ui.controls`) draws a page natively.

Whether an AppLoad window can reach any of these is unknown. Ink now asks once at start, read only, by trying the same imports with `Qt.createQmlObject`, and logs one line ("Ink probe: Library yes/no; PageThumbnail yes/no"); `app/try-on-tablet.sh probe` prints it. If `Library` is reachable but `navigator` is not, the fallback is a small qmldiff companion that owns the opening, as note-links does. On the desktop both answers are no, as expected.
