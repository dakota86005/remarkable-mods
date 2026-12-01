// YNAB for the reMarkable Paper Pro (AppLoad app), 1.1: set as a ledger in the manner of the Daily Folio.
// Reads and writes your plan through https://api.ynab.com/v1 with a personal access token kept in
// /home/root/.local/share/ynab/token. Opens from a saved copy (cache.json); changes made offline wait in
// outbox.json and go to YNAB in order when the tablet is back online.
import QtQuick 2.15
import "logic.js" as L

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
    function saveSettings() {
        var s = { v: 1, planId: app.planId, folded: app.folded, plans: app.plans };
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
                            if (app.token) app.sync(false);
                        });
                    });
                });
            });
        }
    }
    Component.onCompleted: load()

    // ================================================================ network
    property var inflight: []

    function call(method, path, body, done) {
        var entry = { req: null, at: Date.now(), done: done, finished: false };
        try {
            var req = new XMLHttpRequest();
            entry.req = req;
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
            app.inflight.push(entry);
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
        if (status === 403) return "YNAB refused (403). Is the YNAB subscription active?";
        if (status === 429) return "YNAB asked to slow down for a bit. Showing the saved copy.";
        if (status === 404) return "That isn’t in your YNAB plan any more.";
        if (status === 0) return "Couldn’t reach YNAB. Showing the saved copy.";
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
    onVisibleChanged: if (visible && app.loaded && app.token && (!app.cur || Date.now() - Math.max(app.cur.at || 0, app.cur.tried || 0) > 120000)) app.sync(false)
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
    //   { kind: "txn", id, fields }            approve, category, cleared (sent with YNAB's bulk PATCH)
    // A budget write always sends an absolute `target`, so a retry after a lost reply can't apply twice.
    property int opSeq: 0
    function queue(ops, what, plan) {
        var ob = app.outbox.slice(), now = Date.now(), g = "g" + now + "_" + (++app.opSeq);
        ops.forEach(function (o) {
            o.id = "o" + now + "_" + (++app.opSeq); o.g = g; o.plan = plan || app.planId; o.at = now; o.what = what || "";
            ob.push(o); app.applyLocal(o);
        });
        app.outbox = ob;
        app.saveOutbox();
        app.saveCache();
        app.tick++;
        if (!app.busy) app.flush(); else app.wantSync = true;
    }

    // Show a change at once, before YNAB confirms it. Safe to repeat: a set or a known target puts the
    // value; a plain delta is only applied to data read from YNAB before the change (see rebase).
    function applyLocal(o) {
        var s = app.store[o.plan];
        if (o.kind === "budget") {
            var ms = [], k = o.plan + "|" + o.month;
            if (s && s.month && s.month.month === o.month) ms.push(s.month);
            if (app.months[k] && ms.indexOf(app.months[k].data) < 0) ms.push(app.months[k].data);
            ms.forEach(function (m) {
                m.categories.forEach(function (c) {
                    if (c.id !== o.cat) return;
                    var to = o.set !== undefined ? o.set : o.target !== undefined ? o.target : c.budgeted + o.delta;
                    var d = to - c.budgeted;
                    c.budgeted = to;
                    c.balance += d;
                    if (c.goal_under_funded > 0) c.goal_under_funded = Math.max(0, c.goal_under_funded - d);
                    m.to_be_budgeted -= d;
                    m.budgeted += d;
                });
            });
        } else if (o.kind === "txn") {
            var lists = [];
            if (s) lists.push(s.txns);
            for (var a in app.older) lists.push(app.older[a]);
            lists.forEach(function (l) {
                l.forEach(function (t) {
                    if (t.id !== o.id) return;
                    for (var f in o.fields) t[f] = o.fields[f];
                    if (o.fields.category_id && o.categoryName) t.category_name = o.categoryName;
                });
            });
        }
    }
    // After fresh data arrives: put every waiting change back on top of it.
    function rebase(pid) { app.outbox.forEach(function (o) { if (o.plan === pid) app.applyLocal(o); }); }

    // 400, 404, 409, 422: YNAB won't ever take it. 401, 403, 429, 5xx, no answer: keep it and try later.
    function permanent(st) { return st === 400 || st === 404 || st === 409 || st === 422; }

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
                    app.outbox.forEach(function (y) {
                        if (y.g === x.g && y.id !== x.id) { y.undo = (y.undo || []).concat([{ month: x.month, cat: x.cat, base: x.base }]); }
                    });
                });
                drop(ids);
                app.saveOutbox();
                app.flushing = false;
                if (app.outbox.length) { app.flush(); return; }
                var parts = { month: false, accounts: false, txns: false, sched: false };
                app.sentKinds.forEach(function (k) { if (k === "budget") parts.month = true; else { parts.txns = true; parts.accounts = true; } });
                app.sentKinds = [];
                app.sync(false, parts);
                return;
            }
            if (permanent(st) && batch.length > 1) {
                // one bad line spoils a bulk request: send these one at a time to find it
                batch.forEach(function (x) { x.solo = true; });
                app.saveOutbox(); app.flushing = false; app.flush(); return;
            }
            var tries = (o.tries || 0) + 1;
            if (permanent(st) || (st > 0 && st !== 401 && st !== 403 && st !== 429 && tries >= 8)) {
                refuse(still, st, b);
                return;
            }
            still.forEach(function (x) { if (st > 0) x.tries = tries; });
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
            var s = app.store[o.plan];
            if (s) { s.know.t = 0; s.know.a = 0; }
            var back = undo.map(function (u) { return { kind: "budget", month: u.month, cat: u.cat, set: u.base }; });
            var text = "YNAB didn’t take " + (whats.length ? whats.join("; ") : "a change") + ": " + app.problem(st, b)
                     + (back.length ? " The part that went through is being put back." : "");
            app.reject(text);
            app.flushing = false;
            if (back.length) { app.queue(back, "putting back the half that went through", o.plan); return; }
            app.saveOutbox();
            app.sync(false, null, true);
        }

        if (app.sentKinds.indexOf(o.kind) < 0) app.sentKinds = app.sentKinds.concat([o.kind]);
        if (o.kind === "budget") {
            var write = function () {
                app.call("PATCH", base + "/months/" + o.month + "/categories/" + o.cat, { category: { budgeted: o.target } }, function (st2, b2) { done(st2, b2); });
            };
            if (o.target !== undefined) write();
            else if (o.set !== undefined) { o.target = o.set; app.saveOutbox(); write(); }
            else app.api(base + "/months/" + o.month + "/categories/" + o.cat, function (st, b) {
                if (st !== 200 || !b || !b.data || !b.data.category) { done(st === 200 ? 502 : st, b); return; }
                o.base = b.data.category.budgeted;
                o.target = o.base + o.delta;
                app.saveOutbox();                     // the target is kept before writing: a retry resends it, never adds again
                write();
            });
        } else if (o.kind === "txn") {
            var list = batch.map(function (x) { var t = { id: x.tid }; for (var f in x.fields) t[f] = x.fields[f]; return t; });
            app.call("PATCH", base + "/transactions", { transactions: list }, function (st, b) { done(st, b); });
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
    function approve(t, catId, catName) {
        var f = { approved: true };
        if (catId) f.category_id = catId;
        var ah = app.approvedHere.slice(); if (ah.indexOf(t.id) < 0) ah.push(t.id); app.approvedHere = ah;
        app.queue([{ kind: "txn", tid: t.id, fields: f, categoryName: catName || "" }], "approving " + L.payeeOf(t));
    }
    function setCleared(t, on) { app.queue([{ kind: "txn", tid: t.id, fields: { cleared: on ? "cleared" : "uncleared" } }], "marking " + L.payeeOf(t) + (on ? " cleared" : " uncleared")); }
    function setCategory(t, catId, catName) { app.queue([{ kind: "txn", tid: t.id, fields: { category_id: catId }, categoryName: catName }], "filing " + L.payeeOf(t) + " under " + catName); }

    // Approve, asking for a category first when there isn't one.
    function approveOrPick(t) {
        if (L.categoryOf(t) || t.transfer_account_id || t.amount > 0 && t.category_id) app.approve(t);
        else app.openSheet({ kind: "pick", purpose: "approve", t: t, title: "File " + L.payeeOf(t) });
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
        var list = app.toApprove.slice();
        if (app.cur && app.approvedHere.length)
            app.cur.txns.forEach(function (t) { if (app.approvedHere.indexOf(t.id) >= 0 && list.indexOf(t) < 0) list.push(t); });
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
                model: [["plan", "Plan"], ["approve", "To approve" + (app.toApprove.length ? " " + app.toApprove.length : "")], ["accounts", "Accounts"], ["settings", "Settings"], ["close", "Close"]]
                delegate: Row {
                    required property var modelData
                    required property int index
                    K { visible: index > 0; quiet: true; text: "  ·  " }
                    K {
                        text: modelData[1]; quiet: !(app.stack.length === 0 && app.tab === modelData[0]) && !(modelData[0] === "settings" && app.sheetTop && app.sheetTop.kind === "settings")
                        color: quiet ? app.g5 : app.red
                        Tap {
                            anchors.fill: parent
                            onClicked: {
                                var k = modelData[0];
                                if (k === "close") { app.close(); return; }
                                if (k === "settings") { app.openSheet({ kind: "settings" }); return; }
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
            K { quiet: true; text: "←"; visible: nv.page > 0; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: nv.go(nv.page - 1) } }
            K { quiet: true; text: (nv.page + 1) + " of " + nv.count }
            K { quiet: true; text: "→"; visible: nv.page < nv.count - 1; Tap { anchors.fill: parent; anchors.margins: -30 * app.u; onClicked: nv.go(nv.page + 1) } }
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

    // A text field that brings up the tablet's keyboard (falls back to a plain TextInput).
    component Field: Rectangle {
        id: fd
        property var input: null
        property string placeholder: ""
        property bool secret: false                  // a token: dots while typing, unless you tap Show
        property bool shown: false
        signal accepted(string text)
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
            try { fd.input.inputMethodHints = Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhSensitiveData; } catch (e2) {}
            fd.input.accepted.connect(function () { fd.accepted(fd.input.text); });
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
                    var unc = 0, n = 0;
                    (app.cur ? app.cur.accounts : []).forEach(function (a) { if (a.on_budget && !a.closed) unc += a.uncleared_balance; });
                    (app.cur ? app.cur.txns : []).forEach(function (t) { if (t.cleared === "uncleared") n++; });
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
                    { label: "Next bill", value: nb ? nb.name : "None due", sub: nb ? app.money(nb.amount, { whole: true }) + " on the " + L.ordinal(L.dayOf(nb.date)) : "nothing scheduled" },
                    { label: "Age of money", value: m && m.age_of_money ? m.age_of_money + " days" : "–", sub: prev && prev.age_of_money ? prev.age_of_money + " a month ago" : "" },
                    sync ];
            }
            onTapped: (i) => { if (i === items.length - 1) app.sync(true); }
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
        Tap { anchors.fill: parent; anchors.margins: 0; enabled: !!tl.t && !tl.coming; onClicked: app.openSheet({ kind: "txn", id: tl.t.parent ? tl.t.parent.id : tl.t.id, t: tl.t.parent || tl.t }) }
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
                text: !tl.t ? "" : tl.t.cleared === "reconciled" ? "R" : tl.t.cleared === "cleared" ? "✓" : "○"
                Tap { anchors.fill: parent; anchors.margins: -24 * app.u; enabled: !!tl.t && tl.t.cleared !== "reconciled" && !tl.t.parent; onClicked: app.setCleared(tl.t, tl.t.cleared !== "cleared") }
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
            : settingsSheet
    }

    function backLabel() {
        var s = app.stack;
        if (s.length < 2) return app.tab === "plan" ? L.monthName(app.month) : app.tab === "approve" ? "To approve" : "Accounts";
        var p = s[s.length - 2];
        if (p.kind === "category") { var c = app.findCat(p.id); return c ? c.name : "Category"; }
        if (p.kind === "register") { var a = app.findAccount(p.id); return a ? a.name : "Account"; }
        if (p.kind === "txn") return "Transaction";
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
                text: !rs.a ? "" : "Cleared " + app.money(rs.a.cleared_balance) + "." + (rs.a.last_reconciled_at ? " Last reconciled " + L.MONTHS[L.parseIso(rs.a.last_reconciled_at).getMonth()] + " " + L.parseIso(rs.a.last_reconciled_at).getDate() + "." : "") + (rs.a.direct_import_in_error ? " The bank link needs attention in YNAB." : "")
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
                    var ab = rs.reg.afterBills, days = a.last_reconciled_at ? Math.round((app.today - L.parseIso(a.last_reconciled_at)) / 86400000) : -1;
                    return [
                        { label: "Not yet cleared", value: app.money(Math.abs(a.uncleared_balance)), sub: n === 0 ? "nothing waiting" : n === 1 ? "one transaction" : L.words(n).toLowerCase() + " transactions" },
                        { label: "After bills due", value: ab ? app.money(ab.balance) : app.money(a.balance), sub: ab ? "on the " + L.ordinal(L.dayOf(ab.date)) : "nothing scheduled" },
                        { label: "Reconcile", value: days >= 0 ? days + (days === 1 ? " day" : " days") : "Never", sub: days >= 0 ? "since the last one" : "in YNAB for now" } ];
                }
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
            t: row ? (row.coming ? { payee_name: row.payee, amount: row.amount } : row.txn) : null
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
                    visible: !!xs.t && xs.t.approved === false
                    lines: !xs.t ? [] : [{ text: L.categoryOf(xs.t) || xs.t.transfer_account_id ? "Waiting for your approval." : "Waiting for a category and your approval.", action: "Approve" }]
                    onAct: (n) => app.approveOrPick(xs.t)
                }
                Item { width: 1; height: 30 * app.u }
                Repeater {
                    model: {
                        var t = xs.t;
                        if (!t) return [];
                        var r = [];
                        r.push({ k: "Account", v: t.account_name });
                        if (xs.split) t.subtransactions.forEach(function (s, i) { if (!s.deleted) r.push({ k: i === 0 ? "Split" : "", v: (s.category_name || "Needs a category") + "   " + app.money(s.amount) + (s.memo ? "  ·  " + s.memo : "") }); });
                        else r.push({ k: "Category", v: t.transfer_account_id ? "Transfer" : (L.categoryOf(t) || "Needs a category"), act: t.transfer_account_id ? "" : "Change" });
                        if (t.memo) r.push({ k: "Memo", v: t.memo });
                        r.push({ k: "Cleared", v: t.cleared === "reconciled" ? "Reconciled" : t.cleared === "cleared" ? "Cleared" : "Not cleared yet", act: t.cleared === "reconciled" ? "" : t.cleared === "cleared" ? "Mark uncleared" : "Mark cleared" });
                        if (t.flag_color) r.push({ k: "Flag", v: t.flag_name || (t.flag_color.charAt(0).toUpperCase() + t.flag_color.slice(1)), flag: t.flag_color });
                        if (t.import_payee_name_original) r.push({ k: "From the bank", v: t.import_payee_name_original });
                        return r;
                    }
                    delegate: Item {
                        required property var modelData
                        width: app.cw * app.u; height: Math.max(app.rowH * app.u, dv.implicitHeight + 30 * app.u)
                        K { y: 26 * app.u; quiet: true; size: 27; text: modelData.k }
                        Rectangle { visible: !!modelData.flag; x: 330 * app.u; y: 28 * app.u; width: 26 * app.u; height: width; radius: width / 2; color: modelData.flag ? app.flagColors[modelData.flag] || app.g5 : "white" }
                        Body { id: dv; x: (modelData.flag ? 372 : 330) * app.u; y: 14 * app.u; width: parent.width - x - 300 * app.u; wrapMode: Text.WordWrap; text: modelData.v }
                        K {
                            anchors.right: parent.right; y: 26 * app.u; size: 27; color: app.red; text: modelData.act ? modelData.act + " →" : ""
                            Tap {
                                anchors.fill: parent; enabled: !!modelData.act
                                onClicked: {
                                    if (modelData.k === "Category") app.openSheet({ kind: "pick", purpose: "txncat", t: xs.t, title: "File " + L.payeeOf(xs.t) });
                                    else if (modelData.k === "Cleared") app.setCleared(xs.t, xs.t.cleared !== "cleared");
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
                Grid {
                    id: keys
                    columns: 3
                    width: parent.width
                    topPadding: 24 * app.u
                    Repeater {
                        model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "00", "0", "del"]
                        delegate: Rectangle {
                            required property var modelData
                            width: keys.width / 3; height: 116 * app.u
                            color: "white"
                            border.width: 1 * app.u; border.color: app.g5
                            Body { anchors.centerIn: parent; text: modelData === "del" ? "⌫" : modelData; font.pixelSize: 60 * app.u }
                            Tap { anchors.fill: parent; anchors.margins: 0; onClicked: app.slipSet({ cents: L.till(sl.st.cents || 0, modelData, sl.st.fresh), fresh: false }) }
                        }
                    }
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
                if (pk.st.purpose === "approve" || pk.st.purpose === "txncat") { r.unshift({ pair: [{ id: "_rta", name: "Ready to Assign", balance: app.monthData ? app.monthData.to_be_budgeted : 0, inflow: true }, null] }); r.unshift({ head: "Income" }); }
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
                K { text: "Waiting to go to YNAB" }
                Body { width: parent.width; wrapMode: Text.WordWrap; color: app.g5; text: app.outbox.length ? app.pending + (app.pending === 1 ? " change" : " changes") + ". They go as soon as the tablet is online." : "Nothing. Every change has reached YNAB." }
                Rule { }
                Body {
                    width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.15
                    font.italic: true; font.pixelSize: 34 * app.u; color: app.g5
                    text: "Tap a group’s heading on the Plan page to fold or open it. The token lives in /home/root/.local/share/ynab/token and is only sent to api.ynab.com. Revoke it any time in YNAB › Account settings › Developer settings. YNAB 1.1 for the reMarkable."
                }
            }
            Nav { }
        }
    }
}
