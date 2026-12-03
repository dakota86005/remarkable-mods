// Ocotillo handwriting-intelligence mockups. Standalone QML, rendered offscreen at the Paper Pro's
// 1620x2160. Behaviour is simulated; data comes from assets/data.json, produced by the real
// prototype index (ocotillo_index.py) run over a synthetic library. Ink is synthetic, never real.
import QtQuick

Item {
    id: app
    width: 1620; height: 2160
    property string screen: "register"
    property var d: ({})
    // ---- tokens: e-ink greys for chrome, colour only as ink (ochre lamp, sage for heads)
    readonly property color ink: "#000000"
    readonly property color g2: "#333333"
    readonly property color g3: "#555555"
    readonly property color hair: "#555555"
    readonly property color ochre: "#b07d1c"
    readonly property color wash: "#ecd193"
    readonly property color sage: "#4f7a5b"
    readonly property string serif: garamond.name
    FontLoader { id: garamond; source: "fonts/EBGaramond-400-normal.ttf" }
    FontLoader { source: "fonts/EBGaramond-400-italic.ttf" }
    FontLoader { source: "fonts/EBGaramond-500-normal.ttf" }
    FontLoader { source: "fonts/EBGaramond-600-normal.ttf" }
    FontLoader { source: "fonts/EBGaramond-600-italic.ttf" }
    FontLoader { source: "fonts/EBGaramond-700-normal.ttf" }

    Component.onCompleted: {
        var x = new XMLHttpRequest(); x.open("GET", Qt.resolvedUrl("assets/data.json"), false); x.send();
        d = JSON.parse(x.responseText);
    }
    Rectangle { anchors.fill: parent; color: "white" }

    // ---------------------------------------------------------------- shared pieces
    component Caps: Text {     // small caps label, Nave style
        font.family: app.serif; font.pixelSize: 26; font.letterSpacing: 7
        font.capitalization: Font.AllUppercase; color: app.g3
    }
    component Body: Text {
        font.family: app.serif; font.pixelSize: 34; color: app.ink; wrapMode: Text.WordWrap
    }
    component Rule: Rectangle { height: 2; color: app.ink }
    component Hair: Rectangle { height: 1; color: app.hair }
    component Pill: Rectangle {
        property alias text: pt.text
        property bool on: false
        height: 64; width: pt.implicitWidth + 64; radius: 32
        color: on ? app.ink : "white"; border.color: app.ink; border.width: 2
        Text { id: pt; anchors.centerIn: parent; font.family: app.serif; font.pixelSize: 30; color: parent.on ? "white" : app.ink }
    }
    component Ink: Image { fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
    component Source: Caps {   // "WARDS · P. 5 · 21 JUL 2026"
        property var p
        font.pixelSize: 22; font.letterSpacing: 5
        text: p ? (app.shortT(p.title) + "  ·  p. " + p.n + "  ·  " + app.nice(p.date)) : ""
    }
    // Header used by every Ocotillo page: back link, running head, a quiet search glyph
    component Head: Item {
        property string back: "My files"
        property string running: ""
        width: parent.width; height: 150
        Text { x: 72; y: 62; text: "‹  " + parent.back; font.family: app.serif; font.pixelSize: 32; color: app.ink }
        Caps { anchors.horizontalCenter: parent.horizontalCenter; y: 68; text: parent.running; color: app.ink }
        Item { x: parent.width - 120; y: 52; width: 56; height: 56
            Rectangle { x: 6; y: 6; width: 34; height: 34; radius: 17; color: "transparent"; border.color: app.ink; border.width: 3 }
            Rectangle { x: 36; y: 36; width: 18; height: 4; rotation: 45; color: app.ink } }
        Rule { y: 148; x: 72; width: parent.width - 144 }
    }
    function shortT(t) {
        return t.replace("Wards — Internal Medicine", "Wards").replace("Fellowship Reading", "Reading")
                .replace("Bullet Journal", "Bullet Journal").replace("Garden Book", "Garden").replace(" — ", " ")
    }
    function abbr(t) {
        var m = {"Adversaria — 2026": "Adv 26", "Adversaria — 2025": "Adv 25", "Wards — Internal Medicine": "Wards",
                 "Fellowship Reading": "Rdg", "Bullet Journal": "BuJo", "Garden Book": "Gdn", "Things I'd Like to Buy": "Buy"}
        return m[t] || t
    }
    function nice(s) {
        var mo = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
        var p = s.split("-"); return parseInt(p[2]) + " " + mo[parseInt(p[1]) - 1] + " " + p[0];
    }

    Loader { anchors.fill: parent; sourceComponent: ({
        "home": homeC, "register": registerC, "concordance": concC, "source": sourceC, "cards": cardsC,
        "contact": contactC, "head": headC, "heads": headsC, "margin": marginC, "loose": looseC,
        "daybook": daybookC, "desk": deskC, "state-empty": emptyC, "state-reading": readingC,
        "state-offline": offlineC, "state-unread": unreadC, "almanac": almanacC,
        "errata": errataC, "marked": markedC, "contents": contentsC, "xref": xrefC })[app.screen] }

    // ================================================================ 1. HOME (Nave) with entry points
    Component { id: homeC; Item {
        // aisle
        Rectangle { x: 0; y: 0; width: 560; height: 2160; color: "white" }
        Rectangle { x: 559; y: 60; width: 2; height: 2040; color: app.ink }
        Caps { x: 72; y: 80; text: "Thursday"; color: app.ink }
        Text { x: 66; y: 112; text: "3 December"; font.family: app.serif; font.pixelSize: 76; color: app.ink }
        Column { x: 72; y: 270; spacing: 0; width: 430
            Repeater { model: [["Commonplace", 2], ["Residency", 2], ["Planning", 1], ["Home", 2], ["Daybook", 1]]
                delegate: Item { width: 430; height: 92
                    Text { y: 22; text: modelData[0]; font.family: app.serif; font.pixelSize: 38; color: app.ink }
                    Text { anchors.right: parent.right; y: 28; text: modelData[1]; font.family: app.serif; font.pixelSize: 32; color: app.g3 }
                    Hair { anchors.bottom: parent.bottom; width: parent.width } } } }
        // Echo: replaces the watercolour plate once in a while. No badge, no count, no prompt.
        Item { x: 72; y: 860; width: 430; height: 900
            Caps { text: "A year ago this week"; font.pixelSize: 22 }
            Rule { y: 44; width: 430; height: 1 }
            Ink { y: 70; width: 430; source: "assets/" + app.d.echo2.clip.src }
            Source { y: 170; p: app.d.echo2; font.pixelSize: 20; font.letterSpacing: 4 }
            Text { y: 230; width: 430; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3
                   text: "Echoes take the plate's place on about one day in five, and only with a line you wrote." }
        }
        // right side: pills + grid
        Row { x: 640; y: 72; spacing: 22
            Pill { text: "Inbox" } Pill { text: "Today" } Pill { text: "Register"; on: true } Pill { text: "Heads" } }
        Caps { x: 640; y: 200; text: "My files"; color: app.ink }
        Grid { x: 640; y: 260; columns: 3; columnSpacing: 40; rowSpacing: 70
            Repeater { model: app.d.pages.filter(function(p){ return p.n === 1 }).slice(0, 6)
                delegate: Column { spacing: 14; width: 280
                    Rectangle { width: 280; height: 373; border.color: app.ink; border.width: 2
                        Image { anchors.fill: parent; anchors.margins: 2; source: "assets/ink/thumbs/" + modelData.id + ".png"; fillMode: Image.PreserveAspectCrop } }
                    Text { width: 280; text: modelData.title; elide: Text.ElideRight; font.family: app.serif; font.pixelSize: 30; color: app.ink }
                } } }
        Rectangle { x: 640; y: 1830; width: 908; height: 220; border.color: app.ink; border.width: 2
            Caps { x: 32; y: 30; text: "What is new on this page"; color: app.ochre }
            Text { x: 32; y: 76; width: 840; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 30; color: app.ink
                   text: "Two pills join Inbox and Today: Register (the index of everything you've written) and Heads (your commonplace book). The plate sometimes shows an Echo instead of a painting." } }
    } }

    // ================================================================ 2. THE REGISTER (printed index)
    Component { id: registerC; Item {
        Head { running: "The Register" }
        Text { x: 72; y: 190; text: "The Register"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1300; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3; wrapMode: Text.WordWrap
               text: "An index to everything written in your notebooks. 28 pages read; 2 still with the reader." }
        Rule { x: 72; y: 400; width: 1380; height: 1 }
        // two columns of entries, A–M
        property var entries: app.d.register.filter(function(e){ return e.term[0].toUpperCase() <= "M" })
        Column { x: 72; y: 430; width: 640; spacing: 10
            Repeater { model: parent.parent.entries.slice(0, Math.ceil(parent.parent.entries.length / 2)); delegate: entryD } }
        Column { x: 760; y: 430; width: 640; spacing: 10
            Repeater { model: parent.parent.entries.slice(Math.ceil(parent.parent.entries.length / 2)); delegate: entryD } }
        // thumb index: letter tabs cut into the page edge, like a dictionary
        Column { x: 1500; y: 420; spacing: 6
            Repeater { model: "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("")
                delegate: Rectangle { width: 92; height: 56; color: modelData <= "M" && modelData >= "A" && "ABCDEFGHLM".indexOf(modelData) >= 0 ? (modelData === "A" ? app.ink : "white") : "white"
                    border.color: app.ink; border.width: "ABCDEFGHLM".indexOf(modelData) >= 0 ? 2 : 0
                    Text { anchors.centerIn: parent; text: modelData; font.family: app.serif; font.pixelSize: 30
                           color: modelData === "A" ? "white" : ("ABCDEFGHILMNOPRSTWY".indexOf(modelData) >= 0 ? app.ink : "#9a9a9a") } } } }
        Rule { x: 72; y: 2010; width: 1380; height: 1 }
        Text { x: 72; y: 2030; width: 1380; font.family: app.serif; font.pixelSize: 24; color: app.g3; wrapMode: Text.WordWrap
               text: "Adv 25, Adv 26  Adversaria  ·  Wards  Internal Medicine  ·  Rdg  Fellowship Reading  ·  BuJo  Bullet Journal  ·  Gdn  Garden Book.     <font color='#b07d1c'>†</font> the reader was unsure of the word; the ink decides." }
    } }
    Component { id: entryD
        Column { width: 640; spacing: 2
            property var e: modelData
            // letter break
            Text { visible: index === 0 || false; text: ""; height: 0 }
            Text { width: 640; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 32; color: app.ink; textFormat: Text.StyledText
                text: e.term + ",  <font color='#333333'>" + e.locators.slice(0, 5).map(function(l){
                    return (l.heading ? "<b>" : "") + app.abbr(l.title) + " " + l.n + (l.heading ? "</b>" : "") + (l.uncertain ? "<font color='#b07d1c'>†</font>" : "") }).join("; ") + "</font>" }
            Text { visible: e.see.length > 0; leftPadding: 36; width: 640; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3
                   text: "see also " + e.see.join(", ") }
        }
    }

    // ================================================================ 3. CONCORDANCE: the word in your own hand
    Component { id: concC; Item {
        Head { back: "Register"; running: "Concordance" }
        Text { x: 72; y: 190; text: "pancreatitis"; font.family: app.serif; font.pixelSize: 96; font.italic: true; color: app.ink }
        Text { x: 76; y: 318; font.family: app.serif; font.pixelSize: 34; color: app.g3
               text: "Four times, in two notebooks, from 11 February to 2 December." }
        Rule { x: 72; y: 400; width: 1476; height: 1 }
        Column { x: 72; y: 440; width: 1476; spacing: 0
            Repeater { model: app.d.concordance.pancreatitis
                delegate: Item { width: 1476; height: 300
                    Column { width: 300; y: 30; spacing: 8
                        Caps { text: app.shortT(modelData.title); color: app.ink; font.pixelSize: 24 }
                        Text { text: "page " + modelData.n; font.family: app.serif; font.pixelSize: 30; color: app.g3 }
                        Text { text: app.nice(modelData.date); font.family: app.serif; font.pixelSize: 30; color: app.g3 } }
                    Ink { x: 330; y: 24; width: Math.min(1060, modelData.clip.w * 1.35); height: 170; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                    Text { x: 330; y: 210; visible: index === 0; font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3
                           text: "read as: " + modelData.left + " " + modelData.kw + " " + modelData.right }
                    Text { anchors.right: parent.right; y: 90; text: "›"; font.family: app.serif; font.pixelSize: 64; color: app.ink }
                    Hair { anchors.bottom: parent.bottom; width: parent.width } } } }
        Text { x: 72; y: 1720; font.family: app.serif; font.pixelSize: 32; color: app.ink; textFormat: Text.StyledText
               text: "<i>see also</i>  hypertriglyceridemia,  lipids,  TG" }
        Text { x: 72; y: 1790; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Each line is cut from the page itself: your strokes, not a transcription. Tap one to open the page with the word lit." }
    } }

    // ================================================================ 4. BACK TO THE SOURCE: the page, the word lit
    Component { id: sourceC; Item {
        Image { anchors.fill: parent; source: "assets/" + app.d.source_page.png }
        // a slip at the foot of the page, the only chrome
        Rectangle { x: 230; y: 1940; width: 1160; height: 132; radius: 66; color: "white"; border.color: app.ink; border.width: 3
            Text { x: 50; anchors.verticalCenter: parent.verticalCenter; text: "‹  Register"; font.family: app.serif; font.pixelSize: 34; color: app.ink }
            Rectangle { x: 300; y: 26; width: 2; height: 80; color: app.ink }
            Text { x: 340; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.StyledText; font.family: app.serif; font.pixelSize: 34; color: app.ink
                   text: "<i>pancreatitis</i>  ·  2 of 4" }
            Text { anchors.right: parent.right; anchors.rightMargin: 50; anchors.verticalCenter: parent.verticalCenter; text: "‹      ›"; font.family: app.serif; font.pixelSize: 48; color: app.ink } }
        Text { x: 1180; y: 70; width: 380; horizontalAlignment: Text.AlignRight; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.g3; wrapMode: Text.WordWrap
               text: "The lamp is drawn under your strokes, from the word's own stroke ids. Nothing is written into the notebook." }
    } }

    // ================================================================ 5. ALTERNATIVE: the card catalogue
    Component { id: cardsC; Item {
        Head { running: "Catalogue" }
        Text { x: 72; y: 190; text: "Catalogue"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3; text: "Drawer P–R. One card for every subject you return to." }
        // drawer label plate
        Grid { x: 72; y: 420; columns: 2; columnSpacing: 56; rowSpacing: 56
            Repeater { model: app.d.register.filter(function(e){ var c = e.term[0].toUpperCase(); return c >= "P" && c <= "S" && e.locators.length >= 3 }).slice(0, 6)
                delegate: Rectangle { width: 710; height: 440; border.color: app.ink; border.width: 2; color: "white"
                    // ruled card: red headline rule becomes ochre, blue lines become grey
                    Rectangle { x: 0; y: 96; width: parent.width; height: 2; color: app.ochre }
                    Repeater { model: 6; Rectangle { x: 0; y: 150 + index * 46; width: 710; height: 1; color: "#9a9a9a" } }
                    Text { x: 36; y: 30; text: modelData.term; font.family: app.serif; font.pixelSize: 44; color: app.ink }
                    Text { anchors.right: parent.right; anchors.rightMargin: 30; y: 40; text: modelData.locators.length + " pp."; font.family: app.serif; font.pixelSize: 28; color: app.g3 }
                    Column { x: 36; y: 112; spacing: 0
                        Repeater { model: modelData.locators.slice(0, 6)
                            delegate: Text { height: 46; font.family: app.serif; font.pixelSize: 28; color: app.ink; textFormat: Text.StyledText
                                text: app.abbr(modelData.title) + ", p. " + modelData.n + "  <font color='#555555'>" + app.nice(modelData.date) + "</font>" + (modelData.uncertain ? "  <font color='#b07d1c'>†</font>" : "") } } }
                    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 400; width: 30; height: 30; radius: 15; color: "white"; border.color: app.ink; border.width: 2 }
                } } }
        Text { x: 72; y: 1900; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Variant of the Register as a drawer of index cards. Flick the drawer edge to move between letters; tap a card to turn it over (concordance on the back)." }
    } }

    // ================================================================ 6. ALTERNATIVE: search as a contact sheet
    Component { id: contactC; Item {
        Head { running: "Search" }
        Rectangle { x: 72; y: 200; width: 1476; height: 110; border.color: app.ink; border.width: 2; radius: 6
            Text { x: 36; anchors.verticalCenter: parent.verticalCenter; text: "sleep  or  rest"; font.family: app.serif; font.pixelSize: 42; color: app.ink } }
        Text { x: 76; y: 340; font.family: app.serif; font.pixelSize: 32; color: app.g3; text: "Four pages. Ochre marks show where on each page the words sit." }
        Grid { x: 72; y: 420; columns: 4; columnSpacing: 36; rowSpacing: 40
            Repeater { model: app.d.contact
                delegate: Column { spacing: 10; width: 342
                    Rectangle { width: 342; height: 456; border.color: app.ink; border.width: 2
                        Image { x: 9; y: 12; width: 324; height: 432; source: "assets/" + modelData.thumb }
                        Repeater { model: modelData.dots
                            delegate: Rectangle { x: 9 + modelData[0] * 324 - 20; y: 12 + modelData[1] * 432 - 9; width: 40; height: 18; radius: 9; color: app.wash; opacity: .9; border.color: app.ochre; border.width: 2 } } }
                    Caps { text: app.abbr(modelData.title) + " · p. " + modelData.n; color: app.ink; font.pixelSize: 22 }
                    Text { width: 342; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3; text: modelData.words.join(", ") }
                } } }
        Rule { x: 72; y: 1180; width: 1476; height: 1 }
        Caps { x: 72; y: 1220; text: "Also in your words, not your query"; color: app.ink }
        Column { x: 72; y: 1280; spacing: 26
            Repeater { model: app.d.heads.rest.filter(function(h){ return h.hits.join(" ").toLowerCase().indexOf("sleep") < 0 && h.hits.join(" ").toLowerCase().indexOf("rest") < 0 }).slice(0, 3)
                delegate: Row { spacing: 30
                    Source { width: 470; p: modelData; anchors.verticalCenter: parent.verticalCenter }
                    Ink { height: 92; width: 960; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src } } } }
        Text { x: 72; y: 1700; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Lexical hits come first and are exact. The second shelf is concept matching (Sabbath, waiting, idleness): a smaller list, marked as a suggestion." }
    } }

    // ================================================================ 7. A COMMONPLACE HEAD
    Component { id: headC; Item {
        Head { back: "Heads"; running: "Commonplace" }
        Caps { x: 72; y: 196; text: "Head the second  ·  R e"; color: app.sage }
        Text { x: 66; y: 236; text: "Rest"; font.family: app.serif; font.pixelSize: 150; font.italic: true; color: app.ink }
        Text { x: 520; y: 300; width: 1020; font.family: app.serif; font.pixelSize: 32; color: app.g3; wrapMode: Text.WordWrap
               text: "Twelve passages from four notebooks, cut from the pages where you wrote them. Nothing has been moved." }
        Rule { x: 72; y: 440; width: 1476; height: 1 }
        Column { x: 72; y: 480; spacing: 34
            Repeater { model: app.d.heads.rest.filter(function(h, i){ return [1,2,3,4,7,8,10].indexOf(i) >= 0 })
                delegate: Row { spacing: 0
                    Rectangle { width: 3; height: 118; color: app.sage }
                    Item { width: 34; height: 1 }
                    Column { spacing: 4
                        Ink { height: 82; width: 1300; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                        Source { p: modelData } } } } }
        Rule { x: 72; y: 1950; width: 1476; height: 1 }
        Text { x: 72; y: 1975; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 26; color: app.g3
               text: "Gathered by the head's words and its kin (sleep, Sabbath, nap, waiting). Strike a passage to leave it out; write in the margin of this page to add a word of kin." }
    } }

    // ================================================================ 8. THE SHELF OF HEADS (+ empty head)
    Component { id: headsC; Item {
        Head { running: "Heads" }
        Text { x: 72; y: 190; text: "Heads"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1400; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3; wrapMode: Text.WordWrap
               text: "A commonplace book that keeps itself. Name a subject once; passages gather under it from every notebook." }
        Rule { x: 72; y: 400; width: 1476; height: 1 }
        Column { x: 72; y: 420; width: 1476
            Repeater { model: [["Attention", app.d.heads.attention], ["Forgiveness", app.d.heads.forgiveness], ["Rest", app.d.heads.rest], ["Water", app.d.heads.water]]
                delegate: Item { width: 1476; height: 270
                    Text { y: 28; text: modelData[0]; font.family: app.serif; font.pixelSize: 60; font.italic: true; color: app.ink }
                    Text { y: 112; font.family: app.serif; font.pixelSize: 28; color: app.g3
                           text: modelData[1].length + " passages  ·  latest " + app.nice(modelData[1][modelData[1].length - 1].date) }
                    Ink { x: 520; y: 36; height: 80; width: 950; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData[1][modelData[1].length - 1].clip.src }
                    Source { x: 520; y: 140; p: modelData[1][modelData[1].length - 1] }
                    Hair { anchors.bottom: parent.bottom; width: parent.width } } }
            // empty head, just written
            Item { width: 1476; height: 300
                Ink { y: 6; height: 120; width: 400; horizontalAlignment: Image.AlignLeft; source: "assets/ink/head-new.png" }
                Text { y: 128; width: 470; font.family: app.serif; font.pixelSize: 28; color: app.g3; wrapMode: Text.WordWrap; text: "New head, written by hand" }
                Text { x: 520; y: 46; width: 950; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3
                       text: "Nothing gathered yet. Passages will arrive as you write about thresholds, here or anywhere." } } }
        Rectangle { x: 72; y: 1860; width: 1476; height: 150; border.color: app.ink; border.width: 2; radius: 6
            Text { x: 40; anchors.verticalCenter: parent.verticalCenter; font.family: app.serif; font.pixelSize: 34; color: app.g3; font.italic: true
                   text: "Write a new head here with the Marker" } }
    } }

    // ================================================================ 9. MARGINALIA: see-also on the page
    Component { id: marginC; Item {
        Image { anchors.fill: parent; source: "assets/" + app.d.margin_page.png }
        // catchwords in the outer margin: tiny, ochre, only after the page has been read
        Repeater { model: app.d.margin_page.related
            delegate: Text { x: 1520; y: modelData.anchor_y + 6; text: "cf." + "¹²³"[index]; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.ochre } }
        // the slip, tucked in from the margin
        Rectangle { x: 700; y: 980; width: 900; height: 1060; color: "white"; border.color: app.ink; border.width: 3
            Rectangle { x: 10; y: 10; width: parent.width - 20; height: parent.height - 20; color: "transparent"; border.color: app.ink; border.width: 1 }
            Caps { x: 44; y: 40; text: "See also"; color: app.ochre }
            Text { anchors.right: parent.right; anchors.rightMargin: 44; y: 30; text: "×"; font.pixelSize: 50; font.family: app.serif; color: app.ink }
            Column { x: 44; y: 100; spacing: 22; width: 812
                Repeater { model: app.d.margin_page.related
                    delegate: Column { spacing: 8; width: 812
                        Text { font.family: app.serif; font.pixelSize: 30; color: app.ink; textFormat: Text.StyledText
                               text: "<i>" + "¹²³"[index] + "</i>  " + app.shortT(modelData.title) + ", page " + modelData.n + "  <font color='#555555'>· " + app.nice(modelData.date) + "</font>" }
                        Ink { width: 812; height: 110; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                        Text { font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3; text: "shares " + modelData.why.join(", ") }
                        Hair { width: 812; color: "#9a9a9a" } } } }
            Text { x: 44; y: 960; width: 812; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 24; color: app.g3
                   text: "Tap a passage to open it. Hold a cf. mark to say “not related”; it will not come back." } }
    } }

    // ================================================================ 10. LOOSE ENDS
    Component { id: looseC; Item {
        Head { running: "Loose ends" }
        Text { x: 72; y: 190; text: "Loose ends"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1440; font.family: app.serif; font.italic: true; font.pixelSize: 32; color: app.g3; wrapMode: Text.WordWrap
               text: "Boxes you drew and haven't ticked or struck through. Tick them in the notebook; this page only reads." }
        Rule { x: 72; y: 410; width: 1476; height: 1 }
        Column { x: 72; y: 440; width: 1476; spacing: 0
            Repeater { model: app.d.loose_ends.slice().sort(function(a, b){ return a.date < b.date ? 1 : -1 }).slice(0, 10)
                delegate: Item { width: 1476; height: 140
                    Ink { y: 26; height: 70; width: 900; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                    Column { x: 960; y: 26; spacing: 6
                        Caps { text: app.abbr(modelData.title) + " · p. " + modelData.n; color: app.ink; font.pixelSize: 22 }
                        Text { font.family: app.serif; font.pixelSize: 26; color: modelData.carried > 0 ? app.ochre : app.g3
                               text: modelData.carried > 0 ? "carried since " + app.nice(modelData.first_seen) : app.nice(modelData.date) } }
                    Hair { anchors.bottom: parent.bottom; width: parent.width; color: "#9a9a9a" } } } }
        Text { x: 72; y: 1900; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Found by shape, not wording: a small drawn square at the start of a line. A tick inside it, or a line through the words, closes it. The same task copied to a later week counts as carried." }
    } }

    // ================================================================ 11. DAYBOOK carries them forward (printed)
    Component { id: daybookC; Item {
        Caps { x: 96; y: 80; text: "Daybook · December 2026"; font.pixelSize: 22 }
        Text { x: 90; y: 120; text: "Thursday 3"; font.family: app.serif; font.pixelSize: 110; color: app.ink }
        Text { x: 96; y: 262; font.family: app.serif; font.italic: true; font.pixelSize: 32; color: app.g3; text: "Sunrise 7:16 · sunset 5:21 · waxing gibbous" }
        Rule { x: 96; y: 330; width: 1428 }
        // printed lines for writing
        Repeater { model: 26; Rectangle { x: 96; y: 420 + index * 64; width: 900; height: 1; color: "#b5b5b5" } }
        // the carried-forward column, printed in the outer margin like a sidebar in an almanac
        Rectangle { x: 1050; y: 400; width: 474; height: 900; color: "white"; border.color: app.ink; border.width: 2
            Caps { x: 30; y: 28; text: "Carried forward"; color: app.ochre; font.pixelSize: 22 }
            Column { x: 30; y: 80; spacing: 26; width: 414
                Repeater { model: app.d.loose_ends.filter(function(l){ return l.carried > 0 }).concat(app.d.loose_ends.filter(function(l){ return l.carried === 0 && l.date > "2026-11-25" })).slice(0, 5)
                    delegate: Row { spacing: 16
                        Rectangle { width: 28; height: 28; y: 8; border.color: app.ink; border.width: 2 }
                        Column { width: 370
                            Text { width: 370; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 30; color: app.ink; text: modelData.text }
                            Text { font.family: app.serif; font.pixelSize: 22; color: app.g3; text: app.abbr(modelData.title) + " p. " + modelData.n + (modelData.carried ? " · since " + app.nice(modelData.first_seen).replace(" 2026", "") : "") } } } } }
            Text { x: 30; y: 800; width: 414; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 22; color: app.g3
                   text: "Printed from your notebooks at 4:30 this morning." } }
        Text { x: 96; y: 2030; width: 1428; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 26; color: app.g3
               text: "Daybook already reprints each day's page. Ticking a box here closes the original task too: the server matches the tick to the source line." }
    } }

    // ================================================================ 12. THE REFERENCE DESK (ask, answered on paper)
    Component { id: deskC; Item {
        Head { running: "Reference desk" }
        // the inquiry slip, in your hand
        Rectangle { x: 72; y: 200; width: 1476; height: 300; border.color: app.ink; border.width: 2
            Caps { x: 30; y: 22; text: "Inquiry · 3 December, 9:58 pm"; font.pixelSize: 22 }
            Ink { x: 30; y: 70; width: 1300; height: 210; horizontalAlignment: Image.AlignLeft; source: "assets/ink/question.png" } }
        Caps { x: 72; y: 560; text: "Reply"; color: app.ink }
        Text { x: 72; y: 610; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 38; lineHeight: 1.25; color: app.ink; textFormat: Text.RichText
               text: "Mostly they agree, from two directions. On the wards you wrote about sleep as physiology: debt impairs attention the way alcohol does, so protect an anchor window.<sup>1</sup> In Adversaria you wrote about rest as a choice the work will never make for you: “rest has to be chosen”.<sup>2</sup> The one place they meet is attention itself, and in August you joined them: rest is “chosen, then all at once”, like the desert after rain.<sup>3</sup>" }
        Rule { x: 72; y: 1300; width: 1476; height: 1 }
        Column { x: 72; y: 1330; spacing: 28
            Repeater { model: app.d.cites
                delegate: Row { spacing: 26
                    Text { width: 40; text: (index + 1) + ""; font.family: app.serif; font.pixelSize: 34; color: app.ochre }
                    Column { spacing: 6
                        Ink { height: 80; width: 1200; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                        Source { p: modelData } } } } }
        Text { x: 72; y: 1960; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 26; color: app.g3
               text: "Answered from the 3 passages shown, sent as text with no other pages. The reply is a reading of your ink, not a replacement for it; tap a number to open the page." }
    } }

    // ================================================================ 13. STATES
    Component { id: emptyC; Item {
        Head { running: "The Register" }
        Text { x: 72; y: 190; text: "The Register"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Rule { x: 72; y: 400; width: 1476; height: 1 }
        Text { x: 200; y: 760; width: 1220; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 46; color: app.g2
               text: "Nothing has been read yet." }
        Text { x: 200; y: 860; width: 1220; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 34; lineHeight: 1.2; color: app.g3
               text: "reMarkable's handwriting reader needs Connect and Handwriting search switched on. Once it has read a few pages, they are indexed here, usually a few hours after a sync." }
        Text { x: 200; y: 1120; width: 1220; horizontalAlignment: Text.AlignHCenter; font.family: app.serif; font.pixelSize: 34; color: app.ink; text: "Settings  ›  Handwriting search" }
    } }
    Component { id: readingC; Item {
        Head { running: "The Register" }
        Text { x: 72; y: 190; text: "The Register"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1440; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3; text: "28 pages read; 6 still with the reader." }
        Rule { x: 72; y: 400; width: 1476; height: 1 }
        Rectangle { x: 72; y: 440; width: 1476; height: 360; border.color: app.ink; border.width: 2
            Caps { x: 36; y: 30; text: "Waiting to be read"; color: app.ochre }
            Column { x: 36; y: 90; spacing: 14
                Repeater { model: [["HWR Lab", "4 pages", "written 9:40 pm"], ["Bullet Journal", "1 page", "written yesterday"], ["Adversaria 2026", "1 page", "written yesterday"]]
                    delegate: Row { spacing: 30
                        Text { width: 420; text: modelData[0]; font.family: app.serif; font.pixelSize: 34; color: app.ink }
                        Text { width: 260; text: modelData[1]; font.family: app.serif; font.pixelSize: 32; color: app.g3 }
                        Text { text: modelData[2]; font.family: app.serif; font.pixelSize: 32; color: app.g3 } } } }
            Text { x: 36; y: 290; font.family: app.serif; font.italic: true; font.pixelSize: 28; color: app.g3; text: "Last fetched from the reader at 9:52 pm.   Fetch now ›" } }
        Text { x: 72; y: 860; font.family: app.serif; font.pixelSize: 32; color: app.g3; font.italic: true; text: "The rest of the Register works as usual below." }
    } }
    Component { id: offlineC; Item {
        Head { running: "Reference desk" }
        Rectangle { x: 72; y: 200; width: 1476; height: 300; border.color: app.ink; border.width: 2
            Caps { x: 30; y: 22; text: "Inquiry · held"; font.pixelSize: 22 }
            Ink { x: 30; y: 70; width: 1300; height: 210; horizontalAlignment: Image.AlignLeft; source: "assets/ink/question.png" } }
        Text { x: 72; y: 580; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 38; lineHeight: 1.2; color: app.ink
               text: "No connection. Your inquiry is kept and will go to the desk when the tablet is next online; the reply will be waiting here." }
        Text { x: 72; y: 760; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 32; color: app.g3
               text: "Meanwhile, from the Register (works offline):" }
        Column { x: 72; y: 850; spacing: 26
            Repeater { model: app.d.heads.rest.slice(2, 6)
                delegate: Column { spacing: 4
                    Ink { height: 76; width: 1300; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                    Source { p: modelData } } } }
    } }
    Component { id: unreadC; Item {
        Image { anchors.fill: parent; source: "assets/" + app.d.unread_page.png }
        // a pencil bracket in the margin: this page hasn't been read yet, so no cf. marks and no index
        Rectangle { x: 60; y: 300; width: 4; height: 560; color: "#8a8a8a" }
        Rectangle { x: 60; y: 300; width: 22; height: 4; color: "#8a8a8a" }
        Rectangle { x: 60; y: 856; width: 22; height: 4; color: "#8a8a8a" }
        Text { x: 40; y: 880; width: 300; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: "#666666"; wrapMode: Text.WordWrap; text: "not yet read" }
        Text { x: 1100; y: 70; width: 460; horizontalAlignment: Text.AlignRight; font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.g3; wrapMode: Text.WordWrap
               text: "Shown only when you open the margin; the bracket disappears once the reader returns the page." }
    } }

    // ================================================================ 14. THE ALMANAC: a year, in your own words (longitudinal)
    Component { id: almanacC; Item {
        Head { running: "Almanac" }
        Text { x: 72; y: 190; text: "Your 2026"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1440; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3; text: "What you wrote about, month by month. Words appear when they first become frequent." }
        Rule { x: 72; y: 400; width: 1476; height: 1 }
        Column { x: 72; y: 430; width: 1476
            Repeater { model: [["Jan", "Gawande · goals · fellowship", "reading"], ["Feb", "hypertriglyceridemia · GDMT · fibrates", "wards"],
                               ["Mar", "Lent · attention · checklists · tomatoes", "adv"], ["Apr", "DKA · insulin", "wards"], ["May", "Berry · place", "adv"],
                               ["Jun", "sleep · personal statement", "wards"], ["Jul", "monsoon · ocotillo · pancreatitis", "gdn"], ["Aug", "creosote · rain", "adv"],
                               ["Sep", "forgiveness · Sacks · gratitude", "adv"], ["Oct", "hyperkalemia · winter greens", "wards"], ["Nov", "the lamps · coordinator email", "bujo"],
                               ["Dec", "heads · lipids", "adv"]]
                delegate: Item { width: 1476; height: 118
                    Text { y: 34; text: modelData[0]; font.family: app.serif; font.pixelSize: 40; font.italic: true; color: app.ink; width: 140 }
                    Text { x: 150; y: 34; text: modelData[1]; font.family: app.serif; font.pixelSize: 40; color: app.ink }
                    Hair { anchors.bottom: parent.bottom; width: parent.width; color: "#9a9a9a" } } } }
        Text { x: 72; y: 1900; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Burst detection over your own vocabulary: no counts, no streaks. Tap a month to open its pages. Printed once a year as the Almanac's front matter." }
    } }
    // ================================================================ 15. ERRATA LEAF: honest uncertainty
    Component { id: errataC; Item {
        Head { back: "Register"; running: "Errata" }
        Text { x: 72; y: 190; text: "Errata"; font.family: app.serif; font.pixelSize: 96; font.italic: true; color: app.ink }
        Text { x: 76; y: 318; width: 1440; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 34; color: app.g3
               text: "Words the reader may have misread. Your ink is never changed; a correction only fixes how the Register finds it." }
        Rule { x: 72; y: 420; width: 1476; height: 1 }
        Column { x: 72; y: 450; width: 1476; spacing: 0
            Repeater { model: app.d.errata
                delegate: Item { width: 1476; height: 330
                    Caps { y: 30; text: app.shortT(modelData.title) + "  ·  page " + modelData.n + ", line " + modelData.line; color: app.ink; font.pixelSize: 22 }
                    Ink { y: 80; height: 120; width: 420; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.word_clip.src }
                    Text { x: 470; y: 96; textFormat: Text.StyledText; font.family: app.serif; font.pixelSize: 44; color: app.ink
                           text: "<i>for</i> " + modelData.read + "&nbsp;&nbsp;<i>read</i> " + modelData.likely }
                    Ink { x: 470; y: 180; height: 70; width: 900; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.line_clip.src }
                    Row { x: 1130; y: 92; spacing: 24
                        Rectangle { width: 56; height: 56; border.color: app.ink; border.width: 3 }
                        Text { y: 8; text: "tick to accept"; font.family: app.serif; font.italic: true; font.pixelSize: 28; color: app.g3 } }
                    Hair { anchors.bottom: parent.bottom; width: parent.width } } } }
        Text { x: 72; y: 1560; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 30; lineHeight: 1.2; color: app.g3
               text: "Suggestions come from a list of drug and condition names and from your own vocabulary: a word you have written correctly elsewhere outvotes a one-off misreading. Each accepted correction also teaches the search to forgive the same slip next time." }
    } }

    // ================================================================ 16. MARKED PASSAGES: what you boxed and underlined
    Component { id: markedC; Item {
        Head { back: "Register"; running: "Marked passages" }
        Text { x: 72; y: 190; text: "What you marked"; font.family: app.serif; font.pixelSize: 96; color: app.ink }
        Text { x: 76; y: 318; width: 1440; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 34; color: app.g3
               text: "Lines you drew a box around, in every notebook. Your own emphasis, found by its shape." }
        Rule { x: 72; y: 410; width: 1476; height: 1 }
        Column { x: 72; y: 460; spacing: 60
            Repeater { model: app.d.boxed
                delegate: Column { spacing: 14
                    Ink { height: 150; width: 1400; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                    Source { p: modelData } } } }
        Text { x: 72; y: 1880; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Boxes, underlines and circled words also weigh more everywhere else: in the Register, in see-also slips, and in Echoes." }
    } }

    // ================================================================ 17. CONTENTS: a table of contents from your headings
    Component { id: contentsC; Item {
        Head { back: "Wards — Internal Medicine"; running: "Contents" }
        Caps { x: 72; y: 210; text: "Wards — Internal Medicine"; color: app.ink }
        Text { x: 66; y: 250; text: "Contents"; font.family: app.serif; font.pixelSize: 110; font.italic: true; color: app.ink }
        Rule { x: 72; y: 420; width: 1476; height: 1 }
        Column { x: 72; y: 450; width: 1476
            Repeater { model: app.d.contents
                delegate: Item { width: 1476; height: 168
                    Ink { y: 30; height: 100; width: 900; horizontalAlignment: Image.AlignLeft; source: "assets/" + modelData.clip.src }
                    // dot leader to the folio, as in a printed book
                    Text { x: 960; y: 56; width: 380; elide: Text.ElideNone; clip: true; text: "· · · · · · · · · · · · · · · · · · · · · · ·"; font.family: app.serif; font.pixelSize: 30; color: "#8a8a8a" }
                    Text { anchors.right: parent.right; y: 44; text: modelData.n; font.family: app.serif; font.pixelSize: 44; color: app.ink }
                    Text { x: 960; y: 104; text: app.nice(modelData.date); font.family: app.serif; font.italic: true; font.pixelSize: 24; color: app.g3 } } } }
        Text { x: 72; y: 1900; width: 1476; wrapMode: Text.WordWrap; font.family: app.serif; font.pixelSize: 28; color: app.g3
               text: "Built from the lines you underlined at the top of a page. Opens from the notebook's first page, like front matter; tap an entry to turn to it." }
    } }

    // ================================================================ 18. A HANDWRITTEN CROSS-REFERENCE THAT RESOLVES
    Component { id: xrefC; Item {
        Image { anchors.fill: parent; source: "assets/" + app.d.xref.png }
        // dotted ochre rule under your own "link back to…" line: the only sign it resolves
        Row { x: app.d.xref.line_bbox[0]; y: app.d.xref.line_bbox[3] + 14; spacing: 8
            Repeater { model: Math.floor((app.d.xref.line_bbox[2] - app.d.xref.line_bbox[0]) / 22)
                Rectangle { width: 12; height: 5; color: app.ochre } } }
        Rectangle { x: 150; y: 1100; width: 1320; height: 520; color: "white"; border.color: app.ink; border.width: 3
            Rectangle { x: 10; y: 10; width: parent.width - 20; height: parent.height - 20; color: "transparent"; border.color: app.ink; border.width: 1 }
            Caps { x: 44; y: 40; text: "Your note points to"; color: app.ochre }
            Text { x: 44; y: 90; textFormat: Text.StyledText; font.family: app.serif; font.pixelSize: 36; color: app.ink
                   text: "Wards, page " + app.d.xref.target.n + "  <font color='#555555'>· " + app.nice(app.d.xref.target.date) + "</font>" }
            Ink { x: 44; y: 150; width: 1200; height: 250; horizontalAlignment: Image.AlignLeft; source: "assets/" + app.d.xref.target.clip.src }
            Text { x: 44; y: 430; width: 1220; wrapMode: Text.WordWrap; font.family: app.serif; font.italic: true; font.pixelSize: 28; color: app.g3
                   text: "Matched “TG page in Feb” to the February page headed Hypertriglyceridemia.   Open ›     Not this page" } }
    } }
}
