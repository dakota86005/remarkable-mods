// YNAB for the reMarkable Paper Pro (AppLoad app). Version 1.0: read everything, change nothing.
// Talks to https://api.ynab.com/v1 with a personal access token kept in
// /home/root/.local/share/ynab/token, and opens from a saved copy (cache.json) so it works offline.
import QtQuick 2.15
import "logic.js" as L

Rectangle {
    id: app
    anchors.fill: parent
    color: "white"

    // ---- AppLoad contract
    signal close
    function unloading() { syncTimer.stop(); watchdog.stop(); }

    // ---- look
    readonly property real u: width / 1620
    readonly property real ch: height / u                  // canvas height in design px
    readonly property string serif: fRegular.name || "serif"
    readonly property color ink: "#000000"
    readonly property color soft: "#555555"
    readonly property color faint: "#8a8a8a"               // hairlines only
    // Gallery 3 colours, used only where they carry meaning (as in YNAB itself)
    readonly property color green: "#3a7d44"
    readonly property color ochre: "#d9a21b"
    readonly property color red: "#c0392b"
    readonly property var flagColors: ({ red: "#c0392b", orange: "#e07b2a", yellow: "#e3bd1f",
                                         green: "#3a7d44", blue: "#2f6db5", purple: "#7b4ba8" })
    readonly property int margin: 96

    FontLoader { id: fRegular; source: "fonts/Serif-Regular.ttf" }
    FontLoader { id: fSemi; source: "fonts/Serif-SemiBold.ttf" }
    FontLoader { id: fItalic; source: "fonts/Serif-Italic.ttf" }

    // ---- files
    readonly property string dir: "file:///home/root/.local/share/ynab/"
    property string apiBase: "https://api.ynab.com/v1"

    // ---- state
    property bool loaded: false
    property string token: ""
    property var plans: []
    property string planId: ""
    property var cf: L.USD
    property var folded: ({})                 // planId -> { groupId: true }
    property var store: ({})                  // planId -> { month, accounts, txns, know:{a,t}, since, at }
    property var months: ({})                 // isoMonth -> month detail (this session)
    property string month: L.monthStart(new Date())
    property var today: new Date()
    property bool syncing: false
    property string note: ""
    property string tab: "plan"               // plan | approve | accounts
    property int page: 0
    property var stack: []                    // sheets: { kind, ... }
    property int tick: 0                      // bumped when store changes, so bindings re-read it

    readonly property var cur: { tick; return app.store[app.planId] || null; }
    readonly property string thisMonth: L.monthStart(app.today)
    readonly property var monthData: {
        tick;
        if (app.month === app.thisMonth && app.cur && app.cur.month) return app.cur.month;
        return app.months[app.month] || null;
    }
    readonly property var planName: {
        for (var i = 0; i < app.plans.length; i++) if (app.plans[i].id === app.planId) return app.plans[i].name;
        return "";
    }
    readonly property var sheetTop: app.stack.length ? app.stack[app.stack.length - 1] : null

    function money(m, o) { return L.money(m, app.cf, o); }

    // =========================================================== files
    function readFile(name, cb) {
        var done = false;
        try {
            var req = new XMLHttpRequest();
            req.open("GET", app.dir + name);
            req.onreadystatechange = function () {
                if (req.readyState !== XMLHttpRequest.DONE || done) return;
                done = true;
                cb(req.responseText || "");
            };
            req.send();
        } catch (e) {
            console.log("ynab: read " + name + " threw " + e);
            if (!done) { done = true; cb(""); }
        }
    }
    function writeFile(name, text) {
        try {
            var req = new XMLHttpRequest();
            req.open("PUT", app.dir + name);
            req.send(text);
        } catch (e) {
            console.log("ynab: write " + name + " threw " + e);
        }
    }
    function saveSettings() {
        var s = { v: 1, planId: app.planId, folded: app.folded, plans: app.plans };
        if (app.apiBase !== "https://api.ynab.com/v1") s.api = app.apiBase;
        writeFile("settings.json", JSON.stringify(s));
    }
    function saveCache() { writeFile("cache.json", JSON.stringify({ v: 1, store: app.store })); }

    function load() {
        readFile("settings.json", function (t) {
            try {
                if (t) {
                    var s = JSON.parse(t);
                    if (s.planId) app.planId = s.planId;
                    if (s.folded) app.folded = s.folded;
                    if (s.plans) app.plans = s.plans;
                    if (s.api) app.apiBase = s.api;
                }
            } catch (e) { console.log("ynab: settings unreadable " + e); }
            app.pickCurrency();
            app.readFile("token", function (tk) {
                app.token = L.cleanToken(tk);
                app.readFile("cache.json", function (c) {
                    try { if (c) { var o = JSON.parse(c); if (o.store) app.store = o.store; } }
                    catch (e) { console.log("ynab: saved copy unreadable " + e); }
                    app.tick++;
                    app.loaded = true;
                    if (app.token) app.sync(false);
                });
            });
        });
    }
    Component.onCompleted: load()

    // =========================================================== network
    property var inflight: []                 // { req, at, done }

    function api(path, done) {
        var entry = { req: null, at: Date.now(), done: done, finished: false };
        try {
            var req = new XMLHttpRequest();
            entry.req = req;
            req.open("GET", app.apiBase + path);
            req.setRequestHeader("Authorization", "Bearer " + app.token);
            req.setRequestHeader("Accept", "application/json");
            req.onreadystatechange = function () {
                if (req.readyState !== XMLHttpRequest.DONE || entry.finished) return;
                entry.finished = true;
                var body = null;
                try { body = req.responseText ? JSON.parse(req.responseText) : null; } catch (e) {}
                done(req.status, body);
            };
            app.inflight.push(entry);
            watchdog.start();
            req.send();
        } catch (e) {
            entry.finished = true;
            done(0, null);
        }
    }
    Timer {
        id: watchdog
        interval: 5000; repeat: true
        onTriggered: {
            var keep = [];
            app.inflight.forEach(function (e) {
                if (e.finished) return;
                if (Date.now() - e.at > 40000) {
                    e.finished = true;
                    try { e.req.abort(); } catch (x) {}
                    e.done(0, null);
                } else keep.push(e);
            });
            app.inflight = keep;
            if (!keep.length) stop();
        }
    }

    function problem(status, body) {
        if (status === 401) return "YNAB didn’t accept the token. Check it in Settings.";
        if (status === 429) return "YNAB asked to slow down for a bit. Showing the saved copy.";
        if (status === 404) return "That plan isn’t in your YNAB account any more.";
        if (status === 0) return "Couldn’t reach YNAB. Showing the saved copy.";
        var d = body && body.error && body.error.detail;
        return "YNAB answered " + status + (d ? ": " + d : ".");
    }

    // Plans list; picks the default plan the first time.
    function fetchPlans(then) {
        app.api("/plans", function (st, b) {
            if (st !== 200 || !b || !b.data) { then(st, b); return; }
            var list = b.data.plans || b.data.budgets || [];
            list.sort(function (x, y) { return (y.last_modified_on || "") < (x.last_modified_on || "") ? -1 : 1; });
            app.plans = list.map(function (p) { return { id: p.id, name: p.name, currency_format: p.currency_format, last_modified_on: p.last_modified_on }; });
            var def = b.data.default_plan || b.data.default_budget;
            var ok = app.plans.some(function (p) { return p.id === app.planId; });
            if (!ok) app.planId = def && def.id ? def.id : (app.plans.length ? app.plans[0].id : "");
            app.pickCurrency();
            app.saveSettings();
            then(200, b);
        });
    }
    function pickCurrency() {
        for (var i = 0; i < app.plans.length; i++)
            if (app.plans[i].id === app.planId && app.plans[i].currency_format) { app.cf = app.plans[i].currency_format; return; }
        app.cf = L.USD;
    }

    // One sync = the viewed month + accounts (delta) + transactions (delta). About 3 requests.
    function sync(manual) {
        if (app.syncing || !app.token) return;
        app.syncing = true;
        app.note = "";
        app.today = new Date();
        var needPlans = !app.planId || !app.plans.length || manual;
        if (needPlans) app.fetchPlans(function (st, b) {
            if (st !== 200) { app.syncing = false; app.note = app.problem(st, b); return; }
            if (!app.planId) { app.syncing = false; app.note = "There are no plans in this YNAB account yet."; return; }
            app.syncPlan();
        });
        else app.syncPlan();
    }

    function syncPlan() {
        var pid = app.planId;
        var s = app.store[pid] || { month: null, accounts: [], txns: [], know: {}, since: "", at: 0 };
        var since = L.addMonths(app.thisMonth, -1);
        if (s.since !== since) { s.txns = L.trim(s.txns, since); s.know.t = 0; s.since = since; }
        var left = 3, failed = null, wanted = app.month;
        function finish(st, b) {
            if (st !== 200 && !failed) failed = { st: st, b: b };
            if (--left > 0) return;
            if (pid !== app.planId) { app.syncing = false; return; }       // switched plans meanwhile
            if (!failed) s.at = Date.now();
            var st2 = app.store; st2[pid] = s; app.store = st2;
            app.tick++;
            app.saveCache();
            app.syncing = false;
            app.note = failed ? app.problem(failed.st, failed.b) : "";
        }
        var base = "/plans/" + pid;
        app.api(base + "/months/" + (wanted === app.thisMonth ? "current" : wanted), function (st, b) {
            if (st === 200 && b && b.data && b.data.month) {
                if (wanted === app.thisMonth) s.month = b.data.month;
                var m = app.months; m[wanted] = b.data.month; app.months = m;
            }
            finish(st, b);
        });
        app.api(base + "/accounts" + (s.know.a ? "?last_knowledge_of_server=" + s.know.a : ""), function (st, b) {
            if (st === 200 && b && b.data) {
                s.accounts = s.know.a ? L.merge(s.accounts, b.data.accounts) : (b.data.accounts || []).filter(function (a) { return !a.deleted; });
                s.know.a = b.data.server_knowledge || 0;
            }
            finish(st, b);
        });
        app.api(base + "/transactions?since_date=" + since + (s.know.t ? "&last_knowledge_of_server=" + s.know.t : ""), function (st, b) {
            if (st === 200 && b && b.data) {
                s.txns = L.trim(s.know.t ? L.merge(s.txns, b.data.transactions) : (b.data.transactions || []).filter(function (t) { return !t.deleted; }), since);
                s.know.t = b.data.server_knowledge || 0;
            }
            finish(st, b);
        });
    }

    // A month other than this one: fetched when shown, kept for the session.
    function showMonth(m) {
        app.month = m;
        app.page = 0;
        if (m === app.thisMonth || app.months[m] || !app.token) return;
        app.syncing = true;
        app.api("/plans/" + app.planId + "/months/" + m, function (st, b) {
            app.syncing = false;
            if (st === 200 && b && b.data && b.data.month) { var x = app.months; x[m] = b.data.month; app.months = x; app.tick++; }
            else app.note = app.problem(st, b);
        });
    }

    // Older lines for one account's register (not saved).
    property var older: ({})                  // accountId -> [txns]
    property bool loadingOlder: false
    function loadOlder(accountId) {
        if (app.loadingOlder) return;
        app.loadingOlder = true;
        var since = L.addMonths(app.thisMonth, -6);
        app.api("/plans/" + app.planId + "/accounts/" + accountId + "/transactions?since_date=" + since, function (st, b) {
            app.loadingOlder = false;
            if (st === 200 && b && b.data) { var o = app.older; o[accountId] = (b.data.transactions || []).filter(function (t) { return !t.deleted; }); app.older = o; app.tick++; }
            else app.note = app.problem(st, b);
        });
    }

    function choosePlan(id) {
        if (id === app.planId) { app.closeSheet(); return; }
        app.planId = id;
        app.months = ({});
        app.older = ({});
        app.month = app.thisMonth;
        app.page = 0;
        app.pickCurrency();
        app.saveSettings();
        app.stack = [];
        app.tick++;
        app.sync(false);
    }

    function saveToken(t) {
        var c = L.cleanToken(t);
        if (!L.tokenLooksRight(c)) return false;
        app.token = c;
        app.writeFile("token", c + "\n");
        app.plans = [];
        app.planId = "";
        app.store = ({});
        app.months = ({});
        app.tick++;
        app.saveCache();
        app.sync(true);
        return true;
    }
    function forgetToken() {
        app.token = "";
        app.writeFile("token", "");
        app.store = ({});
        app.plans = [];
        app.planId = "";
        app.tick++;
        app.saveCache();
        app.saveSettings();
        app.stack = [];
    }

    // Every 15 minutes while open, and again whenever the app comes back to the screen.
    Timer { id: syncTimer; interval: 15 * 60000; repeat: true; running: app.loaded && !!app.token; onTriggered: app.sync(false) }
    onVisibleChanged: if (visible && app.loaded && app.token && app.cur && Date.now() - app.cur.at > 120000) app.sync(false)

    // =========================================================== sheets
    function openSheet(s) { var st = app.stack.slice(); st.push(s); app.stack = st; }
    function closeSheet() { var st = app.stack.slice(); st.pop(); app.stack = st; }

    // =========================================================== derived lists
    readonly property var planGroups: { tick; return L.groups(app.monthData); }
    readonly property var foldedHere: {
        tick;
        if (app.folded[app.planId]) return app.folded[app.planId];
        return L.defaultFolded(app.planGroups);
    }
    function toggleFold(gid) {
        var f = JSON.parse(JSON.stringify(app.foldedHere));
        if (f[gid]) delete f[gid]; else f[gid] = true;
        var all = app.folded; all[app.planId] = f; app.folded = all;
        app.tick++;
        app.saveSettings();
    }
    readonly property var toApprove: { tick; return app.cur ? L.unapproved(app.cur.txns) : []; }
    readonly property var accountGroups: { tick; return app.cur ? L.accountGroups(app.cur.accounts) : []; }

    readonly property var rows: {
        if (app.tab === "plan") return L.planRows(app.planGroups, app.foldedHere);
        if (app.tab === "approve") return L.dayRows(app.toApprove, app.today);
        return L.accountRows(app.accountGroups);
    }
    readonly property int headH: 104
    readonly property int rowH: app.tab === "plan" ? 132 : 140
    readonly property real listTop: 560
    readonly property real listBottom: app.ch - 170
    readonly property var pages: L.paginate(app.rows, app.listBottom - app.listTop, app.headH, app.rowH)
    onTabChanged: page = 0
    onPagesChanged: if (page >= pages.length) page = Math.max(0, pages.length - 1)

    // =========================================================== little parts
    component Label: Text {
        font.family: app.serif
        font.pixelSize: 36 * app.u
        color: app.ink
        textFormat: Text.PlainText
    }

    component Button: Rectangle {
        id: btn
        property string text: ""
        property bool filled: false
        property bool active: true
        property real fontSize: 34
        signal tapped
        width: Math.max(180 * app.u, lab.implicitWidth + 64 * app.u)
        height: 84 * app.u
        radius: 6 * app.u
        color: filled && active ? app.ink : "white"
        border.width: (active ? 3 : 2) * app.u
        border.color: active ? app.ink : app.soft
        Label {
            id: lab
            anchors.centerIn: parent
            text: btn.text
            font.family: app.serif; font.weight: Font.DemiBold
            font.pixelSize: btn.fontSize * app.u
            color: btn.filled && btn.active ? "white" : (btn.active ? app.ink : app.soft)
        }
        MouseArea { anchors.fill: parent; anchors.margins: -10 * app.u; enabled: btn.active; onClicked: btn.tapped() }
    }

    component Link: Item {
        id: lk
        property string text: ""
        property real fontSize: 34
        signal tapped
        width: ll.implicitWidth
        height: 70 * app.u
        Label { id: ll; anchors.verticalCenter: parent.verticalCenter; text: lk.text; font.pixelSize: lk.fontSize * app.u; color: app.soft }
        MouseArea { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: lk.tapped() }
    }

    component Tab: Item {
        id: tb
        property string text: ""
        property bool active: false
        property int count: 0
        signal tapped
        width: tl.implicitWidth + (cnt.visible ? cnt.width + 14 * app.u : 0) + 8 * app.u
        height: 90 * app.u
        Label {
            id: tl
            text: tb.text
            font.pixelSize: 46 * app.u
            font.weight: tb.active ? Font.DemiBold : Font.Normal
            color: tb.active ? app.ink : app.soft
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
        }
        Rectangle {
            id: cnt
            visible: tb.count > 0
            anchors.left: tl.right; anchors.leftMargin: 14 * app.u
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(height, cl.implicitWidth + 24 * app.u); height: 48 * app.u; radius: height / 2
            color: app.ochre
            Label { id: cl; anchors.centerIn: parent; text: "" + tb.count; font.pixelSize: 28 * app.u; font.weight: Font.DemiBold }
        }
        Rectangle { visible: tb.active; anchors.bottom: parent.bottom; width: parent.width; height: 5 * app.u; color: app.ink }
        MouseArea { anchors.fill: parent; anchors.margins: -16 * app.u; onClicked: tb.tapped() }
    }

    // The Available amount, coloured the way YNAB colours it.
    component Pill: Rectangle {
        id: pl
        property real amount: 0
        property string kind: "zero"           // funded | under | over | zero
        property real fontSize: 34
        width: pt.implicitWidth + 40 * app.u
        height: (pl.fontSize + 26) * app.u
        radius: height / 2
        color: kind === "funded" ? app.green : kind === "under" ? app.ochre : kind === "over" ? app.red : "white"
        border.width: kind === "zero" ? 2 * app.u : 0
        border.color: app.soft
        Label {
            id: pt
            anchors.centerIn: parent
            text: app.money(pl.amount)
            font.pixelSize: pl.fontSize * app.u
            font.weight: Font.DemiBold
            color: pl.kind === "funded" || pl.kind === "over" ? "white" : pl.kind === "under" ? app.ink : app.soft
        }
    }

    // Cleared state: open ring (uncleared), green disc with C (cleared), black disc with a bar (reconciled).
    component ClearedMark: Rectangle {
        id: cm
        property string state_: "uncleared"
        width: 40 * app.u; height: width; radius: width / 2
        color: state_ === "cleared" ? app.green : state_ === "reconciled" ? app.ink : "white"
        border.width: state_ === "uncleared" ? 3 * app.u : 0
        border.color: app.soft
        Label {
            anchors.centerIn: parent
            visible: cm.state_ !== "uncleared"
            text: cm.state_ === "reconciled" ? "R" : "C"
            font.pixelSize: 24 * app.u; font.weight: Font.DemiBold
            color: "white"
        }
    }

    component Eyebrow: Label {
        font.pixelSize: 26 * app.u
        font.letterSpacing: 4 * app.u
        color: app.soft
    }

    component Pager: Item {
        id: pg
        property int page: 0
        property int count: 1
        signal go(int p)
        visible: count > 1
        height: 90 * app.u
        Rectangle { width: parent.width; height: 2 * app.u; color: app.ink }
        Link { anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; text: "‹ Previous"; visible: pg.page > 0; onTapped: pg.go(pg.page - 1) }
        Label { anchors.centerIn: parent; text: (pg.page + 1) + " of " + pg.count; font.italic: true; font.pixelSize: 32 * app.u; color: app.soft }
        Link { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: "Next ›"; visible: pg.page < pg.count - 1; onTapped: pg.go(pg.page + 1) }
    }

    component TxnRow: Item {
        id: tr
        property var t: null
        property string mode: "approve"           // approve | register | category
        width: parent ? parent.width : 0
        height: 140 * app.u
        MouseArea { anchors.fill: parent; onClicked: if (tr.t) app.openSheet({ kind: "txn", t: tr.t.parent || tr.t }) }
        Rectangle {
            visible: !!tr.t && !!tr.t.flag_color
            x: -28 * app.u; y: 24 * app.u
            width: 10 * app.u; height: parent.height - 48 * app.u
            color: tr.t && tr.t.flag_color ? (app.flagColors[tr.t.flag_color] || app.soft) : "white"
        }
        Label {
            id: py
            y: 22 * app.u
            width: parent.width - amt.width - 120 * app.u
            elide: Text.ElideRight
            text: L.payeeOf(tr.t)
            font.pixelSize: 40 * app.u
        }
        Row {
            anchors.top: py.bottom; anchors.topMargin: 4 * app.u
            spacing: 12 * app.u
            width: py.width
            Rectangle {
                id: need
                visible: !!tr.t && !L.categoryOf(tr.t) && !tr.t.transfer_account_id && tr.t.amount < 0
                width: 18 * app.u; height: width; radius: width / 2; color: app.ochre
                anchors.verticalCenter: parent.verticalCenter
            }
            Label {
                width: parent.width - (need.visible ? need.width + 12 * app.u : 0)
                elide: Text.ElideRight
                font.italic: true
                font.pixelSize: 28 * app.u
                color: app.soft
                text: {
                    var t = tr.t;
                    if (!t) return "";
                    var cat = L.categoryOf(t) || (t.amount < 0 && !t.transfer_account_id ? "Needs a category" : "");
                    if (t.transfer_account_id) cat = "Transfer";
                    var bits = [];
                    if (tr.mode === "approve") { bits.push(t.account_name); if (cat) bits.push(cat); }
                    else if (tr.mode === "register") { if (cat) bits.push(cat); if (t.memo) bits.push(t.memo); }
                    else { bits.push(t.account_name); if (t.memo) bits.push(t.memo); }
                    return bits.join("  ·  ");
                }
            }
        }
        Label {
            id: amt
            anchors.right: mark.left; anchors.rightMargin: 24 * app.u
            anchors.verticalCenter: parent.verticalCenter
            text: tr.t ? app.money(tr.t.amount, { plus: true }) : ""
            font.pixelSize: 40 * app.u
            font.weight: Font.DemiBold
            color: tr.t && tr.t.amount > 0 ? app.green : app.ink
        }
        ClearedMark {
            id: mark
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            state_: tr.t ? tr.t.cleared : "uncleared"
        }
    }

    component DayHead: Item {
        property string text: ""
        width: parent ? parent.width : 0
        height: app.headH * app.u
        Eyebrow { anchors.bottom: parent.bottom; anchors.bottomMargin: 16 * app.u; text: parent.text.toUpperCase() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
    }

    // A text field that brings up the tablet's keyboard (falls back to a plain TextInput).
    component Field: Rectangle {
        id: fd
        property var input: null
        property string placeholder: ""
        property bool secret: false
        signal accepted(string text)
        height: 96 * app.u
        radius: 6 * app.u
        border.width: 2 * app.u
        border.color: app.ink
        color: "white"
        Label {
            anchors.verticalCenter: parent.verticalCenter
            x: 24 * app.u
            visible: !fd.input || fd.input.text === ""
            text: fd.placeholder
            font.italic: true; font.pixelSize: 32 * app.u; color: app.soft
        }
        Component.onCompleted: {
            var specs = ["import QtQuick\nimport xofm.libs.controls 1.0\nGeneralTextInput {}", "import QtQuick\nTextInput {}"];
            for (var i = 0; i < specs.length && !fd.input; i++) {
                try { fd.input = Qt.createQmlObject(specs[i], fd, "ynabInput"); } catch (e) { console.log("ynab: text field " + i + " unavailable: " + e); }
            }
            if (!fd.input) return;
            fd.input.anchors.fill = fd;
            fd.input.anchors.leftMargin = Qt.binding(function () { return 24 * app.u; });
            fd.input.anchors.rightMargin = Qt.binding(function () { return 24 * app.u; });
            fd.input.verticalAlignment = TextInput.AlignVCenter;
            fd.input.font = Qt.binding(function () { return Qt.font({ family: app.serif, pixelSize: Math.max(1, Math.round(32 * app.u)) }); });
            fd.input.color = "black";
            fd.input.clip = true;
            try { fd.input.inputMethodHints = Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhSensitiveData; } catch (e2) {}
            fd.input.accepted.connect(function () { fd.accepted(fd.input.text); });
        }
        MouseArea { anchors.fill: parent; enabled: !!fd.input && !fd.input.activeFocus; onClicked: fd.input.forceActiveFocus() }
        function clear() { if (fd.input) { fd.input.text = ""; fd.input.focus = false; } }
        function text() { return fd.input ? fd.input.text : ""; }
    }

    // =========================================================== welcome (no token yet)
    Item {
        anchors.fill: parent
        visible: app.loaded && !app.token
        z: 5
        Rectangle { anchors.fill: parent; color: "white" }
        MouseArea { anchors.fill: parent }
        Column {
            x: app.margin * app.u
            y: 160 * app.u
            width: (1620 - 2 * app.margin) * app.u
            spacing: 36 * app.u
            Eyebrow { text: "YOU NEED A BUDGET" }
            Label { text: "Your plan, on paper"; font.pixelSize: 104 * app.u; font.weight: Font.DemiBold }
            Label {
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: 38 * app.u
                lineHeight: 1.15
                text: "This app reads your YNAB plan with a personal access token. Make one in YNAB on the web: Account settings › Developer settings › New token. Then type it here."
            }
            Field {
                id: welcomeField
                width: parent.width
                placeholder: "Personal access token"
                onAccepted: (t) => welcomeSave.tapped()
            }
            Row {
                spacing: 32 * app.u
                Button {
                    id: welcomeSave
                    text: "Save token"; filled: true
                    onTapped: {
                        if (app.saveToken(welcomeField.text())) { welcomeField.clear(); welcomeMsg.text = ""; }
                        else welcomeMsg.text = "That doesn’t look like a YNAB token. It’s a long run of letters, numbers and dashes.";
                    }
                }
                Button { text: "Close"; onTapped: app.close() }
            }
            Label { id: welcomeMsg; width: parent.width; wrapMode: Text.WordWrap; font.italic: true; color: app.red; font.pixelSize: 32 * app.u }
            Label {
                width: parent.width
                wrapMode: Text.WordWrap
                font.italic: true
                font.pixelSize: 32 * app.u
                color: app.soft
                lineHeight: 1.15
                text: "Or paste it from reManager’s terminal:\necho YOUR-TOKEN > /home/root/.local/share/ynab/token\nthen close this app and open it again.\n\nThe token stays on this tablet and is only sent to YNAB. You can revoke it in YNAB at any time."
            }
        }
    }

    // =========================================================== header
    Item {
        id: header
        x: app.margin * app.u
        width: (1620 - 2 * app.margin) * app.u
        height: 520 * app.u

        Item {
            id: planLine
            y: 92 * app.u
            width: pl1.implicitWidth + 40 * app.u
            height: 44 * app.u
            Eyebrow {
                id: pl1
                anchors.verticalCenter: parent.verticalCenter
                text: "YNAB  ·  " + (app.planName ? app.planName.toUpperCase() : "YOUR PLAN") + (app.plans.length > 1 ? "   ▾" : "")
            }
            MouseArea { anchors.fill: parent; anchors.margins: -20 * app.u; enabled: app.plans.length > 1; onClicked: app.openSheet({ kind: "plans" }) }
        }
        Row {
            anchors.right: parent.right
            y: 80 * app.u
            spacing: 48 * app.u
            Link { text: "Settings"; onTapped: app.openSheet({ kind: "settings" }) }
            Link { text: "Close ×"; onTapped: app.close() }
        }

        // title: the month on Plan, else the tab's name
        Row {
            id: titleRow
            y: 150 * app.u
            spacing: 28 * app.u
            Label {
                id: title
                text: app.tab === "plan" ? L.monthLabel(app.month, app.today) : app.tab === "approve" ? "To approve" : "Accounts"
                font.weight: Font.DemiBold
                font.pixelSize: 112 * app.u
            }
            Row {
                visible: app.tab === "plan"
                anchors.verticalCenter: title.verticalCenter
                anchors.verticalCenterOffset: 8 * app.u
                spacing: 8 * app.u
                Link { text: " ‹ "; fontSize: 56; onTapped: app.showMonth(L.addMonths(app.month, -1)) }
                Link { text: " › "; fontSize: 56; onTapped: app.showMonth(L.addMonths(app.month, 1)) }
                Link { visible: app.month !== app.thisMonth; text: "  This month"; fontSize: 30; onTapped: app.showMonth(app.thisMonth) }
            }
        }

        // Ready to Assign (Plan) / total working balance (Accounts) / count (To approve)
        Column {
            anchors.right: parent.right
            anchors.top: titleRow.top
            anchors.topMargin: 6 * app.u
            spacing: 10 * app.u
            visible: app.tab === "plan" && !!app.monthData
            Eyebrow { anchors.right: parent.right; text: "READY TO ASSIGN" }
            Pill {
                anchors.right: parent.right
                fontSize: 44
                amount: app.monthData ? app.monthData.to_be_budgeted : 0
                kind: !app.monthData ? "zero" : app.monthData.to_be_budgeted < 0 ? "over" : app.monthData.to_be_budgeted > 0 ? "funded" : "zero"
            }
        }

        Label {
            id: status
            anchors.top: titleRow.bottom
            anchors.topMargin: 8 * app.u
            width: parent.width - refreshBtn.width - 40 * app.u
            font.italic: true
            font.pixelSize: 34 * app.u
            color: app.note ? app.red : app.soft
            elide: Text.ElideRight
            text: {
                if (!app.loaded) return "Opening…";
                if (app.syncing) return "Updating from YNAB…";
                if (app.note) return app.note;
                var bits = [];
                if (app.cur && app.cur.at) bits.push("Updated " + L.clock(app.cur.at, Date.now()));
                if (app.tab === "plan" && app.monthData) {
                    if (app.monthData.age_of_money) bits.push("Age of money " + app.monthData.age_of_money + " days");
                    if (app.monthData.activity) bits.push("Spent " + app.money(-app.monthData.activity));
                }
                return bits.join("  ·  ");
            }
        }
        Button {
            id: refreshBtn
            anchors.right: parent.right
            anchors.verticalCenter: status.verticalCenter
            text: app.syncing ? "Updating…" : "Refresh"
            active: !app.syncing && !!app.token
            onTapped: app.sync(true)
        }
    }

    // ---- tabs
    Item {
        id: tabs
        x: app.margin * app.u
        y: 430 * app.u
        width: (1620 - 2 * app.margin) * app.u
        height: 90 * app.u
        Row {
            spacing: 64 * app.u
            Tab { text: "Plan"; active: app.tab === "plan"; onTapped: app.tab = "plan" }
            Tab { text: "To approve"; count: app.toApprove.length; active: app.tab === "approve"; onTapped: app.tab = "approve" }
            Tab { text: "Accounts"; active: app.tab === "accounts"; onTapped: app.tab = "accounts" }
        }
        Rectangle { anchors.top: parent.bottom; width: parent.width; height: 2 * app.u; color: app.ink }
    }

    // =========================================================== the list
    Column {
        id: list
        x: app.margin * app.u
        y: app.listTop * app.u
        width: (1620 - 2 * app.margin) * app.u
        Repeater {
            model: app.pages.length ? app.pages[Math.min(app.page, app.pages.length - 1)] : []
            delegate: Loader {
                required property var modelData
                width: list.width
                sourceComponent: modelData.head !== undefined
                                 ? (app.tab === "plan" ? groupHead : app.tab === "accounts" ? kindHead : dayHead)
                                 : (app.tab === "plan" ? catRow : app.tab === "accounts" ? accountRow : approveRow)
                onLoaded: item.row = modelData
            }
        }
    }

    Label {
        x: app.margin * app.u
        y: (app.listTop + 60) * app.u
        width: (1620 - 2 * app.margin) * app.u
        visible: app.loaded && !!app.token && app.rows.length === 0
        wrapMode: Text.WordWrap
        font.italic: true
        font.pixelSize: 40 * app.u
        color: app.soft
        text: {
            if (app.syncing && !app.cur) return "Reading your plan for the first time…";
            if (app.tab === "approve") return app.cur ? "Nothing waiting. Every transaction is approved." : "";
            if (app.tab === "plan" && !app.monthData) return app.syncing ? "" : "This month hasn’t been read yet. Tap Refresh when Wi‑Fi is on.";
            if (app.tab === "accounts") return app.cur ? "No open accounts in this plan." : "";
            return "";
        }
    }

    Pager {
        x: app.margin * app.u
        y: (app.ch - 150) * app.u
        width: (1620 - 2 * app.margin) * app.u
        page: app.page
        count: app.pages.length
        onGo: (p) => app.page = p
    }

    Component {
        id: groupHead
        Item {
            id: gh
            property var row: null
            width: list.width
            height: app.headH * app.u
            MouseArea { anchors.fill: parent; onClicked: if (gh.row) app.toggleFold(gh.row.group.id) }
            Eyebrow {
                anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * app.u
                width: parent.width - gt.width - 40 * app.u
                elide: Text.ElideRight
                text: gh.row ? (gh.row.folded ? "+  " : "−  ") + gh.row.head.toUpperCase() : ""
                color: app.ink
                font.weight: Font.DemiBold
            }
            Label {
                id: gt
                anchors.right: parent.right
                anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * app.u
                font.italic: true
                font.pixelSize: 30 * app.u
                color: app.soft
                text: {
                    if (!gh.row) return "";
                    var g = gh.row.group;
                    var s = app.money(g.available) + " available";
                    if (gh.row.folded) s = g.cats.length + (g.cats.length === 1 ? " category  ·  " : " categories  ·  ") + s;
                    return s;
                }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2 * app.u; color: app.ink }
        }
    }

    Component {
        id: catRow
        Item {
            id: cr
            property var row: null
            readonly property var c: row ? row.cat : null
            width: list.width
            height: app.rowH * app.u
            MouseArea { anchors.fill: parent; onClicked: if (cr.c) app.openSheet({ kind: "category", id: cr.c.id }) }
            Label {
                id: cn
                y: 20 * app.u
                width: parent.width - pill.width - 60 * app.u
                elide: Text.ElideRight
                text: cr.c ? cr.c.name : ""
                font.pixelSize: 42 * app.u
            }
            Label {
                anchors.top: cn.bottom; anchors.topMargin: 2 * app.u
                width: cn.width
                elide: Text.ElideRight
                font.italic: true
                font.pixelSize: 28 * app.u
                color: app.soft
                text: {
                    var c = cr.c;
                    if (!c) return "";
                    var bits = ["Assigned " + app.money(c.budgeted)];
                    if (c.activity) bits.push((c.activity < 0 ? "spent " : "in ") + app.money(Math.abs(c.activity)));
                    var st = L.targetStatus(c, app.cf);
                    if (st && st !== "Funded" && c.goal_under_funded > 0) bits.push(st);
                    return bits.join("  ·  ");
                }
            }
            Pill {
                id: pill
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                amount: cr.c ? cr.c.balance : 0
                kind: L.tone(cr.c)
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
        }
    }

    Component {
        id: kindHead
        Item {
            id: kh
            property var row: null
            width: list.width
            height: app.headH * app.u
            Eyebrow { anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * app.u; text: kh.row ? kh.row.head.toUpperCase() : ""; color: app.ink; font.weight: Font.DemiBold }
            Label {
                anchors.right: parent.right
                anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * app.u
                font.italic: true; font.pixelSize: 30 * app.u; color: app.soft
                text: kh.row ? app.money(kh.row.total) : ""
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2 * app.u; color: app.ink }
        }
    }

    Component {
        id: accountRow
        Item {
            id: ar
            property var row: null
            readonly property var a: row ? row.account : null
            width: list.width
            height: app.rowH * app.u
            MouseArea { anchors.fill: parent; onClicked: if (ar.a) app.openSheet({ kind: "register", id: ar.a.id, page: 0 }) }
            Label {
                id: an
                y: 22 * app.u
                width: parent.width - bal.width - 60 * app.u
                elide: Text.ElideRight
                text: ar.a ? ar.a.name : ""
                font.pixelSize: 42 * app.u
            }
            Row {
                anchors.top: an.bottom; anchors.topMargin: 4 * app.u
                spacing: 12 * app.u
                Rectangle {
                    visible: !!ar.a && ar.a.direct_import_in_error === true
                    width: 18 * app.u; height: width; radius: width / 2; color: app.red
                    anchors.verticalCenter: parent.verticalCenter
                }
                Label {
                    width: an.width
                    elide: Text.ElideRight
                    font.italic: true; font.pixelSize: 28 * app.u; color: app.soft
                    text: {
                        var a = ar.a;
                        if (!a) return "";
                        var bits = ["Cleared " + app.money(a.cleared_balance)];
                        if (a.uncleared_balance) bits.push("uncleared " + app.money(a.uncleared_balance));
                        if (a.direct_import_in_error) bits.push("bank connection needs attention");
                        else if (a.last_reconciled_at) bits.push("reconciled " + L.shortDate(a.last_reconciled_at.slice(0, 10), app.today));
                        return bits.join("  ·  ");
                    }
                }
            }
            Label {
                id: bal
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: ar.a ? app.money(ar.a.balance) : ""
                font.pixelSize: 42 * app.u
                font.weight: Font.DemiBold
                color: ar.a && ar.a.balance < 0 ? app.ink : app.ink
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
        }
    }

    Component { id: dayHead; DayHead { property var row: null; text: row ? row.head : "" } }
    Component {
        id: approveRow
        TxnRow {
            property var row: null
            t: row ? row.txn : null
            mode: "approve"
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
        }
    }

    // =========================================================== sheets (one at a time, stacked)
    Rectangle {
        id: sheet
        anchors.fill: parent
        visible: !!app.sheetTop
        color: "white"
        z: 10
        MouseArea { anchors.fill: parent }
        Loader {
            anchors.fill: parent
            sourceComponent: !app.sheetTop ? null
                : app.sheetTop.kind === "category" ? categorySheet
                : app.sheetTop.kind === "txn" ? txnSheet
                : app.sheetTop.kind === "register" ? registerSheet
                : app.sheetTop.kind === "plans" ? plansSheet
                : settingsSheet
        }
    }

    // shared top of every sheet: back link, eyebrow, title
    component SheetTop: Item {
        id: st
        property string back: "‹ Back"
        property string eyebrow: ""
        property string title: ""
        width: (1620 - 2 * app.margin) * app.u
        x: app.margin * app.u
        height: tt.y + tt.height
        Link { y: 70 * app.u; text: st.back; onTapped: app.closeSheet() }
        Link { anchors.right: parent.right; y: 70 * app.u; text: "Close ×"; onTapped: app.close() }
        Eyebrow { id: eb; y: 170 * app.u; text: st.eyebrow.toUpperCase(); width: parent.width; elide: Text.ElideRight }
        Label {
            id: tt
            anchors.top: eb.bottom; anchors.topMargin: 6 * app.u
            width: parent.width
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            text: st.title
            font.weight: Font.DemiBold
            font.pixelSize: 96 * app.u
        }
    }

    function backLabel() {
        var s = app.stack;
        if (s.length < 2) return app.tab === "plan" ? "‹ " + L.monthName(app.month) : app.tab === "approve" ? "‹ To approve" : "‹ Accounts";
        var p = s[s.length - 2];
        if (p.kind === "category") return "‹ Category";
        if (p.kind === "register") return "‹ Account";
        return "‹ Back";
    }

    function findCat(id) {
        var m = app.monthData;
        if (!m) return null;
        for (var i = 0; i < m.categories.length; i++) if (m.categories[i].id === id) return m.categories[i];
        return null;
    }
    function findAccount(id) {
        var a = app.cur ? app.cur.accounts : [];
        for (var i = 0; i < a.length; i++) if (a[i].id === id) return a[i];
        return null;
    }
    function setSheetPage(p) { var s = app.stack.slice(); var t = JSON.parse(JSON.stringify(s[s.length - 1])); t.page = p; s[s.length - 1] = t; app.stack = s; }

    // ---- figure: small label over a number
    component Figure: Column {
        property string label: ""
        property string value: ""
        property color valueColor: app.ink
        spacing: 4 * app.u
        Eyebrow { text: parent.label.toUpperCase() }
        Label { text: parent.value; font.pixelSize: 48 * app.u; font.weight: Font.DemiBold; color: parent.valueColor }
    }

    Component {
        id: categorySheet
        Item {
            id: cs
            readonly property var c: { app.tick; return app.findCat(app.sheetTop ? app.sheetTop.id : ""); }
            readonly property var txns: { app.tick; return cs.c && app.cur ? L.forCategory(app.cur.txns, cs.c.id, app.month) : []; }
            readonly property real listY: noteBox.y + noteBox.height + 40
            readonly property var pages: L.paginate(L.dayRows(cs.txns, app.today), app.ch - 170 - cs.listY / app.u, app.headH, 140)
            readonly property int pg: Math.min(app.sheetTop && app.sheetTop.page ? app.sheetTop.page : 0, Math.max(0, cs.pages.length - 1))
            SheetTop { id: top1; back: app.backLabel(); eyebrow: cs.c ? cs.c.category_group_name + "  ·  " + L.monthLabel(app.month, app.today) : ""; title: cs.c ? cs.c.name : "Not in this month" }
            Pill {
                id: bigPill
                anchors.right: top1.right
                y: 160 * app.u
                fontSize: 48
                visible: !!cs.c
                amount: cs.c ? cs.c.balance : 0
                kind: L.tone(cs.c)
            }
            Row {
                id: figs
                x: app.margin * app.u
                anchors.top: top1.bottom; anchors.topMargin: 40 * app.u
                spacing: 110 * app.u
                visible: !!cs.c
                Figure { label: "Assigned"; value: cs.c ? app.money(cs.c.budgeted) : "" }
                Figure { label: "Activity"; value: cs.c ? app.money(cs.c.activity) : "" }
                Figure { label: "Available"; value: cs.c ? app.money(cs.c.balance) : ""; valueColor: cs.c && cs.c.balance < 0 ? app.red : app.ink }
            }
            Column {
                id: tgt
                x: app.margin * app.u
                width: top1.width
                anchors.top: figs.bottom; anchors.topMargin: 40 * app.u
                spacing: 6 * app.u
                visible: !!cs.c && !!cs.c.goal_type
                Eyebrow { text: "TARGET" }
                Label { width: parent.width; wrapMode: Text.WordWrap; text: cs.c ? L.targetText(cs.c, app.cf, app.today) : ""; font.pixelSize: 38 * app.u }
                Row {
                    spacing: 14 * app.u
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 20 * app.u; height: width; radius: width / 2
                        color: cs.c && cs.c.goal_under_funded > 0 ? app.ochre : app.green
                        visible: !!cs.c && !cs.c.goal_snoozed_at
                    }
                    Label { text: cs.c ? L.targetStatus(cs.c, app.cf) : ""; font.italic: true; font.pixelSize: 32 * app.u; color: app.soft }
                }
            }
            Rectangle {
                id: noteBox
                x: app.margin * app.u
                width: top1.width
                anchors.top: tgt.visible ? tgt.bottom : figs.bottom
                anchors.topMargin: (cs.c && cs.c.note ? 40 : 0) * app.u
                height: cs.c && cs.c.note ? noteText.implicitHeight + 64 * app.u : 0
                visible: !!cs.c && !!cs.c.note
                color: "white"
                border.width: 2 * app.u; border.color: app.soft
                radius: 6 * app.u
                Label {
                    id: noteText
                    x: 32 * app.u; y: 32 * app.u
                    width: parent.width - 64 * app.u
                    wrapMode: Text.WordWrap
                    font.italic: true
                    font.pixelSize: 34 * app.u
                    lineHeight: 1.15
                    text: cs.c && cs.c.note ? cs.c.note : ""
                }
            }
            Column {
                id: ctl
                x: app.margin * app.u
                y: cs.listY
                width: top1.width
                Item {
                    width: parent.width; height: 70 * app.u
                    Eyebrow { anchors.bottom: parent.bottom; anchors.bottomMargin: 10 * app.u; text: "THIS MONTH" + (cs.txns.length ? "  ·  " + cs.txns.length : ""); color: app.ink; font.weight: Font.DemiBold }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2 * app.u; color: app.ink }
                }
                Label {
                    visible: cs.txns.length === 0
                    topPadding: 30 * app.u
                    font.italic: true; color: app.soft; font.pixelSize: 34 * app.u
                    text: app.month < L.addMonths(app.thisMonth, -1) ? "Transactions from this far back aren’t kept on the tablet." : "No transactions yet."
                }
                Repeater {
                    model: cs.pages.length ? cs.pages[cs.pg] : []
                    delegate: Loader {
                        required property var modelData
                        width: ctl.width
                        sourceComponent: modelData.head !== undefined ? sheetDayHead : catTxnRow
                        onLoaded: item.row = modelData
                    }
                }
            }
            Pager {
                x: app.margin * app.u
                y: (app.ch - 150) * app.u
                width: top1.width
                page: cs.pg
                count: cs.pages.length
                onGo: (p) => app.setSheetPage(p)
            }
        }
    }
    Component { id: sheetDayHead; DayHead { property var row: null; text: row ? row.head : "" } }
    Component { id: catTxnRow; TxnRow { property var row: null; t: row ? row.txn : null; mode: "category" } }
    Component { id: regTxnRow; TxnRow { property var row: null; t: row ? row.txn : null; mode: "register" } }

    Component {
        id: registerSheet
        Item {
            id: rs
            readonly property var a: { app.tick; return app.findAccount(app.sheetTop ? app.sheetTop.id : ""); }
            readonly property var txns: {
                app.tick;
                if (!rs.a || !app.cur) return [];
                var mine = L.forAccount(app.cur.txns, rs.a.id);
                var more = app.older[rs.a.id];
                return more ? L.merge(more, mine) : mine;
            }
            readonly property var rows: L.dayRows(rs.txns, app.today)
            readonly property real listY: (figs2.y + figs2.height + 40 * app.u)
            readonly property var pages: L.paginate(rs.rows, app.ch - 260 - rs.listY / app.u, app.headH, 140)
            readonly property int pg: Math.min(app.sheetTop && app.sheetTop.page ? app.sheetTop.page : 0, Math.max(0, rs.pages.length - 1))
            SheetTop { id: top2; back: app.backLabel(); eyebrow: rs.a ? (rs.a.on_budget ? "On budget" : "Tracking") + "  ·  " + rs.a.type.replace(/([A-Z])/g, " $1").toLowerCase() : ""; title: rs.a ? rs.a.name : "Account" }
            Row {
                id: figs2
                x: app.margin * app.u
                anchors.top: top2.bottom; anchors.topMargin: 40 * app.u
                spacing: 110 * app.u
                Figure { label: "Working"; value: rs.a ? app.money(rs.a.balance) : "" }
                Figure { label: "Cleared"; value: rs.a ? app.money(rs.a.cleared_balance) : "" }
                Figure { label: "Uncleared"; value: rs.a ? app.money(rs.a.uncleared_balance) : "" }
            }
            Label {
                anchors.right: top2.right
                anchors.bottom: figs2.bottom
                font.italic: true; font.pixelSize: 30 * app.u; color: app.soft
                text: rs.a && rs.a.last_reconciled_at ? "Reconciled " + L.shortDate(rs.a.last_reconciled_at.slice(0, 10), app.today) : ""
            }
            Column {
                id: rl
                x: app.margin * app.u
                y: rs.listY
                width: top2.width
                Label {
                    visible: rs.txns.length === 0
                    topPadding: 30 * app.u
                    font.italic: true; color: app.soft; font.pixelSize: 34 * app.u
                    text: "No transactions since " + L.shortDate(app.cur ? app.cur.since : "", app.today) + "."
                }
                Repeater {
                    model: rs.pages.length ? rs.pages[rs.pg] : []
                    delegate: Loader {
                        required property var modelData
                        width: rl.width
                        sourceComponent: modelData.head !== undefined ? sheetDayHead : regTxnRow
                        onLoaded: item.row = modelData
                    }
                }
            }
            Link {
                x: app.margin * app.u
                y: (app.ch - 250) * app.u
                visible: !!rs.a && !app.older[rs.a.id] && rs.pg === rs.pages.length - 1 || (!!rs.a && rs.txns.length === 0 && !app.older[rs.a.id])
                text: app.loadingOlder ? "Reading earlier transactions…" : "Show the last six months"
                onTapped: app.loadOlder(rs.a.id)
            }
            Pager {
                x: app.margin * app.u
                y: (app.ch - 150) * app.u
                width: top2.width
                page: rs.pg
                count: rs.pages.length
                onGo: (p) => app.setSheetPage(p)
            }
        }
    }

    // a label/value line in the transaction sheet
    component Detail: Item {
        property string label: ""
        property string value: ""
        property color dot: "transparent"
        width: parent ? parent.width : 0
        height: Math.max(96 * app.u, dv.implicitHeight + 40 * app.u)
        Eyebrow { y: 34 * app.u; text: parent.label.toUpperCase(); width: 300 * app.u }
        Rectangle {
            id: dd
            visible: parent.dot !== Qt.rgba(0, 0, 0, 0)
            x: 330 * app.u; y: 36 * app.u
            width: 24 * app.u; height: width; radius: width / 2; color: parent.dot
        }
        Label {
            id: dv
            x: (dd.visible ? 372 : 330) * app.u; y: 22 * app.u
            width: parent.width - x
            wrapMode: Text.WordWrap
            text: parent.value
            font.pixelSize: 38 * app.u
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
    }

    Component {
        id: txnSheet
        Item {
            id: xs
            readonly property var t: app.sheetTop ? app.sheetTop.t : null
            SheetTop { id: top3; back: app.backLabel(); eyebrow: xs.t ? L.dayLabel(xs.t.date, app.today) + (xs.t.date ? "  ·  " + L.shortDate(xs.t.date, app.today) : "") : ""; title: L.payeeOf(xs.t) }
            Label {
                id: bigAmt
                x: app.margin * app.u
                anchors.top: top3.bottom; anchors.topMargin: 20 * app.u
                text: xs.t ? app.money(xs.t.amount, { plus: true }) : ""
                font.pixelSize: 120 * app.u
                font.weight: Font.DemiBold
                color: xs.t && xs.t.amount > 0 ? app.green : app.ink
            }
            Rectangle {
                anchors.left: bigAmt.right; anchors.leftMargin: 40 * app.u
                anchors.verticalCenter: bigAmt.verticalCenter
                visible: !!xs.t && xs.t.approved === false
                width: wa.implicitWidth + 40 * app.u; height: 64 * app.u; radius: height / 2
                color: app.ochre
                Label { id: wa; anchors.centerIn: parent; text: "Waiting for approval"; font.pixelSize: 30 * app.u; font.weight: Font.DemiBold }
            }
            Column {
                x: app.margin * app.u
                width: top3.width
                anchors.top: bigAmt.bottom; anchors.topMargin: 30 * app.u
                Rectangle { width: parent.width; height: 2 * app.u; color: app.ink }
                Detail { label: "Account"; value: xs.t ? xs.t.account_name : "" }
                Detail {
                    label: "Category"
                    visible: !!xs.t && !(xs.t.subtransactions && xs.t.subtransactions.length)
                    value: { var t = xs.t; if (!t) return ""; if (t.transfer_account_id) return "Transfer"; return L.categoryOf(t) || "Needs a category"; }
                    dot: xs.t && !L.categoryOf(xs.t) && !xs.t.transfer_account_id ? app.ochre : "transparent"
                }
                Repeater {
                    model: xs.t && xs.t.subtransactions ? xs.t.subtransactions.filter(function (s) { return !s.deleted; }) : []
                    delegate: Detail {
                        required property var modelData
                        required property int index
                        label: index === 0 ? "Split" : ""
                        value: (modelData.category_name || "Needs a category") + "   " + app.money(modelData.amount) + (modelData.memo ? "\n" + modelData.memo : "")
                    }
                }
                Detail { label: "Memo"; visible: !!xs.t && !!xs.t.memo; value: xs.t && xs.t.memo ? xs.t.memo : "" }
                Detail {
                    label: "Cleared"
                    value: !xs.t ? "" : xs.t.cleared === "reconciled" ? "Reconciled" : xs.t.cleared === "cleared" ? "Cleared" : "Not cleared yet"
                    dot: !xs.t ? "transparent" : xs.t.cleared === "cleared" ? app.green : xs.t.cleared === "reconciled" ? app.ink : "transparent"
                }
                Detail {
                    label: "Flag"
                    visible: !!xs.t && !!xs.t.flag_color
                    value: xs.t && xs.t.flag_color ? (xs.t.flag_name || (xs.t.flag_color.charAt(0).toUpperCase() + xs.t.flag_color.slice(1))) : ""
                    dot: xs.t && xs.t.flag_color ? (app.flagColors[xs.t.flag_color] || app.soft) : "transparent"
                }
                Detail { label: "From the bank"; visible: !!xs.t && !!xs.t.import_payee_name_original; value: xs.t && xs.t.import_payee_name_original ? xs.t.import_payee_name_original : "" }
            }
            Label {
                x: app.margin * app.u
                y: (app.ch - 150) * app.u
                width: top3.width
                wrapMode: Text.WordWrap
                font.italic: true; font.pixelSize: 30 * app.u; color: app.soft
                text: "Approving and editing come in the next version. For now, change this in YNAB."
            }
        }
    }

    Component {
        id: plansSheet
        Item {
            SheetTop { id: top4; back: "‹ Back"; eyebrow: "YNAB"; title: "Your plans" }
            Column {
                x: app.margin * app.u
                width: top4.width
                anchors.top: top4.bottom; anchors.topMargin: 40 * app.u
                Rectangle { width: parent.width; height: 2 * app.u; color: app.ink }
                Repeater {
                    model: app.plans
                    delegate: Item {
                        required property var modelData
                        width: parent.width
                        height: 140 * app.u
                        MouseArea { anchors.fill: parent; onClicked: app.choosePlan(modelData.id) }
                        Label { id: pn; y: 24 * app.u; text: modelData.name; font.pixelSize: 46 * app.u; font.weight: modelData.id === app.planId ? Font.DemiBold : Font.Normal }
                        Label {
                            anchors.top: pn.bottom
                            font.italic: true; font.pixelSize: 28 * app.u; color: app.soft
                            text: (modelData.currency_format ? modelData.currency_format.iso_code + "  ·  " : "") + (modelData.last_modified_on ? "changed " + L.shortDate(modelData.last_modified_on.slice(0, 10), app.today) : "")
                        }
                        Label { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; visible: modelData.id === app.planId; text: "Open"; font.italic: true; color: app.soft; font.pixelSize: 32 * app.u }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.faint }
                    }
                }
            }
        }
    }

    Component {
        id: settingsSheet
        Item {
            SheetTop { id: top5; back: "‹ Back"; eyebrow: "YNAB"; title: "Settings" }
            Column {
                x: app.margin * app.u
                width: top5.width
                anchors.top: top5.bottom; anchors.topMargin: 50 * app.u
                spacing: 30 * app.u
                Eyebrow { text: "TOKEN"; color: app.ink; font.weight: Font.DemiBold }
                Label {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: 36 * app.u
                    text: app.token ? "A token is saved, ending in …" + app.token.slice(-4) + "." : "No token saved."
                }
                Field {
                    id: setField
                    width: parent.width
                    placeholder: "Paste or type a new token"
                    onAccepted: (t) => setSave.tapped()
                }
                Row {
                    spacing: 32 * app.u
                    Button {
                        id: setSave
                        text: "Save new token"; filled: true
                        onTapped: {
                            if (app.saveToken(setField.text())) { setField.clear(); setMsg.text = "Saved. Reading your plans…"; }
                            else setMsg.text = "That doesn’t look like a YNAB token.";
                        }
                    }
                    Button { text: "Forget token"; active: !!app.token; onTapped: app.forgetToken() }
                }
                Label { id: setMsg; width: parent.width; wrapMode: Text.WordWrap; font.italic: true; font.pixelSize: 32 * app.u; color: app.soft }
                Item { width: 1; height: 20 * app.u }
                Eyebrow { text: "PLAN"; color: app.ink; font.weight: Font.DemiBold }
                Row {
                    spacing: 32 * app.u
                    Label { anchors.verticalCenter: parent.verticalCenter; text: app.planName || "None yet"; font.pixelSize: 36 * app.u }
                    Button { text: "Switch plan"; active: app.plans.length > 1; onTapped: app.openSheet({ kind: "plans" }) }
                }
                Item { width: 1; height: 20 * app.u }
                Label {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 30 * app.u; color: app.soft
                    lineHeight: 1.15
                    text: "Tap a group’s heading on the Plan page to fold or open it.\nThe token lives in /home/root/.local/share/ynab/token and is only ever sent to api.ynab.com. Revoke it any time in YNAB › Account settings › Developer settings.\nYNAB 1.0 · reads your plan; changes come next."
                }
            }
        }
    }
}
