// Ask (AppLoad app, Ocotillo): ask a question about your own notes, PDFs and highlights.
// The question goes to your Paper Notes server (relay/notes on the droplet), where Claude reads
// the documents with read-only tools and writes a short answer naming the pages it used.
// Settings: /home/root/.local/share/paper-notes/config  (URL=https://… and KEY=…, written at setup).
import QtQuick 2.15

Rectangle {
    id: app
    anchors.fill: parent
    color: "white"

    // ---- AppLoad contract
    signal close
    function unloading() { tick.stop(); if (app.req) { try { app.req.abort(); } catch (e) {} } }

    // ================================================================ look
    readonly property real u: width / 1620
    readonly property real mx: 140
    readonly property real cw: 1620 - 2 * mx
    readonly property string headFace: fHead.name || "serif"
    readonly property string bodyFace: fBody.name || "serif"
    readonly property string labelFace: fLabel.name || "sans-serif"
    readonly property color ink: "#000000"
    readonly property color g5: "#555555"
    readonly property color g8: "#8a8a8a"
    readonly property color ochre: "#c2932b"          // Ocotillo's one warm accent
    readonly property color ochreInk: "#8a6512"

    FontLoader { id: fHead; source: "fonts/Newsreader-Medium.ttf" }
    FontLoader { id: fBody; source: "fonts/Literata-Regular.ttf" }
    FontLoader { source: "fonts/Literata-Italic.ttf" }
    FontLoader { id: fLabel; source: "fonts/LibreFranklin-Bold.ttf" }

    // ================================================================ state
    property string cfgDir: "file:///home/root/.local/share/paper-notes/"
    property string server: ""
    property string key: ""
    property string moveResult: ""           // last line of move-result (written by post-upgrade)
    property bool loaded: false
    property string phase: "idle"            // idle | asking | answer | error
    property string question: ""
    property string answer: ""
    property var sources: []
    property string problem: ""
    property int waited: 0
    property var req: null
    property var recent: []                  // this session: [{q, a, s}]
    readonly property var suggestions: [
        "What did I write down this week?",
        "What's still open on my to-do lists?",
        "Summarize the last article I highlighted",
        "What have I noted about potassium replacement?"
    ]

    Component.onCompleted: {
        var x = new XMLHttpRequest();
        x.open("GET", app.cfgDir + "config");
        x.onreadystatechange = function () {
            if (x.readyState !== XMLHttpRequest.DONE) return;
            var lines = (x.responseText || "").split("\n");
            for (var i = 0; i < lines.length; i++) {
                var m = /^\s*(URL|KEY)\s*=\s*(.*?)\s*$/.exec(lines[i]);
                if (!m) continue;
                if (m[1] === "URL") app.server = m[2].replace(/\/+$/, "");
                else app.key = m[2];
            }
            app.loaded = true;
        };
        try { x.send(); } catch (e) { app.loaded = true; }

        var mv = new XMLHttpRequest();
        mv.open("GET", app.cfgDir + "move-result");
        mv.onreadystatechange = function () {
            if (mv.readyState === XMLHttpRequest.DONE) app.moveResult = (mv.responseText || "").trim().split("\n").pop();
        };
        try { mv.send(); } catch (e) {}
    }

    // ================================================================ asking
    Timer { id: tick; interval: 5000; repeat: true; onTriggered: app.waited += 5 }

    function ask(q) {
        q = String(q || "").trim();
        if (!q || app.phase === "asking") return;
        if (!app.server || !app.key) { app.problem = "setup"; app.phase = "error"; return; }
        app.question = q; app.answer = ""; app.sources = []; app.problem = "";
        app.phase = "asking"; app.waited = 0; tick.start();
        field.done();
        var x = new XMLHttpRequest();
        app.req = x;
        x.open("POST", app.server + "/notes/ask");
        x.setRequestHeader("Authorization", "Bearer " + app.key);
        x.setRequestHeader("Content-Type", "application/json");
        x.timeout = 240000;
        x.onreadystatechange = function () {
            if (x.readyState !== XMLHttpRequest.DONE || app.req !== x) return;
            tick.stop(); app.req = null;
            var body = null;
            try { body = JSON.parse(x.responseText || "null"); } catch (e) {}
            if (x.status === 200 && body && body.answer) {
                app.answer = body.answer; app.sources = body.sources || [];
                app.phase = "answer";
                var r = app.recent.slice(0, 5); r.unshift({ q: q, a: app.answer, s: app.sources }); app.recent = r;
                scroller.contentY = 0;
                return;
            }
            app.problem = x.status === 0 ? "offline" : x.status === 401 ? "key" : x.status === 503 ? "off" : "server";
            if (body && body.error && app.problem === "server") app.problem = "server:" + body.error;
            app.phase = "error";
        };
        x.send(JSON.stringify({ question: q }));
    }

    function reset() { app.phase = "idle"; app.answer = ""; app.sources = []; field.clear(); }

    function sourceLine(s) {
        var t = s.document;
        if (s.from && s.to && s.to !== s.from) t += ", pages " + s.from + "–" + s.to;
        else if (s.from) t += ", from page " + s.from;
        return t;
    }

    function problemText() {
        var p = app.problem;
        if (p === "setup") return "Ask isn't connected to your server yet. Run the Paper Notes setup line from your Mac once, then open Ask again.";
        if (p === "offline") return "Couldn't reach your server. Check that Wi-Fi is on and try again.";
        if (p === "key") return "Your server didn't accept this tablet's key. Run the setup line from your Mac again.";
        if (p === "off") return "Your server is reachable, but Ask isn't switched on there yet (it needs a Claude API key).";
        if (p.indexOf("server:") === 0) return "Something went wrong on the server: " + p.slice(7);
        return "Something went wrong on the server. Try again in a moment.";
    }

    // ================================================================ pieces
    component Label: Text {
        font.family: app.labelFace; font.pixelSize: 26 * app.u; font.letterSpacing: 3 * app.u
        font.capitalization: Font.AllUppercase; color: app.g5
    }
    component Body: Text {
        font.family: app.bodyFace; font.pixelSize: 38 * app.u; color: app.ink
        wrapMode: Text.Wrap; lineHeight: 1.3
    }
    component Tap: MouseArea { anchors.margins: -14 * app.u }

    // A text field that brings up the tablet's keyboard (falls back to a plain TextInput).
    component Field: Rectangle {
        id: fd
        property var input: null
        property string placeholder: ""
        signal accepted(string text)
        height: 120 * app.u
        border.width: 3 * app.u; border.color: app.ink
        color: "white"
        Text {
            anchors.verticalCenter: parent.verticalCenter
            x: 30 * app.u
            visible: !fd.input || fd.input.text === ""
            text: fd.placeholder
            font.family: app.bodyFace; font.italic: true; font.pixelSize: 40 * app.u; color: app.g8
        }
        Component.onCompleted: {
            var specs = ["import QtQuick\nimport xofm.libs.controls 1.0\nGeneralTextInput {}", "import QtQuick\nTextInput {}"];
            for (var i = 0; i < specs.length && !fd.input; i++) {
                try { fd.input = Qt.createQmlObject(specs[i], fd, "askInput"); } catch (e) { console.log("ask: text field " + i + " unavailable: " + e); }
            }
            if (!fd.input) return;
            fd.input.anchors.fill = fd;
            fd.input.anchors.leftMargin = Qt.binding(function () { return 30 * app.u; });
            fd.input.anchors.rightMargin = Qt.binding(function () { return 30 * app.u; });
            fd.input.verticalAlignment = TextInput.AlignVCenter;
            fd.input.font = Qt.binding(function () { return Qt.font({ family: app.bodyFace, pixelSize: Math.max(1, Math.round(40 * app.u)) }); });
            fd.input.color = "black";
            fd.input.clip = true;
            fd.input.accepted.connect(function () { fd.accepted(fd.input.text); });
        }
        Tap { anchors.fill: parent; anchors.margins: 0; enabled: !!fd.input && !fd.input.activeFocus; onClicked: fd.input.forceActiveFocus() }
        function clear() { if (fd.input) { fd.input.text = ""; fd.input.focus = false; } }
        function done() { if (fd.input) fd.input.focus = false; }
        function text() { return fd.input ? fd.input.text : ""; }
        function setText(t) { if (fd.input) fd.input.text = t; }
    }

    // ================================================================ page
    Item {
        x: app.mx * app.u; y: 88 * app.u
        width: app.cw * app.u; height: 64 * app.u
        Label { anchors.verticalCenter: parent.verticalCenter; text: "Ocotillo  ·  Ask" }
        Label {
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            text: "Close"; color: app.ink
            Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.close() }
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2 * app.u; color: app.ink }
    }

    Text {
        id: title
        x: app.mx * app.u; y: 210 * app.u
        text: "Ask your notes"
        font.family: app.headFace; font.pixelSize: 104 * app.u; color: app.ink
    }
    Text {
        id: sub
        anchors.top: title.bottom; anchors.topMargin: 4 * app.u; x: title.x
        text: "Your handwriting, your PDFs and what you highlighted, read by Claude."
        font.family: app.bodyFace; font.italic: true; font.pixelSize: 36 * app.u; color: app.g5
    }

    Field {
        id: field
        anchors.top: sub.bottom; anchors.topMargin: 56 * app.u
        x: app.mx * app.u; width: (app.cw - 220) * app.u
        placeholder: "What would you like to know?"
        onAccepted: function (t) { app.ask(t) }
    }
    Rectangle {
        anchors.top: field.top; anchors.left: field.right; anchors.leftMargin: 20 * app.u
        width: 200 * app.u; height: field.height
        color: app.phase === "asking" ? app.g8 : app.ink
        Text {
            anchors.centerIn: parent; text: "Ask"
            font.family: app.labelFace; font.pixelSize: 34 * app.u; font.letterSpacing: 3 * app.u
            font.capitalization: Font.AllUppercase; color: "white"
        }
        Tap { anchors.fill: parent; onClicked: app.ask(field.text()) }
    }

    // ---- everything below the question
    Flickable {
        id: scroller
        anchors.top: field.bottom; anchors.topMargin: 70 * app.u
        x: app.mx * app.u; width: app.cw * app.u
        height: app.height - y - 120 * app.u
        contentHeight: col.height + 60 * app.u
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        flickDeceleration: 100000          // e-ink: page-like jumps, no coasting

        Column {
            id: col
            width: parent.width
            spacing: 34 * app.u

            // idle: a few ways in, and this session's earlier questions
            Label { visible: app.phase === "idle"; text: "Try" }
            Repeater {
                model: app.phase === "idle" ? app.suggestions : []
                delegate: Item {
                    width: col.width; height: sline.height + 10 * app.u
                    Row {
                        spacing: 24 * app.u
                        Rectangle { width: 10 * app.u; height: 10 * app.u; radius: 5 * app.u; color: app.ochre; anchors.verticalCenter: parent.verticalCenter }
                        Body { id: sline; width: col.width - 40 * app.u; text: modelData }
                    }
                    Tap { anchors.fill: parent; onClicked: { field.setText(modelData); app.ask(modelData); } }
                }
            }
            Item { visible: app.phase === "idle" && app.recent.length > 0; width: 1; height: 20 * app.u }
            Label { visible: app.phase === "idle" && app.recent.length > 0; text: "Asked earlier" }
            Repeater {
                model: app.phase === "idle" ? app.recent : []
                delegate: Body {
                    width: col.width; color: app.g5; font.italic: true; text: modelData.q
                    Tap {
                        anchors.fill: parent
                        onClicked: { app.question = modelData.q; app.answer = modelData.a; app.sources = modelData.s; app.phase = "answer"; field.setText(modelData.q); }
                    }
                }
            }

            // how the last server move went
            Item { visible: serverMove.visible; width: 1; height: 20 * app.u }
            Label { visible: serverMove.visible; text: "Last server move" }
            Body {
                id: serverMove
                visible: app.phase === "idle" && app.moveResult !== ""
                width: col.width; font.pixelSize: 32 * app.u; color: app.g5
                textFormat: Text.PlainText; text: app.moveResult
            }

            // asking
            Body {
                visible: app.phase === "asking"; width: col.width; color: app.g5; font.italic: true
                text: "Reading your notes" + (app.waited >= 10 ? " … " + app.waited + " seconds" : " …")
            }
            Body {
                visible: app.phase === "asking" && app.waited >= 30; width: col.width; color: app.g8
                font.pixelSize: 32 * app.u
                text: "Longer questions take a minute: Claude is reading whole documents."
            }

            // the answer
            Text {
                visible: app.phase === "answer"; width: col.width; wrapMode: Text.Wrap
                text: app.question
                font.family: app.headFace; font.pixelSize: 56 * app.u; color: app.ink
            }
            Rectangle { visible: app.phase === "answer"; width: 120 * app.u; height: 6 * app.u; color: app.ochre }
            Body { visible: app.phase === "answer"; width: col.width; text: app.answer; textFormat: Text.PlainText }
            Item { visible: app.phase === "answer" && app.sources.length > 0; width: 1; height: 10 * app.u }
            Label { visible: app.phase === "answer" && app.sources.length > 0; text: "Read for this answer" }
            Repeater {
                model: app.phase === "answer" ? app.sources : []
                delegate: Body { width: col.width; font.pixelSize: 32 * app.u; color: app.g5; text: app.sourceLine(modelData) }
            }
            Item { visible: app.phase === "answer"; width: 1; height: 20 * app.u }
            Label {
                visible: app.phase === "answer" || app.phase === "error"
                text: "Ask something else"; color: app.ochreInk
                Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.reset() }
            }

            // problems
            Body { visible: app.phase === "error"; width: col.width; text: app.problemText() }
        }
    }

    Text {
        anchors.bottom: parent.bottom; anchors.bottomMargin: 60 * app.u; x: app.mx * app.u
        width: app.cw * app.u; wrapMode: Text.Wrap
        visible: app.phase !== "asking"
        text: "New handwriting reaches Ask a few minutes after the tablet syncs."
        font.family: app.bodyFace; font.italic: true; font.pixelSize: 28 * app.u; color: app.g8
    }
}
