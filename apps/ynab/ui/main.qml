// YNAB for the reMarkable Paper Pro (AppLoad app), 1.5: set as a ledger in the manner of the Daily Folio.
// Reads and writes your plan through https://api.ynab.com/v1 with a personal access token kept in
// /home/root/.local/share/ynab/token. Opens from a saved copy (cache.json); changes made offline wait in
// outbox.json and go to YNAB in order when the tablet is back online.
import QtQuick 2.15
import "logic.js" as L
import "charts.js" as C

Rectangle {
    id: app
    anchors.fill: parent
    color: "white"

    // ---- AppLoad contract
    signal close
    function unloading() { syncTimer.stop(); watchdog.stop(); }

    // ================================================================ look
    readonly property real u: width / 1620
    readonly property real ch: height / u                  // canvas height in design px
    readonly property real mx: 140                         // side margin (design px)
    readonly property real cw: 1620 - 2 * mx               // content width
    readonly property string headFace: fHead.name || "serif"
    readonly property string bodyFace: fBody.name || "serif"
    readonly property string labelFace: fLabel.name || "sans-serif"
    readonly property color ink: "#000000"
    readonly property color g5: "#555555"
    readonly property color g8: "#8a8a8a"
    readonly property color red: "#b3261e"                 // one red: something wants a decision
    readonly property color ochre: "#c2932b"               // a target's dot
    readonly property color ochreInk: "#8a6512"
    readonly property color green: "#4f7a5b"               // money coming in
    readonly property var flagColors: ({ red: "#b3261e", orange: "#d7782a", yellow: "#d9b21f",
                                         green: "#4f7a5b", blue: "#2f6db5", purple: "#7b4ba8" })
    readonly property real thin: 2
    readonly property real thick: 10

    FontLoader { id: fHead; source: "fonts/Newsreader-Medium.ttf" }
    FontLoader { id: fBody; source: "fonts/Literata-Regular.ttf" }
    FontLoader { source: "fonts/Literata-Italic.ttf" }
    FontLoader { source: "fonts/Literata-SemiBold.ttf" }
    FontLoader { id: fLabel; source: "fonts/LibreFranklin-Bold.ttf" }
    FontLoader { source: "fonts/LibreFranklin-Medium.ttf" }

    // ================================================================ files
    readonly property string dir: "file:///home/root/.local/share/ynab/"
    property string apiBase: "https://api.ynab.com/v1"

    // ================================================================ state
    property bool loaded: false
    property string token: ""
    property var plans: []
    property string planId: ""
    property var cf: L.USD
    property var folded: ({})                 // planId -> { groupId: true }
    property var store: ({})                  // planId -> { month, accounts, txns, sched, know:{a,t,s}, since, at, tried, years }
    property var months: ({})                 // "planId|isoMonth" -> { at, data } (this session)
    property string month: L.monthStart(new Date())
    property var today: new Date()
    property bool syncing: false              // a read of the plan is running
    property bool flushing: false             // a change is on its way to YNAB
    property bool loadingMonth: false         // another month is being read
    property bool checkingToken: false
    property bool wantSync: false             // asked for while busy: run when free
    property bool plansStale: false           // YNAB said a plan is gone: read the plan list again
    property real holdUntil: 0                // YNAB asked us to slow down: no automatic requests until then
    property string note: ""                  // the state of the last read (cleared by the next one)
    property var rejected: []                 // changes YNAB refused: shown until dismissed { id, text }
    property string tab: "plan"               // plan | approve | accounts
    property int page: 0
    property var stack: []                    // sheets, top last: { kind, ... }
    property int tick: 0                      // bumped whenever cached data changes
    property var outbox: []                   // changes waiting for YNAB, oldest first
    property var approvedHere: []             // approved on this visit to To approve: kept in place so rows don't jump
    property bool cannotSave: false
    // what the person did, counted once: a move is two budget writes queued together
    readonly property int pending: { var seen = {}, n = 0; app.outbox.forEach(function (o) { if (!seen[o.g]) { seen[o.g] = true; n++; } }); return n; }
    readonly property bool busy: app.syncing || app.flushing || app.checkingToken

    readonly property var cur: { tick; return app.store[app.planId] || null; }
    readonly property string thisMonth: L.monthStart(app.today)
    // Only the month asked for: a saved copy of November is never shown as December.
    readonly property var monthData: { tick; return app.monthFor(app.month); }
    function monthFor(m) {
        var c = app.store[app.planId];
        if (c && c.month && c.month.month === m) return c.month;
        var x = app.months[app.planId + "|" + m];
        return x ? x.data : null;
    }
    readonly property string planName: {
        for (var i = 0; i < app.plans.length; i++) if (app.plans[i].id === app.planId) return app.plans[i].name;
        return "";
    }
    readonly property var sheetTop: app.stack.length ? app.stack[app.stack.length - 1] : null

    function money(m, o) { return L.money(m, app.cf, o); }
    function num(m) { return L.num(m, app.cf); }
    function snum(m) { return (m < 0 ? "−" : "") + L.num(m, app.cf); }

    // ================================================================ files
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
    // The saved copy and the outbox are written to two files in turn (name.a.json, name.b.json), each
    // with a sequence number, so a power cut mid-write can only spoil the newer one; reading takes the
    // newest that parses.
    property var seqs: ({})
    function saveJson(base, obj) {
        var n = (app.seqs[base] || 0) + 1; var s = app.seqs; s[base] = n; app.seqs = s;
        obj.seq = n;
        app.writeFile(base + (n % 2 ? ".a.json" : ".b.json"), JSON.stringify(obj));
    }
    function loadJson(base, cb) {
        var got = [], broken = false;
        app.readFile(base + ".a.json", function (a) {
            app.readFile(base + ".b.json", function (b) {
                app.readFile(base + ".json", function (c) {              // 1.0 and early 1.1 wrote one file
                    [a, b, c].forEach(function (t, i) {
                        if (!t) return;
                        try { var o = JSON.parse(t); o.seq = o.seq || (i === 2 ? 0 : 1); got.push(o); }
                        catch (e) { broken = true; }
                    });
                    got.sort(function (x, y) { return y.seq - x.seq; });
                    if (got.length) { var s = app.seqs; s[base] = got[0].seq; app.seqs = s; }
                    cb(got.length ? got[0] : null, broken && !got.length);
                });
            });
        });
    }
    // ---- the month's cover: shown on opening once a day (or every time, or never)
    property string coverMode: "daily"
    property string coverSeen: ""
    property var captions: ({})                   // plates/captions.json: { "12": "Phainopepla in desert mistletoe" }
    function maybeCover() {
        if (!app.loaded || !app.token || app.coverMode === "never") return;
        var t = L.iso(new Date());
        if (app.coverMode === "daily" && app.coverSeen === t) return;
        app.coverSeen = t; app.saveSettings();
        app.month = app.thisMonth; app.page = 0;
        app.stack = [{ kind: "cover" }];
    }
    function saveSettings() {
        var s = { v: 1, planId: app.planId, folded: app.folded, plans: app.plans, cover: app.coverMode, coverSeen: app.coverSeen };
        if (app.apiBase !== "https://api.ynab.com/v1") s.api = app.apiBase;
        writeFile("settings.json", JSON.stringify(s));
    }
    function saveCache() { app.saveJson("cache", { v: 1, store: app.store }); }
    function saveOutbox() { app.saveJson("outbox", { v: 1, ops: app.outbox, rejected: app.rejected }); }
    // The token only ever goes to YNAB; another address is accepted only on this machine (the test harness).
    function apiAllowed(u) { return u === "https://api.ynab.com/v1" || /^http:\/\/(127\.0\.0\.1|localhost):\d+\/v1$/.test(u); }

    // Can this app save at all? (A hand install has no data folder.) Checked once, a moment after writing.
    Timer { id: probeTimer; interval: 1500; onTriggered: app.readFile("probe", function (pr) { app.cannotSave = pr.trim() !== "ok"; }) }
    function load() {
        app.writeFile("probe", "ok");
        probeTimer.start();
        {
            app.readFile("settings.json", function (t) {
                try {
                    if (t) {
                        var s = JSON.parse(t);
                        if (s.planId) app.planId = s.planId;
                        if (s.folded) app.folded = s.folded;
                        if (s.plans) app.plans = s.plans;
                        if (s.api && app.apiAllowed(s.api)) app.apiBase = s.api;
                        if (s.cover === "daily" || s.cover === "always" || s.cover === "never") app.coverMode = s.cover;
                        if (s.coverSeen) app.coverSeen = s.coverSeen;
                    }
                } catch (e) { console.log("ynab: settings unreadable " + e); }
                app.pickCurrency();
                app.readFile("token", function (tk) {
                    app.token = L.cleanToken(tk);
                    app.loadJson("outbox", function (o, broken) {
                        if (o && o.ops) app.outbox = o.ops.filter(function (x) { return x && x.g; });
                        if (o && o.rejected) app.rejected = o.rejected;
                        if (broken) app.reject("Changes saved on the tablet couldn’t be read back, so they weren’t sent. Check them in YNAB.");
                        app.loadJson("cache", function (c) {
                            if (c && c.store) app.store = c.store;
                            app.tick++;
                            app.loaded = true;
                            app.maybeCover();
                            if (app.token) app.sync(false);
                        });
                    });
                });
            });
        }
    }
    Component.onCompleted: {
        load();
        app.readCaptions();
    }
    function readCaptions() {
        app.readFile("plates/captions.json", function (t) {
            var c = {};
            try { if (t) c = L.cleanCaptions(JSON.parse(t)); } catch (e) { console.log("ynab: captions unreadable " + e); }
            app.captions = c;
        });
    }

    // ================================================================ network
    property var inflight: []

    function call(method, path, body, done) {
        // the entry's own functions hold its state: an object read back from a property var may be a copy
        var entry = { at: Date.now(), finished: false }, req = null;
        entry.over = function () { return entry.finished; };
        entry.expire = function () {
            if (entry.finished) return;
            entry.finished = true;
            try { if (req) req.abort(); } catch (x) {}
            done(0, null);
        };
        try {
            req = new XMLHttpRequest();
            req.open(method, app.apiBase + path);
            req.setRequestHeader("Authorization", "Bearer " + app.token);
            req.setRequestHeader("Accept", "application/json");
            if (body) req.setRequestHeader("Content-Type", "application/json");
            req.onreadystatechange = function () {
                if (req.readyState !== XMLHttpRequest.DONE || entry.finished) return;
                entry.finished = true;
                var b = null;
                try { b = req.responseText ? JSON.parse(req.responseText) : null; } catch (e) {}
                if (req.status === 429) app.holdUntil = Date.now() + 10 * 60000;
                done(req.status, b);
            };
            app.inflight = app.inflight.concat([entry]);
            watchdog.start();
            req.send(body ? JSON.stringify(body) : null);
        } catch (e) {
            entry.finished = true;
            done(0, null);
        }
    }
    function api(path, done) { app.call("GET", path, null, done); }

    Timer {
        id: watchdog
        interval: 5000; repeat: true
        onTriggered: {
            var keep = [], late = [];
            app.inflight.forEach(function (e) {
                if (e.over()) return;
                if (Date.now() - e.at > 40000) late.push(e);
                else keep.push(e);
            });
            app.inflight = keep;
            if (!keep.length) stop();
            // ended only now: a request their callbacks start joins the list kept above, not one overwritten
            late.forEach(function (e) { e.expire(); });
        }
    }

    function problem(status, body) {
        if (status === 401) return "YNAB didn’t accept the token. Check it in Settings.";
        if (status === 403) return "YNAB refused (403). Is the YNAB subscription active?";
        if (status === 429) return "YNAB asked to slow down for a bit. Showing the saved copy.";
        if (status === 404) return "That isn’t in your YNAB plan any more.";
        if (status === 0) return "Couldn’t reach YNAB. Showing the saved copy.";
        if (status === -2) return "the cleared balance in YNAB changed while it waited. Reconcile again.";
        var d = body && body.error && body.error.detail;
        return "YNAB answered " + status + (d ? ": " + d : ".");
    }
    function reject(text) {
        var r = app.rejected.slice(); r.push({ id: "r" + Date.now() + "_" + r.length, text: text }); app.rejected = r;
        app.saveOutbox();
    }
    function dismissRejected(id) { app.rejected = app.rejected.filter(function (r) { return r.id !== id; }); app.saveOutbox(); }

    function applyPlans(b) {
        var list = b.data.plans || b.data.budgets || [];
        list.sort(function (x, y) { return (y.last_modified_on || "") < (x.last_modified_on || "") ? -1 : 1; });
        app.plans = list.map(function (p) { return { id: p.id, name: p.name, currency_format: p.currency_format, last_modified_on: p.last_modified_on }; });
        var def = b.data.default_plan || b.data.default_budget;
        var ok = app.plans.some(function (p) { return p.id === app.planId; });
        if (!ok) app.planId = def && def.id ? def.id : (app.plans.length ? app.plans[0].id : "");
        app.plansStale = false;
        app.pickCurrency();
        app.saveSettings();
    }
    function fetchPlans(then) {
        app.api("/plans", function (st, b) {
            if (st !== 200 || !b || !b.data) { then(st || 0, b); return; }
            app.applyPlans(b);
            then(200, b);
        });
    }
    function pickCurrency() {
        for (var i = 0; i < app.plans.length; i++)
            if (app.plans[i].id === app.planId && app.plans[i].currency_format) { app.cf = app.plans[i].currency_format; return; }
        app.cf = L.USD;
    }

    // When a read, a send or a token check ends: run whatever was asked for in the meantime.
    function idle() {
        if (app.busy) return;
        if (app.wantSync) { app.wantSync = false; app.sync(false); }
    }

    // One sync = waiting changes first, then the viewed month, plus accounts, transactions and
    // scheduled transactions as delta requests. `parts` narrows the read after a change went through.
    function sync(manual, parts, noFlush) {
        if (!app.token) return;
        if (!manual && Date.now() < app.holdUntil) return;
        if (manual) app.holdUntil = 0;
        if (app.busy) { app.wantSync = true; return; }
        if (app.outbox.length && !noFlush) { app.flush(); return; }
        app.syncing = true;
        app.today = new Date();
        var needPlans = !app.planId || !app.plans.length || manual || app.plansStale;
        if (needPlans) app.fetchPlans(function (st, b) {
            if (st !== 200) { app.note = app.problem(st, b); app.syncing = false; app.idle(); return; }
            if (!app.planId) { app.note = "There are no plans in this YNAB account yet."; app.syncing = false; app.idle(); return; }
            app.syncPlan(parts);
        });
        else app.syncPlan(parts);
    }

    function syncPlan(parts) {
        parts = parts || { month: true, accounts: true, txns: true, sched: true };
        var pid = app.planId;
        var s = app.store[pid] || { month: null, accounts: [], txns: [], sched: [], know: {}, since: "", at: 0, years: {} };
        if (!s.sched) s.sched = [];
        if (!s.years) s.years = {};
        var since = L.addMonths(app.thisMonth, -1);
        if (s.since !== since) { s.txns = L.trim(s.txns, since); s.know.t = 0; s.since = since; parts.txns = true; }
        var jobs = [], failed = null, wanted = app.month, left = 0;
        function finish(st, b) {
            if (st !== 200 && !failed) failed = { st: st, b: b };
            if (st === 404) app.plansStale = true;
            if (--left > 0) return;
            s.tried = Date.now();
            if (pid === app.planId) {
                if (!failed) s.at = Date.now();
                var st2 = app.store; st2[pid] = s; app.store = st2;
                app.rebase(pid);
                app.saveCache();
                app.note = failed ? app.problem(failed.st, failed.b) : "";
            } else app.wantSync = true;                  // the plan changed meanwhile: read the new one
            app.tick++;
            app.syncing = false;
            app.idle();
        }
        var base = "/plans/" + pid;
        // Always the explicit month: YNAB's "current" is the UTC month, not the tablet's.
        if (parts.month) jobs.push(function () {
            app.api(base + "/months/" + wanted, function (st, b) {
                if (st === 200 && b && b.data && b.data.month && b.data.month.month === wanted) {
                    if (wanted === app.thisMonth) s.month = b.data.month;
                    var m = app.months; m[pid + "|" + wanted] = { at: Date.now(), data: b.data.month }; app.months = m;
                } else if (st === 200) st = -1;
                finish(st, b);
            });
        });
        if (parts.accounts) jobs.push(function () {
            app.api(base + "/accounts" + (s.know.a ? "?last_knowledge_of_server=" + s.know.a : ""), function (st, b) {
                if (st === 200 && b && b.data) {
                    s.accounts = s.know.a ? L.merge(s.accounts, b.data.accounts) : (b.data.accounts || []).filter(function (a) { return !a.deleted; });
                    s.know.a = b.data.server_knowledge || 0;
                }
                finish(st, b);
            });
        });
        // A delta read asks for every change, whatever its date, so a transaction moved before the
        // window is seen and trimmed; a full read starts at the 1st of last month.
        if (parts.txns) jobs.push(function () {
            app.api(base + "/transactions?" + (s.know.t ? "last_knowledge_of_server=" + s.know.t : "since_date=" + since), function (st, b) {
                if (st === 200 && b && b.data) {
                    s.txns = L.trim(s.know.t ? L.merge(s.txns, b.data.transactions) : (b.data.transactions || []).filter(function (t) { return !t.deleted; }), since);
                    s.know.t = b.data.server_knowledge || 0;
                }
                finish(st, b);
            });
        });
        if (parts.sched) jobs.push(function () {
            app.api(base + "/scheduled_transactions" + (s.know.s ? "?last_knowledge_of_server=" + s.know.s : ""), function (st, b) {
                if (st === 200 && b && b.data) {
                    s.sched = s.know.s ? L.merge(s.sched, b.data.scheduled_transactions) : (b.data.scheduled_transactions || []).filter(function (x) { return !x.deleted; });
                    s.know.s = b.data.server_knowledge || 0;
                }
                finish(st, b);
            });
        });
        left = jobs.length;
        if (!left) { app.syncing = false; app.idle(); return; }
        jobs.forEach(function (j) { j(); });
    }

    // Another month: read once, then again when it's more than two minutes old.
    function showMonth(m) {
        app.month = m;
        app.page = 0;
        var key = app.planId + "|" + m, x = app.months[key];
        if (!app.token || app.monthFor(m) && (!x || Date.now() - x.at < 120000)) return;
        if (app.loadingMonth) return;
        app.loadingMonth = true;
        var pid = app.planId;
        app.api("/plans/" + pid + "/months/" + m, function (st, b) {
            app.loadingMonth = false;
            if (pid === app.planId && app.month !== m) Qt.callLater(function () { app.showMonth(app.month); });
            if (st === 200 && b && b.data && b.data.month && b.data.month.month === m) {
                var mm = app.months; mm[pid + "|" + m] = { at: Date.now(), data: b.data.month }; app.months = mm;
                if (m === app.thisMonth && app.store[pid]) { var s2 = app.store; s2[pid].month = b.data.month; app.store = s2; }
                app.rebase(pid); app.tick++;
            } else {
                if (st === 404) app.plansStale = true;
                app.note = app.problem(st, b);
            }
        });
    }

    // Older lines for one account's register (not saved).
    property var older: ({})
    property bool loadingOlder: false
    function loadOlder(accountId) {
        if (app.loadingOlder) return;
        app.loadingOlder = true;
        var since = L.addMonths(app.thisMonth, -6), pid = app.planId;
        app.api("/plans/" + pid + "/accounts/" + accountId + "/transactions?since_date=" + since, function (st, b) {
            app.loadingOlder = false;
            if (st === 200 && b && b.data && pid === app.planId) {
                var o = app.older; o[accountId] = (b.data.transactions || []).filter(function (t) { return !t.deleted; }); app.older = o;
                app.rebase(pid); app.tick++;
            } else if (st !== 200) app.note = app.problem(st, b);
        });
    }
    // An account's lines for its register: the six-month read when there is one, with the newer
    // saved copy of any line it shares (so edits and deletions show), else the saved copy.
    function accountTxns(aid) {
        var s = app.cur;
        if (!s) return [];
        var mine = L.forAccount(s.txns, aid), more = app.older[aid];
        if (!more) return mine;
        var by = {}, since = s.since || "";
        mine.forEach(function (t) { by[t.id] = t; });
        var out = mine.slice();
        more.forEach(function (t) { if (!by[t.id] && t.date < since) out.push(t); });
        return out;
    }

    // A category's last twelve months, for the year strip and for ledgers older than the saved copy:
    // one request, kept for half a day.
    function loadYear(cid) {
        var s = app.cur;
        if (!s || !app.token) return;
        var y = s.years && s.years[cid];
        if (y && Date.now() - y.at < 12 * 3600000 && y.from === L.addMonths(app.thisMonth, -11)) return;
        var from = L.addMonths(app.thisMonth, -11), pid = app.planId;
        app.api("/plans/" + pid + "/categories/" + cid + "/transactions?since_date=" + from, function (st, b) {
            if (st !== 200 || !b || !b.data || pid !== app.planId || !app.store[pid]) return;
            var list = (b.data.transactions || []).filter(function (t) { return !t.deleted; })
                         .map(function (t) { return { id: t.id, date: t.date, amount: t.amount, payee_name: t.payee_name, memo: t.memo,
                                                      category_id: cid, account_id: t.account_id, account_name: t.account_name,
                                                      approved: t.approved, cleared: t.cleared, subtransactions: [] }; });
            var st2 = app.store; if (!st2[pid].years) st2[pid].years = {};
            st2[pid].years[cid] = { at: Date.now(), from: from, txns: list };
            app.store = st2; app.tick++; app.saveCache();
        });
    }

    // ---- reports: a year of transactions and YNAB's month list, read at most twice a day (2 requests)
    property bool loadingReports: false
    function loadReports(force) {
        var s = app.cur, pid = app.planId;
        if (!s || !app.token || app.loadingReports) return;
        var from = L.addMonths(app.thisMonth, -12), r = s.reports;
        if (!force && r && r.from === from && Date.now() - r.at < 12 * 3600000) return;
        if (!force && Date.now() < app.holdUntil) return;
        app.loadingReports = true;
        var got = { txns: null, months: null }, left = 2, bad = null;
        function end(st, b) {
            if (st !== 200 && !bad) bad = { st: st, b: b };
            if (--left > 0) return;
            app.loadingReports = false;
            if (bad || pid !== app.planId || !app.store[pid]) { if (bad) app.note = app.problem(bad.st, bad.b); app.tick++; return; }
            var st2 = app.store;
            st2[pid].reports = { at: Date.now(), from: from, txns: got.txns, months: got.months };
            app.store = st2; app.tick++; app.saveCache();
        }
        app.api("/plans/" + pid + "/transactions?since_date=" + from, function (st, b) {
            if (st === 200 && b && b.data)
                got.txns = (b.data.transactions || []).filter(function (t) { return !t.deleted; }).map(function (t) {
                    var r = { id: t.id, date: t.date, amount: t.amount, account_id: t.account_id, category_id: t.category_id || null,
                              transfer_account_id: t.transfer_account_id || null };
                    // a split's lines, so a transfer or Ready to Assign inside it isn't counted as spending
                    var subs = (t.subtransactions || []).filter(function (x) { return !x.deleted; });
                    if (subs.length) r.subtransactions = subs.map(function (x) { return { amount: x.amount, category_id: x.category_id || null, transfer_account_id: x.transfer_account_id || null }; });
                    return r;
                });
            end(st, b);
        });
        app.api("/plans/" + pid + "/months", function (st, b) {
            if (st === 200 && b && b.data)
                got.months = (b.data.months || []).map(function (m) { return { month: m.month, income: m.income, budgeted: m.budgeted, activity: m.activity, deleted: !!m.deleted }; });
            end(st, b);
        });
    }
    // The year's lines with the saved copy laid over them, so what changed on the tablet counts.
    readonly property var reportTxns: {
        tick;
        var s = app.cur;
        if (!s) return [];
        var out = s.txns.filter(function (t) { return !t.deleted; }), seen = {};
        out.forEach(function (t) { seen[t.id] = true; });
        ((s.reports && s.reports.txns) || []).forEach(function (t) { if (!seen[t.id] && t.date < (s.since || "")) out.push(t); });
        return out;
    }
    readonly property bool haveYear: { tick; return !!(app.cur && app.cur.reports && app.cur.reports.txns); }
    readonly property var chartStyle: ({ u: app.u, ink: "#000000", g5: "#555555", g8: "#8a8a8a", label: app.labelFace, body: app.bodyFace,
                                         water: "#2f6db5", waterLight: "#b9cde8", green: "#4f7a5b", greenLight: "#c3d6c8",
                                         ochre: "#c2932b", ochreInk: "#8a6512", ochreLight: "#e8d6a8", red: "#b3261e",
                                         fmt: function (m) { return app.money(m, { whole: true }); } })
    readonly property var reportList: [
        ["rain", "Rain and river", "Thirty days of spending, as rain over the money in checking."],
        ["strata", "Strata", "What you own above the ground, and what you owe below it."],
        ["canal", "Canal map", "A month’s income, and the canals it ran down to each group."],
        ["petals", "Twelve petals", "The year as a rose: one petal a month, as long as what it spent."],
        ["days", "A year of days", "Every day of the last twelve months as a dot, sized by what it spent."]]

    function choosePlan(id) {
        if (id === app.planId) { app.closeSheet(); return; }
        app.planId = id;
        app.older = ({});
        app.month = app.thisMonth;
        app.page = 0;
        app.pickCurrency();
        app.saveSettings();
        app.stack = [];
        app.tick++;
        app.sync(false);                              // waits for a running read, then reads this plan
    }

    // A new token is checked before anything is thrown away. Same YNAB account (any known plan comes
    // back): the saved copy and the waiting changes stay. Another account: both go, and you're told.
    function saveToken(t) {
        var c = L.cleanToken(t);
        if (!L.tokenLooksRight(c)) return false;
        app.token = c;
        app.writeFile("token", c + "\n");
        app.note = "";
        app.checkingToken = true;
        app.holdUntil = 0;
        app.fetchPlans(function (st, b) {
            app.checkingToken = false;
            if (st !== 200) { app.note = app.problem(st, b); app.tick++; app.idle(); return; }
            var ids = {}; app.plans.forEach(function (p) { ids[p.id] = true; });
            var known = Object.keys(app.store).some(function (k) { return ids[k]; }) || app.outbox.some(function (o) { return ids[o.plan]; });
            var lost = app.outbox.filter(function (o) { return !ids[o.plan]; });
            var lostN = {}; lost.forEach(function (o) { lostN[o.g] = true; }); lostN = Object.keys(lostN).length;
            if (!known) { app.store = ({}); app.months = ({}); app.older = ({}); }
            else { var s = {}; for (var k in app.store) if (ids[k]) s[k] = app.store[k]; app.store = s; }
            app.outbox = app.outbox.filter(function (o) { return ids[o.plan]; });
            if (lostN) app.reject(lostN + (lostN === 1 ? " change was" : " changes were") + " waiting for a plan this token can’t see, so " + (lostN === 1 ? "it wasn’t" : "they weren’t") + " sent.");
            app.saveOutbox(); app.saveCache();
            app.tick++;
            app.sync(false);
        });
        return true;
    }
    function forgetToken() {
        app.token = "";
        app.writeFile("token", "");
        app.store = ({});
        app.months = ({});
        app.older = ({});
        app.approvedHere = [];
        app.plans = [];
        app.planId = "";
        app.outbox = [];
        app.rejected = [];
        app.saveOutbox();
        app.tick++;
        app.saveCache();
        app.saveSettings();
        app.stack = [];
    }

    Timer { id: syncTimer; interval: 15 * 60000; repeat: true; running: app.loaded && !!app.token; onTriggered: app.sync(false) }
    onVisibleChanged: {
        if (!visible) return;
        app.maybeCover();
        if (app.loaded && app.token && (!app.cur || Date.now() - Math.max(app.cur.at || 0, app.cur.tried || 0) > 120000)) app.sync(false);
    }
    // The date moves on its own, offline too; at a new month the plan follows it and is read again.
    Timer {
        interval: 60000; repeat: true; running: app.loaded
        onTriggered: {
            var n = new Date();
            if (L.iso(n) === L.iso(app.today)) return;
            var was = app.month === app.thisMonth;
            app.today = n;
            if (was && app.month !== app.thisMonth) { app.month = app.thisMonth; app.page = 0; app.sync(false); }
            app.tick++;
        }
    }

    // ================================================================ changes (outbox)
    // Ops (each { id, g, plan, at, what }; ops queued together share g):
    //   { kind: "budget", month, cat, delta }  assigned += delta: read fresh once, the result kept as `target`
    //   { kind: "budget", month, cat, set }    assigned = set
    //   { kind: "txn", tid, fields }           approve, category, cleared, memo, flag, amount, date (YNAB's bulk PATCH)
    //   { kind: "create", txn }                a new transaction, sent with an import_id so it can't arrive twice
    //   { kind: "reconcile", account, bank, adjust }   an adjustment if needed, then cleared → reconciled
    //   { kind: "sched", act, sid, body }      a scheduled transaction: create, update (full body) or delete
    //   { kind: "goal", cat, fields }          a category's target (goal_target null removes it)
    // A budget write always sends an absolute `target`, so a retry after a lost reply can't apply twice.
    property int opSeq: 0
    function queue(ops, what, plan) {
        var ob = app.outbox.slice(), now = Date.now(), g = "g" + now + "_" + (++app.opSeq), w = app.work();
        ops.forEach(function (o) {
            o.id = "o" + now + "_" + (++app.opSeq); o.g = g; o.plan = plan || app.planId; o.at = now; o.what = what || "";
            ob.push(o); app.applyLocal(o, w);
        });
        app.outbox = ob;
        app.commit(w);
        app.saveOutbox();
        app.saveCache();
        app.tick++;
        if (!app.busy) app.flush(); else app.wantSync = true;
    }

    // The saved copies are changed on one read of each property and assigned back (commit): xochitl's Qt
    // drops changes made in place to an object held in a property var.
    function work() { return { store: app.store, months: app.months, older: app.older }; }
    function commit(w) { app.store = w.store; app.months = w.months; app.older = w.older; }
    // Show a change at once, before YNAB confirms it. Each object a change touches remembers it (_ap),
    // so putting the waiting changes back on top of data (rebase) never applies one twice to the same
    // copy; fresh copies from YNAB carry no marks and get every waiting change again.
    function once(obj, key) {
        if (!obj) return false;
        if (obj._ap && obj._ap[key]) return false;
        if (!obj._ap) obj._ap = {};
        obj._ap[key] = 1;
        return true;
    }
    function monthCopies(w, plan, month) {
        var s = w.store[plan], ms = [], k = plan + "|" + month;
        if (s && s.month && s.month.month === month) ms.push(s.month);
        if (w.months[k] && ms.indexOf(w.months[k].data) < 0) ms.push(w.months[k].data);
        return ms;
    }
    function txnLists(w, plan) {
        var s = w.store[plan], lists = [];
        if (s) lists.push(s.txns);
        if (plan === app.planId) for (var a in w.older) lists.push(w.older[a]);
        return lists;
    }
    // Money in or out of an account (by cleared state) and a category's month, each copy once per key.
    function acctMove(w, plan, key, aid, amt, cleared) {
        var s = w.store[plan];
        if (!s || !amt) return;
        s.accounts.forEach(function (a) {
            if (a.id !== aid || !app.once(a, key)) return;
            a.balance += amt;
            if (cleared === "uncleared") a.uncleared_balance += amt; else a.cleared_balance += amt;
        });
    }
    function catMove(w, plan, key, cid, date, amt) {
        if (!cid || !amt || !date) return;
        app.monthCopies(w, plan, date.slice(0, 8) + "01").forEach(function (m) {
            m.categories.forEach(function (c) {
                if (c.id !== cid || !app.once(c, key)) return;
                if (c.name === "Inflow: Ready to Assign") { m.to_be_budgeted += amt; return; }
                c.activity += amt; c.balance += amt;
            });
        });
    }
    function spend(w, o, plan, t) {
        app.acctMove(w, plan, o.id, t.account_id, t.amount, t.cleared);
        var subs = t.subtransactions || [];
        if (!subs.length) app.catMove(w, plan, o.id, t.category_id, t.date, t.amount);
        subs.forEach(function (x, i) { app.catMove(w, plan, o.id + ":" + i, x.category_id, t.date, x.amount); });
        // a transfer's other side arrives in its account too (YNAB makes it uncleared)
        if (t.transfer_account_id && t.transfer_account_id !== t.account_id) app.acctMove(w, plan, o.id + "t", t.transfer_account_id, -t.amount, "uncleared");
    }
    function applyLocal(o, w) {
        var s = w.store[o.plan];
        if (o.kind === "budget") {
            app.monthCopies(w, o.plan, o.month).forEach(function (m) {
                m.categories.forEach(function (c) {
                    if (c.id !== o.cat) return;
                    var to = o.set !== undefined ? o.set : o.target !== undefined ? o.target : null;
                    // once per copy, per change: a target re-applied over a copy that already holds a later move would undo it
                    if (!app.once(c, o.id)) return;
                    if (to === null) to = c.budgeted + o.delta;
                    var d = to - c.budgeted;
                    c.budgeted = to;
                    c.balance += d;
                    if (c.goal_under_funded > 0) c.goal_under_funded = Math.max(0, c.goal_under_funded - d);
                    m.to_be_budgeted -= d;
                    m.budgeted += d;
                });
            });
        } else if (o.kind === "txn") {
            // the old line comes out of the account and its category, the new one goes in (each copy once)
            if (o.was) {
                var was = o.was, f0 = o.fields;
                var na = f0.amount !== undefined ? f0.amount : was.amount, nc = f0.cleared !== undefined ? f0.cleared : was.cleared;
                app.acctMove(w, o.plan, o.id + "-", was.account_id, -was.amount, was.cleared);
                app.acctMove(w, o.plan, o.id + "+", was.account_id, na, nc);
                if (!was.split) {
                    app.catMove(w, o.plan, o.id + "-", was.category_id, was.date, -was.amount);
                    app.catMove(w, o.plan, o.id + "+", f0.category_id !== undefined ? f0.category_id : was.category_id, f0.date || was.date, na);
                }
            }
            app.txnLists(w, o.plan).forEach(function (l) {
                l.forEach(function (t) {
                    if (t.id !== (o.tid || o.id)) return;
                    for (var f in o.fields) t[f] = o.fields[f];
                    if (o.fields.category_id && o.categoryName) t.category_name = o.categoryName;
                });
            });
        } else if (o.kind === "create") {
            if (!s) return;
            var lid = "local:" + o.id;
            if (s.txns.some(function (t) { return t.id === lid; })) return;
            var t = {};
            for (var k in o.txn) t[k] = o.txn[k];
            t.id = lid; t._local = true; t.deleted = false;
            t.subtransactions = (o.txn.subtransactions || []).map(function (x, i) {
                return { id: lid + ":" + i, amount: x.amount, category_id: x.category_id, category_name: (o.splitNames || [])[i] || null, memo: x.memo || null, deleted: false };
            });
            t.account_name = o.accountName || ""; t.category_name = o.categoryName || null;
            t.payee_name = o.txn.payee_name || o.payeeName || "";
            if (o.transfer) t.transfer_account_id = o.transfer;
            s.txns.push(t);
            app.spend(w, o, o.plan, t);
        } else if (o.kind === "reconcile") {
            if (!s) return;
            s.txns.forEach(function (t) { if (t.account_id === o.account && t.cleared === "cleared") t.cleared = "reconciled"; });
            if (o.adjust) {
                var aid = "local:" + o.id;
                if (!s.txns.some(function (t) { return t.id === aid; })) {
                    var adj = { id: aid, _local: true, date: o.date, amount: o.adjust, account_id: o.account, account_name: o.accountName || "",
                                payee_name: "Reconciliation Balance Adjustment", category_id: o.rta || null, category_name: o.rta ? "Inflow: Ready to Assign" : null,
                                cleared: "reconciled", approved: true, memo: "Entered on the reMarkable", subtransactions: [], deleted: false };
                    s.txns.push(adj);
                    app.spend(w, o, o.plan, adj);
                }
            }
            if (!s.reconciled) s.reconciled = {};
            s.reconciled[o.account] = o.at;
        } else if (o.kind === "sched") {
            if (!s) return;
            if (o.act === "create") {
                var sid = "local:" + o.id;
                if (s.sched.some(function (x) { return x.id === sid; })) return;
                var n = { id: sid, _local: true, deleted: false, date_first: o.body.date, date_next: o.body.date,
                          account_name: o.accountName || "", category_name: o.categoryName || null };
                for (var b in o.body) n[b] = o.body[b];
                if (o.transfer) n.transfer_account_id = o.transfer;
                s.sched.push(n);
            } else if (o.act === "delete") {
                s.sched = s.sched.filter(function (x) { return x.id !== o.sid; });
            } else s.sched.forEach(function (x) {
                if (x.id !== o.sid) return;
                for (var f in o.body) x[f] = o.body[f];
                if (o.body.date) x.date_next = o.body.date;
                if (o.categoryName !== undefined) x.category_name = o.categoryName;
            });
        } else if (o.kind === "goal") {
            var cms = [];
            if (s && s.month) cms.push(s.month);
            for (var key in w.months) if (key.indexOf(o.plan + "|") === 0 && cms.indexOf(w.months[key].data) < 0) cms.push(w.months[key].data);
            cms.forEach(function (m) {
                m.categories.forEach(function (c) {
                    if (c.id !== o.cat) return;
                    var f = o.fields;
                    if (f.goal_target === null) {
                        c.goal_type = null; c.goal_target = 0; c.goal_under_funded = 0; c.goal_target_date = null; c.goal_cadence = null;
                        return;
                    }
                    if (!c.goal_type) { c.goal_type = "NEED"; c.goal_cadence = 1; c.goal_cadence_frequency = 1; c.goal_day = null; }
                    c.goal_target = f.goal_target;
                    if (f.goal_frequency === "weekly") { c.goal_cadence = 2; c.goal_cadence_frequency = 1; c.goal_day = c.goal_day || 0; }
                    else if (f.goal_frequency === "monthly") { c.goal_cadence = 1; c.goal_cadence_frequency = 1; c.goal_day = null; }
                    if (c.goal_type === "NEED" && c.goal_cadence !== 2) c.goal_under_funded = Math.max(0, f.goal_target - c.budgeted);
                });
            });
        }
    }
    // After fresh data arrives: put every waiting change back on top of it.
    // Stand-ins for new transactions and schedules leave once their change is no longer waiting
    // (YNAB's own copy arrives with the read that follows).
    function rebase(pid) {
        var w = app.work(), s = w.store[pid];
        if (s) {
            var live = {};
            app.outbox.forEach(function (o) { live["local:" + o.id] = true; });
            s.txns = s.txns.filter(function (t) { return !t._local || live[t.id]; });
            if (s.sched) s.sched = s.sched.filter(function (x) { return !x._local || live[x.id]; });
        }
        app.outbox.forEach(function (o) { if (o.plan === pid) app.applyLocal(o, w); });
        app.commit(w);
    }

    // 400, 404, 409, 422: YNAB won't ever take it. 401, 403, 429, 5xx, no answer: keep it and try later.
    // -2: a reconcile found YNAB's cleared balance changed while it waited.
    // Notes on waiting changes (what a retry must know) are copied into a new outbox, never written in place.
    function patchOps(ids, f) {
        app.outbox = app.outbox.map(function (x) {
            if (ids.indexOf(x.id) < 0) return x;
            var y = {}; for (var k in x) y[k] = x[k];
            f(y);
            return y;
        });
    }
    function permanent(st) { return st === 400 || st === 404 || st === 409 || st === 422 || st === -2; }

    function flush() {
        if (app.busy || !app.token || !app.outbox.length) return;
        if (Date.now() < app.holdUntil) return;
        app.flushing = true;
        var o = app.outbox[0], batch = [o];
        if (o.kind === "txn" && !o.solo)
            for (var i = 1; i < app.outbox.length && batch.length < 50; i++) {
                var x = app.outbox[i];
                if (x.kind !== "txn" || x.plan !== o.plan || x.solo) break;
                batch.push(x);
            }
        var base = "/plans/" + o.plan;

        function drop(ids) {
            var ob = app.outbox.filter(function (x) { return ids.indexOf(x.id) < 0; });
            app.outbox = ob;
        }
        function done(st, b) {
            var ids = batch.map(function (x) { return x.id; });
            var still = app.outbox.filter(function (x) { return ids.indexOf(x.id) >= 0; });
            if (st >= 200 && st < 300) {
                // a move's other half learns what went through, so it can be put back if it fails
                still.forEach(function (x) {
                    if (x.kind !== "budget" || x.base === undefined) return;
                    var mates = app.outbox.filter(function (y) { return y.g === x.g && y.id !== x.id; }).map(function (y) { return y.id; });
                    app.patchOps(mates, function (y) { y.undo = (y.undo || []).concat([{ month: x.month, cat: x.cat, base: x.base }]); });
                });
                drop(ids);
                app.saveOutbox();
                app.flushing = false;
                if (app.outbox.length) { app.flush(); return; }
                var parts = { month: false, accounts: false, txns: false, sched: false };
                app.sentKinds.forEach(function (k) {
                    if (k === "budget" || k === "goal") parts.month = true;
                    else if (k === "sched") parts.sched = true;
                    else { parts.txns = true; parts.accounts = true; parts.month = true; }
                });
                app.sentKinds = [];
                app.sync(false, parts);
                return;
            }
            if (permanent(st) && batch.length > 1) {
                // one bad line spoils a bulk request: send these one at a time to find it
                app.patchOps(batch.map(function (x) { return x.id; }), function (y) { y.solo = true; });
                app.saveOutbox(); app.flushing = false; app.flush(); return;
            }
            var tries = (o.tries || 0) + 1;
            if (permanent(st) || (st > 0 && st !== 401 && st !== 403 && st !== 429 && tries >= 8)) {
                refuse(still, st, b);
                return;
            }
            if (st > 0) app.patchOps(still.map(function (x) { return x.id; }), function (y) { y.tries = tries; });
            app.saveOutbox();
            app.flushing = false;
            app.note = app.pending + (app.pending === 1 ? " change is" : " changes are") + " waiting to go to YNAB. " + (st === 0 ? "No connection." : app.problem(st, b));
            // YNAB answered but wouldn't take it now: still read the plan, so the page isn't frozen
            if (st > 0 && st !== 401 && Date.now() >= app.holdUntil) app.sync(false, null, true);
            else app.idle();
        }
        // YNAB refused for good: drop it and the rest of its group, put back any half that went through,
        // read everything again so the page shows what YNAB really holds, and say so until dismissed.
        function refuse(list, st, b) {
            var gs = {}; list.forEach(function (x) { gs[x.g] = true; });
            var undo = [], whats = [];
            app.outbox.forEach(function (x) {
                if (!gs[x.g]) return;
                if (x.undo) undo = undo.concat(x.undo);
                if (whats.indexOf(x.what) < 0 && x.what) whats.push(x.what);
            });
            app.outbox = app.outbox.filter(function (x) { return !gs[x.g]; });
            // read the plan in full again, and every month of it as soon as it's shown
            var stx = app.store, s = stx[o.plan];
            if (s) { s.know = { a: 0, t: 0, s: (s.know && s.know.s) || 0 }; app.store = stx; }
            var mm = app.months;
            for (var mk in mm) if (mk.indexOf(o.plan + "|") === 0) mm[mk] = { at: 0, data: mm[mk].data };
            app.months = mm;
            var back = undo.map(function (u) { return { kind: "budget", month: u.month, cat: u.cat, set: u.base }; });
            var text = "YNAB didn’t take " + (whats.length ? whats.join("; ") : "a change") + ": " + app.problem(st, b)
                     + (back.length ? " The part that went through is being put back." : "");
            app.reject(text);
            app.flushing = false;
            if (back.length) { app.queue(back, "putting back the half that went through", o.plan); return; }
            app.saveOutbox();
            if (app.outbox.length) app.wantSync = true;       // the changes behind it go once the plan is read
            app.sync(false, null, true);
        }

        if (app.sentKinds.indexOf(o.kind) < 0) app.sentKinds = app.sentKinds.concat([o.kind]);
        if (o.kind === "budget") {
            var write = function () {
                app.call("PATCH", base + "/months/" + o.month + "/categories/" + o.cat, { category: { budgeted: o.target } }, function (st2, b2) { done(st2, b2); });
            };
            if (o.target !== undefined) write();
            else if (o.set !== undefined) { o.target = o.set; app.patchOps([o.id], function (y) { y.target = o.target; }); app.saveOutbox(); write(); }
            else app.api(base + "/months/" + o.month + "/categories/" + o.cat, function (st, b) {
                if (st !== 200 || !b || !b.data || !b.data.category) { done(st === 200 ? 502 : st, b); return; }
                o.base = b.data.category.budgeted;
                o.target = o.base + o.delta;
                app.patchOps([o.id], function (y) { y.base = o.base; y.target = o.target; });
                app.saveOutbox();                     // the target is kept before writing: a retry resends it, never adds again
                write();
            });
        } else if (o.kind === "txn") {
            // one entry per transaction: later changes to the same one are folded into it, in order
            var list = [], at = {};
            batch.forEach(function (x) {
                var t = at[x.tid];
                if (!t) { t = at[x.tid] = { id: x.tid }; list.push(t); }
                for (var f in x.fields) t[f] = x.fields[f];
            });
            app.call("PATCH", base + "/transactions", { transactions: list }, function (st, b) { done(st, b); });
        } else if (o.kind === "create") {
            // 409: YNAB already has this import_id on the account, so an earlier try got there
            var nt = {}; for (var k in o.txn) nt[k] = o.txn[k];
            nt.import_id = L.importId(o.id);
            app.call("POST", base + "/transactions", { transaction: nt }, function (st, b) { done(st === 409 ? 201 : st, b); });
        } else if (o.kind === "reconcile") {
            // YNAB's cleared balance must still be the one the bank was compared with (else something
            // cleared meanwhile, and the person is told rather than the difference forced in); then the
            // adjustment, if any (import_id: never twice), then cleared → reconciled (absolute: safe to repeat).
            var markAll = function () {
                app.api(base + "/accounts/" + o.account + "/transactions", function (st2, b2) {
                    if (st2 !== 200 || !b2 || !b2.data) { done(st2 === 200 ? 502 : st2, b2); return; }
                    var ids = (b2.data.transactions || []).filter(function (t) { return !t.deleted && t.cleared === "cleared"; })
                                                          .map(function (t) { return { id: t.id, cleared: "reconciled" }; });
                    if (!ids.length) { done(200, null); return; }
                    app.call("PATCH", base + "/transactions", { transactions: ids }, function (st3, b3) { done(st3, b3); });
                });
            };
            app.api(base + "/accounts/" + o.account, function (st, b) {
                if (st !== 200 || !b || !b.data || !b.data.account) { done(st === 200 ? 502 : st, b); return; }
                var cb = b.data.account.cleared_balance;
                if (o.adjust && !o.adjusted && cb === o.bank) {                        // an earlier try's answer was lost
                    o.adjusted = true; app.patchOps([o.id], function (y) { y.adjusted = true; }); app.saveOutbox();
                }
                if (cb !== (o.adjusted || !o.adjust ? o.bank : o.bank - o.adjust)) { done(-2, null); return; }
                if (o.adjusted || !o.adjust) { markAll(); return; }
                app.call("POST", base + "/transactions", { transaction: {
                        account_id: o.account, date: o.date, amount: o.adjust, payee_name: "Reconciliation Balance Adjustment",
                        category_id: o.rta || null, memo: "Entered on the reMarkable", cleared: "reconciled", approved: true,
                        import_id: L.importId(o.id) } }, function (st4, b4) {
                    if (st4 === 201 || st4 === 200 || st4 === 409) { o.adjusted = true; app.patchOps([o.id], function (y) { y.adjusted = true; }); app.saveOutbox(); markAll(); }
                    else done(st4, b4);
                });
            });
        } else if (o.kind === "sched") {
            var sp = base + "/scheduled_transactions";
            if (o.act === "delete") app.call("DELETE", sp + "/" + o.sid, null, function (st, b) { done(st === 404 ? 200 : st, b); });
            else if (o.act === "update") app.call("PUT", sp + "/" + o.sid, { scheduled_transaction: o.body }, function (st, b) { done(st, b); });
            else {
                // a schedule has no import_id: after a try whose answer was lost, look before sending again
                var send = function () {
                    o.sent = true; app.patchOps([o.id], function (y) { y.sent = true; }); app.saveOutbox();
                    app.call("POST", sp, { scheduled_transaction: o.body }, function (st, b) { done(st, b); });
                };
                if (!o.sent) send();
                else app.api(sp, function (st, b) {
                    if (st !== 200 || !b || !b.data) { done(st === 200 ? 502 : st, b); return; }
                    var there = (b.data.scheduled_transactions || []).some(function (x) {
                        return !x.deleted && x.account_id === o.body.account_id && x.amount === o.body.amount
                            && x.date_next === o.body.date && (x.payee_name || "") === (o.payeeName || o.body.payee_name || "");
                    });
                    if (there) done(201, null); else send();
                });
            }
        } else if (o.kind === "goal") {
            app.call("PATCH", base + "/categories/" + o.cat, { category: o.fields }, function (st, b) { done(st, b); });
        } else done(200, null);
    }
    property var sentKinds: []

    // Money from one place to another in the viewed month ("rta" = Ready to Assign).
    function nameOf(id) { if (id === "rta") return "Ready to Assign"; var c = app.findCat(id); return c ? c.name : "a category"; }
    function move(fromId, toId, minor) {
        var milli = L.toMilli(minor, app.cf), ops = [];
        if (!milli || fromId === toId) return;
        if (fromId !== "rta") ops.push({ kind: "budget", month: app.month, cat: fromId, delta: -milli });
        if (toId !== "rta") ops.push({ kind: "budget", month: app.month, cat: toId, delta: milli });
        app.queue(ops, "moving " + app.money(milli) + " from " + app.nameOf(fromId) + " to " + app.nameOf(toId));
    }
    // What you typed is what YNAB gets, whatever the saved copy said.
    function setAssigned(c, minor) {
        var v = L.toMilli(minor, app.cf);
        if (v !== c.budgeted) app.queue([{ kind: "budget", month: app.month, cat: c.id, set: v }], "assigning " + app.money(v) + " to " + c.name);
    }
    // What a transaction was before a change, so the account and category can follow it locally.
    function wasOf(t) {
        return { account_id: t.account_id, amount: t.amount, cleared: t.cleared, category_id: t.category_id || null, date: t.date,
                 split: !!(t.subtransactions && t.subtransactions.length) };
    }
    function approve(t, catId, catName) {
        var f = { approved: true };
        if (catId) f.category_id = catId;
        var ah = app.approvedHere.slice(); if (ah.indexOf(t.id) < 0) ah.push(t.id); app.approvedHere = ah;
        app.queue([{ kind: "txn", tid: t.id, fields: f, categoryName: catName || "", was: catId ? app.wasOf(t) : null }], "approving " + L.payeeOf(t));
    }
    function setCleared(t, on) { app.editTxn(t, { cleared: on ? "cleared" : "uncleared" }, "marking " + L.payeeOf(t) + (on ? " cleared" : " uncleared")); }
    function setCategory(t, catId, catName) { app.editTxn(t, { category_id: catId }, "filing " + L.payeeOf(t) + " under " + catName, catName); }
    function editTxn(t, fields, what, catName) {
        if (!t || t._local) return;
        app.queue([{ kind: "txn", tid: t.id, fields: fields, categoryName: catName || "", was: app.wasOf(t) }], what);
    }

    // Approve, asking for a category first when there isn't one.
    function approveOrPick(t) {
        if (L.categoryOf(t) || t.transfer_account_id || t.amount > 0 && t.category_id) app.approve(t);
        else app.openSheet({ kind: "pick", purpose: "approve", t: t, title: "File " + L.payeeOf(t) });
    }

    function rtaId() {
        var m = app.monthFor(app.thisMonth) || app.monthData, id = "";
        if (m) m.categories.forEach(function (c) { if (c.name === "Inflow: Ready to Assign") id = c.id; });
        return id;
    }
    function isoToday() { return L.iso(app.today); }

    // YNAB's API can't set last_reconciled_at, so a reconcile made here is remembered on the tablet.
    function reconciledAt(a) {
        var y = a.last_reconciled_at ? new Date(a.last_reconciled_at) : null;
        if (y && isNaN(y.getTime())) y = L.parseIso(a.last_reconciled_at);
        var here = app.cur && app.cur.reconciled && app.cur.reconciled[a.id] ? new Date(app.cur.reconciled[a.id]) : null;
        return here && (!y || here > y) ? here : y;
    }
    function openReconcile(a) {
        var shown = L.owed(a) ? -a.cleared_balance : a.cleared_balance;
        app.openSheet({ kind: "reconcile", id: a.id, cents: L.toMinor(Math.abs(shown), app.cf), neg: shown < 0, fresh: true });
    }
    // ---- reconcile: the bank's cleared balance (YNAB's sign); any difference becomes an adjustment
    function reconcile(a, bank) {
        var adjust = L.reconcileDiff(a, bank);
        app.queue([{ kind: "reconcile", account: a.id, accountName: a.name, bank: bank, adjust: adjust, date: app.isoToday(), rta: app.rtaId() }],
                  "reconciling " + a.name);
    }

    // ---- a new transaction (dated today or earlier), a schedule (a future date), or both (repeats)
    // e: { acct, acctName, payee, payeeId, transfer, cat, catName, date, freq, memo, cleared, flag, cents, inflow }
    function addEntry(e) {
        var amount = (e.inflow ? 1 : -1) * L.toMilli(e.cents, app.cf), ops = [];
        if (!amount || !e.acct) return;
        var who = {};
        if (e.payeeId) who.payee_id = e.payeeId; else who.payee_name = (e.payee || "").slice(0, 200);
        var cat = e.cat || null, memo = e.memo ? e.memo.slice(0, 500) : null, freq = e.freq || "never";
        function body(date) {
            var b = { account_id: e.acct, date: date, amount: amount, category_id: cat, memo: memo, flag_color: e.flag || null };
            for (var k in who) b[k] = who[k];
            return b;
        }
        var label = (e.payee || "a transaction");
        if (e.date <= app.isoToday()) {
            var t = body(e.date), lines = app.splitLines(e), names = null;
            t.cleared = e.cleared ? "cleared" : "uncleared"; t.approved = true;
            if (lines) {
                // a split: the lines carry the categories and must add up to the amount, to the milliunit
                var sign = e.inflow ? 1 : -1;
                t.category_id = null;
                t.subtransactions = lines.map(function (l) { return { amount: sign * L.toMilli(l.cents, app.cf), category_id: l.cat, memo: l.memo || null }; });
                t.subtransactions[t.subtransactions.length - 1].amount += amount - t.subtransactions.reduce(function (a, x) { return a + x.amount; }, 0);
                names = lines.map(function (l) { return l.catName; });
            }
            ops.push({ kind: "create", txn: t, accountName: e.acctName, categoryName: lines ? "Split" : e.catName || null, splitNames: names,
                       payeeName: e.payee, transfer: e.transfer || "" });
            if (freq !== "never") {
                // YNAB schedules only future dates: a repeat entered for an earlier day goes on from the next one to come
                var nx = L.nextFuture({ date_first: e.date, date_next: e.date, frequency: freq }, app.isoToday());
                var sb = body(nx); sb.frequency = freq;
                if (nx) ops.push({ kind: "sched", act: "create", body: sb, accountName: e.acctName, categoryName: e.catName || null, payeeName: e.payee, transfer: e.transfer || "" });
            }
        } else {
            var b2 = body(e.date); b2.frequency = freq;
            ops.push({ kind: "sched", act: "create", body: b2, accountName: e.acctName, categoryName: e.catName || null, payeeName: e.payee, transfer: e.transfer || "" });
        }
        if (app.store[app.planId]) { var stx = app.store; stx[app.planId].lastAcct = e.acct; app.store = stx; }
        app.queue(ops, (e.date <= app.isoToday() ? "adding " : "scheduling ") + label + " for " + app.money(Math.abs(amount)));
    }

    // A split is used only for a transaction entered now (YNAB's API can't create a scheduled split),
    // never for a transfer, and only when its lines add up to the amount.
    function splitLines(e) {
        var l = e.splits || [];
        if (l.length < 2 || e.transfer || (e.date || "") > app.isoToday() || (e.freq || "never") !== "never") return null;
        return L.splitLeft(e.cents || 0, l) === 0 ? l : null;
    }

    // ---- scheduled transactions: YNAB's PUT takes the whole thing
    function findSched(id) {
        var l = app.cur ? app.cur.sched : [];
        for (var i = 0; i < l.length; i++) if (l[i].id === id) return l[i];
        return null;
    }
    function schedBody(x, over) {
        var b = { account_id: x.account_id, date: x.date_next, amount: x.amount, category_id: x.category_id || null,
                  memo: x.memo || null, flag_color: x.flag_color || null, frequency: x.frequency || "never" };
        if (x.payee_id) b.payee_id = x.payee_id; else b.payee_name = x.payee_name || null;
        for (var k in over || {}) b[k] = over[k];
        return b;
    }
    function schedSet(x, over, what, catName) {
        if (!x || x._local) return;
        app.queue([{ kind: "sched", act: "update", sid: x.id, body: app.schedBody(x, over), categoryName: catName }], what);
    }
    function schedDelete(x) {
        if (!x || x._local) return;
        app.queue([{ kind: "sched", act: "delete", sid: x.id }], "deleting the schedule for " + (x.payee_name || "a payee"));
    }
    // The next one is skipped: the schedule moves on, or ends if it only happened once.
    function schedSkip(x) {
        if (!x || x._local) return;
        var nx = L.nextFuture(x, app.isoToday());
        if (nx) app.schedSet(x, { date: nx }, "skipping " + (x.payee_name || "a scheduled transaction") + " on " + L.shortDate(x.date_next, app.today));
        else app.schedDelete(x);
    }
    // Enter it now: the transaction today, and the schedule moves on (or ends).
    function schedEnter(x) {
        if (!x || x._local) return;
        var t = { account_id: x.account_id, date: x.date_next < app.isoToday() ? x.date_next : app.isoToday(), amount: x.amount,
                  category_id: x.category_id || null, memo: x.memo || null, flag_color: x.flag_color || null, cleared: "uncleared", approved: true };
        if (x.payee_id) t.payee_id = x.payee_id; else t.payee_name = x.payee_name || null;
        var ops = [{ kind: "create", txn: t, accountName: x.account_name, categoryName: x.category_name || null, payeeName: x.payee_name,
                     transfer: x.transfer_account_id || "" }];
        var nx = L.nextFuture(x, app.isoToday());
        if (nx) ops.push({ kind: "sched", act: "update", sid: x.id, body: app.schedBody(x, { date: nx }) });
        else ops.push({ kind: "sched", act: "delete", sid: x.id });
        app.queue(ops, "entering " + (x.payee_name || "a scheduled transaction") + " now");
    }

    // ---- a category's target (a monthly or weekly "needed for spending"; null removes it)
    function setGoal(c, minor, freq) {
        var f = { goal_target: L.toMilli(minor, app.cf) };
        if (freq) f.goal_frequency = freq;
        app.queue([{ kind: "goal", cat: c.id, fields: f }], (c.goal_type ? "changing the target for " : "setting a target for ") + c.name);
    }
    function removeGoal(c) { app.queue([{ kind: "goal", cat: c.id, fields: { goal_target: null } }], "removing the target for " + c.name); }

    // Open the new-transaction sheet, on an account if one is in view.
    function openEntry(acct) {
        var a = acct ? app.findAccount(acct) : null;
        if (!a) {
            var last = app.cur && app.cur.lastAcct ? app.findAccount(app.cur.lastAcct) : null;
            a = last && !last.closed ? last : null;
        }
        if (!a && app.cur) app.cur.accounts.forEach(function (x) { if (!a && !x.closed && x.on_budget && x.type === "checking") a = x; });
        if (!a && app.cur) app.cur.accounts.forEach(function (x) { if (!a && !x.closed) a = x; });
        app.openSheet({ kind: "entry", acct: a ? a.id : "", acctName: a ? a.name : "", payee: "", payeeId: "", transfer: "", cat: "", catName: "",
                        date: app.isoToday(), freq: "never", memo: "", cleared: false, flag: "", cents: 0, fresh: true, inflow: false });
    }

    // ================================================================ sheets
    function openSheet(s) { var st = app.stack.slice(); st.push(s); app.stack = st; }
    function closeSheet() { var st = app.stack.slice(); st.pop(); app.stack = st; }
    function replaceSheet(s) { var st = app.stack.slice(); st[st.length - 1] = s; app.stack = st; }
    function setSheetPage(p) { var s = app.stack.slice(); var t = {}; var o = s[s.length - 1]; for (var k in o) t[k] = o[k]; t.page = p; s[s.length - 1] = t; app.stack = s; }

    function openSlip(kind, cat) {
        var m = app.monthData;
        if (!m) return;
        var choices = L.slipChoices(kind, cat, m, 3);
        var amt = 0;
        if (kind === "cover") amt = -cat.balance;
        else if (kind === "fund") amt = cat.goal_under_funded || 0;
        else if (kind === "set") amt = cat.budgeted;
        else if (kind === "moveout") amt = Math.max(0, cat.balance);
        else if (kind === "takeback") amt = -m.to_be_budgeted;
        else if (kind === "assign") amt = choices.length ? Math.min(m.to_be_budgeted, choices[0].want || 0) : m.to_be_budgeted;
        var pick = kind === "fund" && choices.length && choices[0].id === "rta" && m.to_be_budgeted < amt ? (choices[1] || choices[0]) : choices[0];
        app.openSheet({ kind: "slip", mode: kind, cat: cat ? cat.id : "", choice: pick ? pick.id : "", choiceName: pick ? pick.name : "",
                        extra: null, cents: L.toMinor(Math.max(0, amt), app.cf), fresh: true });
    }
    function slipSet(fields) { var s = app.stack.slice(); var o = s[s.length - 1], t = {}; for (var k in o) t[k] = o[k]; for (var f in fields) t[f] = fields[f]; s[s.length - 1] = t; app.stack = s; }

    // ================================================================ derived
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
    readonly property int daysRemaining: L.daysLeft(app.today, app.month)
    readonly property var needs: { tick; return app.monthData ? L.needsYou(app.monthData, app.month === app.thisMonth ? app.toApprove.length : 0, app.cf, 4) : []; }

    function findCat(id) {
        var m = app.monthData;
        if (!m) return null;
        for (var i = 0; i < m.categories.length; i++) if (m.categories[i].id === id) return m.categories[i];
        return null;
    }
    function groupOf(c) {
        for (var i = 0; i < app.planGroups.length; i++) if (app.planGroups[i].id === c.category_group_id) return app.planGroups[i];
        return null;
    }
    function findAccount(id) {
        var a = app.cur ? app.cur.accounts : [];
        for (var i = 0; i < a.length; i++) if (a[i].id === id) return a[i];
        return null;
    }
    function findTxn(id) {
        var t = app.cur ? app.cur.txns : [];
        for (var i = 0; i < t.length; i++) if (t[i].id === id) return t[i];
        for (var a in app.older) for (var j = 0; j < app.older[a].length; j++) if (app.older[a][j].id === id) return app.older[a][j];
        return null;
    }

    // ---- Plan rows: groups with their own column heads; bills end in "Due", the rest in "A day".
    readonly property var planRows: {
        var rows = [];
        app.planGroups.forEach(function (g) {
            var bill = L.isBillGroup(g), f = !!app.foldedHere[g.id];
            rows.push({ head: g.name, group: g, bill: bill, folded: f });
            if (!f) g.cats.forEach(function (c) { rows.push({ cat: c, bill: bill }); });
        });
        return rows;
    }

    // ---- layout (design px)
    readonly property real contentTop: 420
    readonly property real factsTop: app.ch - 330
    readonly property real navTop: app.ch - 112
    readonly property int rowH: 76
    readonly property int headH: 92
    // Changes YNAB refused stay at the top of every page until you tap OK.
    readonly property var alerts: {
        var a = app.rejected.map(function (r) { return { kind: "rejected", id: r.id, text: r.text, action: "OK" }; });
        if (app.cannotSave) a.push({ kind: "info", text: "Nothing can be saved on this tablet: the folder /home/root/.local/share/ynab is missing. Install the app from the Mods app, or make that folder.", action: "" });
        return a;
    }
    readonly property var boxLines: app.tab === "plan" ? app.alerts.concat(app.needs) : app.alerts
    readonly property real needsH: {
        if (!app.boxLines.length) return 0;
        var h = 74 + 24;
        app.boxLines.forEach(function (l) { h += 72 * Math.max(1, Math.ceil(l.text.length / 50)); });
        return h;
    }
    readonly property var pages: {
        var r = app.tab === "plan" ? app.planRows : app.tab === "approve" ? app.approveRows : app.accountRows;
        var bottom = app.tab === "approve" ? app.navTop - 40 : app.factsTop - 30;
        var avail = bottom - app.contentTop - (app.tab === "plan" ? 92 : 0);
        var first = avail - app.needsH;
        var out = [], cur = [], used = 0, cap = first;
        for (var i = 0; i < r.length; i++) {
            var h = r[i].head !== undefined ? app.headH : app.rowH;
            if (cur.length && (used + h > cap || (r[i].head !== undefined && used + h + app.rowH > cap))) { out.push(cur); cur = []; used = 0; cap = avail; }
            cur.push(r[i]); used += h;
        }
        if (cur.length || !out.length) out.push(cur);
        return out;
    }
    readonly property var pageRows: app.pages[Math.min(app.page, app.pages.length - 1)] || []
    onTabChanged: { page = 0; approvedHere = []; }
    onPagesChanged: if (page >= pages.length) page = Math.max(0, pages.length - 1)

    readonly property var approveRows: {
        var rows = [], last = "";
        // what you approved here stays in its place, ticked, until you leave: rows never move under the pen
        var list = app.toApprove.slice(), ids = {};
        list.forEach(function (t) { ids[t.id] = true; });
        if (app.cur && app.approvedHere.length)
            app.cur.txns.forEach(function (t) { if (app.approvedHere.indexOf(t.id) >= 0 && !ids[t.id]) { ids[t.id] = true; list.push(t); } });
        list.sort(L.newestFirst).forEach(function (t) {
            var m = t.date.slice(0, 7);
            if (m !== last) { rows.push({ head: L.monthName(m + "-01") }); last = m; }
            rows.push({ txn: t });
        });
        return rows;
    }
    readonly property var accountRows: {
        var rows = [];
        app.accountGroups.forEach(function (g) {
            rows.push({ head: g.name, total: g.total });
            g.accounts.forEach(function (a) { rows.push({ account: a }); });
        });
        return rows;
    }

    // ================================================================ type and parts
    component Body: Text {
        font.family: app.bodyFace
        font.pixelSize: 41 * app.u
        color: app.ink
        textFormat: Text.PlainText
    }
    component Head: Text {
        font.family: app.headFace
        font.weight: Font.Medium
        color: app.ink
        textFormat: Text.PlainText
    }
    // small sans capitals
    component K: Text {
        property bool quiet: false
        property real size: 31
        font.family: app.labelFace
        font.weight: quiet ? Font.Medium : Font.Bold
        font.pixelSize: size * app.u
        font.letterSpacing: size * 0.11 * app.u
        font.capitalization: Font.AllUppercase
        color: quiet ? app.g5 : app.ink
        textFormat: Text.PlainText
    }
    component Rule: Rectangle { width: parent ? parent.width : 0; height: app.thin * app.u; color: app.ink }
    component VRule: Rectangle { width: 1 * app.u; color: app.g5 }

    component Tap: MouseArea { anchors.margins: -14 * app.u }

    // The running line at the top of every page: where you are, and the date.
    component RunLine: Item {
        id: rl
        property string where: ""
        property string sub: ""
        property bool back: false
        signal tapped
        x: app.mx * app.u; y: 88 * app.u
        width: app.cw * app.u; height: 64 * app.u
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 10 * app.u
            K { text: (rl.back ? "← " : "") + rl.where }
            K { visible: rl.sub !== ""; quiet: true; text: "·  " + rl.sub }
        }
        Tap { anchors.fill: parent; anchors.rightMargin: parent.width / 2; onClicked: rl.tapped() }
        Rule { anchors.bottom: parent.bottom }
    }

    // Masthead: a big name on the left, one figure on the right, a heavy rule beneath.
    component Mast: Item {
        id: ms
        property string title: ""
        property real titleSize: 168
        property string label: ""
        property string figure: ""
        property color figureColor: app.ink
        signal figureTapped
        x: app.mx * app.u; y: 168 * app.u
        width: app.cw * app.u; height: 236 * app.u
        Head {
            anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.bottomMargin: 18 * app.u
            width: parent.width - fig.width - 40 * app.u
            text: ms.title
            font.pixelSize: ms.titleSize * app.u
            font.letterSpacing: -ms.titleSize * 0.02 * app.u
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 70 * app.u
            elide: Text.ElideRight
        }
        Column {
            id: fig
            anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.bottomMargin: 24 * app.u
            K { x: fig.width - width; quiet: true; text: ms.label; visible: ms.label !== "" }
            Head { x: fig.width - width; text: ms.figure; font.pixelSize: 98 * app.u; color: ms.figureColor }
        }
        Tap { anchors.fill: fig; onClicked: ms.figureTapped() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: app.thick * app.u; color: app.ink }
    }

    // A boxed set of lines, each with one action (the red rule means: wants a decision).
    component NeedsBox: Item {
        id: nb
        property string label: "Needs you"
        property color bar: app.red
        property color labelColor: app.red
        property var lines: []                     // { text, action }
        signal act(var line)
        implicitHeight: nbc.implicitHeight
        Rectangle {
            x: -30 * app.u; height: parent.height
            width: 8 * app.u; color: nb.bar
        }
        Column {
            id: nbc
            width: parent.width
            spacing: 6 * app.u
            K { text: nb.label; color: nb.labelColor }
            Repeater {
                model: nb.lines
                delegate: Item {
                    required property var modelData
                    width: nb.width; height: Math.max(66 * app.u, lt.implicitHeight + 8 * app.u)
                    Body {
                        id: lt
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - la.width - 40 * app.u
                        wrapMode: Text.WordWrap
                        text: modelData.text
                        font.italic: true; font.pixelSize: 48 * app.u
                    }
                    K { id: la; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: modelData.action ? modelData.action + " →" : ""; color: app.red; size: 30 }
                    Tap { anchors.fill: parent; enabled: !!modelData.action; onClicked: nb.act(modelData) }
                }
            }
        }
    }

    // The fact strip at the foot of a page.
    component Facts: Item {
        id: fs
        property var items: []                     // { label, value, sub, tap }
        signal tapped(int i)
        x: app.mx * app.u; y: app.factsTop * app.u
        width: app.cw * app.u; height: 200 * app.u
        Rule { }
        Row {
            y: 24 * app.u
            Repeater {
                model: fs.items
                delegate: Item {
                    required property var modelData
                    required property int index
                    width: fs.width / Math.max(1, fs.items.length); height: 170 * app.u
                    VRule { visible: index > 0; height: parent.height }
                    Column {
                        x: (index > 0 ? 28 : 0) * app.u
                        width: parent.width - x - 20 * app.u
                        spacing: 4 * app.u
                        K { text: modelData.label; color: app.red; size: 27 }
                        Body { text: modelData.value; font.pixelSize: 52 * app.u; width: parent.width; elide: Text.ElideRight }
                        Text {
                            text: modelData.sub || ""; width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 2
                            font.family: app.labelFace; font.weight: Font.Medium; font.pixelSize: 31 * app.u; color: app.g5
                        }
                    }
                    Tap { anchors.fill: parent; enabled: !!modelData.tap; onClicked: fs.tapped(index) }
                }
            }
        }
    }

    // The section strip at the very foot: the four places, and paging.
    component Nav: Item {
        id: nv
        property int page: 0
        property int count: 1
        signal go(int p)
        x: app.mx * app.u; y: app.navTop * app.u
        width: app.cw * app.u; height: 80 * app.u
        Rectangle { width: parent.width; height: 1 * app.u; color: app.g5 }
        Row {
            y: 26 * app.u
            spacing: 0
            Repeater {
                model: [["plan", "Plan"], ["approve", "Approve" + (app.toApprove.length ? " " + app.toApprove.length : "")], ["accounts", "Accounts"], ["add", "Add"], ["reports", "Reports"], ["settings", "Settings"], ["close", "Close"]]
                delegate: Row {
                    required property var modelData
                    required property int index
                    K { visible: index > 0; quiet: true; size: 27; text: " · " }
                    K {
                        size: 27
                        text: modelData[1]; quiet: !(app.stack.length === 0 && app.tab === modelData[0]) && !(app.sheetTop && (app.sheetTop.kind === (modelData[0] === "add" ? "entry" : modelData[0]) || modelData[0] === "reports" && app.sheetTop.kind === "report"))
                        color: quiet ? app.g5 : app.red
                        Tap {
                            anchors.fill: parent
                            onClicked: {
                                var k = modelData[0];
                                if (k === "close") { app.close(); return; }
                                if (k === "settings") { app.openSheet({ kind: "settings" }); return; }
                                if (k === "reports") { app.stack = []; app.openSheet({ kind: "reports" }); app.loadReports(false); return; }
                                if (k === "add") { app.openEntry(app.sheetTop && app.sheetTop.kind === "register" ? app.sheetTop.id : ""); return; }
                                app.stack = []; app.tab = k;
                            }
                        }
                    }
                }
            }
        }
        Row {
            anchors.right: parent.right; y: 26 * app.u
            spacing: 18 * app.u
            visible: nv.count > 1
            K { quiet: true; size: 27; text: "←"; visible: nv.page > 0; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: nv.go(nv.page - 1) } }
            K { quiet: true; size: 27; text: (nv.page + 1) + "/" + nv.count }
            K { quiet: true; size: 27; text: "→"; visible: nv.page < nv.count - 1; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: nv.go(nv.page + 1) } }
        }
    }

    // A ledger row: a name cell and right-aligned figure cells, each figure behind a hairline.
    component Cell: Item {
        id: cl
        property string text: ""
        property bool quiet: false
        property bool bold: false
        property color color: app.ink
        property bool rule: true
        property bool italic: false
        property bool small: false
        height: parent ? parent.height : 0
        VRule { visible: cl.rule; height: parent.height }
        Body {
            anchors.right: parent.right; anchors.rightMargin: 14 * app.u
            anchors.verticalCenter: parent.verticalCenter
            text: cl.text
            color: cl.quiet ? app.g5 : cl.color
            font.weight: cl.bold ? Font.DemiBold : Font.Normal
            font.italic: cl.italic
            font.pixelSize: (cl.small ? 34 : 41) * app.u
        }
    }
    component HeadCell: Item {
        id: hc
        property string text: ""
        property bool rule: true
        height: parent ? parent.height : 0
        VRule { visible: hc.rule; height: parent.height }
        K { anchors.right: parent.right; anchors.rightMargin: 14 * app.u; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; quiet: true; size: 27; text: hc.text }
    }
    component BoxTag: Rectangle {
        id: bt
        property string text: "Approve"
        signal tapped
        width: btl.implicitWidth + 24 * app.u; height: 44 * app.u
        color: "white"; border.width: 2 * app.u; border.color: app.red
        K { id: btl; anchors.centerIn: parent; text: bt.text; color: app.red; size: 24 }
        Tap { anchors.fill: parent; onClicked: bt.tapped() }
    }
    component Btn: Rectangle {
        id: bn
        property string text: ""
        property bool solid: false
        property bool active: true
        signal tapped
        width: Math.max(220 * app.u, bl.implicitWidth + 70 * app.u); height: 96 * app.u
        color: solid && active ? app.ink : "white"
        border.width: app.thin * app.u; border.color: active ? app.ink : app.g5
        K { id: bl; anchors.centerIn: parent; text: bn.text; size: 32; color: bn.solid && bn.active ? "white" : (bn.active ? app.ink : app.g5) }
        Tap { anchors.fill: parent; enabled: bn.active; onClicked: bn.tapped() }
    }
    component Dot: Rectangle { width: 22 * app.u; height: width; radius: width / 2; color: app.ochre }

    // The till keypad: digits fill from the right, 00 for whole amounts, ⌫ takes one back.
    component TillPad: Grid {
        id: tp
        property real keyH: 116
        signal key(string k)
        columns: 3
        Repeater {
            model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "00", "0", "del"]
            delegate: Rectangle {
                required property var modelData
                width: tp.width / 3; height: tp.keyH * app.u
                color: "white"
                border.width: 1 * app.u; border.color: app.g5
                Body { anchors.centerIn: parent; text: modelData === "del" ? "⌫" : modelData; font.pixelSize: 60 * app.u }
                Tap { anchors.fill: parent; anchors.margins: 0; onClicked: tp.key(modelData) }
            }
        }
    }

    // A labelled line on a detail page: label, value, and at most one action.
    component KV: Item {
        id: kv
        property string k: ""
        property string v: ""
        property string act: ""
        property bool quietValue: false
        signal acted
        width: parent ? parent.width : 0
        height: Math.max(app.rowH * app.u, kvv.implicitHeight + 30 * app.u)
        K { y: 26 * app.u; quiet: true; size: 27; text: kv.k }
        Body { id: kvv; x: 330 * app.u; y: 14 * app.u; width: parent.width - x - 330 * app.u; wrapMode: Text.WordWrap; text: kv.v; color: kv.quietValue ? app.g5 : app.ink; font.italic: kv.quietValue }
        K {
            anchors.right: parent.right; y: 26 * app.u; size: 27; color: app.red; text: kv.act ? kv.act + " →" : ""
            Tap { anchors.fill: parent; enabled: !!kv.act; onClicked: kv.acted() }
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
    }

    // Flag colours as a row of dots; the first, an empty ring, means no flag.
    component FlagDots: Row {
        id: fdots
        property string value: ""
        signal picked(string c)
        spacing: 26 * app.u
        Repeater {
            model: ["", "red", "orange", "yellow", "green", "blue", "purple"]
            delegate: Rectangle {
                required property var modelData
                width: 46 * app.u; height: width; radius: width / 2
                color: modelData ? app.flagColors[modelData] : "white"
                border.width: (modelData === fdots.value ? 6 : modelData ? 0 : 2) * app.u
                border.color: modelData === fdots.value ? app.ink : app.g5
                Tap { anchors.fill: parent; anchors.margins: -10 * app.u; onClicked: fdots.picked(modelData) }
            }
        }
    }

    // A text field that brings up the tablet's keyboard (falls back to a plain TextInput).
    component Field: Rectangle {
        id: fd
        property var input: null
        property string placeholder: ""
        property bool secret: false                  // a token: dots while typing, unless you tap Show
        property bool shown: false
        property string initial: ""
        property bool sensitive: true
        signal accepted(string text)
        signal edited(string text)
        height: 100 * app.u
        border.width: app.thin * app.u; border.color: app.ink
        color: "white"
        Body {
            anchors.verticalCenter: parent.verticalCenter
            x: 24 * app.u
            visible: !fd.input || fd.input.text === ""
            text: fd.placeholder
            font.italic: true; font.pixelSize: 36 * app.u; color: app.g5
        }
        Component.onCompleted: {
            var specs = ["import QtQuick\nimport xofm.libs.controls 1.0\nGeneralTextInput {}", "import QtQuick\nTextInput {}"];
            for (var i = 0; i < specs.length && !fd.input; i++) {
                try { fd.input = Qt.createQmlObject(specs[i], fd, "ynabInput"); } catch (e) { console.log("ynab: text field " + i + " unavailable: " + e); }
            }
            if (!fd.input) return;
            fd.input.anchors.fill = fd;
            fd.input.anchors.leftMargin = Qt.binding(function () { return 24 * app.u; });
            fd.input.anchors.rightMargin = Qt.binding(function () { return (fd.secret ? 150 : 24) * app.u; });
            if (fd.secret) fd.input.echoMode = Qt.binding(function () { return fd.shown ? TextInput.Normal : TextInput.Password; });
            fd.input.verticalAlignment = TextInput.AlignVCenter;
            fd.input.font = Qt.binding(function () { return Qt.font({ family: app.bodyFace, pixelSize: Math.max(1, Math.round(34 * app.u)) }); });
            fd.input.color = "black";
            fd.input.clip = true;
            try { fd.input.inputMethodHints = fd.sensitive ? Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhSensitiveData : Qt.ImhNone; } catch (e2) {}
            if (fd.initial) fd.input.text = fd.initial;
            fd.input.accepted.connect(function () { fd.accepted(fd.input.text); });
            fd.input.textChanged.connect(function () { fd.edited(fd.input.text); });
        }
        Tap { anchors.fill: parent; anchors.margins: 0; enabled: !!fd.input && !fd.input.activeFocus; onClicked: fd.input.forceActiveFocus() }
        K {
            visible: fd.secret; z: 2
            anchors.right: parent.right; anchors.rightMargin: 24 * app.u; anchors.verticalCenter: parent.verticalCenter
            quiet: true; text: fd.shown ? "Hide" : "Show"
            Tap { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: fd.shown = !fd.shown }
        }
        function clear() { if (fd.input) { fd.input.text = ""; fd.input.focus = false; } fd.shown = false; }
        function text() { return fd.input ? fd.input.text : ""; }
        function setText(t) { if (fd.input) fd.input.text = t; }
    }

    // ================================================================ the main pages
    Item {
        id: mainPage
        anchors.fill: parent
        visible: app.loaded && !!app.token && !app.sheetTop

        RunLine {
            where: app.tab === "plan" ? "Plan" : app.tab === "approve" ? "To approve" : "Accounts"
            sub: app.planName + (app.plans.length > 1 ? "  ▾" : "")
            onTapped: if (app.plans.length > 1) app.openSheet({ kind: "plans" })
            Row {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                spacing: 26 * app.u
                K { quiet: true; visible: app.tab === "plan"; text: "←"; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.showMonth(L.addMonths(app.month, -1)) } }
                K {
                    quiet: true
                    text: app.tab === "plan" && app.month !== app.thisMonth ? "Back to " + L.monthName(app.thisMonth) : L.longDate(app.today)
                    color: app.tab === "plan" && app.month !== app.thisMonth ? app.red : app.g5
                    Tap { anchors.fill: parent; enabled: app.month !== app.thisMonth; onClicked: app.showMonth(app.thisMonth) }
                }
                K { quiet: true; visible: app.tab === "plan"; text: "→"; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.showMonth(L.addMonths(app.month, 1)) } }
            }
        }

        Mast {
            title: app.tab === "plan" ? L.monthLabel(app.month, app.today) : app.tab === "approve" ? "To approve" : "Accounts"
            label: app.tab === "plan" ? "Ready to assign" : app.tab === "approve" ? "Waiting" : "On budget"
            figure: {
                app.tick;
                if (app.tab === "plan") return app.monthData ? app.money(app.monthData.to_be_budgeted) : "";
                if (app.tab === "approve") return "" + app.toApprove.length;
                var t = 0; (app.cur ? app.cur.accounts : []).forEach(function (a) { if (a.on_budget && !a.closed) t += a.balance; });
                return app.money(t);
            }
            figureColor: app.tab === "plan" && app.monthData ? (app.monthData.to_be_budgeted < 0 ? app.red : app.monthData.to_be_budgeted > 0 ? app.green : app.ink) : app.ink
            onFigureTapped: {
                if (app.tab !== "plan" || !app.monthData) return;
                if (app.monthData.to_be_budgeted > 0) app.openSlip("assign", null);
                else if (app.monthData.to_be_budgeted < 0) app.openSlip("takeback", null);
            }
        }

        // ---- the page body
        Column {
            id: body
            x: app.mx * app.u
            y: app.contentTop * app.u
            width: app.cw * app.u

            Item {                                            // Needs you, first page of the plan only
                width: parent.width
                height: needsBox.visible ? needsBox.height + 34 * app.u : 0
                NeedsBox {
                    id: needsBox
                    x: 30 * app.u; y: 14 * app.u
                    width: parent.width - 30 * app.u
                    visible: app.page === 0 && app.boxLines.length > 0
                    label: app.alerts.length && !(app.tab === "plan" && app.needs.length) ? "YNAB said no" : "Needs you"
                    lines: app.boxLines
                    onAct: (n) => {
                        if (n.kind === "rejected") app.dismissRejected(n.id);
                        else if (n.kind === "cover") app.openSlip("cover", n.cat);
                        else if (n.kind === "fund") app.openSlip("fund", n.cat);
                        else if (n.kind === "assign") app.openSlip("assign", null);
                        else if (n.kind === "takeback") app.openSlip("takeback", null);
                        else if (n.kind === "approve") app.tab = "approve";
                    }
                }
            }

            Repeater {
                model: app.pageRows
                delegate: Loader {
                    required property var modelData
                    width: body.width
                    sourceComponent: app.tab === "plan" ? (modelData.head !== undefined ? planHead : planRow)
                                   : app.tab === "approve" ? (modelData.head !== undefined ? simpleHead : approveRow)
                                   : (modelData.head !== undefined ? accountHead : accountRow)
                    onLoaded: item.row = modelData
                }
            }

            // page totals, with a double rule
            Item {
                visible: app.tab === "plan" && app.pageRows.length > 0
                width: parent.width; height: 92 * app.u
                readonly property var sums: {
                    var a = 0, s = 0, l = 0;
                    app.pageRows.forEach(function (r) {
                        if (r.cat) { a += r.cat.budgeted; s += r.cat.activity < 0 ? -r.cat.activity : 0; l += r.cat.balance; }
                        else if (r.head !== undefined && r.folded) { a += r.group.budgeted; s += r.group.activity < 0 ? -r.group.activity : 0; l += r.group.available; }
                    });
                    return { a: a, s: s, l: l };
                }
                Rule { y: 8 * app.u }
                Row {
                    y: 8 * app.u; height: 72 * app.u
                    Item { width: app.planCols[0] * app.u; height: parent.height
                        Body { anchors.verticalCenter: parent.verticalCenter; text: "This page"; font.weight: Font.DemiBold } }
                    Cell { width: app.planCols[1] * app.u; text: app.snum(parent.parent.sums.a); bold: true }
                    Cell { width: app.planCols[2] * app.u; text: app.num(parent.parent.sums.s); bold: true }
                    Cell { width: app.planCols[3] * app.u; text: app.snum(parent.parent.sums.l); bold: true; color: parent.parent.sums.l < 0 ? app.red : app.ink }
                    Cell { width: app.planCols[4] * app.u; text: "" }
                }
                Rule { y: 80 * app.u }
                Rule { y: 86 * app.u }
            }

            Body {
                visible: app.loaded && app.pageRows.length === 0
                topPadding: 40 * app.u
                width: parent.width
                wrapMode: Text.WordWrap
                font.italic: true; font.pixelSize: 44 * app.u; color: app.g5
                text: {
                    if (app.syncing && !app.cur) return "Reading your plan for the first time…";
                    if (app.tab === "approve") return app.cur ? "Nothing waiting. Every transaction is approved." : "";
                    if (app.tab === "plan" && !app.monthData) return app.syncing ? "" : "This month hasn’t been read yet. Tap Last synced when Wi‑Fi is on.";
                    if (app.tab === "accounts") return app.cur ? "No open accounts in this plan." : "";
                    return "";
                }
            }
        }

        Facts {
            visible: app.tab !== "approve"
            items: {
                app.tick;
                var sync = { label: app.syncing ? "Syncing" : app.note ? "Not synced" : "Last synced",
                             value: app.cur && app.cur.at ? L.clock(app.cur.at, Date.now()) : "Never",
                             sub: app.syncing ? "reading YNAB…"
                                : app.pending ? app.pending + (app.pending === 1 ? " change waiting" : " changes waiting")
                                : /token/i.test(app.note) ? "token not accepted"
                                : app.note ? "tap to try again" : "tap to sync", tap: true };
                if (app.tab === "accounts") {
                    var unc = 0, n = 0, counted = {};
                    (app.cur ? app.cur.accounts : []).forEach(function (a) { if (a.on_budget && !a.closed) { unc += a.uncleared_balance; counted[a.id] = true; } });
                    (app.cur ? app.cur.txns : []).forEach(function (t) { if (t.cleared === "uncleared" && counted[t.account_id]) n++; });
                    var err = (app.cur ? app.cur.accounts : []).filter(function (a) { return a.direct_import_in_error && !a.closed; });
                    return [
                        { label: "Not yet cleared", value: app.money(unc), sub: n === 1 ? "one transaction" : n + " transactions" },
                        { label: "Bank links", value: err.length ? err.length + " need attention" : "All well", sub: err.length ? err.map(function (a) { return a.name; }).join(", ") : "every linked account is importing" },
                        sync ];
                }
                var m = app.monthData, nb = L.nextBill(app.cur ? app.cur.sched : [], app.planGroups, app.today);
                var prev = app.monthFor(L.addMonths(app.month, -1));
                return [
                    { label: "Days left", value: "" + app.daysRemaining, sub: app.daysRemaining > 0 ? "through the " + L.ordinal(L.daysInMonth(app.month)) : "this month is closed" },
                    { label: "Next bill", value: nb ? nb.name : "None due", sub: nb ? app.money(nb.amount, { whole: true }) + " on the " + L.ordinal(L.dayOf(nb.date)) : "nothing scheduled", tap: true },
                    { label: "Age of money", value: m && m.age_of_money ? m.age_of_money + " days" : "–", sub: prev && prev.age_of_money ? prev.age_of_money + " a month ago" : "" },
                    sync ];
            }
            onTapped: (i) => { if (i === items.length - 1) app.sync(true); else if (app.tab === "plan" && i === 1) app.openSheet({ kind: "schedlist", page: 0 }); }
        }

        Nav { page: app.page; count: app.pages.length; onGo: (p) => app.page = p }
    }

    // ---- plan columns: name | assigned | spent | left | due or a day
    readonly property var planCols: [app.cw - 4 * 205 + 15, 205, 205, 235, 165]

    Component {
        id: planHead
        Item {
            id: ph
            property var row: null
            width: body.width; height: app.headH * app.u
            Row {
                anchors.fill: parent
                Item {
                    width: app.planCols[0] * app.u; height: parent.height
                    K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: ph.row ? (ph.row.folded ? "+ " : "") + ph.row.head : "" ; width: parent.width - 20 * app.u; elide: Text.ElideRight }
                }
                HeadCell { width: app.planCols[1] * app.u; text: "Assigned" }
                HeadCell { width: app.planCols[2] * app.u; text: "Spent" }
                Item {
                    width: app.planCols[3] * app.u; height: parent.height
                    VRule { height: parent.height }
                    K { anchors.right: parent.right; anchors.rightMargin: 14 * app.u; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; quiet: !(ph.row && ph.row.folded); size: 27
                        text: ph.row && ph.row.folded ? app.snum(ph.row.group.available) : "Left"; color: ph.row && ph.row.folded && ph.row.group.available < 0 ? app.red : (quiet ? app.g5 : app.ink) }
                }
                HeadCell { width: app.planCols[4] * app.u; text: ph.row && ph.row.bill ? "Due" : "A day" }
            }
            Rule { anchors.bottom: parent.bottom }
            Tap { anchors.fill: parent; anchors.margins: 0; onClicked: if (ph.row) app.toggleFold(ph.row.group.id) }
        }
    }

    Component {
        id: planRow
        Item {
            id: pr
            property var row: null
            readonly property var c: row ? row.cat : null
            width: body.width; height: app.rowH * app.u
            Tap { anchors.fill: parent; anchors.margins: 0; onClicked: if (pr.c) { app.openSheet({ kind: "category", id: pr.c.id, page: 0 }); app.loadYear(pr.c.id); } }
            Row {
                anchors.fill: parent
                Item {
                    width: app.planCols[0] * app.u; height: parent.height
                    Row {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 14 * app.u
                        Dot { anchors.verticalCenter: parent.verticalCenter; visible: !!pr.c && pr.c.goal_under_funded > 0 && !pr.c.goal_snoozed_at }
                        Body { width: app.planCols[0] * app.u - 50 * app.u; elide: Text.ElideRight; text: pr.c ? pr.c.name : "" }
                    }
                }
                Cell { width: app.planCols[1] * app.u; quiet: true; text: pr.c ? app.num(pr.c.budgeted) : "" ; color: app.g5 }
                Cell {
                    width: app.planCols[2] * app.u; quiet: !!pr.c && pr.c.activity < 0
                    text: !pr.c ? "" : pr.c.activity < 0 ? app.num(pr.c.activity) : pr.c.activity > 0 ? "+" + app.num(pr.c.activity) : "–"
                    color: pr.c && pr.c.activity > 0 ? app.green : app.g8
                }
                Cell {
                    width: app.planCols[3] * app.u
                    text: !pr.c ? "" : pr.c.balance < 0 ? app.num(pr.c.balance) + " over" : app.num(pr.c.balance)
                    bold: !!pr.c && pr.c.balance !== 0
                    color: !pr.c ? app.ink : pr.c.balance < 0 ? app.red : pr.c.balance === 0 ? app.g8 : app.ink
                }
                Cell {
                    width: app.planCols[4] * app.u; small: true; quiet: true
                    text: {
                        app.tick;
                        var c = pr.c;
                        if (!c) return "";
                        if (pr.row.bill) return L.dueCell(c, app.cur ? app.cur.txns : [], app.cur ? app.cur.sched : [], app.month).text;
                        var d = L.perDay(c, app.daysRemaining);
                        return d ? app.num(d) : "–";
                    }
                }
            }
        }
    }

    Component {
        id: simpleHead
        Item {
            id: sh
            property var row: null
            width: body.width; height: app.headH * app.u
            K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: sh.row ? sh.row.head : "" }
            K { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 27; quiet: true; text: "Amount" }
            Rule { anchors.bottom: parent.bottom }
        }
    }

    // A transaction line: day | payee · detail | mark | amount
    component TxnLine: Item {
        id: tl
        property var t: null
        property string detail: ""
        property bool showBalance: false
        property real balance: 0
        property bool coming: false
        property int day: 0
        width: parent ? parent.width : 0; height: app.rowH * app.u
        readonly property real amtW: 230
        readonly property real balW: tl.showBalance ? 250 : 0
        readonly property real markW: 200
        Tap {
            anchors.fill: parent; anchors.margins: 0; enabled: !!tl.t && (!tl.coming || !!tl.t._s)
            onClicked: {
                if (tl.coming) app.openSheet({ kind: "sched", id: tl.t._s.id });
                else app.openSheet({ kind: "txn", id: tl.t.parent ? tl.t.parent.id : tl.t.id, t: tl.t.parent || tl.t });
            }
        }
        Rectangle {
            visible: !!tl.t && !!tl.t.flag_color && !tl.coming
            x: -26 * app.u; y: 14 * app.u; width: 8 * app.u; height: parent.height - 28 * app.u
            color: tl.t && tl.t.flag_color ? (app.flagColors[tl.t.flag_color] || app.g5) : "white"
        }
        Body { width: 70 * app.u; anchors.verticalCenter: parent.verticalCenter; text: tl.day ? "" + tl.day : ""; color: app.g5; font.pixelSize: 34 * app.u }
        Row {
            x: 70 * app.u
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - 70 * app.u - (tl.amtW + tl.balW + tl.markW) * app.u
            spacing: 10 * app.u
            Body { id: py; text: L.payeeOf(tl.t); font.italic: tl.coming; color: tl.coming ? app.g5 : app.ink; width: Math.min(implicitWidth, parent.width * 0.62); elide: Text.ElideRight }
            Body { text: tl.detail ? "· " + tl.detail : ""; color: app.g5; font.pixelSize: 31 * app.u; font.italic: tl.coming; anchors.baseline: py.baseline; width: parent.width - py.width - 10 * app.u; elide: Text.ElideRight }
        }
        Item {
            x: parent.width - (tl.amtW + tl.balW + tl.markW) * app.u
            width: tl.markW * app.u; height: parent.height
            BoxTag {
                anchors.centerIn: parent
                visible: !!tl.t && !tl.coming && tl.t.approved === false
                onTapped: app.approveOrPick(tl.t.parent || tl.t)
            }
            K {
                anchors.centerIn: parent
                visible: !!tl.t && !tl.coming && tl.t.approved !== false
                quiet: true; size: 34
                text: !tl.t ? "" : tl.t._local ? "…" : tl.t.cleared === "reconciled" ? "R" : tl.t.cleared === "cleared" ? "✓" : "○"
                Tap { anchors.fill: parent; anchors.margins: -24 * app.u; enabled: !!tl.t && !tl.t._local && tl.t.cleared !== "reconciled" && !tl.t.parent; onClicked: app.setCleared(tl.t, tl.t.cleared !== "cleared") }
            }
        }
        Cell {
            x: parent.width - (tl.amtW + tl.balW) * app.u; width: tl.amtW * app.u
            text: !tl.t ? "" : (tl.t.amount > 0 ? "+" : "") + app.num(tl.t.amount)
            color: tl.t && tl.t.amount > 0 ? app.green : app.ink
            bold: !!tl.t && tl.t.amount > 0
            italic: tl.coming; quiet: tl.coming
        }
        Cell {
            visible: tl.showBalance
            x: parent.width - tl.balW * app.u; width: tl.balW * app.u
            text: (tl.balance < 0 ? "−" : "") + app.num(tl.balance)
            bold: !tl.coming; italic: tl.coming; quiet: tl.coming
        }
    }

    Component {
        id: approveRow
        TxnLine {
            property var row: null
            t: row ? row.txn : null
            day: row && row.txn ? L.dayOf(row.txn.date) : 0
            detail: { var x = row ? row.txn : null; if (!x) return ""; var c = L.categoryOf(x); return (c || (x.amount < 0 && !x.transfer_account_id ? "needs a category" : "")) + (c || x.amount < 0 ? " · " : "") + x.account_name; }
        }
    }

    Component {
        id: accountHead
        Item {
            id: ah
            property var row: null
            width: body.width; height: app.headH * app.u
            Row {
                anchors.fill: parent
                Item { width: parent.width - 2 * 280 * app.u; height: parent.height
                    K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: ah.row ? ah.row.head : "" } }
                HeadCell { width: 280 * app.u; text: "Cleared" }
                HeadCell { width: 280 * app.u; text: "Working" }
            }
            Rule { anchors.bottom: parent.bottom }
        }
    }
    Component {
        id: accountRow
        Item {
            id: ar
            property var row: null
            readonly property var a: row ? row.account : null
            width: body.width; height: app.rowH * app.u
            Tap { anchors.fill: parent; anchors.margins: 0; onClicked: if (ar.a) app.openSheet({ kind: "register", id: ar.a.id, page: 0 }) }
            Row {
                anchors.fill: parent
                Item {
                    width: parent.width - 2 * 280 * app.u; height: parent.height
                    Row {
                        anchors.verticalCenter: parent.verticalCenter; spacing: 16 * app.u
                        Body { text: ar.a ? ar.a.name : ""; width: Math.min(implicitWidth, (app.cw - 620) * app.u); elide: Text.ElideRight }
                        BoxTag { anchors.verticalCenter: parent.verticalCenter; visible: !!ar.a && ar.a.direct_import_in_error === true; text: "Bank link"; onTapped: app.openSheet({ kind: "register", id: ar.a.id, page: 0 }) }
                    }
                }
                Cell { width: 280 * app.u; quiet: true; text: ar.a ? (ar.a.cleared_balance < 0 ? "−" : "") + app.num(ar.a.cleared_balance) : "" }
                Cell { width: 280 * app.u; bold: true; text: ar.a ? (ar.a.balance < 0 ? "−" : "") + app.num(ar.a.balance) : "" }
            }
        }
    }

    // ================================================================ welcome (no token yet)
    Item {
        anchors.fill: parent
        visible: app.loaded && !app.token
        RunLine { where: "YNAB"; sub: "on paper" }
        Mast { title: "Your plan" }
        Column {
            x: app.mx * app.u; y: app.contentTop * app.u
            width: app.cw * app.u
            spacing: 34 * app.u
            Body {
                width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.15
                font.italic: true; font.pixelSize: 46 * app.u
                text: "This app reads and changes your YNAB plan with a personal access token. Make one in YNAB on the web: Account settings › Developer settings › New token. Then type it here."
            }
            Field { id: welcomeField; width: parent.width; secret: true; placeholder: "Personal access token"; onAccepted: (t) => welcomeSave.tapped() }
            Row {
                spacing: 30 * app.u
                Btn {
                    id: welcomeSave
                    text: "Save token"; solid: true
                    onTapped: {
                        if (app.saveToken(welcomeField.text())) { welcomeField.clear(); welcomeMsg.text = ""; }
                        else welcomeMsg.text = "That doesn’t look like a YNAB token. It’s a long run of letters, numbers and dashes.";
                    }
                }
                Btn { text: "Close"; onTapped: app.close() }
            }
            Body { id: welcomeMsg; width: parent.width; wrapMode: Text.WordWrap; font.italic: true; color: app.red; font.pixelSize: 36 * app.u }
            Rule { }
            K { text: "Or from reManager’s terminal"; quiet: true }
            Body {
                width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.15; font.pixelSize: 36 * app.u; color: app.g5
                text: "echo YOUR-TOKEN > /home/root/.local/share/ynab/token\nthen close this app and open it again.\n\nThe token stays on this tablet and is only sent to YNAB. You can revoke it in YNAB at any time."
            }
        }
    }

    // ================================================================ sheets
    Loader {
        anchors.fill: parent
        active: !!app.sheetTop
        sourceComponent: !app.sheetTop ? null
            : app.sheetTop.kind === "category" ? categorySheet
            : app.sheetTop.kind === "txn" ? txnSheet
            : app.sheetTop.kind === "register" ? registerSheet
            : app.sheetTop.kind === "slip" ? slipSheet
            : app.sheetTop.kind === "pick" ? pickSheet
            : app.sheetTop.kind === "plans" ? plansSheet
            : app.sheetTop.kind === "reconcile" ? reconcileSheet
            : app.sheetTop.kind === "entry" ? entrySheet
            : app.sheetTop.kind === "split" ? splitSheet
            : app.sheetTop.kind === "pickacct" ? pickAcctSheet
            : app.sheetTop.kind === "date" ? dateSheet
            : app.sheetTop.kind === "freq" ? freqSheet
            : app.sheetTop.kind === "sched" ? schedSheet
            : app.sheetTop.kind === "schedlist" ? schedListSheet
            : app.sheetTop.kind === "amount" ? amountSheet
            : app.sheetTop.kind === "text" ? textSheet
            : app.sheetTop.kind === "reports" ? reportsSheet
            : app.sheetTop.kind === "cover" ? coverSheet
            : app.sheetTop.kind === "report" ? reportSheet
            : settingsSheet
    }

    function backLabel() {
        var s = app.stack;
        if (s.length < 2) return app.tab === "plan" ? L.monthName(app.month) : app.tab === "approve" ? "To approve" : "Accounts";
        var p = s[s.length - 2];
        if (p.kind === "category") { var c = app.findCat(p.id); return c ? c.name : "Category"; }
        if (p.kind === "register") { var a = app.findAccount(p.id); return a ? a.name : "Account"; }
        if (p.kind === "txn") return "Transaction";
        if (p.kind === "entry") return "New transaction";
        if (p.kind === "split") return "Split";
        if (p.kind === "sched") { var x = app.findSched(p.id); return x && x.payee_name ? x.payee_name : "Scheduled"; }
        if (p.kind === "schedlist") return "Coming up";
        if (p.kind === "reconcile") return "Reconcile";
        if (p.kind === "reports") return "Reports";
        if (p.kind === "cover") return L.monthName(app.month);
        if (p.kind === "settings") return "Settings";
        return "Back";
    }

    // ---- category page
    Component {
        id: categorySheet
        Item {
            id: cs
            readonly property var c: { app.tick; return app.findCat(app.sheetTop ? app.sheetTop.id : ""); }
            readonly property var g: cs.c ? app.groupOf(cs.c) : null
            readonly property bool bill: !!cs.g && L.isBillGroup(cs.g)
            // months older than the saved transactions use the year read for this category
            readonly property var ledger: {
                app.tick;
                if (!cs.c) return [];
                var cur = app.cur, src = cur ? cur.txns : [];
                if (cur && cur.since && app.month < cur.since && cur.years && cur.years[cs.c.id]) src = cur.years[cs.c.id].txns;
                return L.categoryLedger(cs.c, src, app.month, !!cs.g && cs.g.name === "Credit Card Payments");
            }
            readonly property var year: { app.tick; var y = cs.c && app.cur && app.cur.years ? app.cur.years[cs.c.id] : null; return y ? L.yearStrip(y.txns, cs.c.id, app.thisMonth) : null; }
            readonly property real tableY: cs.tableTop
            property real tableTop: 0
            readonly property int perPage: Math.max(3, Math.floor((app.navTop - 60 - 470 - cs.tableTop / app.u - app.headH) / app.rowH))
            readonly property int pages: Math.max(1, Math.ceil(cs.ledger.length / cs.perPage))
            readonly property int pg: Math.min(app.sheetTop && app.sheetTop.page ? app.sheetTop.page : 0, cs.pages - 1)

            RunLine { where: app.backLabel(); back: true; sub: cs.g ? cs.g.name : ""; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast {
                title: cs.c ? cs.c.name : "Not in this month"
                label: cs.c && cs.c.balance < 0 ? "Over by" : "Left"
                figure: cs.c ? app.money(Math.abs(cs.c.balance)) : ""
                figureColor: cs.c && cs.c.balance < 0 ? app.red : app.ink
            }
            Column {
                id: top
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                spacing: 22 * app.u
                Body {
                    width: parent.width; wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 46 * app.u
                    text: {
                        var c = cs.c;
                        if (!c) return "";
                        if (cs.bill) {
                            var d = L.dueCell(c, app.cur ? app.cur.txns : [], app.cur ? app.cur.sched : [], app.month);
                            return d.paid ? "Paid this month" + (d.text.length > 2 ? ", on the " + d.text.slice(2) : "") + "." : (d.text !== "–" ? "Due on the " + d.text + "." : "");
                        }
                        var pd = L.perDay(c, app.daysRemaining);
                        if (pd) return "About " + app.money(pd) + " a day for the " + app.daysRemaining + (app.daysRemaining === 1 ? " day" : " days") + " left.";
                        if (c.balance < 0) return "Spent " + app.money(-c.balance) + " more than it had.";
                        return "";
                    }
                    visible: text !== ""
                }
                NeedsBox {
                    x: 30 * app.u; width: parent.width - 30 * app.u
                    visible: !!cs.c && cs.c.balance < 0
                    label: "Overspent"
                    lines: cs.c && cs.c.balance < 0 ? [{ text: "Short by " + app.money(-cs.c.balance) + ".", action: "Cover it" }] : []
                    onAct: (n) => app.openSlip("cover", cs.c)
                }
                NeedsBox {
                    x: 30 * app.u; width: parent.width - 30 * app.u
                    visible: !!cs.c && !!cs.c.goal_type
                    label: "Target"; bar: app.ochre; labelColor: app.ochreInk
                    lines: {
                        var c = cs.c;
                        if (!c || !c.goal_type) return [];
                        var st = L.targetStatus(c, app.cf);
                        return [{ text: L.targetText(c, app.cf, app.today) + (st ? ". " + st + "." : "."), action: c.goal_under_funded > 0 && !c.goal_snoozed_at ? "Fund it" : "" }];
                    }
                    onAct: (n) => app.openSlip("fund", cs.c)
                }
                Row {
                    spacing: 50 * app.u
                    visible: !!cs.c
                    K { text: "Change assigned →"; color: app.red; size: 29; Tap { anchors.fill: parent; onClicked: app.openSlip("set", cs.c) } }
                    K { text: "Move money out →"; color: app.red; size: 29; visible: !!cs.c && cs.c.balance > 0; Tap { anchors.fill: parent; onClicked: app.openSlip("moveout", cs.c) } }
                    K {
                        text: cs.c && cs.c.goal_type ? "Change target →" : "Set a target →"; color: app.ochreInk; size: 29
                        visible: !!cs.c && !(cs.g && cs.g.name === "Credit Card Payments")
                        Tap { anchors.fill: parent; onClicked: app.openSheet({ kind: "amount", purpose: "target", id: cs.c.id, fresh: true,
                                                                               cents: cs.c.goal_type ? L.toMinor(cs.c.goal_target || 0, app.cf) : 0,
                                                                               freq: cs.c.goal_cadence === 2 ? "weekly" : "monthly" }) }
                    }
                }
                Item { width: 1; height: 1; Component.onCompleted: cs.tableTop = Qt.binding(function () { return top.y + top.height; }) }
            }
            Column {
                id: lt
                x: app.mx * app.u; y: top.y + top.height + 10 * app.u
                width: app.cw * app.u
                Item {
                    width: parent.width; height: app.headH * app.u
                    K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: L.monthLabel(app.month, app.today) }
                    HeadCell { x: parent.width - 470 * app.u; width: 230 * app.u; text: "Amount" }
                    HeadCell { x: parent.width - 240 * app.u; width: 240 * app.u; text: "Left" }
                    Rule { anchors.bottom: parent.bottom }
                }
                Repeater {
                    model: cs.ledger.slice(cs.pg * cs.perPage, (cs.pg + 1) * cs.perPage)
                    delegate: Item {
                        required property var modelData
                        width: lt.width; height: app.rowH * app.u
                        Tap { anchors.fill: parent; anchors.margins: 0; enabled: !!modelData.txn; onClicked: app.openSheet({ kind: "txn", t: modelData.txn.parent || modelData.txn }) }
                        Body { width: 70 * app.u; anchors.verticalCenter: parent.verticalCenter; text: "" + modelData.day; color: app.g5; font.pixelSize: 34 * app.u }
                        Row {
                            x: 70 * app.u; anchors.verticalCenter: parent.verticalCenter; spacing: 10 * app.u
                            width: parent.width - 540 * app.u
                            Body { id: lp; text: modelData.txn ? L.payeeOf(modelData.txn) : modelData.label; font.italic: !modelData.txn; width: Math.min(implicitWidth, parent.width * 0.6); elide: Text.ElideRight }
                            Body { visible: !!modelData.txn; text: modelData.txn ? "· " + modelData.txn.account_name : ""; color: app.g5; font.pixelSize: 31 * app.u; anchors.baseline: lp.baseline }
                            BoxTag { visible: !!modelData.txn && modelData.txn.approved === false; anchors.verticalCenter: parent.verticalCenter; onTapped: app.approveOrPick(modelData.txn.parent || modelData.txn) }
                        }
                        Cell { x: parent.width - 470 * app.u; width: 230 * app.u; text: (modelData.amount > 0 && modelData.txn ? "+" : "") + app.num(modelData.amount); color: modelData.txn && modelData.amount > 0 ? app.green : app.ink }
                        Cell { x: parent.width - 240 * app.u; width: 240 * app.u; bold: true; text: (modelData.left < 0 ? "−" : "") + app.num(modelData.left); color: modelData.left < 0 ? app.red : app.ink }
                    }
                }
            }
            // the year in twelve bars
            Column {
                x: app.mx * app.u; y: (app.navTop - 470) * app.u
                width: app.cw * app.u
                spacing: 10 * app.u
                visible: app.month === app.thisMonth
                K { size: 29; text: "The year" }
                Rule { }
                Row {
                    id: bars
                    width: parent.width; height: 230 * app.u
                    readonly property real peak: { var t = 1; if (cs.year) cs.year.bars.forEach(function (b) { if (b.spent > t) t = b.spent; }); return t; }
                    Repeater {
                        model: cs.year ? cs.year.bars : []
                        delegate: Item {
                            required property var modelData
                            width: bars.width / 12; height: bars.height
                            Rectangle {
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: lbl.top; anchors.bottomMargin: 6 * app.u
                                width: parent.width * 0.5
                                height: Math.max(3 * app.u, (bars.height - 100 * app.u) * modelData.spent / bars.peak)
                                color: modelData.now ? "white" : app.ink
                                border.width: modelData.now ? app.thin * app.u : 0; border.color: app.ink
                            }
                            Column {
                                id: lbl
                                anchors.bottom: parent.bottom; width: parent.width
                                Body { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: Math.round(modelData.spent / 1000) + ""; font.pixelSize: 30 * app.u }
                                K { width: parent.width; horizontalAlignment: Text.AlignHCenter; quiet: true; size: 24; text: modelData.letter }
                            }
                        }
                    }
                }
                Body {
                    width: parent.width; wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 40 * app.u
                    text: !cs.year ? (app.token ? "Reading the year…" : "") : !cs.year.top ? "Nothing spent here in the last year." :
                          (cs.year.months === 1 ? "Spent " + app.money(cs.year.avg, { whole: true }) + " in " + L.monthName(cs.year.from) + ". "
                          : "Average " + app.money(cs.year.avg, { whole: true }) + " a month over " + cs.year.months + " months, " + L.monthName(cs.year.from) + " to " + L.monthName(cs.year.to) + ". ") +
                          L.monthName(cs.year.top.month) + " was the most at " + app.money(cs.year.top.spent, { whole: true }) + "."
                }
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    visible: !!cs.c && !!cs.c.note
                    font.pixelSize: 36 * app.u; color: app.g5
                    text: cs.c && cs.c.note ? "Your note: " + cs.c.note : ""
                }
            }
            Nav { page: cs.pg; count: cs.pages; onGo: (p) => app.setSheetPage(p) }
        }
    }

    // ---- register
    Component {
        id: registerSheet
        Item {
            id: rs
            readonly property var a: { app.tick; return app.findAccount(app.sheetTop ? app.sheetTop.id : ""); }
            readonly property var txns: {
                app.tick;
                if (!rs.a || !app.cur) return [];
                return app.accountTxns(rs.a.id);
            }
            readonly property var reg: rs.a ? L.registerRows(rs.a, rs.txns, app.cur ? app.cur.sched : [], app.today, app.cf) : { rows: [], afterBills: null }
            readonly property var pages: {
                var avail = app.factsTop - 30 - 520, out = [], cur = [], used = 0, r = rs.reg.rows;
                for (var i = 0; i < r.length; i++) {
                    var h = r[i].head !== undefined ? app.headH : r[i].brought ? 92 : app.rowH;
                    if (cur.length && used + h > avail) { out.push(cur); cur = []; used = 0; }
                    cur.push(r[i]); used += h;
                }
                if (cur.length || !out.length) out.push(cur);
                return out;
            }
            readonly property int pg: Math.min(app.sheetTop && app.sheetTop.page ? app.sheetTop.page : 0, rs.pages.length - 1)
            RunLine { where: app.backLabel(); back: true; sub: rs.a ? (rs.a.on_budget ? "on budget" : "tracking") : ""; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast { title: rs.a ? rs.a.name : "Account"; label: "Working balance"; figure: rs.a ? app.money(rs.a.balance) : "" }
            Body {
                x: app.mx * app.u; y: 430 * app.u; width: app.cw * app.u
                font.italic: true; font.pixelSize: 46 * app.u; wrapMode: Text.WordWrap
                text: { var w = rs.a ? app.reconciledAt(rs.a) : null;
                        return !rs.a ? "" : "Cleared " + app.money(rs.a.cleared_balance) + "." + (w ? " Last reconciled " + L.MONTHS[w.getMonth()] + " " + w.getDate() + "." : "") + (rs.a.direct_import_in_error ? " The bank link needs attention in YNAB." : ""); }
            }
            Column {
                id: rl
                x: app.mx * app.u; y: 520 * app.u
                width: app.cw * app.u
                Repeater {
                    model: rs.pages[rs.pg] || []
                    delegate: Loader {
                        required property var modelData
                        width: rl.width
                        sourceComponent: modelData.head !== undefined ? regHead : modelData.brought ? regBrought : regLine
                        onLoaded: item.row = modelData
                    }
                }
                Body {
                    visible: rs.reg.rows.length === 0
                    topPadding: 30 * app.u; font.italic: true; color: app.g5
                    text: "No transactions since " + L.shortDate(app.cur ? app.cur.since : "", app.today) + "."
                }
                K {
                    topPadding: 30 * app.u
                    visible: !!rs.a && !app.older[rs.a.id] && rs.pg === rs.pages.length - 1
                    quiet: true; size: 29
                    text: app.loadingOlder ? "Reading earlier months…" : "Show six months →"
                    Tap { anchors.fill: parent; onClicked: app.loadOlder(rs.a.id) }
                }
            }
            Facts {
                items: {
                    var a = rs.a;
                    if (!a) return [];
                    var n = 0; rs.txns.forEach(function (t) { if (t.cleared === "uncleared") n++; });
                    var ab = rs.reg.afterBills, when = app.reconciledAt(a), days = when ? Math.max(0, Math.round((L.parseIso(L.iso(app.today)) - L.parseIso(L.iso(when))) / 86400000)) : -1;
                    return [
                        { label: "Not yet cleared", value: app.money(Math.abs(a.uncleared_balance)), sub: n === 0 ? "nothing waiting" : n === 1 ? "one transaction" : L.words(n).toLowerCase() + " transactions" },
                        { label: "After bills due", value: ab ? app.money(ab.balance) : app.money(a.balance), sub: ab ? "on the " + L.ordinal(L.dayOf(ab.date)) : "nothing scheduled" },
                        { label: "Reconcile", value: days === 0 ? "Today" : days > 0 ? days + (days === 1 ? " day" : " days") : "Never", sub: days > 0 ? "since the last one · tap" : "tap to reconcile", tap: true } ];
                }
                onTapped: (i) => { if (i === 2 && rs.a) app.openReconcile(rs.a); }
            }
            Nav { page: rs.pg; count: rs.pages.length; onGo: (p) => app.setSheetPage(p) }
        }
    }
    Component {
        id: regHead
        Item {
            id: rh
            property var row: null
            width: parent ? parent.width : 0; height: app.headH * app.u
            K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: rh.row ? rh.row.head : "" }
            HeadCell { x: parent.width - 480 * app.u; width: 230 * app.u; text: "Amount" }
            HeadCell { x: parent.width - 250 * app.u; width: 250 * app.u; text: "Balance" }
            Rule { anchors.bottom: parent.bottom }
        }
    }
    Component {
        id: regBrought
        Item {
            id: rb
            property var row: null
            width: parent ? parent.width : 0; height: 92 * app.u
            Rule { y: 6 * app.u }
            Body { y: 6 * app.u; height: 74 * app.u; verticalAlignment: Text.AlignVCenter; text: rb.row ? rb.row.brought : ""; font.weight: Font.DemiBold }
            Cell { x: parent.width - 250 * app.u; y: 6 * app.u; width: 250 * app.u; height: 74 * app.u; bold: true; text: rb.row ? (rb.row.balance < 0 ? "−" : "") + app.num(rb.row.balance) : "" }
            Rule { y: 80 * app.u }
            Rule { y: 86 * app.u }
        }
    }
    Component {
        id: regLine
        TxnLine {
            property var row: null
            showBalance: true
            t: row ? (row.coming ? { payee_name: row.payee, amount: row.amount, _s: row.s } : row.txn) : null
            coming: !!row && !!row.coming
            day: row ? row.day : 0
            balance: row ? row.balance : 0
            detail: !row ? "" : row.coming ? row.cat : (L.categoryOf(row.txn) || (row.txn.transfer_account_id ? "transfer" : row.txn.amount < 0 ? "needs a category" : ""))
        }
    }

    // ---- one transaction
    Component {
        id: txnSheet
        Item {
            id: xs
            readonly property var t: { app.tick; var x = app.sheetTop ? (app.findTxn(app.sheetTop.t ? app.sheetTop.t.id : app.sheetTop.id) || app.sheetTop.t) : null; return x; }
            readonly property bool split: !!xs.t && !!xs.t.subtransactions && xs.t.subtransactions.length > 0
            readonly property bool live: { app.tick; return !!xs.t && !xs.t._local && !!app.findTxn(xs.t.id); }
            RunLine { where: app.backLabel(); back: true; sub: xs.t ? xs.t.account_name : ""; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: xs.t ? L.longDate(L.parseIso(xs.t.date)) : "" } }
            Mast {
                title: L.payeeOf(xs.t); titleSize: 140
                label: xs.t && xs.t.amount > 0 ? "Inflow" : "Outflow"
                figure: xs.t ? (xs.t.amount > 0 ? "+" : "") + app.money(Math.abs(xs.t.amount)) : ""
                figureColor: xs.t && xs.t.amount > 0 ? app.green : app.ink
            }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                NeedsBox {
                    x: 30 * app.u; width: parent.width - 30 * app.u
                    visible: !!xs.t && xs.t.approved === false && xs.live
                    lines: !xs.t ? [] : [{ text: L.categoryOf(xs.t) || xs.t.transfer_account_id ? "Waiting for your approval." : "Waiting for a category and your approval.", action: "Approve" }]
                    onAct: (n) => app.approveOrPick(xs.t)
                }
                NeedsBox {
                    x: 30 * app.u; width: parent.width - 30 * app.u
                    visible: !!xs.t && !!xs.t._local
                    label: "On its way"; bar: app.g5; labelColor: app.g5
                    lines: [{ text: "Waiting to go to YNAB. It can be changed once it’s there.", action: "" }]
                }
                Item { width: 1; height: 30 * app.u }
                Repeater {
                    model: {
                        var t = xs.t;
                        if (!t) return [];
                        var r = [], live = xs.live;
                        r.push({ k: "Account", v: t.account_name });
                        r.push({ k: "Date", v: app.dateText(t.date), act: live ? "Change" : "" });
                        r.push({ k: "Amount", v: (t.amount > 0 ? "+" : "−") + app.money(Math.abs(t.amount)), act: live && !xs.split ? "Change" : "" });
                        if (xs.split) t.subtransactions.forEach(function (s, i) { if (!s.deleted) r.push({ k: i === 0 ? "Split" : "", v: (s.category_name || "Needs a category") + "   " + app.money(s.amount) + (s.memo ? "  ·  " + s.memo : "") }); });
                        else r.push({ k: "Category", v: t.transfer_account_id ? "Transfer" : (L.categoryOf(t) || "Needs a category"), act: t.transfer_account_id || !live ? "" : "Change" });
                        r.push({ k: "Memo", v: t.memo || "None", quiet: !t.memo, act: live ? (t.memo ? "Change" : "Add") : "" });
                        r.push({ k: "Cleared", v: t.cleared === "reconciled" ? "Reconciled" : t.cleared === "cleared" ? "Cleared" : "Not cleared yet", act: !live || t.cleared === "reconciled" ? "" : t.cleared === "cleared" ? "Mark uncleared" : "Mark cleared" });
                        r.push({ k: "Flag", flags: true, v: t.flag_name || "" });
                        if (t.import_payee_name_original) r.push({ k: "From the bank", v: t.import_payee_name_original });
                        return r;
                    }
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: Math.max(app.rowH * app.u, dv.implicitHeight + 30 * app.u)
                        K { y: 26 * app.u; quiet: true; size: 27; text: modelData.k }
                        Body { id: dv; visible: !modelData.flags; x: 330 * app.u; y: 14 * app.u; width: parent.width - x - 300 * app.u; wrapMode: Text.WordWrap; text: modelData.v
                               color: modelData.quiet ? app.g5 : app.ink; font.italic: !!modelData.quiet }
                        FlagDots {
                            visible: !!modelData.flags; x: 330 * app.u; y: 14 * app.u
                            value: xs.t && xs.t.flag_color ? xs.t.flag_color : ""
                            enabled: xs.live
                            onPicked: (c) => { if ((xs.t.flag_color || "") !== c) app.editTxn(xs.t, { flag_color: c || null }, (c ? "flagging " : "unflagging ") + L.payeeOf(xs.t)); }
                        }
                        K {
                            anchors.right: parent.right; y: 26 * app.u; size: 27; color: app.red; text: modelData.act ? modelData.act + " →" : ""
                            Tap {
                                anchors.fill: parent; enabled: !!modelData.act
                                onClicked: {
                                    var t = xs.t;
                                    if (modelData.k === "Category") app.openSheet({ kind: "pick", purpose: "txncat", t: t, title: "File " + L.payeeOf(t) });
                                    else if (modelData.k === "Cleared") app.setCleared(t, t.cleared !== "cleared");
                                    else if (modelData.k === "Date") app.openSheet({ kind: "date", purpose: "txn", id: t.id, value: t.date, min: "", max: app.isoToday() });
                                    else if (modelData.k === "Amount") app.openSheet({ kind: "amount", purpose: "txn", id: t.id, cents: L.toMinor(Math.abs(t.amount), app.cf), inflow: t.amount > 0, fresh: true });
                                    else if (modelData.k === "Memo") app.openSheet({ kind: "text", purpose: "txnmemo", id: t.id, value: t.memo || "", title: "Memo" });
                                }
                            }
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                    }
                }
            }
            Nav { }
        }
    }

    // ---- the entry slip: cover, fund, assign, set, move out, take back
    Component {
        id: slipSheet
        Item {
            id: sl
            readonly property var st: app.sheetTop || ({})
            readonly property var target: { app.tick; return app.findCat(sl.st.cat || ""); }
            readonly property var m: app.monthData
            readonly property var choices: {
                app.tick;
                var ch = L.slipChoices(sl.st.mode, sl.target, sl.m, 3);
                if (sl.st.extra && !ch.some(function (c) { return c.id === sl.st.extra.id; })) ch.push(sl.st.extra);
                return ch;
            }
            readonly property var choice: { for (var i = 0; i < sl.choices.length; i++) if (sl.choices[i].id === sl.st.choice) return sl.choices[i]; return null; }
            readonly property bool into: sl.st.mode === "moveout" || sl.st.mode === "assign"      // choices receive the money
            readonly property bool takeback: sl.st.mode === "takeback"
            readonly property real milli: L.toMilli(sl.st.cents || 0, app.cf)
            readonly property string what: {
                var md = sl.st.mode, t = sl.target ? sl.target.name : "";
                if (md === "cover") return "Cover " + t;
                if (md === "fund") return "Fund " + t;
                if (md === "set") return t;
                if (md === "moveout") return "Move from " + t;
                if (md === "takeback") return "Take back";
                return "Assign";
            }
            readonly property string confirmText: {
                var a = app.money(sl.milli), md = sl.st.mode, cn = sl.choice ? (sl.choice.id === "rta" ? "Ready to Assign" : sl.choice.name) : "";
                if (md === "set") return "Set assigned to " + a;
                if (!sl.choice) return "Choose where";
                if (md === "cover") return "Cover " + a + " from " + cn;
                if (md === "fund") return "Fund " + a + " from " + cn;
                if (md === "moveout") return "Move " + a + " to " + cn;
                if (md === "takeback") return "Take " + a + " from " + cn;
                return "Assign " + a + " to " + cn;
            }
            function confirm() {
                var md = sl.st.mode, cents = sl.st.cents || 0;
                if (!sl.ready) return;
                if (md === "set") app.setAssigned(sl.target, cents);
                else if (!sl.choice || !cents) return;
                else if (md === "cover" || md === "fund") app.move(sl.choice.id, sl.target.id, cents);
                else if (md === "moveout") app.move(sl.target.id, sl.choice.id, cents);
                else if (md === "takeback") app.move(sl.choice.id, "rta", cents);
                else app.move("rta", sl.choice.id, cents);
                app.closeSheet();
            }
            // Ready only when it would change something: a key pressed for "set" (so a prefilled
            // 0.00 for a negative amount is never written), and never a category into itself.
            readonly property bool ready: sl.st.mode === "set" ? !!sl.target && !sl.st.fresh && sl.milli !== sl.target.budgeted
                                        : !!sl.choice && sl.milli > 0 && !(sl.target && sl.choice.id === sl.target.id)
            function after(c) {
                var sign = sl.into ? 1 : -1;
                return c.left + sign * sl.milli;
            }

            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            K {
                x: app.mx * app.u; y: 178 * app.u
                color: app.red
                text: {
                    var md = sl.st.mode, g = sl.target ? (sl.target.category_group_name || "") : "";
                    if (md === "cover") return "Overspent · " + g;
                    if (md === "fund") return "Target · " + g;
                    if (md === "set") return "Assigned · " + L.monthLabel(app.month, app.today);
                    if (md === "moveout") return "Move money · " + g;
                    return "Ready to assign · " + L.monthLabel(app.month, app.today);
                }
            }
            Mast {
                title: sl.what; titleSize: 150
                label: sl.st.mode === "cover" ? "Short by" : sl.st.mode === "fund" ? "Wants" : sl.st.mode === "set" ? "Assigned now" : sl.st.mode === "moveout" ? "Left now" : "Ready to assign"
                figure: {
                    var md = sl.st.mode, t = sl.target, m = sl.m;
                    if (md === "cover" && t) return app.money(-t.balance);
                    if (md === "fund" && t) return app.money(t.goal_under_funded || 0);
                    if (md === "set" && t) return app.money(t.budgeted);
                    if (md === "moveout" && t) return app.money(t.balance);
                    return m ? app.money(m.to_be_budgeted) : "";
                }
                figureColor: sl.st.mode === "cover" || sl.st.mode === "takeback" ? app.red : app.ink
            }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                spacing: 0
                Body {
                    width: parent.width; wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 44 * app.u; bottomPadding: 20 * app.u
                    text: {
                        var md = sl.st.mode;
                        if (md === "set") return "Type the new amount for this month. The difference comes from, or goes back to, Ready to Assign.";
                        var a = app.money(sl.milli);
                        if (sl.into) return "Choose where the " + a + " goes. Nothing changes in YNAB until you confirm.";
                        return "Choose where the " + a + " comes from. Nothing changes in YNAB until you confirm.";
                    }
                }
                Item {
                    visible: sl.st.mode !== "set"
                    width: parent.width; height: app.headH * app.u
                    K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: sl.into ? "To" : "From" }
                    HeadCell { x: parent.width - 520 * app.u; width: 260 * app.u; text: "Left now" }
                    HeadCell { x: parent.width - 260 * app.u; width: 260 * app.u; text: "After" }
                    Rule { anchors.bottom: parent.bottom }
                }
                Repeater {
                    model: sl.st.mode === "set" ? [] : sl.choices.concat([{ id: "_other", name: "Another category…" }])
                    delegate: Item {
                        required property var modelData
                        readonly property bool on: modelData.id === sl.st.choice
                        width: app.cw * app.u; height: app.rowH * app.u
                        Tap {
                            anchors.fill: parent; anchors.margins: 0
                            onClicked: {
                                if (modelData.id === "_other") { app.openSheet({ kind: "pick", purpose: "slip", exclude: sl.st.cat || "", title: sl.into ? "Move it to" : "Take it from" }); return; }
                                var f = { choice: modelData.id };
                                if (sl.st.mode === "assign" && sl.st.fresh && modelData.want) f.cents = L.toMinor(Math.min(sl.m.to_be_budgeted, modelData.want), app.cf);
                                app.slipSet(f);
                            }
                        }
                        Rectangle {
                            visible: modelData.id !== "_other"
                            anchors.verticalCenter: parent.verticalCenter
                            width: 34 * app.u; height: width; radius: width / 2
                            border.width: app.thin * app.u; border.color: app.ink
                            color: "white"
                            Rectangle { anchors.centerIn: parent; visible: parent.parent.on; width: 18 * app.u; height: width; radius: width / 2; color: app.ink }
                        }
                        Body { x: 60 * app.u; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.italic: modelData.id === "_other"; color: modelData.id === "_other" ? app.g5 : app.ink; width: parent.width - 600 * app.u; elide: Text.ElideRight }
                        Cell { visible: modelData.id !== "_other"; x: parent.width - 520 * app.u; width: 260 * app.u; quiet: true; text: modelData.left !== undefined ? (modelData.left < 0 ? "−" : "") + app.num(modelData.left) : "" }
                        Cell {
                            visible: modelData.id !== "_other"; x: parent.width - 260 * app.u; width: 260 * app.u
                            readonly property real v: modelData.left !== undefined ? sl.after(modelData) : 0
                            text: (v < 0 ? "−" : "") + app.num(v); bold: parent.on; color: v < 0 ? app.red : app.ink
                        }
                    }
                }
                Item { width: 1; height: 26 * app.u }
                K { quiet: true; text: sl.st.mode === "set" ? "Assigned for " + L.monthName(app.month) : "Amount" }
                Head {
                    width: parent.width; horizontalAlignment: Text.AlignRight
                    text: L.tillText(sl.st.cents || 0, app.cf)
                    font.pixelSize: 124 * app.u
                }
                Rectangle { width: parent.width; height: 8 * app.u; color: app.ink }
                TillPad {
                    width: parent.width
                    topPadding: 24 * app.u
                    onKey: (k) => app.slipSet({ cents: L.till(sl.st.cents || 0, k, sl.st.fresh), fresh: false })
                }
                Item { width: 1; height: 36 * app.u }
                Item {
                    width: parent.width; height: 100 * app.u
                    Btn { text: "Cancel"; onTapped: app.closeSheet() }
                    Btn {
                        anchors.right: parent.right
                        solid: true
                        active: sl.ready
                        text: sl.confirmText
                        onTapped: sl.confirm()
                    }
                }
                Body {
                    topPadding: 18 * app.u
                    visible: sl.st.mode === "set" && !!sl.target && !!sl.m
                    font.italic: true; font.pixelSize: 36 * app.u; color: app.g5
                    text: sl.target && sl.m ? "Ready to Assign after: " + app.money(sl.m.to_be_budgeted - (sl.milli - sl.target.budgeted)) : ""
                }
            }
        }
    }

    // ---- pick a category (two columns, paged)
    Component {
        id: pickSheet
        Item {
            id: pk
            readonly property var st: app.sheetTop || ({})
            readonly property var rows: {
                var r = [];
                app.planGroups.forEach(function (g) {
                    if (g.name === "Credit Card Payments" && pk.st.purpose !== "slip") return;
                    var cs = g.cats.filter(function (c) { return c.id !== pk.st.exclude; });   // never a category into itself
                    if (!cs.length) return;
                    r.push({ head: g.name });
                    for (var i = 0; i < cs.length; i += 2) r.push({ pair: [cs[i], cs[i + 1] || null] });
                });
                if (pk.st.purpose === "approve" || pk.st.purpose === "txncat" || pk.st.purpose === "entry" || pk.st.purpose === "sched") { r.unshift({ pair: [{ id: "_rta", name: "Ready to Assign", balance: app.monthData ? app.monthData.to_be_budgeted : 0, inflow: true }, null] }); r.unshift({ head: "Income" }); }
                return r;
            }
            readonly property var pages: L.paginate(pk.rows, app.navTop - 60 - 430, app.headH, app.rowH)
            readonly property int pg: Math.min(pk.st.page || 0, Math.max(0, pk.pages.length - 1))
            function pick(c) {
                var p = pk.st.purpose;
                var internalRta = c.id === "_rta";
                var rtaId = "";
                if (internalRta && app.monthData) app.monthData.categories.forEach(function (x) { if (x.name === "Inflow: Ready to Assign") rtaId = x.id; });
                app.closeSheet();
                if (p === "approve") app.approve(pk.st.t, internalRta ? rtaId : c.id, internalRta ? "Inflow: Ready to Assign" : c.name);
                else if (p === "txncat") app.setCategory(pk.st.t, internalRta ? rtaId : c.id, internalRta ? "Inflow: Ready to Assign" : c.name);
                else if (p === "slip") app.slipSet({ extra: { id: c.id, name: c.name, left: c.balance }, choice: c.id });
                else if (p === "split") app.slipSet({ cat: c.id, catName: c.name });
                else if (p === "entry") app.slipSet({ cat: internalRta ? rtaId : c.id, catName: internalRta ? "Ready to Assign" : c.name, inflow: internalRta ? true : app.sheetTop.inflow });
                else if (p === "sched") { var x = app.findSched(pk.st.id); if (x) app.schedSet(x, { category_id: internalRta ? rtaId : c.id }, "filing " + (x.payee_name || "a schedule") + " under " + c.name, internalRta ? "Inflow: Ready to Assign" : c.name); }
            }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: pk.st.title || "Choose a category"; titleSize: 140; label: "Choose"; figure: "" }
            Column {
                id: pc
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Repeater {
                    model: pk.pages[pk.pg] || []
                    delegate: Item {
                        required property var modelData
                        width: pc.width; height: (modelData.head !== undefined ? app.headH : app.rowH) * app.u
                        K { visible: modelData.head !== undefined; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: modelData.head || "" }
                        Rule { visible: modelData.head !== undefined; anchors.bottom: parent.bottom }
                        Row {
                            visible: !!modelData.pair
                            anchors.fill: parent
                            Repeater {
                                model: modelData.pair || []
                                delegate: Item {
                                    required property var modelData
                                    width: pc.width / 2; height: app.rowH * app.u
                                    visible: !!modelData
                                    Body { anchors.verticalCenter: parent.verticalCenter; width: parent.width - 220 * app.u; elide: Text.ElideRight; text: modelData ? modelData.name : "" }
                                    Body { anchors.right: parent.right; anchors.rightMargin: 40 * app.u; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 34 * app.u
                                        color: modelData && modelData.balance < 0 ? app.red : app.g5; text: modelData ? (modelData.balance < 0 ? "−" : "") + app.num(modelData.balance) : "" }
                                    Rectangle { anchors.bottom: parent.bottom; width: parent.width - 30 * app.u; height: 1 * app.u; color: app.g5 }
                                    Tap { anchors.fill: parent; anchors.margins: 0; enabled: !!modelData; onClicked: pk.pick(modelData) }
                                }
                            }
                        }
                    }
                }
            }
            Nav { page: pk.pg; count: pk.pages.length; onGo: (p) => app.setSheetPage(p) }
        }
    }

    // ---- reconcile an account: the bank's cleared balance on the keypad
    Component {
        id: reconcileSheet
        Item {
            id: rc
            readonly property var st: app.sheetTop || ({})
            readonly property var a: { app.tick; return app.findAccount(rc.st.id || ""); }
            readonly property bool owe: L.owed(rc.a)
            readonly property real typed: (rc.st.neg ? -1 : 1) * L.toMilli(rc.st.cents || 0, app.cf)
            readonly property real bank: rc.a ? L.bankBalance(rc.a, rc.typed) : 0
            readonly property real diff: rc.a ? L.reconcileDiff(rc.a, rc.bank) : 0
            readonly property var lines: { app.tick; return rc.a ? app.accountTxns(rc.a.id) : []; }
            readonly property var waiting: rc.lines.filter(function (t) { return t.cleared === "uncleared" && !t._local; }).sort(L.newestFirst)
            readonly property int nClear: { var n = 0; rc.lines.forEach(function (t) { if (t.cleared === "cleared") n++; }); return n; }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast {
                title: "Reconcile"
                label: rc.owe ? "Cleared, owed" : "Cleared in YNAB"
                figure: rc.a ? app.money(rc.owe ? -rc.a.cleared_balance : rc.a.cleared_balance) : ""
            }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 10 * app.u
                    font.italic: true; font.pixelSize: 44 * app.u
                    text: (rc.owe ? "Type what the bank says you owe" : "Type the balance the bank shows") + ", counting only what has cleared there."
                          + (rc.waiting.length ? " Tap ○ on anything below that the bank already shows." : "")
                }
                Item {
                    visible: rc.waiting.length > 0
                    width: parent.width; height: app.headH * app.u
                    K { anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: "Not cleared yet" }
                    HeadCell { x: parent.width - 230 * app.u; width: 230 * app.u; text: "Amount" }
                    Rule { anchors.bottom: parent.bottom }
                }
                Repeater {
                    model: rc.waiting.slice(0, 4)
                    delegate: TxnLine {
                        required property var modelData
                        width: app.cw * app.u
                        t: modelData; day: L.dayOf(modelData.date)
                        detail: L.categoryOf(modelData) || ""
                    }
                }
                Body {
                    visible: rc.waiting.length > 4
                    topPadding: 8 * app.u; font.italic: true; font.pixelSize: 34 * app.u; color: app.g5
                    text: "and " + (rc.waiting.length - 4) + " more in the register"
                }
                Item {
                    width: parent.width; height: 90 * app.u
                    K { anchors.bottom: parent.bottom; quiet: true; text: rc.owe ? "The bank says you owe" : "The bank’s balance" }
                    K {
                        anchors.right: parent.right; anchors.bottom: parent.bottom
                        text: rc.st.neg ? "Minus  ✓" : "Minus"; quiet: !rc.st.neg; color: rc.st.neg ? app.red : app.g5; size: 27
                        Tap { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: app.slipSet({ neg: !rc.st.neg }) }
                    }
                }
                Head {
                    width: parent.width; horizontalAlignment: Text.AlignRight
                    text: (rc.st.neg ? "−" : "") + L.tillText(rc.st.cents || 0, app.cf)
                    font.pixelSize: 124 * app.u
                }
                Rectangle { width: parent.width; height: 8 * app.u; color: app.ink }
                TillPad {
                    width: parent.width; topPadding: 24 * app.u; keyH: 104
                    onKey: (k) => app.slipSet({ cents: L.till(rc.st.cents || 0, k, rc.st.fresh), fresh: false })
                }
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; topPadding: 22 * app.u; bottomPadding: 22 * app.u
                    font.italic: true; font.pixelSize: 40 * app.u
                    color: rc.diff ? app.red : app.ink
                    text: {
                        if (!rc.a) return "";
                        if (!rc.diff) return "It matches. " + (rc.nClear ? L.words(rc.nClear) + (rc.nClear === 1 ? " cleared transaction" : " cleared transactions") + " will be marked reconciled." : "Nothing new to mark, but the balance is confirmed.");
                        var d = Math.abs(rc.diff);
                        return (rc.owe ? "YNAB shows " + app.money(d) + (rc.diff < 0 ? " less" : " more") + " owed than the bank does."
                                       : "YNAB’s cleared balance is " + app.money(d) + (rc.diff > 0 ? " below" : " above") + " the bank’s.")
                             + " Reconciling adds an adjustment of " + (rc.diff > 0 ? "+" : "−") + app.money(d) + ", as YNAB does.";
                    }
                }
                Item {
                    width: parent.width; height: 100 * app.u
                    Btn { text: "Cancel"; onTapped: app.closeSheet() }
                    Btn {
                        anchors.right: parent.right; solid: true; active: !!rc.a
                        text: rc.diff ? "Reconcile and adjust" : "Reconcile"
                        onTapped: { app.reconcile(rc.a, rc.bank); app.closeSheet(); }
                    }
                }
            }
        }
    }

    function dateText(d) {
        if (!d) return "";
        var t = app.isoToday();
        if (d === t) return "Today";
        if (d === L.addDays(t, -1)) return "Yesterday";
        if (d === L.addDays(t, 1)) return "Tomorrow";
        var x = L.parseIso(d);
        return L.DAYS[x.getDay()] + ", " + L.MONTHS[x.getMonth()] + " " + x.getDate() + (x.getFullYear() !== app.today.getFullYear() ? ", " + x.getFullYear() : "");
    }

    // ---- a new transaction
    Component {
        id: entrySheet
        Item {
            id: en
            readonly property var st: app.sheetTop || ({})
            readonly property real milli: (en.st.inflow ? 1 : -1) * L.toMilli(en.st.cents || 0, app.cf)
            readonly property var from: { app.tick; return app.findAccount(en.st.acct || ""); }
            readonly property var to: { app.tick; return en.st.transfer ? app.findAccount(en.st.transfer) : null; }
            // a transfer between two on-budget accounts has no category
            readonly property bool needsCat: !en.st.transfer || (!!en.to && !!en.from && en.from.on_budget && !en.to.on_budget)
            readonly property bool later: (en.st.date || "") > app.isoToday()
            readonly property var hints: {
                app.tick;
                if (!app.cur) return [];
                var l = L.payeeChoices(app.cur.txns, app.cur.accounts, en.st.payee, en.st.acct, 4);
                return l.some(function (p) { return p.name === en.st.payee; }) ? [] : l;
            }
            // a split: only for a transaction entered now, with a category (not a transfer), once there's an amount
            readonly property bool canSplit: en.needsCat && !en.st.transfer && !en.later && (en.st.freq || "never") === "never" && (en.st.cents || 0) > 0
            readonly property bool hasSplit: en.canSplit && (en.st.splits || []).length >= 2
            readonly property bool splitBad: en.hasSplit && L.splitLeft(en.st.cents || 0, en.st.splits) !== 0
            readonly property bool ready: !!en.st.acct && en.milli !== 0 && !!(en.st.payee || en.st.payeeId) && !en.splitBad
            function openSplit() {
                var seed = en.st.cat && en.st.catName !== "Ready to Assign" && !(en.st.splits || []).length;
                app.openSheet({ kind: "split", total: en.st.cents || 0, inflow: !!en.st.inflow, lines: en.st.splits || [],
                                cat: seed ? en.st.cat : "", catName: seed ? en.st.catName : "", cents: 0, fresh: true });
            }
            function choose(p) {
                payeeField.setText(p.name);
                var f = { payee: p.name, payeeId: p.payee_id || "", transfer: p.transfer || "" };
                if (!p.transfer && !en.st.cat && p.category_id && p.category_name) { f.cat = p.category_id; f.catName = p.category_name; }
                if (p.transfer) { f.cat = ""; f.catName = ""; }
                if (en.st.fresh && p.amount) f.inflow = p.amount > 0;
                app.slipSet(f);
            }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast {
                title: en.st.payee || "New transaction"; titleSize: 140
                label: en.later ? "Scheduled" : en.st.inflow ? "Inflow" : "Outflow"
                figure: (en.st.inflow ? "+" : "") + app.money(Math.abs(en.milli))
                figureColor: en.st.inflow ? app.green : app.ink
            }
            Column {
                id: ec
                x: app.mx * app.u; y: 424 * app.u
                width: app.cw * app.u
                Item {
                    width: parent.width; height: 118 * app.u
                    K { y: 40 * app.u; quiet: true; size: 27; text: "Payee" }
                    Field {
                        id: payeeField
                        x: 330 * app.u; y: 9 * app.u; width: parent.width - x
                        sensitive: false; initial: en.st.payee || ""; placeholder: "Who was it?"
                        onEdited: (t) => { if (t !== en.st.payee) app.slipSet({ payee: t, payeeId: "", transfer: "" }); }
                    }
                }
                Flow {
                    x: 330 * app.u; width: parent.width - x
                    spacing: 18 * app.u; bottomPadding: en.hints.length ? 14 * app.u : 0
                    Repeater {
                        model: en.hints
                        delegate: Rectangle {
                            required property var modelData
                            width: hl.implicitWidth + 36 * app.u; height: 64 * app.u
                            border.width: 1 * app.u; border.color: app.g5; color: "white"
                            Body { id: hl; anchors.centerIn: parent; text: modelData.name; font.pixelSize: 34 * app.u; font.italic: !!modelData.transfer }
                            Tap { anchors.fill: parent; anchors.margins: -6 * app.u; onClicked: en.choose(modelData) }
                        }
                    }
                }
                Rectangle { width: parent.width; height: 1 * app.u; color: app.g5 }
                KV {
                    k: "Category"; quietValue: !en.st.catName && !en.hasSplit
                    v: en.hasSplit ? "Split: " + en.st.splits.map(function (l) { return l.catName; }).join(", ")
                       : en.needsCat ? (en.st.catName || "None yet") : "Transfer, no category"
                    act: en.hasSplit ? "Change" : en.needsCat ? (en.st.catName ? "Change" : "Choose") : ""
                    onActed: { if (en.hasSplit) en.openSplit(); else app.openSheet({ kind: "pick", purpose: "entry", title: "File " + (en.st.payee || "it") }); }
                    K {
                        anchors.right: parent.right; anchors.rightMargin: 230 * app.u; y: 26 * app.u; size: 27; quiet: true
                        visible: en.canSplit && !en.hasSplit; text: "Split"
                        Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: en.openSplit() }
                    }
                }
                KV { k: "Account"; v: en.st.acctName || "Choose one"; act: "Change"; onActed: app.openSheet({ kind: "pickacct" }) }
                KV {
                    k: "Date"; v: app.dateText(en.st.date) + (en.later ? " · scheduled" : "")
                    act: "Change"
                    onActed: app.openSheet({ kind: "date", purpose: "entry", value: en.st.date, min: "", max: L.addDays(app.isoToday(), 5 * 365) })
                }
                KV {
                    k: "Repeats"
                    v: L.freqName(en.st.freq) + (en.st.freq !== "never" && !en.later ? ", next " + app.dateText(L.nextFuture({ date_first: en.st.date, date_next: en.st.date, frequency: en.st.freq }, app.isoToday())) : "")
                    act: "Change"
                    onActed: app.openSheet({ kind: "freq", purpose: "entry", value: en.st.freq })
                }
                Item {
                    width: parent.width; height: 118 * app.u
                    K { y: 40 * app.u; quiet: true; size: 27; text: "Memo" }
                    Field {
                        x: 330 * app.u; y: 9 * app.u; width: parent.width - x
                        sensitive: false; initial: en.st.memo || ""; placeholder: "Optional"
                        onEdited: (t) => { if (t !== en.st.memo) app.slipSet({ memo: t }); }
                    }
                }
                Item {
                    width: parent.width; height: app.rowH * app.u
                    K { y: 26 * app.u; quiet: true; size: 27; text: "Cleared" }
                    K {
                        x: 330 * app.u; y: 22 * app.u; size: 30
                        visible: !en.later
                        text: en.st.cleared ? "✓  Cleared" : "○  Not yet"; quiet: !en.st.cleared
                        Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ cleared: !en.st.cleared }) }
                    }
                    FlagDots { anchors.right: parent.right; y: 14 * app.u; value: en.st.flag || ""; onPicked: (c) => app.slipSet({ flag: c }) }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                }
                Item {
                    width: parent.width; height: 150 * app.u
                    Row {
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 26 * app.u
                        spacing: 40 * app.u
                        K { text: "Outflow"; color: en.st.inflow ? app.g5 : app.red; quiet: !!en.st.inflow
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ inflow: false }) } }
                        K { text: "Inflow"; color: en.st.inflow ? app.green : app.g5; quiet: !en.st.inflow
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ inflow: true }) } }
                    }
                    Head {
                        anchors.right: parent.right; anchors.bottom: parent.bottom
                        text: L.tillText(en.st.cents || 0, app.cf); font.pixelSize: 116 * app.u
                        color: en.st.inflow ? app.green : app.ink
                    }
                }
                Rectangle { width: parent.width; height: 8 * app.u; color: app.ink }
                TillPad {
                    width: parent.width; topPadding: 20 * app.u; keyH: 96
                    onKey: (k) => app.slipSet({ cents: L.till(en.st.cents || 0, k, en.st.fresh), fresh: false })
                }
                Item { width: 1; height: 28 * app.u }
                Item {
                    width: parent.width; height: 100 * app.u
                    Btn { text: "Cancel"; onTapped: app.closeSheet() }
                    Btn {
                        anchors.right: parent.right; solid: true; active: en.ready
                        text: !en.st.acct ? "Choose an account" : !(en.st.payee || en.st.payeeId) ? "Who was it?" : !en.milli ? "Type the amount"
                            : en.splitBad ? "The split doesn’t add up"
                            : (en.later ? "Schedule " : "Add ") + app.money(Math.abs(en.milli))
                              + (en.hasSplit ? " · split " + en.st.splits.length + " ways" : en.st.catName && en.needsCat ? " · " + en.st.catName : "")
                        onTapped: { if (!en.ready) return; app.addEntry(en.st); app.closeSheet(); }
                    }
                }
            }
        }
    }

    // ---- split a new transaction across categories: one line at a time on the till keypad
    Component {
        id: splitSheet
        Item {
            id: sp
            readonly property var st: app.sheetTop || ({})
            readonly property var lines: sp.st.lines || []
            readonly property int rest: L.splitLeft(sp.st.total || 0, sp.lines)
            readonly property bool lineOk: !!sp.st.cat && (sp.st.cents || 0) > 0 && (sp.st.cents || 0) <= sp.rest
            // Done takes the line being typed too, when it finishes the split
            readonly property var finished: sp.lineOk && sp.st.cents === sp.rest ? sp.lines.concat([sp.line()]) : sp.lines
            readonly property bool doneOk: sp.finished.length >= 2 && L.splitLeft(sp.st.total || 0, sp.finished) === 0
            function line() { return { cat: sp.st.cat, catName: sp.st.catName, cents: sp.st.cents }; }
            function fig(c) { return (sp.st.inflow ? "+" : "") + app.money(Math.abs(L.toMilli(c, app.cf))); }
            function add() {
                if (!sp.lineOk) return;
                app.slipSet({ lines: sp.lines.concat([sp.line()]), cat: "", catName: "", cents: 0, fresh: true });
            }
            function done(l) { app.closeSheet(); app.slipSet({ splits: l }); }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast {
                title: "Split"; titleSize: 140
                // what's left once the line being typed is counted
                readonly property int after: sp.rest - (sp.lineOk ? sp.st.cents : 0)
                label: after === 0 ? "All split" : "Still to split"
                figure: sp.fig(Math.max(0, after))
                figureColor: after === 0 ? app.ink : app.red
            }
            Column {
                x: app.mx * app.u; y: 424 * app.u
                width: app.cw * app.u
                Repeater {
                    model: sp.lines
                    delegate: Item {
                        required property var modelData
                        required property int index
                        width: parent.width; height: app.rowH * app.u
                        Body { anchors.verticalCenter: parent.verticalCenter; width: parent.width - 520 * app.u; elide: Text.ElideRight; text: modelData.catName }
                        Body { anchors.right: parent.right; anchors.rightMargin: 200 * app.u; anchors.verticalCenter: parent.verticalCenter
                               text: sp.fig(modelData.cents); color: sp.st.inflow ? app.green : app.ink }
                        K {
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: "Remove"; size: 24
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u
                                  onClicked: { var l = sp.lines.slice(); l.splice(index, 1); app.slipSet({ lines: l }); } }
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                    }
                }
                Rule { visible: sp.lines.length > 0 }
                KV {
                    k: sp.lines.length ? "Next line" : "First line"; quietValue: !sp.st.catName
                    v: sp.st.catName || "Choose a category"
                    act: sp.st.catName ? "Change" : "Choose"
                    onActed: app.openSheet({ kind: "pick", purpose: "split", title: "File this line" })
                }
                Item {
                    width: parent.width; height: 150 * app.u
                    K {
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 26 * app.u
                        visible: sp.rest > 0 && sp.st.cents !== sp.rest; quiet: true
                        text: "The rest, " + sp.fig(sp.rest)
                        Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ cents: sp.rest, fresh: false }) }
                    }
                    Head {
                        anchors.right: parent.right; anchors.bottom: parent.bottom
                        text: L.tillText(sp.st.cents || 0, app.cf); font.pixelSize: 116 * app.u
                        color: (sp.st.cents || 0) > sp.rest ? app.red : sp.st.inflow ? app.green : app.ink
                    }
                }
                Rectangle { width: parent.width; height: 8 * app.u; color: app.ink }
                TillPad {
                    width: parent.width; topPadding: 20 * app.u; keyH: 96
                    onKey: (k) => app.slipSet({ cents: L.till(sp.st.cents || 0, k, sp.st.fresh), fresh: false })
                }
                Item { width: 1; height: 28 * app.u }
                Item {
                    width: parent.width; height: 100 * app.u
                    Btn {
                        text: sp.lines.length ? "Don’t split" : "Cancel"
                        onTapped: { if (sp.lines.length) sp.done([]); else app.closeSheet(); }
                    }
                    Btn {
                        anchors.right: parent.right; solid: true; active: sp.doneOk || sp.lineOk
                        text: sp.doneOk ? "Done, " + sp.finished.length + " lines"
                            : sp.lineOk ? "Add this line"
                            : (sp.st.cents || 0) > sp.rest ? "More than is left"
                            : sp.rest === 0 ? "A split needs two lines"
                            : !sp.st.cat ? "Choose a category" : "Type this line’s amount"
                        onTapped: { if (sp.doneOk) sp.done(sp.finished); else sp.add(); }
                    }
                }
            }
        }
    }

    // ---- choose an account (for a new transaction)
    Component {
        id: pickAcctSheet
        Item {
            id: pa
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: "Which account"; titleSize: 140 }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Repeater {
                    model: app.accountRows
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: (modelData.head !== undefined ? app.headH : app.rowH) * app.u
                        K { visible: modelData.head !== undefined; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: modelData.head || "" }
                        Rule { visible: modelData.head !== undefined; anchors.bottom: parent.bottom }
                        Body { visible: !!modelData.account; anchors.verticalCenter: parent.verticalCenter; text: modelData.account ? modelData.account.name : "" }
                        Cell { visible: !!modelData.account; x: parent.width - 300 * app.u; width: 300 * app.u; quiet: true
                               text: modelData.account ? (modelData.account.balance < 0 ? "−" : "") + app.num(modelData.account.balance) : "" }
                        Rectangle { visible: !!modelData.account; anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                        Tap {
                            anchors.fill: parent; anchors.margins: 0; enabled: !!modelData.account
                            onClicked: {
                                var a = modelData.account;
                                app.closeSheet();
                                var top = app.sheetTop, f = { acct: a.id, acctName: a.name };
                                if (top && top.transfer === a.id) { f.transfer = ""; f.payee = ""; f.payeeId = ""; }
                                app.slipSet(f);
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- a date, from a month of days
    Component {
        id: dateSheet
        Item {
            id: ds
            readonly property var st: app.sheetTop || ({})
            readonly property string shown: ds.st.shown || (ds.st.value || app.isoToday()).slice(0, 8) + "01"
            readonly property int lead: L.parseIso(ds.shown).getDay()
            readonly property int n: L.daysInMonth(ds.shown)
            function ok(d) { return (!ds.st.min || d >= ds.st.min) && (!ds.st.max || d <= ds.st.max); }
            function pick(d) {
                if (!ds.ok(d)) return;
                var p = ds.st.purpose, id = ds.st.id;
                app.closeSheet();
                if (p === "entry") app.slipSet({ date: d, cleared: d > app.isoToday() ? false : app.sheetTop.cleared });
                else if (p === "txn") { var t = app.findTxn(id); if (t && t.date !== d) app.editTxn(t, { date: d }, "moving " + L.payeeOf(t) + " to " + app.dateText(d)); }
                else if (p === "sched") { var x = app.findSched(id); if (x && x.date_next !== d) app.schedSet(x, { date: d }, "moving " + (x.payee_name || "a scheduled transaction") + " to " + app.dateText(d)); }
            }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: L.monthName(ds.shown) + " " + ds.shown.slice(0, 4); titleSize: 140; label: "Chosen"; figure: ds.st.value ? app.dateText(ds.st.value) : "" }
            Item {
                x: app.mx * app.u; y: 440 * app.u
                width: app.cw * app.u; height: 80 * app.u
                K { quiet: true; text: "← " + L.monthName(L.addMonths(ds.shown, -1)); anchors.verticalCenter: parent.verticalCenter
                    Tap { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: app.slipSet({ shown: L.addMonths(ds.shown, -1) }) } }
                K { quiet: true; text: L.monthName(L.addMonths(ds.shown, 1)) + " →"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    Tap { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: app.slipSet({ shown: L.addMonths(ds.shown, 1) }) } }
            }
            Grid {
                id: cal
                x: app.mx * app.u; y: 560 * app.u
                width: app.cw * app.u
                columns: 7
                Repeater {
                    model: ["S", "M", "T", "W", "T", "F", "S"]
                    delegate: Item { required property var modelData; width: cal.width / 7; height: 70 * app.u
                        K { anchors.centerIn: parent; quiet: true; size: 27; text: modelData } }
                }
                Repeater {
                    model: 42
                    delegate: Item {
                        required property int index
                        readonly property int dn: index - ds.lead + 1
                        readonly property string d: dn >= 1 && dn <= ds.n ? ds.shown.slice(0, 8) + (dn < 10 ? "0" : "") + dn : ""
                        width: cal.width / 7; height: 150 * app.u
                        Rectangle {
                            visible: parent.d !== ""
                            anchors.centerIn: parent; width: 112 * app.u; height: width; radius: width / 2
                            color: parent.d === ds.st.value ? app.ink : "white"
                            border.width: parent.d === app.isoToday() ? 3 * app.u : 0; border.color: app.ink
                        }
                        Body {
                            anchors.centerIn: parent; text: parent.d ? "" + parent.dn : ""
                            font.pixelSize: 46 * app.u
                            color: parent.d === ds.st.value ? "white" : ds.ok(parent.d) ? app.ink : app.g8
                        }
                        Tap { anchors.fill: parent; anchors.margins: 0; enabled: parent.d !== "" && ds.ok(parent.d); onClicked: ds.pick(parent.d) }
                    }
                }
            }
            Body {
                x: app.mx * app.u; y: (560 + 70 + 6 * 150 + 30) * app.u; width: app.cw * app.u; wrapMode: Text.WordWrap
                font.italic: true; font.pixelSize: 38 * app.u; color: app.g5
                text: ds.st.purpose === "entry" ? "A date after today makes it a scheduled transaction." : ds.st.purpose === "txn" ? "A transaction can’t be dated after today." : "A schedule’s next date is after today."
            }
        }
    }

    // ---- how often it repeats
    Component {
        id: freqSheet
        Item {
            id: fq
            readonly property var st: app.sheetTop || ({})
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: "Repeats"; titleSize: 140 }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Repeater {
                    model: L.FREQS
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: app.rowH * app.u
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 34 * app.u; height: width; radius: width / 2
                            border.width: app.thin * app.u; border.color: app.ink; color: "white"
                            Rectangle { anchors.centerIn: parent; visible: modelData[0] === fq.st.value; width: 18 * app.u; height: width; radius: width / 2; color: app.ink }
                        }
                        Body { x: 60 * app.u; anchors.verticalCenter: parent.verticalCenter; text: modelData[1] }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                        Tap {
                            anchors.fill: parent; anchors.margins: 0
                            onClicked: {
                                var f = modelData[0], p = fq.st.purpose, id = fq.st.id;
                                app.closeSheet();
                                if (p === "entry") app.slipSet({ freq: f });
                                else if (p === "sched") { var x = app.findSched(id); if (x && x.frequency !== f) app.schedSet(x, { frequency: f }, (x.payee_name || "a schedule") + ": " + modelData[1].toLowerCase()); }
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- one scheduled transaction
    Component {
        id: schedSheet
        Item {
            id: sc
            readonly property var sk: { app.tick; return app.findSched(app.sheetTop ? app.sheetTop.id : ""); }
            readonly property bool live: !!sc.sk && !sc.sk._local
            property bool sure: false
            RunLine { where: app.backLabel(); back: true; sub: sc.sk ? sc.sk.account_name : ""; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast {
                title: sc.sk ? (sc.sk.payee_name || "Scheduled") : "Gone from YNAB"; titleSize: 140
                label: sc.sk ? L.freqName(sc.sk.frequency) : ""
                figure: sc.sk ? (sc.sk.amount > 0 ? "+" : "") + app.money(Math.abs(sc.sk.amount)) : ""
                figureColor: sc.sk && sc.sk.amount > 0 ? app.green : app.ink
            }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 20 * app.u
                    font.italic: true; font.pixelSize: 46 * app.u
                    text: !sc.sk ? "" : sc.sk._local ? "Waiting to go to YNAB. It can be changed once it’s there." : "Next on " + app.dateText(sc.sk.date_next) + "."
                }
                KV { k: "Account"; v: sc.sk ? sc.sk.account_name || "" : "" }
                KV {
                    k: "Category"; v: !sc.sk ? "" : sc.sk.transfer_account_id ? "Transfer" : sc.sk.category_name || "None yet"
                    act: sc.live && !sc.sk.transfer_account_id ? "Change" : ""
                    onActed: app.openSheet({ kind: "pick", purpose: "sched", id: sc.sk.id, title: "File " + (sc.sk.payee_name || "it") })
                }
                KV {
                    k: "Next"; v: sc.sk ? app.dateText(sc.sk.date_next) : ""; act: sc.live ? "Change" : ""
                    onActed: app.openSheet({ kind: "date", purpose: "sched", id: sc.sk.id, value: sc.sk.date_next, min: L.addDays(app.isoToday(), 1), max: L.addDays(app.isoToday(), 5 * 365) })
                }
                KV { k: "Repeats"; v: sc.sk ? L.freqName(sc.sk.frequency) : ""; act: sc.live ? "Change" : ""; onActed: app.openSheet({ kind: "freq", purpose: "sched", id: sc.sk.id, value: sc.sk.frequency }) }
                KV {
                    k: "Amount"; v: sc.sk ? (sc.sk.amount > 0 ? "+" : "−") + app.money(Math.abs(sc.sk.amount)) : ""; act: sc.live ? "Change" : ""
                    onActed: app.openSheet({ kind: "amount", purpose: "sched", id: sc.sk.id, cents: L.toMinor(Math.abs(sc.sk.amount), app.cf), inflow: sc.sk.amount > 0, fresh: true })
                }
                KV {
                    k: "Memo"; v: sc.sk && sc.sk.memo ? sc.sk.memo : "None"; quietValue: !(sc.sk && sc.sk.memo); act: sc.live ? (sc.sk.memo ? "Change" : "Add") : ""
                    onActed: app.openSheet({ kind: "text", purpose: "schedmemo", id: sc.sk.id, value: sc.sk.memo || "", title: "Memo" })
                }
                Item {
                    width: parent.width; height: app.rowH * app.u
                    K { y: 26 * app.u; quiet: true; size: 27; text: "Flag" }
                    FlagDots { x: 330 * app.u; y: 14 * app.u; value: sc.sk && sc.sk.flag_color ? sc.sk.flag_color : ""; enabled: sc.live
                        onPicked: (c) => { if ((sc.sk.flag_color || "") !== c) app.schedSet(sc.sk, { flag_color: c || null }, "flagging " + (sc.sk.payee_name || "a schedule")); } }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                }
                Item { width: 1; height: 50 * app.u }
                Row {
                    visible: sc.live
                    spacing: 60 * app.u
                    K { text: "Enter it now →"; color: app.red; size: 29; Tap { anchors.fill: parent; onClicked: { app.schedEnter(sc.sk); app.closeSheet(); } } }
                    K { text: "Skip this one →"; color: app.red; size: 29; Tap { anchors.fill: parent; onClicked: app.schedSkip(sc.sk) } }
                    K { text: sc.sure ? "Tap again to delete" : "Delete →"; color: app.red; size: 29
                        Tap { anchors.fill: parent; onClicked: { if (!sc.sure) { sc.sure = true; return; } app.schedDelete(sc.sk); app.closeSheet(); } } }
                }
                Body {
                    visible: sc.live; topPadding: 20 * app.u; width: parent.width; wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 36 * app.u; color: app.g5
                    text: { if (!sc.sk) return ""; var nx = L.nextFuture(sc.sk, app.isoToday());
                            return "Enter it now adds it to " + (sc.sk.account_name || "the account") + " today" + (nx ? " and moves the schedule to " + app.dateText(nx) + "." : " and ends the schedule."); }
                }
            }
            Nav { }
        }
    }

    // ---- everything scheduled, by date
    Component {
        id: schedListSheet
        Item {
            id: sx
            readonly property var rows: {
                app.tick;
                var l = (app.cur ? app.cur.sched : []).filter(function (x) { return !x.deleted; }).slice();
                l.sort(function (a, b) { return a.date_next < b.date_next ? -1 : a.date_next > b.date_next ? 1 : 0; });
                var r = [], last = "";
                l.forEach(function (x) {
                    var m = x.date_next.slice(0, 7);
                    if (m !== last) { r.push({ head: L.monthName(m + "-01") + (m.slice(0, 4) !== String(app.today.getFullYear()) ? " " + m.slice(0, 4) : "") }); last = m; }
                    r.push({ s: x });
                });
                return r;
            }
            readonly property var pages: L.paginate(sx.rows, app.navTop - 60 - 520, app.headH, app.rowH)
            readonly property int pg: Math.min(app.sheetTop && app.sheetTop.page ? app.sheetTop.page : 0, Math.max(0, sx.pages.length - 1))
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast { title: "Coming up"; label: "Scheduled"; figure: "" + (app.cur ? app.cur.sched.length : 0) }
            K {
                x: app.mx * app.u; y: 440 * app.u; text: "Schedule one →"; color: app.red; size: 29
                Tap { anchors.fill: parent; onClicked: { app.openEntry(""); app.slipSet({ date: L.addDays(app.isoToday(), 1), freq: "monthly" }); } }
            }
            Column {
                id: sxc
                x: app.mx * app.u; y: 500 * app.u
                width: app.cw * app.u
                Repeater {
                    model: sx.pages[sx.pg] || []
                    delegate: Item {
                        required property var modelData
                        width: sxc.width; height: (modelData.head !== undefined ? app.headH : app.rowH) * app.u
                        K { visible: modelData.head !== undefined; anchors.bottom: parent.bottom; anchors.bottomMargin: 12 * app.u; size: 29; text: modelData.head || "" }
                        HeadCell { visible: modelData.head !== undefined; x: parent.width - 230 * app.u; width: 230 * app.u; text: "Amount" }
                        Rule { visible: modelData.head !== undefined; anchors.bottom: parent.bottom }
                        TxnLine {
                            visible: !!modelData.s
                            width: parent.width
                            coming: true
                            t: modelData.s ? { payee_name: modelData.s.payee_name, amount: modelData.s.amount, _s: modelData.s } : null
                            day: modelData.s ? L.dayOf(modelData.s.date_next) : 0
                            detail: modelData.s ? L.freqName(modelData.s.frequency).toLowerCase() + " · " + (modelData.s.account_name || "") : ""
                        }
                    }
                }
                Body {
                    visible: sx.rows.length === 0
                    topPadding: 30 * app.u; font.italic: true; color: app.g5
                    text: "Nothing scheduled."
                }
            }
            Nav { page: sx.pg; count: sx.pages.length; onGo: (p) => app.setSheetPage(p) }
        }
    }

    // ---- an amount on the keypad: a transaction's, a schedule's, or a category's target
    Component {
        id: amountSheet
        Item {
            id: am
            readonly property var st: app.sheetTop || ({})
            readonly property bool goal: am.st.purpose === "target"
            readonly property var t: { app.tick; return am.st.purpose === "txn" ? app.findTxn(am.st.id) : null; }
            readonly property var sk: { app.tick; return am.st.purpose === "sched" ? app.findSched(am.st.id) : null; }
            readonly property var c: { app.tick; return am.goal ? app.findCat(am.st.id) : null; }
            // dated or yearly targets keep their schedule: only the amount changes
            readonly property bool fixedCadence: !!am.c && !!am.c.goal_type && (!!am.c.goal_target_date || (am.c.goal_cadence !== 1 && am.c.goal_cadence !== 2))
            readonly property real milli: (am.goal || !am.st.inflow ? (am.goal ? 1 : -1) : 1) * L.toMilli(am.st.cents || 0, app.cf)
            readonly property real now: am.t ? am.t.amount : am.sk ? am.sk.amount : am.c && am.c.goal_type ? am.c.goal_target : 0
            readonly property bool ready: am.goal ? !!am.c && am.milli > 0 && (am.milli !== am.now || (!am.fixedCadence && am.st.freq !== am.cadence))
                                                  : am.milli !== 0 && am.milli !== am.now
            readonly property string cadence: !am.c || !am.c.goal_type ? "" : am.c.goal_cadence === 2 ? "weekly" : am.c.goal_cadence === 1 ? "monthly" : ""
            property bool sure: false
            function confirm() {
                if (!am.ready) return;
                if (am.goal) app.setGoal(am.c, am.st.cents, am.fixedCadence ? "" : am.st.freq || "monthly");
                else if (am.t) app.editTxn(am.t, { amount: am.milli }, "changing " + L.payeeOf(am.t) + " to " + app.money(Math.abs(am.milli)));
                else if (am.sk) app.schedSet(am.sk, { amount: am.milli }, "changing " + (am.sk.payee_name || "a schedule") + " to " + app.money(Math.abs(am.milli)));
                app.closeSheet();
            }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            K {
                x: app.mx * app.u; y: 178 * app.u; color: am.goal ? app.ochreInk : app.red
                text: am.goal ? "Target · " + (am.c ? am.c.category_group_name || "" : "") : am.sk ? "Scheduled · amount" : "Transaction · amount"
            }
            Mast {
                title: am.goal ? (am.c ? am.c.name : "") : am.t ? L.payeeOf(am.t) : am.sk ? am.sk.payee_name || "" : ""
                titleSize: 140
                label: am.goal ? (am.c && am.c.goal_type ? "Target now" : "No target yet") : "Now"
                figure: am.goal ? (am.c && am.c.goal_type ? app.money(am.c.goal_target) : "–") : (am.now > 0 ? "+" : "") + app.money(Math.abs(am.now))
                figureColor: !am.goal && am.now > 0 ? app.green : app.ink
            }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; bottomPadding: 20 * app.u
                    font.italic: true; font.pixelSize: 44 * app.u
                    text: am.goal ? (am.fixedCadence ? "This target keeps its date and schedule; only the amount changes." : "How much this category needs, and how often. YNAB counts it from this month.")
                        : am.sk ? "The new amount for every one still to come." : "The new amount. The account and the category follow it."
                }
                Repeater {
                    model: am.goal && !am.fixedCadence ? [["monthly", "Every month"], ["weekly", "Every week"]] : []
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: app.rowH * app.u
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 34 * app.u; height: width; radius: width / 2
                            border.width: app.thin * app.u; border.color: app.ink; color: "white"
                            Rectangle { anchors.centerIn: parent; visible: (am.st.freq || "monthly") === modelData[0]; width: 18 * app.u; height: width; radius: width / 2; color: app.ink }
                        }
                        Body { x: 60 * app.u; anchors.verticalCenter: parent.verticalCenter; text: modelData[1] }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                        Tap { anchors.fill: parent; anchors.margins: 0; onClicked: app.slipSet({ freq: modelData[0] }) }
                    }
                }
                Item {
                    width: parent.width; height: 120 * app.u
                    Row {
                        visible: !am.goal
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 10 * app.u
                        spacing: 40 * app.u
                        K { text: "Outflow"; color: am.st.inflow ? app.g5 : app.red; quiet: !!am.st.inflow
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ inflow: false }) } }
                        K { text: "Inflow"; color: am.st.inflow ? app.green : app.g5; quiet: !am.st.inflow
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.slipSet({ inflow: true }) } }
                    }
                    K { visible: am.goal; anchors.bottom: parent.bottom; anchors.bottomMargin: 10 * app.u; quiet: true
                        text: (am.st.freq || am.cadence || "monthly") === "weekly" && !am.fixedCadence ? "Needed each week" : "Needed" }
                }
                Head {
                    width: parent.width; horizontalAlignment: Text.AlignRight
                    text: L.tillText(am.st.cents || 0, app.cf); font.pixelSize: 124 * app.u
                    color: !am.goal && am.st.inflow ? app.green : app.ink
                }
                Rectangle { width: parent.width; height: 8 * app.u; color: app.ink }
                TillPad {
                    width: parent.width; topPadding: 24 * app.u
                    onKey: (k) => app.slipSet({ cents: L.till(am.st.cents || 0, k, am.st.fresh), fresh: false })
                }
                Item { width: 1; height: 36 * app.u }
                Item {
                    width: parent.width; height: 100 * app.u
                    Btn { text: "Cancel"; onTapped: app.closeSheet() }
                    Btn {
                        anchors.right: parent.right; solid: true; active: am.ready
                        text: am.goal ? "Set target to " + app.money(am.milli) : "Change to " + (am.milli > 0 ? "+" : "") + app.money(Math.abs(am.milli))
                        onTapped: am.confirm()
                    }
                }
                K {
                    topPadding: 40 * app.u
                    visible: am.goal && !!am.c && !!am.c.goal_type
                    text: am.sure ? "Tap again to remove the target" : "Remove the target →"; color: app.red; size: 29
                    Tap { anchors.fill: parent; onClicked: { if (!am.sure) { am.sure = true; return; } app.removeGoal(am.c); app.closeSheet(); } }
                }
            }
        }
    }

    // ---- a memo
    Component {
        id: textSheet
        Item {
            id: tx
            readonly property var st: app.sheetTop || ({})
            function save() {
                var v = memoField.text().trim().slice(0, 500), p = tx.st.purpose;
                app.closeSheet();
                if (p === "txnmemo") { var t = app.findTxn(tx.st.id); if (t && (t.memo || "") !== v) app.editTxn(t, { memo: v || null }, "a memo on " + L.payeeOf(t)); }
                else if (p === "schedmemo") { var x = app.findSched(tx.st.id); if (x && (x.memo || "") !== v) app.schedSet(x, { memo: v || null }, "a memo on " + (x.payee_name || "a schedule")); }
            }
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: tx.st.title || "Memo"; titleSize: 140 }
            Column {
                x: app.mx * app.u; y: 440 * app.u
                width: app.cw * app.u
                spacing: 30 * app.u
                Field { id: memoField; width: parent.width; sensitive: false; initial: tx.st.value || ""; placeholder: "A few words"; onAccepted: (t) => tx.save() }
                Row {
                    spacing: 30 * app.u
                    Btn { text: "Save"; solid: true; onTapped: tx.save() }
                    Btn { text: "Cancel"; onTapped: app.closeSheet() }
                }
            }
        }
    }


    // ---- reports: the index
    Component {
        id: reportsSheet
        Item {
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet()
                K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; quiet: true; text: L.longDate(app.today) } }
            Mast { title: "Reports" }
            Column {
                x: app.mx * app.u; y: 440 * app.u
                width: app.cw * app.u
                Repeater {
                    model: app.reportList
                    delegate: Item {
                        required property var modelData
                        required property int index
                        width: app.cw * app.u; height: 210 * app.u
                        Head { y: 24 * app.u; text: modelData[1]; font.pixelSize: 78 * app.u }
                        Body { y: 122 * app.u; width: parent.width - 120 * app.u; text: modelData[2]; font.italic: true; font.pixelSize: 38 * app.u; color: app.g5; elide: Text.ElideRight }
                        K { anchors.right: parent.right; y: 56 * app.u; text: "→"; color: app.red }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                        Tap { anchors.fill: parent; anchors.margins: 0; onClicked: app.openSheet({ kind: "report", which: modelData[0] }) }
                    }
                }
                Body {
                    topPadding: 40 * app.u; width: parent.width; wrapMode: Text.WordWrap
                    font.italic: true; font.pixelSize: 36 * app.u; color: app.g5
                    text: "Strata, Twelve petals and A year of days need the last twelve months, read from YNAB at most twice a day. Rain and river and the Canal map use what’s already on the tablet."
                }
                K {
                    topPadding: 24 * app.u; quiet: true; size: 27
                    visible: !!app.token
                    text: app.loadingReports ? "Reading…" : (app.haveYear ? "The year was read " + L.clock(app.cur.reports.at, Date.now()) + ".  " : "") + "Read it again →"
                    Tap { anchors.fill: parent; enabled: !app.loadingReports; onClicked: app.loadReports(true) }
                }
            }
            Nav { }
        }
    }

    // ---- one report: a sentence, a drawing, a key
    Component {
        id: reportSheet
        Item {
            id: rp
            readonly property string which: app.sheetTop ? app.sheetTop.which || "rain" : "rain"
            readonly property int idx: { for (var i = 0; i < app.reportList.length; i++) if (app.reportList[i][0] === rp.which) return i; return 0; }
            readonly property bool needsYear: rp.which === "strata" || rp.which === "days" || rp.which === "petals"
            readonly property bool ready: !rp.needsYear || (rp.which === "petals" ? !!(app.cur && app.cur.reports && app.cur.reports.months) : app.haveYear)
            readonly property var d: {
                app.tick;
                var c = app.cur;
                if (!c || !rp.ready) return null;
                if (rp.which === "rain") return L.rainRiver(app.reportTxns, c.accounts, app.today, 30, app.rtaId());
                if (rp.which === "strata") return L.strata(app.reportTxns, c.accounts, app.today);
                if (rp.which === "canal") return app.monthData ? L.canal(app.monthData) : null;
                if (rp.which === "petals") return L.petals(c.reports.months, app.today);
                return L.yearOfDays(app.reportTxns, c.accounts, app.today, app.rtaId());
            }
            readonly property var head: {
                var d = rp.d, f = function (m) { return app.money(m, { whole: true }); };
                if (!d) return { label: "", figure: "", say: app.loadingReports ? "Reading the last twelve months from YNAB…" : app.token ? "This one needs the last twelve months. Tap Reports, then Read the year again, when Wi‑Fi is on." : "" };
                if (rp.which === "rain") return { label: "Spent, 30 days", figure: f(d.total),
                    say: "Rain fell on " + (30 - d.dry) + " of the last 30 days" + (d.wettest ? "; the heaviest was " + app.dateText(d.wettest.date) + ", at " + f(d.wettest.spent) : "") + ". Checking and cash ran from " + f(d.days[0].balance) + " to " + f(d.now) + "." };
                if (rp.which === "strata") { var z = d.cols[d.cols.length - 1];
                    return { label: "Net worth", figure: (z.net < 0 ? "−" : "") + f(Math.abs(z.net)),
                    say: "You own " + f(z.own) + " and owe " + f(z.owe) + ". That’s " + (d.change >= 0 ? "up " : "down ") + f(Math.abs(d.change)) + " since the end of " + L.monthName(d.cols[0].date.slice(0, 8) + "01") + "." }; }
                if (rp.which === "canal") return { label: "Came in", figure: f(d.income),
                    say: f(d.income) + " came in during " + L.monthName(app.month) + " and " + f(d.spent) + " ran out to " + d.flows.length + (d.flows.length === 1 ? " group" : " groups") + (d.kept ? "; " + f(d.kept) + " stayed in the reservoir." : d.drawn ? "; " + f(d.drawn) + " more came from money that was already there." : ".") };
                if (rp.which === "petals") return { label: "An average month", figure: f(d.avg),
                    say: (d.top ? L.monthName(d.top.month) + " was the fullest at " + f(d.top.spent) : "Not enough months yet") + (d.calm ? "; " + L.monthName(d.calm.month) + " the calmest at " + f(d.calm.spent) : "") + ". Green outlines are what came in." };
                return { label: "Days with nothing spent", figure: "" + d.still,
                    say: d.still + " of the last " + d.days + " days had nothing spent. A dot grows with the day’s spending; days past " + f(d.cap) + " are ringed." };
            }
            readonly property string key: rp.which === "rain" ? "Rain: what was spent each day  ·  River: checking and cash at the day’s end  ·  Green dot: money in"
                : rp.which === "strata" ? "Above the ground: what you own  ·  Below: what you owe  ·  Red thread: net worth"
                : rp.which === "canal" ? "Spending by group, widest first, with its biggest categories  ·  Green: not spent"
                : rp.which === "petals" ? "Petal: spending  ·  Green outline: income  ·  Dashed: this month, still growing  ·  Black: the fullest month"
                : "Ring: nothing spent  ·  Dot: something spent  ·  Ringed dot: a big day"
            RunLine {
                where: app.backLabel(); back: true; sub: (rp.idx + 1) + " of 5"; onTapped: app.closeSheet()
                Row {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    spacing: 26 * app.u
                    K { quiet: true; visible: rp.which === "canal"; text: "← " + L.monthName(L.addMonths(app.month, -1)); Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.showMonth(L.addMonths(app.month, -1)) } }
                    K { quiet: true; visible: rp.which === "canal" && app.month < app.thisMonth; text: L.monthName(L.addMonths(app.month, 1)) + " →"; Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.showMonth(L.addMonths(app.month, 1)) } }
                    K { quiet: true; visible: rp.which === "canal"; text: "·" }
                    K { color: app.red; text: app.reportList[(rp.idx + 1) % 5][1] + " →"
                        Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: app.replaceSheet({ kind: "report", which: app.reportList[(rp.idx + 1) % 5][0] }) } }
                }
            }
            Mast { title: app.reportList[rp.idx][1] + (rp.which === "canal" ? ", " + L.monthName(app.month) : ""); titleSize: 150; label: rp.head.label; figure: rp.head.figure }
            Body {
                id: say
                x: app.mx * app.u; y: 430 * app.u; width: app.cw * app.u
                wrapMode: Text.WordWrap; font.italic: true; font.pixelSize: 44 * app.u
                text: rp.head.say
            }
            Canvas {
                id: cv
                x: app.mx * app.u; y: say.y + say.height + 50 * app.u
                width: app.cw * app.u; height: Math.max(1, (app.navTop - 150) * app.u - y)
                property var chart: rp.d
                onChartChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d");
                    ctx.reset();
                    if (!rp.d) return;
                    var f = rp.which === "rain" ? C.rainRiver : rp.which === "strata" ? C.strata : rp.which === "canal" ? C.canal : rp.which === "petals" ? C.petals : C.yearOfDays;
                    f(ctx, width, height, rp.d, app.chartStyle);
                }
            }
            Text {
                x: app.mx * app.u; y: (app.navTop - 110) * app.u; width: app.cw * app.u
                visible: !!rp.d
                wrapMode: Text.WordWrap; text: rp.key
                font.family: app.labelFace; font.weight: Font.Medium; font.pixelSize: 27 * app.u; color: app.g5
            }
            Nav { }
        }
    }


    // ---- the month's cover: a painting if there is one, the month's name, a few sentences
    function styled(parts) {
        var col = { red: app.red, green: app.green, ochre: app.ochreInk };
        return parts.map(function (p) {
            var t = typeof p === "string" ? p : p.t;
            t = String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
            return typeof p === "string" || !col[p.c] ? t : "<font color=\"" + col[p.c] + "\">" + t + "</font>";
        }).join("");
    }
    Component {
        id: coverSheet
        Item {
            id: cvr
            readonly property bool closed: app.month < app.thisMonth
            readonly property string mm: app.month.slice(5, 7)
            readonly property var lines: {
                app.tick;
                var m = app.monthData;
                if (!m) return [];
                var c = app.cur, since = app.haveYear ? c.reports.from : (c ? c.since : "");
                return L.coverLines(m, { cf: app.cf, approve: app.month === app.thisMonth ? app.toApprove.length : 0, daysLeft: app.daysRemaining, closed: cvr.closed,
                                         still: cvr.closed && c ? L.stillDays(app.reportTxns, c.accounts, app.month, app.today, app.rtaId(), since) : -1 });
            }
            // the plate: plates/MM.png in the tablet's data folder, looked for before it's loaded
            property string plateSrc: ""
            function findPlate() {
                var want = cvr.mm;
                cvr.plateSrc = "";
                app.readFile("plates/" + want + ".png", function (t) { if (t && t.length > 64 && want === cvr.mm) cvr.plateSrc = app.dir + "plates/" + want + ".png"; });
            }
            onMmChanged: findPlate()
            Component.onCompleted: { findPlate(); app.readCaptions(); }
            readonly property bool hasPlate: plate.status === Image.Ready
            readonly property real topY: cvr.hasPlate ? plate.height / app.u + 30 : 88
            Image {
                id: plate
                x: 0; y: 0; width: parent.width; height: width * 910 / 1620
                fillMode: Image.PreserveAspectFit; asynchronous: false; cache: false
                sourceSize.width: Math.max(1, Math.round(width))              // a large painting is decoded at screen size
                source: cvr.plateSrc
                visible: cvr.hasPlate
            }
            RunLine {
                y: cvr.topY * app.u
                where: app.planName || "YNAB"; sub: app.month.slice(0, 4) + (cvr.closed ? " · closed" : "")
                Row {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    spacing: 26 * app.u
                    K { quiet: true; text: "←"; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.showMonth(L.addMonths(app.month, -1)) } }
                    K { quiet: true; text: cvr.closed ? "Back to " + L.monthName(app.thisMonth) : L.longDate(app.today); color: cvr.closed ? app.red : app.g5
                        Tap { anchors.fill: parent; enabled: cvr.closed; onClicked: app.showMonth(app.thisMonth) } }
                    K { quiet: true; text: "→"; visible: cvr.closed; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: app.showMonth(L.addMonths(app.month, 1)) } }
                }
            }
            Head {
                id: mname
                x: app.mx * app.u; y: (cvr.topY + (cvr.hasPlate ? 70 : 110)) * app.u
                text: L.monthName(app.month); font.pixelSize: (cvr.hasPlate ? 190 : 250) * app.u
                font.letterSpacing: -4 * app.u
            }
            Rectangle { id: crule; x: app.mx * app.u; y: mname.y + mname.height + 4 * app.u; width: app.cw * app.u; height: app.thick * app.u; color: app.ink }
            Column {
                x: app.mx * app.u; y: crule.y + 50 * app.u
                width: app.cw * app.u
                spacing: 18 * app.u
                Repeater {
                    model: cvr.lines
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: ln.implicitHeight + 6 * app.u
                        Text {
                            id: ln
                            width: parent.width - 80 * app.u; wrapMode: Text.WordWrap
                            textFormat: Text.StyledText; text: app.styled(modelData.parts)
                            font.family: app.bodyFace; font.italic: true; font.pixelSize: (cvr.hasPlate ? 54 : 62) * app.u; color: app.ink
                            lineHeight: 1.08
                        }
                        K { anchors.right: parent.right; y: 18 * app.u; visible: !!modelData.kind; text: "→"; color: app.red }
                        Tap {
                            anchors.fill: parent; anchors.margins: 0; enabled: !!modelData.kind
                            onClicked: {
                                var k = modelData.kind;
                                if (k === "assign") app.openSlip("assign", null);
                                else if (k === "takeback") app.openSlip("takeback", null);
                                else if (k === "cover") app.openSlip("cover", modelData.cat);
                                else if (k === "fund") app.openSlip("fund", modelData.cat);
                                else { app.stack = []; app.tab = k === "approve" ? "approve" : "plan"; }
                            }
                        }
                    }
                }
                Body {
                    visible: !app.monthData
                    font.italic: true; font.pixelSize: 46 * app.u; color: app.g5; width: parent.width; wrapMode: Text.WordWrap
                    text: app.loadingMonth || app.syncing ? "Reading the month…" : "This month hasn’t been read yet."
                }
            }
            Item {
                x: app.mx * app.u; y: (app.navTop - 90) * app.u
                width: app.cw * app.u; height: 60 * app.u
                K { anchors.verticalCenter: parent.verticalCenter; quiet: true; size: 26; visible: cvr.hasPlate; text: (app.captions && app.captions[cvr.mm]) || ""; width: parent.width - 400 * app.u; elide: Text.ElideRight }
                K {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: "The ledger ›"; color: app.red
                    Tap { anchors.fill: parent; anchors.margins: -24 * app.u; onClicked: { app.stack = []; app.tab = "plan"; } }
                }
            }
            Nav { }
        }
    }

    Component {
        id: plansSheet
        Item {
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: "Your plans" }
            Column {
                x: app.mx * app.u; y: 430 * app.u
                width: app.cw * app.u
                Repeater {
                    model: app.plans
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: 130 * app.u
                        Tap { anchors.fill: parent; anchors.margins: 0; onClicked: app.choosePlan(modelData.id) }
                        Body { y: 20 * app.u; text: modelData.name; font.pixelSize: 50 * app.u; font.weight: modelData.id === app.planId ? Font.DemiBold : Font.Normal }
                        K { y: 86 * app.u; quiet: true; size: 26; text: (modelData.currency_format ? modelData.currency_format.iso_code + "  ·  " : "") + (modelData.last_modified_on ? "changed " + L.shortDate(modelData.last_modified_on.slice(0, 10), app.today) : "") }
                        K { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; visible: modelData.id === app.planId; text: "Open"; color: app.red }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1 * app.u; color: app.g5 }
                    }
                }
            }
            Nav { }
        }
    }

    Component {
        id: settingsSheet
        Item {
            RunLine { where: app.backLabel(); back: true; onTapped: app.closeSheet() }
            Mast { title: "Settings" }
            Column {
                x: app.mx * app.u; y: 440 * app.u
                width: app.cw * app.u
                spacing: 28 * app.u
                K { text: "Token" }
                Body { width: parent.width; wrapMode: Text.WordWrap; text: app.token ? "A token is saved, ending in …" + app.token.slice(-4) + "." : "No token saved." }
                Field { id: setField; width: parent.width; secret: true; placeholder: "Paste or type a new token"; onAccepted: (t) => setSave.tapped() }
                Row {
                    spacing: 30 * app.u
                    Btn {
                        id: setSave
                        text: "Save new token"; solid: true
                        onTapped: {
                            if (app.saveToken(setField.text())) { setField.clear(); setMsg.text = "Saved. Reading your plans…"; }
                            else setMsg.text = "That doesn’t look like a YNAB token.";
                        }
                    }
                    Btn { text: "Forget token"; active: !!app.token; onTapped: app.forgetToken() }
                }
                Body { id: setMsg; width: parent.width; wrapMode: Text.WordWrap; font.italic: true; font.pixelSize: 36 * app.u; color: app.g5 }
                Rule { }
                K { text: "Plan" }
                Row {
                    spacing: 30 * app.u
                    Body { anchors.verticalCenter: parent.verticalCenter; text: app.planName || "None yet" }
                    Btn { text: "Switch plan"; active: app.plans.length > 1; onTapped: app.openSheet({ kind: "plans" }) }
                }
                Rule { }
                K { text: "The month’s cover" }
                Row {
                    spacing: 50 * app.u
                    Repeater {
                        model: [["daily", "Once a day"], ["always", "Every time"], ["never", "Never"]]
                        delegate: K {
                            required property var modelData
                            text: (app.coverMode === modelData[0] ? "✓  " : "○  ") + modelData[1]
                            quiet: app.coverMode !== modelData[0]
                            Tap { anchors.fill: parent; anchors.margins: -20 * app.u; onClicked: { app.coverMode = modelData[0]; app.saveSettings(); } }
                        }
                    }
                }
                K { text: "Show it now →"; color: app.red; size: 27; Tap { anchors.fill: parent; onClicked: { app.month = app.thisMonth; app.stack = [{ kind: "cover" }]; } } }
                Rule { }
                K { text: "Waiting to go to YNAB" }
                Body { width: parent.width; wrapMode: Text.WordWrap; color: app.g5; text: app.outbox.length ? app.pending + (app.pending === 1 ? " change" : " changes") + ". They go as soon as the tablet is online." : "Nothing. Every change has reached YNAB." }
                Rule { }
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.15
                    font.italic: true; font.pixelSize: 34 * app.u; color: app.g5
                    text: "Tap a group’s heading on the Plan page to fold or open it. The token lives in /home/root/.local/share/ynab/token and is only sent to api.ynab.com. Revoke it any time in YNAB › Account settings › Developer settings. Paintings for the month’s cover go in /home/root/.local/share/ynab/plates/ as 01.png to 12.png (1620 × 910). YNAB 1.5 for the reMarkable."
                }
            }
            Nav { }
        }
    }
}
