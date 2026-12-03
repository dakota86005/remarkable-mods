// Ink: a research prototype of Ocotillo's first surfaces on top of the helper (ocohelper serve).
// Three pages, each a list of cuttings from your own pages, drawn from your strokes:
//   Loose ends  — rows that start with a drawn box you haven't ticked or struck through;
//   Contents    — rows holding an underlined word, notebook by notebook;
//   Concordance — every place a word was written. Tap any written word, anywhere, to get here.
//   Concept     — every place an idea was written, in any of its forms (MI, heart attack), from the
//                 helper's concept lexicon. Reached from a concordance ("Also under …") or a cf. slip.
//   Errata      — words the reader may have misread, "for metoprolo1 read metoprolol"; the ink never changes.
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
    property string screen: "loose"        // loose | contents | errata | concordance | concept
    property string back: "loose"          // where ‹ goes from the concordance
    property string prevWord: ""           // where ‹ goes from a concept page, if it came from a word
    property var concept: null             // the helper's concept header, for this screen
    property var related: ({})             // pageId -> its best related page (or null)
    property string word: ""
    property var rows: []                  // current list
    property var strips: ({})              // "page:line" -> strip reply
    property int sheet: 0                  // e-ink pages instead of scrolling
    readonly property int perSheet: 8
    property bool busy: true
    property string note: ""
    property var status: null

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
                app.show(app.screen, app.word);
            });
        }
    }

    // =========================================================== navigation
    function show(name, arg) {
        if ((name === "concordance" || name === "concept") && app.isTab(app.screen)) app.back = app.screen;
        if (name === "concept") app.prevWord = app.screen === "concordance" ? app.word : app.screen === "concept" ? app.prevWord : "";
        app.screen = name; app.word = arg || ""; app.sheet = 0; app.rows = []; app.busy = true; app.note = ""; app.concept = null;
        var args = name === "loose" ? ["loose_ends"] : name === "contents" ? ["contents"] : name === "errata" ? ["errata"]
                 : name === "concept" ? ["concept", app.word] : ["concordance", app.word];
        var w = app.word;
        app.request(args, function (rc, out) {
            if (app.screen !== name || app.word !== w) return;
            var rows = out;
            if (name === "concept") { app.concept = out.length ? out[0] : null; rows = out.slice(1); }
            app.rows = rows; app.busy = false;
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
    function loadStrips() {
        var vis = app.rows.slice(app.sheet * app.perSheet, (app.sheet + 1) * app.perSheet);
        vis.forEach(function (r) {
            var key = r.page + ":" + r.line;
            if (app.strips[key] !== undefined) return;
            app.request(["strip", r.page, String(r.line)], function (rc, out) {
                var s = Object.assign({}, app.strips);
                s[key] = rc === 0 && out.length ? { bbox: out[0].bbox, words: out[0].words, strokes: out.slice(1) } : null;
                app.strips = s;
            });
        });
        vis.forEach(function (r) {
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
    function isTab(n) { return n === "loose" || n === "contents" || n === "errata"; }
    function backLabel() { return app.back === "loose" ? "Loose ends" : app.back === "contents" ? "Contents" : "Errata"; }
    function esc(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
    function slipFor(row) {
        if (app.screen === "errata") return null;
        var r = app.related[row.page];
        return r && r.slip && r.here_line === row.line ? r : null;
    }
    function followSlip(r) {
        if (r.why === "concept") app.show("concept", r.concept); else app.show("concordance", r.words[0]);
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
        if (app.screen === "errata") return app.rows.length ? app.plural(app.rows.length, "place", "places") + " where the reader may have slipped. Your ink is never changed." : "";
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
            x: 72; y: 62; visible: app.screen === "concordance" || app.screen === "concept"
            text: "‹  " + (app.screen === "concept" && app.prevWord ? app.prevWord : app.backLabel())
            font.family: app.serif; font.pixelSize: 32; color: app.ink
            MouseArea { anchors.fill: parent; anchors.margins: -24
                        onClicked: app.screen === "concept" && app.prevWord ? app.show("concordance", app.prevWord) : app.show(app.back) }
        }
        Row {
            x: 72; y: 52; spacing: 20; visible: app.isTab(app.screen)
            Repeater {
                model: [["loose", "Loose ends"], ["contents", "Contents"], ["errata", "Errata"]]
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
            text: app.screen === "loose" ? "Loose ends" : app.screen === "contents" ? "Contents" : app.screen === "errata" ? "Errata"
                : app.screen === "concept" ? (app.concept ? app.concept.name : "") : app.shownWord()
            font.family: app.serif; font.pixelSize: 96; font.italic: app.screen === "concordance" || app.screen === "concept"; color: app.ink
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
        Rectangle { x: 72; y: 400; width: 1476; height: 1; color: app.hair }

        // the cuttings
        Column {
            x: 72; y: 420; width: 1476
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
                        Text { text: modelData.n ? "page " + modelData.n : ""; font.family: app.serif; font.pixelSize: 28; color: app.g3 }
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
                            MouseArea { anchors.fill: parent; anchors.margins: -12; onClicked: app.followSlip(parent.slip) }
                        }
                    }
                    InkStrip {
                        objectName: "inkstrip"
                        x: 330; y: 14; width: 1110; height: 158
                        strip: parent.strip || null
                        wash: modelData.boxes ? modelData.boxes : (app.screen === "concordance" || app.screen === "errata") && modelData.bbox ? [modelData.bbox] : []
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
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: canvas.height - 230; spacing: 60
            visible: app.rows.length > app.perSheet
            Text { text: "‹"; font.family: app.serif; font.pixelSize: 64; color: app.sheet > 0 ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turn(-1) } }
            Text { y: 20; text: (app.sheet + 1) + " of " + Math.ceil(app.rows.length / app.perSheet); font.family: app.serif; font.pixelSize: 30; color: app.g3 }
            Text { text: "›"; font.family: app.serif; font.pixelSize: 64; color: (app.sheet + 1) * app.perSheet < app.rows.length ? app.ink : "#bbbbbb"
                   MouseArea { anchors.fill: parent; anchors.margins: -30; onClicked: app.turn(1) } }
        }
        Text {
            x: 72; y: canvas.height - 120; width: 1476; wrapMode: Text.WordWrap
            font.family: app.serif; font.pixelSize: 26; color: app.g3
            text: "Cut from your pages, from your own strokes. Tap any written word to see everywhere you wrote it."
                  + (app.status ? "  ·  " + app.plural(app.status.pages, "page", "pages") + " read"
                     + (app.status.unread ? ", " + app.status.unread + " not read yet" : "") : "")
        }
    }
}
