// Ink: a research prototype of Ocotillo's first surfaces on top of the helper (ocohelper serve).
//   Index       — the Register: a back-of-book index to everything written, typeset in two columns with a
//                 thumb index of letters. Words, concepts with their see-references, underlined headings and
//                 word pairs; locators are notebook and page, bold in a heading, † where the reader was unsure.
// The other pages are lists of cuttings from your own pages, drawn from your strokes:
//   Loose ends  — rows that start with a drawn box you haven't ticked or struck through;
//   Contents    — rows holding an underlined word, notebook by notebook;
//   Concordance — every place a word was written. Tap any written word, anywhere, to get here.
//   Concept     — every place an idea was written, in any of its forms (MI, heart attack), from the
//                 helper's concept lexicon. Reached from a concordance ("Also under …") or a cf. slip.
//   Errata      — words the reader may have misread, "for metoprolo1 read metoprolol"; the ink never changes.
//   Heads       — the commonplace book's: words and ideas you came back to on three or more days, each with
//                 its days drawn on one scale; a head opens every line on it, oldest first, dated.
//   Almanac     — a year as twelve months, each with the subjects most its own (no counts: not a writing stat).
// A cutting may carry one "cf." slip: the page elsewhere that shares its idea, only when the helper can
// say why (a shared concept or two rare words) and only beside the row that carries it.
// It only reads. Nothing is written into a notebook. Not packaged; see ../README.md.
import QtQuick 2.15
import net.asivery.AppLoad 1.0
import "state.js" as S

Rectangle {
    id: app
    anchors.fill: parent
    color: "white"

    // ---- AppLoad contract
    signal close
    function unloading() { pingTimer.stop(); }

    // ---- research probe, read only: can an AppLoad app reach xochitl's own library and its window navigator?
    // Logged once at start ("Ink probe: ..." in journalctl), never shown. When both are there, a cutting's
    // "turn to page N" opens that page in xochitl, the way our note-links mod opens a notebook at a page
    // (see ../08-page-view-hook.md). Asking opens and changes nothing.
    property string xochitlProbe: ""
    property var xLib: null                // xochitl's Library singleton (entryForId), if reachable
    property var xNav: null                // a window navigator (open("legacydevice/window/main", {documentId, page}))
    property string xNavFrom: ""
    readonly property bool canOpen: !!app.xLib && !!app.xNav
    function isNav(n) { try { return !!n && typeof n.open === "function"; } catch (e) { return false; } }
    // where xochitl keeps one: on an ancestor, on the window's root, or on any item in the window
    // (its home sidebar's root carries one, which is where note-links uses it); the walk is bounded
    function findNavigator() {
        var d = 1;
        for (var p = app.parent; p; p = p.parent, d++) {
            try { if (app.isNav(p.windowNavigator)) return { nav: p.windowNavigator, from: "ancestor " + d }; } catch (e) {}
        }
        var w = null;
        try { w = Window.window; } catch (e2) { w = null; }
        try { if (w && app.isNav(w.windowNavigator)) return { nav: w.windowNavigator, from: "window" }; } catch (e3) {}
        try {
            var q = [w ? w.contentItem : null], seen = 0;
            for (var i = 0; i < q.length && seen < 8000; i++) {
                var it = q[i]; if (!it || it === app) continue;
                seen++;
                try { if (app.isNav(it.windowNavigator)) return { nav: it.windowNavigator, from: "tree, " + seen + " items in" }; } catch (e4) {}
                var ch = it.children || [];
                for (var k = 0; k < ch.length; k++) q.push(ch[k]);
            }
        } catch (e5) {}
        return null;
    }
    function probeXochitl() {
        var r = [];
        try {
            var o = Qt.createQmlObject("import QtQuick; import com.remarkable; import xofm.libs.library; QtObject { property var lib: Library }", app, "inkProbeLibrary");
            var lib = o.lib;
            r.push("Library " + (lib ? "yes" : "null") + (lib && typeof lib.entryForId === "function" ? ", entryForId yes" : ""));
            if (lib && typeof lib.entryForId === "function") app.xLib = lib;
            o.destroy();
        } catch (e) { r.push("Library no"); }
        try {
            var t = Qt.createQmlObject("import QtQuick; import com.remarkable; import device.view.navigator; import device.ui.controls; PageThumbnail { visible: false }", app, "inkProbeThumb");
            r.push("PageThumbnail yes"); t.destroy();
        } catch (e2) { r.push("PageThumbnail no"); }
        var f = app.findNavigator();
        if (f) { app.xNav = f.nav; app.xNavFrom = f.from; }
        r.push("windowNavigator " + (f ? "yes (" + f.from + ")" : "no"));
        app.xochitlProbe = r.join("; ");
        console.log("Ink probe: " + app.xochitlProbe);
    }
    // A JS library keeps its state for as long as xochitl's QML engine lives, so a reopened Ink may find the
    // last one's bookkeeping: its requests went to a helper that is gone, and its "asked" marks would hide slips.
    Component.onCompleted: {
        S.pending = {}; S.relAsked = {};
        if (S.place && Date.now() - S.place.at < app.keepPlaceMs) app.restorePlace(S.place);
        S.place = null;
        Qt.callLater(app.probeXochitl);   // after the host has set us up, so the walk sees the whole window
    }

    // ---- turning to a page: Ink keeps your place, opens the page in xochitl and closes; reopened within
    // half an hour it comes back where you were (only if xochitl keeps the engine's JS state, which it should)
    readonly property int keepPlaceMs: 30 * 60 * 1000
    property int resumeSheet: 0
    function canOpenRow(r) { return app.canOpen && !!r && !!r.doc && r.n > 0; }
    function openPage(r) {
        if (!app.canOpenRow(r)) return;
        var e = null;
        try { e = app.xLib.entryForId(r.doc); } catch (x) { e = null; }
        if (!e) { app.note = "That notebook isn\u2019t on this tablet any more."; return; }
        if (e.archived) { app.note = "Download \u201c" + e.visibleName + "\u201d to this tablet first, then turn to the page."; return; }
        S.place = { at: Date.now(), screen: app.screen, word: app.word, back: app.back, prevWord: app.prevWord, entry: app.entry,
                    letter: app.letter, indexSheet: app.indexSheet, sheet: app.sheet, catSheet: app.catSheet, head: app.head };
        var args = ({});
        args.documentId = r.doc; args.openedFrom = "Ocotillo Ink"; args.page = r.n - 1;
        try { app.xNav.open("legacydevice/window/main", args); }
        catch (x2) { S.place = null; app.note = "Ink couldn\u2019t open the page from here."; console.log("Ink open: failed, " + x2); return; }
        console.log("Ink open: page " + r.n + " (" + app.xNavFrom + ")");
        closeTimer.start();
    }
    Timer { id: closeTimer; interval: 250; onTriggered: app.close() }
    function restorePlace(p) {
        app.screen = p.screen; app.word = p.word || ""; app.back = p.back || "index"; app.prevWord = p.prevWord || "";
        app.entry = p.entry || null; app.letter = p.letter || ""; app.indexSheet = p.indexSheet || 0;
        app.catSheet = p.catSheet || 0; app.resumeSheet = p.sheet || 0; app.head = p.head || null;
    }
    // the first screen, once the helper answers: where Ink was left, or the index
    function resume() {
        if (app.screen === "entry" && app.entry) app.show("entry", app.entry);
        else app.show(app.screen, app.word);
    }

    // ---- look: e-ink greys for chrome, ochre only as a wash under ink
    readonly property real u: width / 1620
    readonly property color ink: "#000000"
    readonly property color g3: "#555555"
    readonly property color hair: "#555555"
    readonly property color wash: "#ecd193"
    readonly property string serif: fReg.name || "serif"
    FontLoader { id: fReg; source: "fonts/EBGaramond-400-normal.ttf" }
    FontLoader { source: "fonts/EBGaramond-400-italic.ttf" }
    FontLoader { source: "fonts/EBGaramond-600-normal.ttf" }

    // ---- state (never mutate var properties in place on xochitl: always assign a new value)
    property bool ready: false
    property int pings: 0
    property string screen: "index"        // index | loose | contents | heads | almanac | errata | catalog | concordance | concept | entry | head
    property string back: "index"          // where ‹ goes from the concordance
    property string prevWord: ""           // where ‹ goes from a concept page, if it came from a word
    property var concept: null             // the helper's concept header, for this screen
    property var related: ({})             // pageId -> its best related page (or null)
    // cf. slips (related pages) are research: off in Ink 1.0, so no "related" requests and no slips are drawn.
    // Concept pages and abbreviation-aware search stay on; they never suggest a link by themselves.
    property bool linking: false
    // Heads, the Almanac and Catalog cards are research too: their tabs are hidden in Ink 1.0 (the code stays).
    property bool research: false
    readonly property var tabs: app.research
        ? [["index", "Index"], ["loose", "Loose ends"], ["contents", "Contents"], ["heads", "Heads"], ["almanac", "Almanac"], ["errata", "Errata"], ["catalog", "Catalog"]]
        : [["index", "Index"], ["loose", "Loose ends"], ["contents", "Contents"], ["errata", "Errata"]]
    property string word: ""
    property var rows: []                  // current list
    property var strips: ({})              // "page:line" -> strip reply
    property int sheet: 0                  // e-ink pages instead of scrolling
    readonly property int perSheet: 8
    property bool busy: true
    property bool cfGone: false            // the two pages on a cf. view were marked "not related"
    property string note: ""
    property var status: null
    // the Register: its header (letters, notebooks with sigla), the letter on show, its entries and sheets
    property var regHead: null
    property string letter: ""
    property var entries: []
    property var regSheets: []             // [[start, mid, end], ...]: entries in the left and right columns
    property int indexSheet: 0
    property var entry: null               // a heading or pair entry shown as its cuttings
    property bool regAll: true             // the whole index flows across letters (up to regAllMax entries), else a letter at a time
    readonly property int regAllMax: 1500
    readonly property int colCap: 1400     // a column's height for entries, in canvas pixels
    // the catalog: a card for each notebook, six to a sheet
    property var cards: []
    property int catSheet: 0
    property int catMark: -2               // the card a "see also" just turned to
    readonly property int perCards: 6
    // heads: the list's header (the library's first and last written day) and the head on show
    property var headsHead: null
    property var echoes: []                // lines from pages written this week in earlier years (shown under Heads)
    property int today: 0                  // a day number to stand in for today (the simulator's), else the clock's
    property var head: null
    // the almanac: its header (year, years, pages, the fullest month's pages) and twelve months
    property var almanac: null
    property var months: []
    property int almYear: 0

    // =========================================================== backend
    AppLoad {
        id: backend
        applicationID: "ocotillo-ink"
        onMessageReceived: (type, contents) => app.fromBackend(type, contents)
    }
    function request(args, done) {
        S.seq++;
        var id = "r" + S.seq;
        S.pending[id] = { out: "", done: done };
        backend.sendMessage(1, id + "\n" + args.join("\n"));
    }
    function fromBackend(type, contents) {
        var nl = contents.indexOf("\n"); if (nl < 0) return;
        var id = contents.slice(0, nl), body = contents.slice(nl + 1), p = S.pending[id];
        if (!p) return;
        if (type === 2) { p.out += body; return; }
        if (type !== 3) return;
        delete S.pending[id];
        var lines = p.out.split("\n").filter(function (l) { return l.length > 0; }), out = [];
        for (var i = 0; i < lines.length; i++) { try { out.push(JSON.parse(lines[i])); } catch (e) {} }
        if (p.done) p.done(parseInt(body, 10), out);
    }
    // AppLoad drops messages sent before the backend connects, so knock until it answers.
    Timer {
        id: pingTimer
        interval: 700; repeat: true; running: true; triggeredOnStart: true
        onTriggered: {
            if (app.ready) { stop(); return; }
            if (++app.pings > 30) { stop(); app.busy = false; app.note = "The Ink helper didn’t start. Close Ink and open it again."; return; }
            app.request(["ping"], function () {
                if (app.ready) return;
                app.ready = true; pingTimer.stop();
                app.request(["status"], function (rc, out) { app.status = out.length ? out[0] : null; });
                app.resume();
            });
        }
    }

    // =========================================================== navigation
    function show(name, arg) {
        if ((name === "concordance" || name === "concept" || name === "entry" || name === "head") && app.isTab(app.screen)) app.back = app.screen;
        if (name === "head") { if (typeof arg === "object" && arg) app.head = arg; else if (!app.head || app.head.ref !== arg) app.head = null;
                               arg = app.head ? app.head.ref : arg; }
        if (name === "concept") app.prevWord = app.screen === "concordance" ? app.word : app.screen === "concept" ? app.prevWord : "";
        if (name === "entry") { app.entry = arg; arg = arg.term; }
        app.screen = name; app.word = arg || ""; app.sheet = 0; app.rows = []; app.busy = true; app.note = ""; app.concept = null; app.cfGone = false;
        if (name === "index") { app.loadIndex("", false); return; }
        if (name === "heads") {
            app.echoes = [];
            // three days make a head; a young library with few of those also gets the ones written on two
            var got = function (rc, out) {
                if (app.screen !== "heads") return;
                app.headsHead = rc === 0 && out.length ? out[0] : null; app.rows = rc === 0 ? out.slice(1) : []; app.busy = false; app.resumeAt();
                if (!app.rows.length) app.note = "No heads yet. A word or an idea becomes a head once you have written about it on two different days, two weeks apart.";
            };
            app.request(["heads"], function (rc, out) {
                if (app.screen !== "heads") return;
                if (rc === 0 && out.length && out[0].heads < 6) app.request(["heads", "2"], got);
                else got(rc, out);
            });
            app.request(["echoes", String(app.today || Math.floor(Date.now() / 86400000)), "1"], function (rc, out) {
                if (app.screen !== "heads") return;
                app.echoes = rc === 0 ? out.slice(1) : []; app.fetchStrips(app.echoes);
            });
            return;
        }
        if (name === "almanac") {
            if (arg) app.almYear = parseInt(arg, 10) || 0;
            app.request(app.almYear ? ["almanac", String(app.almYear)] : ["almanac"], function (rc, out) {
                if (app.screen !== "almanac") return;
                app.almanac = rc === 0 && out.length ? out[0] : null; app.months = rc === 0 ? out.slice(1) : []; app.busy = false;
                if (app.almanac) app.almYear = app.almanac.year;
                if (!app.almanac || !app.almanac.pages) app.note = "No dated pages yet. The almanac fills in from the dates your pages carry.";
            });
            return;
        }
        if (name === "head") {   // every line on one head, oldest first, each with its page's date
            var ref = String(arg), hw = ref;
            app.request(ref.charAt(0) === "c" ? ["concept", ref.slice(2)] : ["concordance", ref.slice(2)], function (rc, out) {
                if (app.screen !== "head" || app.word !== hw) return;
                var rows = out;
                if (ref.charAt(0) === "c") { app.concept = out.length ? out[0] : null; rows = out.slice(1); }
                rows = rows.slice().sort(function (a, b) { return (a.t || 9e15) - (b.t || 9e15) || (a.n - b.n) || (a.line - b.line); });
                app.rows = rows; app.busy = false; app.resumeAt();
                if (!rows.length) app.note = "Nothing written under this yet.";
                app.loadStrips();
            });
            return;
        }
        if (name === "catalog") {
            app.request(["catalog"], function (rc, out) {
                if (app.screen !== "catalog") return;
                app.cards = rc === 0 ? out : []; app.busy = false;
                app.catSheet = Math.max(0, Math.min(app.catSheet, Math.ceil(app.cards.length / app.perCards) - 1));
                if (!app.cards.length) app.note = "No notebooks read yet. Cards appear here once the reader has read a few pages.";
            });
            return;
        }
        if (name === "entry") {   // a heading or word pair: its cuttings, straight from the entry's locators
            var docs = app.regHead ? app.regHead.docs : [];
            app.rows = (app.entry.loc || []).map(function (l) {
                return { page: l.page, line: l.line, n: l.n, doc: l.doc || (docs[l.d] ? docs[l.d].doc : ""),
                         title: l.title !== undefined ? l.title : docs[l.d] ? docs[l.d].title : "" };
            });
            app.busy = false; app.resumeAt(); app.loadStrips(); return;
        }
        var args = name === "loose" ? ["loose_ends"] : name === "contents" ? ["contents"] : name === "errata" ? ["errata"]
                 : name === "concept" ? ["concept", app.word] : ["concordance", app.word];
        var w = app.word;
        app.request(args, function (rc, out) {
            if (app.screen !== name || app.word !== w) return;
            var rows = out;
            if (name === "concept") { app.concept = out.length ? out[0] : null; rows = out.slice(1); }
            app.rows = rows; app.busy = false; app.resumeAt();
            if (!rows.length) app.note = name === "loose" ? "Nothing open. Every box you drew is ticked or struck through."
                                     : name === "contents" ? "No headings yet. Underline a line in any notebook and it appears here."
                                     : name === "concept" ? "Nothing written under this yet."
                                     : name === "errata" ? "No likely misreadings. When the reader slips on a word you wrote correctly elsewhere, it appears here."
                                     : "“" + app.word + "” isn’t in the index yet.";
            app.loadStrips();
            // the same idea under other words, for the line under a concordance's summary
            if (name === "concordance" && rows.length)
                app.request(["concept", app.shownWord()], function (rc2, o2) {
                    if (app.screen === "concordance" && app.word === w && rc2 === 0 && o2.length) app.concept = o2[0];
                });
        });
    }
    // ---- the Register
    // A small index (most libraries) is loaded whole and flows from letter to letter like a book's; a
    // letter tab turns to the sheet where that letter starts. A very large one is served a letter at a time.
    function loadIndex(L, atEnd) {
        app.busy = true;
        app.request(["register"], function (rc, out) {
            if (app.screen !== "index") return;
            app.regHead = rc === 0 && out.length ? out[0] : null;
            var ls = app.regHead ? Object.keys(app.regHead.letters) : [];
            if (!ls.length) { app.entries = []; app.regSheets = []; app.busy = false;
                              app.note = "Nothing to index yet. Words appear here once the reader has read a few pages."; return; }
            app.regAll = app.regHead.entries <= app.regAllMax;
            if (app.regAll) {
                app.request(["register", "all"], function (rc2, out2) {
                    if (app.screen !== "index") return;
                    var es = out2.slice(1), sheets = app.pack(es), at = app.indexSheet;
                    if (L) for (var k = 0; k < sheets.length; k++) if (es.slice(sheets[k][0], sheets[k][2]).some(function (e) { return e.L === L; })) { at = k; break; }
                    app.entries = es; app.regSheets = sheets;
                    app.indexSheet = Math.max(0, Math.min(at, sheets.length - 1));
                    app.letter = es.length ? es[sheets[app.indexSheet][0]].L : "";
                    app.busy = false;
                });
                return;
            }
            var want = L && app.regHead.letters[L] ? L : app.letter && app.regHead.letters[app.letter] ? app.letter : ls[0];
            app.request(["register", want], function (rc2, out2) {
                if (app.screen !== "index") return;
                var sheets = app.pack(out2), keep = want === app.letter && !L;
                app.letter = want; app.entries = out2; app.regSheets = sheets;
                app.indexSheet = atEnd ? sheets.length - 1 : keep ? Math.min(app.indexSheet, sheets.length - 1) : 0;
                app.busy = false;
            });
        });
    }
    function plainLen(s) { return String(s).replace(/<[^>]+>/g, "").replace(/&[a-z]+;/g, "x").length; }
    // estimated height of an entry in a 670-pixel column (EB Garamond: about 46 characters a line at 30 px)
    function entryHeight(e) {
        var h = Math.ceil(app.plainLen(app.entryText(e)) / 44) * 40 + 12;
        if (e.also && e.also.length) h += Math.ceil(app.plainLen("see also " + e.also.join(", ")) / 50) * 33;
        return h;
    }
    function pack(es) {
        var sheets = [], col = 0, used = 0, start = 0, mid = -1;
        for (var i = 0; i < es.length; i++) {
            var h = app.entryHeight(es[i]) + (i === 0 || es[i].L !== es[i - 1].L ? 64 : 0);
            if (used + h > app.colCap && used > 0) {
                if (col === 0) { mid = i; col = 1; }
                else { sheets.push([start, mid, i]); start = i; col = 0; mid = -1; }
                used = 0;
            }
            used += h;
        }
        sheets.push([start, mid < 0 ? es.length : mid, es.length]);
        return sheets;
    }
    // "Wards 1, 4–6; Adv’26 5†": notebooks by siglum, runs of three or more pages as a range, bold where
    // the word sits in a heading, a dagger where every reading of it on that page was a guess
    function locText(e) {
        var docs = app.regHead ? app.regHead.docs : [], locs = e.loc || [], out = [], nums = [], cur = -1;
        function flush() { if (cur >= 0) out.push(app.esc(docs[cur] ? docs[cur].sig : "?") + (nums.length ? "\u00a0" + nums.join(", ") : "")); }
        for (var i = 0; i < locs.length;) {
            var l = locs[i], j = i;
            if (l.d !== cur) { flush(); cur = l.d; nums = []; }
            while (j + 1 < locs.length && locs[j + 1].d === l.d && locs[j + 1].n === locs[j].n + 1 && !!locs[j + 1].h === !!l.h && !!locs[j + 1].u === !!l.u) j++;
            if (j < i + 2) j = i;
            var s = l.n ? (j > i ? l.n + "\u2013" + locs[j].n : String(l.n)) : "";
            if (s && l.h) s = "<b>" + s + "</b>";
            if (l.u) s += "<font color=\"#9a7230\">\u2020</font>";
            if (s) nums.push(s);
            i = j + 1;
        }
        flush();
        return out.join("; ") + (e.more ? "; <i>and " + e.more + " more</i>" : "");
    }
    function entryText(e) {
        if (e.kind === "see") return app.esc(e.term) + ", <i>see</i> " + app.esc((e.see || []).join("; "));
        return app.esc(e.term) + ", " + app.locText(e);
    }
    function openEntry(e) {
        if (e.kind === "word") app.show("concordance", e.key);
        else if (e.kind === "concept") app.show("concept", e.cid);
        else if (e.kind === "see") app.show("concept", e.cid[0]);
        else app.show("entry", e);
    }
    // a see-also name: "c:<cid>" opens that concept's page, "w:<key>" that word's concordance
    function openAlso(ref) {
        var r = String(ref), k = r.slice(2);
        if (r.charAt(0) === "c") app.show("concept", k);
        else if (r.charAt(0) === "w") app.show("concordance", k);
    }
    function sheetCol(c) {
        var s = app.regSheets[app.indexSheet]; if (!s) return [];
        return c === 0 ? app.entries.slice(s[0], s[1]) : app.entries.slice(s[1], s[2]);
    }
    function letters() { return app.regHead ? Object.keys(app.regHead.letters) : []; }
    // a letter heading above the first entry of each letter
    function letterBreak(c, i) {
        var s = app.regSheets[app.indexSheet]; if (!s) return false;
        var k = (c === 0 ? s[0] : s[1]) + i;
        return k === 0 || (app.entries[k] && app.entries[k - 1] && app.entries[k].L !== app.entries[k - 1].L);
    }
    function sheetLetters() {
        var on = {}; app.sheetCol(0).concat(app.sheetCol(1)).forEach(function (e) { on[e.L] = true; }); return on;
    }
    function turnIndex(d) {
        var t = app.indexSheet + d, ls = app.letters(), k = ls.indexOf(app.letter);
        if (t >= 0 && t < app.regSheets.length) {
            app.indexSheet = t;
            if (app.regAll) app.letter = app.entries[app.regSheets[t][0]].L;
            return;
        }
        if (app.regAll) return;
        if (d > 0 && k + 1 < ls.length) app.loadIndex(ls[k + 1], false);
        if (d < 0 && k > 0) app.loadIndex(ls[k - 1], true);
    }
    // the sigla on this sheet, spelled out
    function sigKey() {
        if (!app.regHead) return "";
        var used = {}, out = [];
        app.sheetCol(0).concat(app.sheetCol(1)).forEach(function (e) { (e.loc || []).forEach(function (l) { used[l.d] = true; }); });
        var unsure = app.sheetCol(0).concat(app.sheetCol(1)).some(function (e) { return (e.loc || []).some(function (l) { return l.u; }); });
        app.regHead.docs.forEach(function (d) { if (used[d.d]) out.push("<i>" + app.esc(d.sig) + "</i>\u00a0" + app.esc(d.title)); });
        return out.join(" · ") + (unsure ? ".  <font color=\"#9a7230\">\u2020</font> the reader was unsure of the word; the ink decides." : "");
    }
    // the ink of each row's line, asked for once
    function fetchStrips(rows) {
        rows.forEach(function (r) {
            var key = r.page + ":" + r.line;
            if (app.strips[key] !== undefined) return;
            app.request(["strip", r.page, String(r.line)], function (rc, out) {
                var s = Object.assign({}, app.strips);
                s[key] = rc === 0 && out.length ? { bbox: out[0].bbox, words: out[0].words, strokes: out.slice(1) } : null;
                app.strips = s;
            });
        });
    }
    function loadStrips() {
        if (app.screen === "heads") return;
        var vis = app.rows.slice(app.sheet * app.perSheet, (app.sheet + 1) * app.perSheet);
        app.fetchStrips(vis);
        if (app.linking) vis.forEach(function (r) {
            if (S.relAsked[r.page]) return;
            S.relAsked[r.page] = true;
            app.request(["related", r.page, "1"], function (rc, out) {
                var m = Object.assign({}, app.related);
                m[r.page] = rc === 0 && out.length ? out[0] : null;
                app.related = m;
            });
        });
    }
    // other written forms of the concordance word's idea, when this form was itself read as that idea
    function alsoForms() {
        var c = app.concept; if (app.screen !== "concordance" || !c || !c.forms) return [];
        var seen = false, other = [];
        c.forms.forEach(function (f) { if (f.form === c.query) seen = true; else other.push(f.text); });
        return seen ? other : [];
    }
    function isTab(n) { return n === "index" || n === "loose" || n === "contents" || n === "heads" || n === "almanac" || n === "errata" || n === "catalog"; }
    function backLabel() { return app.back === "index" ? "Index" : app.back === "loose" ? "Loose ends" : app.back === "contents" ? "Contents" : app.back === "catalog" ? "Catalog" : app.back === "heads" ? "Heads" : app.back === "almanac" ? "Almanac" : "Errata"; }
    // ---- catalog cards
    // "Jan 4 – Dec 2, 2026.  7 pp.": when the notebook was written, and its extent, as a card's imprint gives them
    function cardImprint(c) {
        var a = c.first ? new Date(c.first) : null, b = c.last ? new Date(c.last) : null, d = "";
        if (a && b) {
            if (Qt.formatDate(a, "yyyyMMdd") === Qt.formatDate(b, "yyyyMMdd")) d = Qt.formatDate(b, "MMM d, yyyy");
            else if (a.getFullYear() === b.getFullYear()) d = Qt.formatDate(a, "MMM d") + " \u2013 " + Qt.formatDate(b, "MMM d, yyyy");
            else d = Qt.formatDate(a, "MMM d, yyyy") + " \u2013 " + Qt.formatDate(b, "MMM d, yyyy");
        }
        var ext = c.pages ? (c.pages === 1 ? "1 p." : c.pages + " pp.") : "";
        if (c.unread) ext += c.pages ? "  " + c.unread + " not yet read." : "Not yet read: " + app.plural(c.unread, "page", "pages") + ".";
        return (d ? d + ".  " : "") + ext;
    }
    function upperFirst(t) { t = String(t); return t.charAt(0).toUpperCase() + t.slice(1); }
    // a heading on a card opens as its cutting; a "see also" turns to that notebook's card
    function openCardHead(c, h) {
        app.show("entry", { kind: "heading", term: h.t, pages: 1, loc: [{ d: c.d, doc: c.doc, n: h.n, page: h.page, line: h.line, title: c.title }] });
    }
    function cardTitle(d) { for (var i = 0; i < app.cards.length; i++) if (app.cards[i].d === d) return app.cardName(app.cards[i]); return ""; }
    function cardName(c) { return c.title || c.sig || "Untitled notebook"; }
    function turnToCard(d) {
        for (var i = 0; i < app.cards.length; i++) if (app.cards[i].d === d) { app.catSheet = Math.floor(i / app.perCards); app.catMark = d; return; }
    }
    function esc(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
    function slipFor(row) {
        if (!app.linking) return null;
        if (app.screen === "errata" || (app.screen === "entry" && app.entry && app.entry.kind === "cf")) return null;
        var r = app.related[row.page];
        if (r && app.screen === "loose" && row.carried > 0 && r.same_notebook) return null;   // "carried since" already says it
        return r && r.slip && r.here_line === row.line ? r : null;
    }
    // on the two lines of a cf. slip, a wash under the words they share (or the concept's written forms)
    function cfWash(strip) {
        var e = app.entry; if (!strip || !strip.words || !e) return [];
        var key = function (t) { return String(t).toLowerCase().replace(/[^a-z0-9]+/g, ""); }, want = {};
        (e.why === "concept" ? (e.here + " " + e.there).split(/\s+/) : e.words).forEach(function (w) { if (key(w)) want[key(w)] = true; });
        return strip.words.filter(function (w) { return want[key(w.text)] || want[key(w.text).replace(/s$/, "")]; }).map(function (w) { return w.bbox; });
    }
    // "Not related" on a cf. view: the helper keeps the mark (yours.db) and never offers this pair again; Undo takes it back
    function markUnrelated(on) {
        var e = app.entry; if (!e || e.kind !== "cf" || !e.loc || e.loc.length < 2) return;
        var a = e.loc[0].page, b = e.loc[1].page;
        app.request([on ? "unlink" : "relink", a, b], function (rc, out) {
            if (rc !== 0) return;
            app.cfGone = on;
            var m = Object.assign({}, app.related); delete m[a]; delete m[b]; app.related = m;
            S.relAsked[a] = false; S.relAsked[b] = false;
        });
    }
    // a cf. slip opens the two lines together: this row, and the row on the other page that shares its idea
    function followSlip(r, row) {
        app.show("entry", { kind: "cf", term: r.why === "concept" ? r.name : r.words.join(", "), why: r.why, pages: 2,
                            here: r.here || "", there: r.there || "", words: r.words || [],
                            loc: [{ page: row.page, line: row.line, n: row.n, doc: row.doc || "", title: row.title || "" },
                                  { page: r.page, line: r.line, n: r.n, doc: r.doc || "", title: r.title || "" }] });
    }
    // a restored place turns back to the sheet it was on, once its rows are in
    function resumeAt() {
        if (app.resumeSheet <= 0) return;
        app.sheet = Math.max(0, Math.min(app.resumeSheet, Math.ceil(app.rows.length / app.perSheet) - 1)); app.resumeSheet = 0;
    }
    function turn(d) {
        var n = Math.ceil(app.rows.length / app.perSheet);
        var t = Math.max(0, Math.min(n - 1, app.sheet + d));
        if (t !== app.sheet) { app.sheet = t; app.loadStrips(); }
    }
    // the word as you most often wrote it (the index matches on a folded form: lower case, no plural -s)
    function shownWord() {
        var c = {}, best = app.word, bn = 0;
        app.rows.forEach(function (r) {
            var t = (r.text || "").replace(/^[.,;:!?()\[\]"']+|[.,;:!?()\[\]"']+$/g, "");
            c[t] = (c[t] || 0) + 1; if (c[t] > bn) { bn = c[t]; best = t; }
        });
        return best;
    }
    // "Mar 8", or "Mar 8, 2026" when the year matters; days are page dates in ms
    function dayText(t, withYear) { return t ? Qt.formatDate(new Date(t), withYear ? "MMM d, yyyy" : "MMM d") : ""; }
    function dayRange(a, b) {
        var da = new Date(a), db = new Date(b);
        return da.getFullYear() === db.getFullYear() ? "from " + app.dayText(a, false) + " to " + app.dayText(b, true)
                                                     : "from " + app.dayText(a, true) + " to " + app.dayText(b, true);
    }
    // a head's day on the library's own scale, 0 to 1
    function dayAt(d) {
        var h = app.headsHead; if (!h || h.to <= h.from) return 0.5;
        return (d - h.from) / (h.to - h.from);
    }
    function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
    function summary() {
        if (app.screen === "concordance") {
            var books = {}; app.rows.forEach(function (r) { books[r.title] = 1; });
            var nb = Object.keys(books).length;
            return app.rows.length ? (app.plural(app.rows.length, "time", "times") + ", in " + app.plural(nb, "notebook", "notebooks") + ".") : "";
        }
        if (app.screen === "concept") {
            var c = app.concept; if (!c || !app.rows.length) return "";
            var f = (c.forms || []).map(function (x) { return x.text; });
            return app.plural(app.rows.length, "place", "places") + ", in " + app.plural(c.notebooks, "notebook", "notebooks")
                 + (f.length > 1 ? ", written " + (f.length > 5 ? f.slice(0, 5).join(", ") + "…" : f.slice(0, -1).join(", ") + " and " + f[f.length - 1]) : "") + ".";
        }
        if (app.screen === "index") {
            var r = app.regHead; if (!r) return "";
            return "Everything you have written, indexed: " + app.plural(r.entries, "entry", "entries")
                 + (app.status ? " from " + app.plural(app.status.pages, "page", "pages") : "") + ". Tap an entry to see the ink.";
        }
        if (app.screen === "entry") {
            var e = app.entry; if (!e) return "";
            if (e.kind === "cf") return e.why === "concept"
                ? (e.here && e.there && e.here.toLowerCase() !== e.there.toLowerCase() ? "One idea on two pages: written “" + e.here + "” here and “" + e.there + "” there."
                                                                                       : "One idea on two pages.")
                : "Two pages that share " + e.words.map(function (w) { return "“" + w + "”"; }).join(e.words.length > 2 ? ", " : " and ") + ".";
            return e.kind === "pair" ? "Written side by side on " + app.plural(e.pages, "page", "pages") + "."
                                     : "Underlined on " + app.plural(e.pages, "page", "pages") + ".";
        }
        if (app.screen === "almanac") {
            var a = app.almanac; if (!a || !a.pages) return "";
            return a.year + ", month by month: under each, the subjects most its own. Tap one to see the ink.";
        }
        if (app.screen === "heads") return app.rows.length ? app.plural(app.rows.length, "subject", "subjects") + " you came back to, on " + (app.headsHead && app.headsHead.min_days === 2 ? "two" : "three")
                                                             + " or more days at least two weeks apart. Tap one for every line on it." : "";
        if (app.screen === "head") {
            var h = app.head; if (!app.rows.length) return "";
            return (h ? "Written on " + app.plural(h.days, "day", "days") + ", " + app.dayRange(h.first, h.last) + ". " : "") + "Oldest first.";
        }
        if (app.screen === "errata") return app.rows.length ? app.plural(app.rows.length, "place", "places") + " where the reader may have slipped. Your ink is never changed." : "";
        if (app.screen === "catalog") return app.cards.length ? "A card for each of your " + app.plural(app.cards.length, "notebook", "notebooks") + ", as a library would file it." : "";
        if (app.screen === "loose") {
            if (!app.rows.length) return "";
            var carried = app.rows.filter(function (r) { return r.carried > 0; }).length;
            return app.plural(app.rows.length, "box", "boxes") + " still open" + (carried ? ", " + carried + " carried from earlier pages" : "")
                 + ". Tick them in the notebook; this page only reads.";
        }
        return app.rows.length ? app.plural(app.rows.length, "heading", "headings") + ", from the lines you underlined." : "";
    }

    // =========================================================== page
    Item {
        id: canvas
        width: 1620; height: app.height / app.u
        scale: app.u; transformOrigin: Item.TopLeft

        // header: back link or tabs, and a rule
        Text {
            x: 72; y: 62; visible: app.screen === "concordance" || app.screen === "concept" || app.screen === "entry" || app.screen === "head"
            text: "‹  " + (app.screen === "concept" && app.prevWord ? app.prevWord : app.backLabel())
            font.family: app.serif; font.pixelSize: 32; color: app.ink
            MouseArea { anchors.fill: parent; anchors.margins: -24
                        onClicked: app.screen === "concept" && app.prevWord ? app.show("concordance", app.prevWord) : app.show(app.back) }
        }
        Row {
            x: 72; y: 52; spacing: 20; visible: app.isTab(app.screen)
            Repeater {
                model: app.tabs
                delegate: Rectangle {
                    property bool on: app.screen === modelData[0]
                    height: 64; width: pt.implicitWidth + 64; radius: 32
                    color: on ? app.ink : "white"; border.color: app.ink; border.width: 2
                    Text { id: pt; anchors.centerIn: parent; text: modelData[1]; font.family: app.serif; font.pixelSize: 30; color: parent.on ? "white" : app.ink }
                    MouseArea { anchors.fill: parent; onClicked: app.show(modelData[0]) }
                }
            }
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 72; y: 66
            text: "INK"; font.family: app.serif; font.pixelSize: 26; font.letterSpacing: 7; color: app.g3
            MouseArea { anchors.fill: parent; anchors.margins: -24; onClicked: app.close() }
        }
        Rectangle { y: 148; x: 72; width: 1476; height: 2; color: app.ink }

        // title block
        Text {
            x: 72; y: 182
            text: app.screen === "index" ? "Index" : app.screen === "loose" ? "Loose ends" : app.screen === "contents" ? "Contents" : app.screen === "errata" ? "Errata" : app.screen === "catalog" ? "Catalog" : app.screen === "heads" ? "Heads" : app.screen === "almanac" ? "Almanac"
                : app.screen === "head" ? (app.head ? app.upperFirst(app.head.term) : app.concept ? app.concept.name : "")
                : app.screen === "concept" ? (app.concept ? app.concept.name : "") : app.screen === "entry" ? app.word : app.shownWord()
            width: 1476; elide: Text.ElideRight
            font.family: app.serif; font.pixelSize: 96; font.italic: app.screen === "concordance" || app.screen === "concept" || app.screen === "entry" || app.screen === "head"; color: app.ink
        }
        Text {
            x: 76; y: 312; width: 1440; wrapMode: Text.WordWrap
            text: app.busy ? "Reading…" : (app.note || app.summary())
            font.family: app.serif; font.pixelSize: 34; font.italic: !!app.note; color: app.g3
        }
        Text {   // the same idea, other words: a way into the concept page
            x: 76; y: 352; width: 1440; elide: Text.ElideRight
            property var other: app.alsoForms()
            visible: !app.busy && other.length > 0
            text: app.concept ? "Also under “" + app.concept.name + "”: " + (other.length > 4 ? other.slice(0, 4).join(", ") + "…" : other.join(", ")) + "   ›" : ""
            font.family: app.serif; font.pixelSize: 28; font.italic: true; color: app.ink
            MouseArea { anchors.fill: parent; anchors.margins: -12; onClicked: app.show("concept", app.concept.concept) }
        }
        Text {   // on the two lines of a cf. slip: tell Ocotillo the link is wrong (quietly, and undoably)
            x: 402; y: 420 + Math.min(app.rows.length, app.perSheet) * 186 + 40; width: 1100
            visible: !app.busy && app.screen === "entry" && !!app.entry && app.entry.kind === "cf"
            textFormat: Text.StyledText
            text: app.cfGone ? "Noted: these two will not be suggested together again.   <u>Undo</u>" : "<u>Not related</u>"
            font.family: app.serif; font.pixelSize: 28; font.italic: true; color: app.cfGone ? app.g3 : app.ink
            MouseArea { anchors.fill: parent; anchors.margins: -12; onClicked: app.markUnrelated(!app.cfGone) }
        }
        Rectangle { x: 72; y: 400; width: 1476; height: 1; color: app.hair }

        // the Register: two columns of entries, and a thumb index of letters cut into the right edge
        Repeater {
            model: app.screen === "index" ? 2 : 0
            delegate: Column {
                id: regcol
                objectName: "regcol" + index
                property int colIndex: index
                x: index === 0 ? 72 : 790; y: 430; width: 670; spacing: 0
                Repeater {
                    model: app.sheetCol(index)
                    delegate: Column {
                        width: 670
                        property bool brk: app.letterBreak(regcol.colIndex, index)
                        Text {   // the letter, as a printed index sets it between groups
                            visible: parent.brk; height: visible ? 64 : 0; verticalAlignment: Text.AlignTop
                            text: modelData.L || ""; font.family: app.serif; font.pixelSize: 34; font.letterSpacing: 6; font.weight: Font.DemiBold; color: app.ink
                        }
                        Text {
                            width: 670; wrapMode: Text.WordWrap; textFormat: Text.StyledText
                            text: app.entryText(modelData)
                            font.family: app.serif; font.pixelSize: 30; color: app.ink
                            MouseArea { anchors.fill: parent; onClicked: app.openEntry(modelData) }
                        }
                        Flow {   // "see also": each name opens the entry it names
                            id: alsoFlow
                            objectName: "also"
                            property var ent: modelData
                            visible: !!(ent.also && ent.also.length); x: 34; width: 636; spacing: 7
                            Text { text: "see also"; font.family: app.serif; font.italic: true; font.pixelSize: 25; color: app.g3 }
                            Repeater {
                                model: alsoFlow.visible ? alsoFlow.ent.also.length : 0
                                delegate: Text {
                                    objectName: "alsoName"
                                    text: alsoFlow.ent.also[index] + (index < alsoFlow.ent.also.length - 1 ? "," : "")
                                    font.family: app.serif; font.italic: true; font.pixelSize: 25; color: app.g3
                                    MouseArea {
                                        anchors.fill: parent; anchors.margins: -8
                                        enabled: !!(alsoFlow.ent.ak && alsoFlow.ent.ak[index])
                                        onClicked: app.openAlso(alsoFlow.ent.ak[index])
                                    }
                                }
                            }
                        }
                        Item { width: 1; height: 12 }
                    }
                }
            }
        }
        Column {
            x: 1494; y: 420; spacing: 3; visible: app.screen === "index"
            Repeater {
                model: app.screen === "index" ? ((app.regHead && app.regHead.letters["#"]) ? ["#"] : []).concat("ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("")) : []
                delegate: Rectangle {
                    property bool has: !!(app.regHead && app.regHead.letters[modelData])
                    property bool on: app.regAll ? !!app.sheetLetters()[modelData] : app.letter === modelData
                    width: 72; height: 49; color: on ? app.ink : "white"
                    border.color: app.ink; border.width: has && !on ? 2 : 0
                    Text { anchors.centerIn: parent; text: modelData; font.family: app.serif; font.pixelSize: 28
                           color: parent.on ? "white" : parent.has ? app.ink : "#bbbbbb" }
                    MouseArea { anchors.fill: parent; enabled: parent.has; onClicked: app.loadIndex(modelData, false) }
                }
            }
        }

        // the cuttings
        // the catalog: a card for each notebook, laid out like a shelf list's cards
        Repeater {
            model: app.screen === "catalog" ? app.cards.slice(app.catSheet * app.perCards, (app.catSheet + 1) * app.perCards) : []
            delegate: Rectangle {
                id: card
                objectName: "card"
                property var c: modelData
                x: 72 + (index % 2) * 762; y: 428 + Math.floor(index / 2) * 488
                width: 714; height: 460; color: "white"; border.color: app.ink; border.width: app.catMark === c.d ? 5 : 2
                Text {   // the call number, in the card's left margin
                    x: 26; y: 34; width: 112; wrapMode: Text.WrapAnywhere; maximumLineCount: 2
                    text: card.c.sig || "\u2014"; font.family: app.serif; font.pixelSize: 24; color: app.g3
                }
                Text {
                    x: 150; y: 24; width: 536; elide: Text.ElideRight
                    text: app.cardName(card.c) + "."; font.family: app.serif; font.pixelSize: 32; color: app.ink
                }
                Rectangle { x: 24; y: 78; width: 666; height: 2; color: "#9a7230" }
                Text {
                    x: 150; y: 94; width: 536; elide: Text.ElideRight
                    text: app.cardImprint(card.c); font.family: app.serif; font.pixelSize: 26; color: app.g3
                }
                Column {   // the notes, set one under another, each cut off at its share of the card
                x: 150; y: 140; width: 536; spacing: 10
                Item {   // the contents note: the lines you underlined, in page order
                    objectName: "cardContents"
                    width: 536; height: Math.min(need, 114); clip: true
                    visible: !!(card.c.contents && card.c.contents.length)
                    property real need: cflow.height
                    Flow {
                        id: cflow
                        width: parent.width; spacing: 8
                        Text { text: "Contents:"; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink }
                        Repeater {
                            model: card.c.contents ? card.c.contents.length : 0
                            delegate: Text {
                                objectName: "cardHead"
                                property var h: card.c.contents[index]
                                width: Math.min(implicitWidth, 536); wrapMode: Text.WordWrap
                                text: h.t + (index < card.c.contents.length - 1 ? " \u2014" : card.c.headings > card.c.contents.length ? " \u2014 \u2026" : ".")
                                font.family: app.serif; font.pixelSize: 24; color: app.ink
                                MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: app.openCardHead(card.c, parent.h) }
                            }
                        }
                    }
                }
                Item {   // see also: the notebooks that share the most with this one
                    objectName: "cardAlso"
                    width: 536; height: Math.min(need, 36); clip: true
                    visible: !!(card.c.also && card.c.also.length)
                    property real need: aflow.height
                    Flow {
                        id: aflow
                        width: parent.width; spacing: 8
                        Text { text: "See also"; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink }
                        Repeater {
                            model: card.c.also ? card.c.also.length : 0
                            delegate: Text {
                                objectName: "cardSee"
                                property int d: card.c.also[index].d
                                text: app.cardTitle(d) + (index < card.c.also.length - 1 ? ";" : ".")
                                font.family: app.serif; font.pixelSize: 24; color: app.ink
                                MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: app.turnToCard(parent.d) }
                            }
                        }
                    }
                }
                Item {   // the tracings: numbered subjects, then the title, as a printed card ends
                    objectName: "cardTracings"
                    width: 536; height: Math.min(need, 80); clip: true
                    property real need: tflow.height
                    Flow {
                        id: tflow
                        width: parent.width; spacing: 14
                        Repeater {
                            model: card.c.subjects ? card.c.subjects.length : 0
                            delegate: Text {
                                objectName: "cardSubj"
                                property var sj: card.c.subjects[index]
                                text: (index + 1) + ". " + app.upperFirst(sj.t) + "."
                                font.family: app.serif; font.pixelSize: 24; color: app.ink
                                MouseArea { anchors.fill: parent; anchors.margins: -6; onClicked: app.openAlso(parent.sj.r) }
                            }
                        }
                        Text { text: "I. Title."; font.family: app.serif; font.pixelSize: 24; color: app.g3; visible: card.c.d >= 0 }
                    }
                }
                }
                Rectangle {   // the hole for the drawer's rod
                    anchors.horizontalCenter: parent.horizontalCenter; y: 406; width: 28; height: 28; radius: 14
                    color: "white"; border.color: app.ink; border.width: 2
                }
            }
        }
        Row {
            id: catTurner
            anchors.horizontalCenter: parent.horizontalCenter; y: canvas.height - 236; spacing: 60
            visible: app.screen === "catalog" && app.cards.length > app.perCards
            property int n: Math.ceil(app.cards.length / app.perCards)
            Text { text: "‹"; font.family: app.serif; font.pixelSize: 64; color: app.catSheet > 0 ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: { app.catMark = -2; app.catSheet = Math.max(0, app.catSheet - 1); } } }
            Text { y: 20; text: (app.catSheet + 1) + " of " + catTurner.n; font.family: app.serif; font.pixelSize: 30; color: app.g3 }
            Text { text: "›"; font.family: app.serif; font.pixelSize: 64; color: app.catSheet + 1 < catTurner.n ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: { app.catMark = -2; app.catSheet = Math.min(catTurner.n - 1, app.catSheet + 1); } } }
        }

        // Heads: a line each, its days drawn as ink ticks on the library's own scale, over a wash from its first day
        // to its last. Tap a head for every line on it.
        Column {
            x: 72; y: 412; width: 1476; visible: app.screen === "heads"
            Item {   // the scale: the library's first and last written days
                width: 1476; height: 40; visible: app.rows.length > 0 && !!app.headsHead
                Text { x: 720; y: 8; text: app.headsHead ? app.dayText(app.headsHead.from * 86400000, true) : ""
                       font.family: app.serif; font.italic: true; font.pixelSize: 22; color: app.g3 }
                Text { anchors.right: parent.right; y: 8; text: app.headsHead ? app.dayText(app.headsHead.to * 86400000, true) : ""
                       font.family: app.serif; font.italic: true; font.pixelSize: 22; color: app.g3 }
            }
            Repeater {
                model: app.screen === "heads" ? app.rows.slice(app.sheet * app.perSheet, (app.sheet + 1) * app.perSheet) : []
                delegate: Item {
                    id: headRow
                    objectName: "headRow"
                    width: 1476; height: 150
                    property var h: modelData
                    Text { objectName: "headTerm"; y: 22; width: 680; elide: Text.ElideRight; text: app.upperFirst(headRow.h.term)
                           font.family: app.serif; font.pixelSize: 46; color: app.ink }
                    Text { y: 90; width: 680; elide: Text.ElideRight
                           text: app.plural(headRow.h.days, "day", "days") + "  ·  " + app.plural(headRow.h.notebooks, "notebook", "notebooks")
                                 + "  ·  " + app.dayText(headRow.h.first, true) + " \u2013 " + app.dayText(headRow.h.last, true)
                           font.family: app.serif; font.pixelSize: 24; color: app.g3 }
                    Item {   // its days on the library's scale
                        id: days
                        x: 720; y: 44; width: 756; height: 60
                        property real a: app.dayAt(Math.floor(headRow.h.first / 86400000)) * width
                        property real b: app.dayAt(Math.floor(headRow.h.last / 86400000)) * width
                        Rectangle { y: 30; width: parent.width; height: 1; color: "#9a9a9a" }
                        Rectangle { x: days.a; y: 12; width: Math.max(4, days.b - days.a); height: 36; color: app.wash }
                        Repeater {
                            model: headRow.h.when || []
                            delegate: Rectangle { x: app.dayAt(modelData) * days.width - 1.5; y: 4; width: 3; height: 52; color: app.ink }
                        }
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#9a9a9a" }
                    MouseArea { anchors.fill: parent; onClicked: app.show("head", headRow.h) }
                }
            }
        }

        // an echo under the heads: one line from a page written this week in an earlier year, in its own ink
        Item {
            id: echo
            objectName: "echo"
            x: 72; width: 1476; height: 204
            y: 412 + (app.rows.length ? 40 + Math.min(app.rows.length, app.perSheet) * 150 : 0) + 34
            visible: app.screen === "heads" && !app.busy && app.sheet === 0 && !!e
            property var e: app.echoes.length ? app.echoes[0] : null
            property var strip: e ? app.strips[e.page + ":" + e.line] : undefined
            Text {
                objectName: "echoCaption"
                text: !echo.e ? "" : (echo.e.years === 1 ? "A year ago this week" : ["", "", "Two", "Three", "Four", "Five"][echo.e.years] + " years ago this week")
                font.family: app.serif; font.italic: true; font.pixelSize: 30; color: app.ink
            }
            Column {
                y: 56; width: 300; spacing: 6
                Text { width: 290; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                       text: echo.e ? (echo.e.title || "").toUpperCase() : ""; lineHeight: 1.15
                       font.family: app.serif; font.pixelSize: 22; font.letterSpacing: 5; color: app.ink }
                Text {
                    property bool live: app.canOpenRow(echo.e)
                    text: !echo.e || !echo.e.n ? "" : (live ? "turn to page " : "page ") + echo.e.n
                    font.family: app.serif; font.pixelSize: 28; color: live ? app.ink : app.g3
                    MouseArea { anchors.fill: parent; anchors.margins: -14; enabled: parent.live; onClicked: app.openPage(echo.e) }
                }
                Text { text: echo.e ? app.dayText(echo.e.t, true) : ""; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink }
            }
            InkStrip {
                objectName: "echoStrip"
                x: 330; y: 44; width: 1110; height: 158
                strip: echo.strip || null
                wash: []
                washColor: app.wash
                onWordTapped: (w) => app.show("concordance", w.n)
            }
            Text { x: 330; y: 100; visible: echo.strip === null; text: echo.e ? echo.e.text || "" : ""
                   font.family: app.serif; font.italic: true; font.pixelSize: 32; color: app.g3 }
        }

        // the Almanac: twelve months, three to a row, each with the subjects most its own. No counts or bars:
        // how much you wrote is not the point (07: no writing stats)
        Repeater {
            model: app.screen === "almanac" && !app.busy && app.almanac && app.almanac.pages ? app.months : []
            delegate: Item {
                id: month
                objectName: "almMonth"
                property var mo: modelData
                x: 72 + (index % 3) * 500; y: 424 + Math.floor(index / 3) * 352; width: 476; height: 340
                Rectangle { width: parent.width; height: 1; color: app.hair }
                Text { y: 18; text: Qt.locale("en_US").standaloneMonthName(month.mo.m - 1).toUpperCase()
                       font.family: app.serif; font.pixelSize: 24; font.letterSpacing: 5; color: month.mo.pages ? app.ink : "#9a9a9a" }
                Column {
                    y: 76; width: parent.width; spacing: 6
                    Repeater {
                        model: month.mo.subjects || []
                        delegate: Text {
                            objectName: "almSubject"
                            width: 476; elide: Text.ElideRight; text: app.upperFirst(modelData.t)
                            font.family: app.serif; font.italic: true; font.pixelSize: 31; color: app.ink
                            MouseArea { anchors.fill: parent; onClicked: app.openAlso(modelData.r) }
                        }
                    }
                }
            }
        }
        Row {   // the almanac turns by year
            id: almTurner
            anchors.horizontalCenter: parent.horizontalCenter; y: canvas.height - 236; spacing: 60
            visible: app.screen === "almanac" && !!app.almanac && ys.length > 1
            property var ys: app.almanac ? app.almanac.years || [] : []
            property int k: app.almanac ? ys.indexOf(app.almanac.year) : -1
            Text { text: "‹"; font.family: app.serif; font.pixelSize: 64; color: almTurner.k > 0 ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: if (almTurner.k > 0) app.show("almanac", String(almTurner.ys[almTurner.k - 1])) } }
            Text { objectName: "almYear"; y: 20; text: app.almanac ? String(app.almanac.year) : ""; font.family: app.serif; font.pixelSize: 30; color: app.g3 }
            Text { text: "›"; font.family: app.serif; font.pixelSize: 64; color: almTurner.k + 1 < almTurner.ys.length ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: if (almTurner.k + 1 < almTurner.ys.length) app.show("almanac", String(almTurner.ys[almTurner.k + 1])) } }
        }

        Column {
            x: 72; y: 420; width: 1476; visible: app.screen !== "index" && app.screen !== "catalog" && app.screen !== "heads" && app.screen !== "almanac"
            Repeater {
                model: app.rows.slice(app.sheet * app.perSheet, (app.sheet + 1) * app.perSheet)
                delegate: Item {
                    width: 1476; height: 186
                    property var strip: app.strips[modelData.page + ":" + modelData.line]
                    Column {
                        y: 30; width: 300; spacing: 6
                        Text { width: 290; wrapMode: Text.WordWrap; maximumLineCount: app.screen === "errata" ? 1 : 2; elide: Text.ElideRight
                               text: (modelData.title || "").toUpperCase(); lineHeight: 1.15
                               font.family: app.serif; font.pixelSize: 22; font.letterSpacing: 5; color: app.ink }
                        Text {   // "turn to page N" opens it in xochitl, when Ink's probe found the way in; else just where it is
                            objectName: "pageLabel"
                            property bool live: app.canOpenRow(modelData)
                            text: !modelData.n ? "" : (live ? "turn to page " : "page ") + modelData.n
                            font.family: app.serif; font.pixelSize: 28; color: live ? app.ink : app.g3
                            MouseArea { anchors.fill: parent; anchors.margins: -14; enabled: parent.live; onClicked: app.openPage(modelData) }
                        }
                        Text {   // on a head, when this page was written
                            visible: app.screen === "head" && !!modelData.t
                            text: visible ? app.dayText(modelData.t, true) : ""
                            font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink
                        }
                        Text {   // a task written again on later pages: one row, at its latest page
                            visible: app.screen === "loose" && modelData.carried > 0
                            text: visible ? "carried since " + Qt.formatDate(new Date(modelData.since), "MMM d") : ""
                            font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink
                        }
                        Text {   // errata: the reading, the way a printed errata leaf gives it
                            visible: app.screen === "errata" && !!modelData.suggest; width: 290; wrapMode: Text.WordWrap
                            textFormat: Text.StyledText
                            text: visible ? "for <i>" + app.esc(modelData.read) + "</i> " + (modelData.strong ? "read" : "perhaps") + " <i>" + app.esc(modelData.suggest) + "</i>" : ""
                            font.family: app.serif; font.pixelSize: 24; color: app.ink
                        }
                        Text {   // cf.: one page elsewhere that shares this row's idea
                            property var slip: app.slipFor(modelData)
                            visible: !!slip; width: 290; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                            text: slip ? "cf. " + slip.title + ", p. " + slip.n : ""
                            font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.ink
                            MouseArea { anchors.fill: parent; anchors.margins: -12; onClicked: app.followSlip(parent.slip, modelData) }
                        }
                    }
                    InkStrip {
                        objectName: "inkstrip"
                        x: 330; y: 14; width: 1110; height: 158
                        strip: parent.strip || null
                        wash: app.screen === "entry" && app.entry && app.entry.kind === "cf" ? app.cfWash(parent.strip) : modelData.boxes ? modelData.boxes : (app.screen === "concordance" || app.screen === "errata" || app.screen === "head") && modelData.bbox ? [modelData.bbox] : []
                        washColor: app.wash
                        onWordTapped: (w) => app.show("concordance", w.n)
                    }
                    Text {
                        x: 330; y: 70; visible: parent.strip === undefined
                        text: "…"; font.family: app.serif; font.pixelSize: 34; color: app.g3
                    }
                    Text {   // a row whose ink can't be placed (strokes moved since the cloud read it)
                        x: 330; y: 70; visible: parent.strip === null
                        text: modelData.text || ""; font.family: app.serif; font.italic: true; font.pixelSize: 32; color: app.g3
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#9a9a9a" }
                }
            }
        }

        // foot: sheet turner and a quiet line about where this comes from
        Row {   // the index turns like a book: past a letter's last sheet comes the next letter
            anchors.horizontalCenter: parent.horizontalCenter; y: canvas.height - 236; spacing: 60
            visible: app.screen === "index" && app.regSheets.length > 0
            property int k: app.letters().indexOf(app.letter)
            Text { text: "‹"; font.family: app.serif; font.pixelSize: 64; color: app.indexSheet > 0 || (!app.regAll && parent.k > 0) ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turnIndex(-1) } }
            Text { y: 20; text: app.regAll ? (app.indexSheet + 1) + " of " + app.regSheets.length
                                           : app.letter + (app.regSheets.length > 1 ? "  ·  " + (app.indexSheet + 1) + " of " + app.regSheets.length : "")
                   font.family: app.serif; font.pixelSize: 30; color: app.g3 }
            Text { text: "›"; font.family: app.serif; font.pixelSize: 64
                   color: app.indexSheet + 1 < app.regSheets.length || (!app.regAll && parent.k + 1 < app.letters().length) ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turnIndex(1) } }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: canvas.height - 230; spacing: 60
            visible: app.screen !== "index" && app.screen !== "catalog" && app.rows.length > app.perSheet
            Text { text: "‹"; font.family: app.serif; font.pixelSize: 64; color: app.sheet > 0 ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turn(-1) } }
            Text { y: 20; text: (app.sheet + 1) + " of " + Math.ceil(app.rows.length / app.perSheet); font.family: app.serif; font.pixelSize: 30; color: app.g3 }
            Text { text: "›"; font.family: app.serif; font.pixelSize: 64; color: (app.sheet + 1) * app.perSheet < app.rows.length ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turn(1) } }
        }
        Text {   // the index's key to its sigla, for the notebooks on this sheet
            x: 72; y: canvas.height - 140; width: 1476; wrapMode: Text.WordWrap; visible: app.screen === "index"
            maximumLineCount: 2; elide: Text.ElideRight
            textFormat: Text.StyledText; font.family: app.serif; font.pixelSize: 25; color: app.g3
            text: visible ? app.sigKey() : ""
        }
        Text {
            x: 72; y: canvas.height - 120; width: 1476; wrapMode: Text.WordWrap; visible: app.screen !== "index"
            font.family: app.serif; font.pixelSize: 26; color: app.g3
            text: (app.screen === "catalog" ? "Filed from your notebooks; nothing in them is changed. Tap a subject or a heading to see the ink."
                   : app.screen === "heads" ? "Dated by your pages: each tick is a day you wrote it, from your first page to your latest."
                   : app.screen === "almanac" ? "Dated by your pages. A month's subjects are the words and ideas you wrote then more than at any other time."
                                            : "Cut from your pages, from your own strokes. Tap any written word to see everywhere you wrote it.")
                  + (app.status ? "  ·  " + app.plural(app.status.pages, "page", "pages") + " read"
                     + (app.status.unread ? ", " + app.status.unread + " not read yet" : "") : "")
        }
    }
}
