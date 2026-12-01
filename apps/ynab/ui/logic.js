// YNAB app: pure helpers (money, dates, targets, merging delta responses, building the lists).
// No Qt here, so it also runs under node for tests (harness/test_logic.js).
.pragma library

var USD = { iso_code: "USD", decimal_digits: 2, decimal_separator: ".", symbol_first: true,
            group_separator: ",", currency_symbol: "$", display_symbol: true };

var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"];
var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
var DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

// ------------------------------------------------------------------ money

// milliunits -> "$1,234.56"; negatives get a true minus sign. opts.plus adds "+" to inflows,
// opts.whole drops the cents when they are zero.
function money(milli, cf, opts) {
    cf = cf || USD;
    opts = opts || {};
    var d = cf.decimal_digits === undefined ? 2 : cf.decimal_digits;
    var neg = milli < 0;
    var units = Math.round(Math.abs(milli) / Math.pow(10, 3 - d));      // in the smallest shown unit
    var p = Math.pow(10, d);
    var whole = Math.floor(units / p), frac = units % p;
    var w = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, cf.group_separator || "");
    var s = w;
    if (d > 0 && !(opts.whole && frac === 0)) {
        var f = String(frac);
        while (f.length < d) f = "0" + f;
        s += (cf.decimal_separator || ".") + f;
    }
    if (cf.display_symbol !== false) s = cf.symbol_first ? cf.currency_symbol + s : s + cf.currency_symbol;
    if (neg && units > 0) s = "−" + s;
    else if (opts.plus && milli > 0) s = "+" + s;
    return s;
}

// The colour a category's Available amount wears, as YNAB does it.
//   over: spent more than was there; under: a target still needs money this month;
//   funded: money available; zero: nothing there and nothing asked.
function tone(c) {
    if (!c) return "zero";
    if (c.balance < 0) return "over";
    if (c.goal_under_funded > 0 && !c.goal_snoozed_at) return "under";
    if (c.balance > 0) return "funded";
    return "zero";
}

// ------------------------------------------------------------------ dates

function pad(n) { return n < 10 ? "0" + n : "" + n; }
function iso(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
function parseIso(s) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || "");
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
}
function monthStart(d) { return iso(new Date(d.getFullYear(), d.getMonth(), 1)); }
function addMonths(isoMonth, n) {
    var d = parseIso(isoMonth);
    return iso(new Date(d.getFullYear(), d.getMonth() + n, 1));
}
function monthName(isoMonth) { var d = parseIso(isoMonth); return d ? MONTHS[d.getMonth()] : ""; }
function monthLabel(isoMonth, today) {
    var d = parseIso(isoMonth);
    if (!d) return "";
    return MONTHS[d.getMonth()] + (today && d.getFullYear() === today.getFullYear() ? "" : " " + d.getFullYear());
}
function ordinal(n) {
    var s = ["th", "st", "nd", "rd"], v = n % 100;
    return n + (s[(v - 20) % 10] || s[v] || s[0]);
}
// "Today", "Yesterday", "Saturday" (this week), "Mon, Nov 3", "Mon, Nov 3, 2025"
function dayLabel(isoDate, today) {
    var d = parseIso(isoDate);
    if (!d) return "";
    var t = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    var diff = Math.round((t - d) / 86400000);
    if (diff === 0) return "Today";
    if (diff === 1) return "Yesterday";
    if (diff === -1) return "Tomorrow";
    if (diff > 1 && diff < 7) return DAYS[d.getDay()];
    var s = DAY[d.getDay()] + ", " + MON[d.getMonth()] + " " + d.getDate();
    if (d.getFullYear() !== today.getFullYear()) s += ", " + d.getFullYear();
    return s;
}
function shortDate(isoDate, today) {
    var d = parseIso(isoDate);
    if (!d) return "";
    var s = MON[d.getMonth()] + " " + d.getDate();
    if (today && d.getFullYear() !== today.getFullYear()) s += ", " + d.getFullYear();
    return s;
}
// "7:42 AM" today, "yesterday at 7:42 AM", "Nov 3 at 7:42 AM"
function clock(ms, now) {
    if (!ms) return "";
    var d = new Date(ms), n = new Date(now || Date.now());
    var h = d.getHours(), m = d.getMinutes();
    var t = ((h + 11) % 12 + 1) + ":" + pad(m) + (h < 12 ? " AM" : " PM");
    var days = Math.round((new Date(n.getFullYear(), n.getMonth(), n.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
    if (days === 0) return t;
    if (days === 1) return "yesterday at " + t;
    return MON[d.getMonth()] + " " + d.getDate() + " at " + t;
}

// ------------------------------------------------------------------ targets

function cadenceText(c, today) {
    var cad = c.goal_cadence, every = c.goal_cadence_frequency || 1, day = c.goal_day;
    if (cad === 2) {                                                   // weekly
        var w = day !== null && day !== undefined ? " by " + DAYS[day] : "";
        return (every > 1 ? "every " + every + " weeks" : "each week") + w;
    }
    if (cad === 13) {                                                  // yearly
        return c.goal_target_date ? "by " + shortDate(c.goal_target_date, today) + " each year" : "each year";
    }
    if (cad === 1 || cad === 3 || cad === 4 || cad === 6 || cad === 12) { // monthly kinds
        var by = day ? "by the " + ordinal(day) : "by month end";
        if (cad === 1 && every === 1) return by + " each month";
        var n = cad === 1 ? every : cad;
        return by + ", every " + n + " months";
    }
    if (c.goal_target_date) return "by " + shortDate(c.goal_target_date, today);
    return "";
}

// A target in plain words, e.g. "Refill up to $550 by month end each month".
function targetText(c, cf, today) {
    if (!c || !c.goal_type) return "";
    var amt = money(c.goal_target || 0, cf, { whole: true });
    var s;
    switch (c.goal_type) {
    case "TB": s = "Save " + amt; break;
    case "TBD": s = "Save " + amt + (c.goal_target_date ? " by " + shortDate(c.goal_target_date, today) : ""); break;
    case "MF": s = "Set aside " + amt + " each month"; break;
    case "DEBT": s = "Pay " + amt + " each month"; break;
    case "NEED":
        s = (c.goal_needs_whole_amount === false ? "Refill up to " : "Set aside another ") + amt;
        var ct = cadenceText(c, today);
        if (ct) s += " " + ct;
        break;
    default: s = "Target " + amt;
    }
    if (c.goal_snoozed_at) s += " (snoozed)";
    return s;
}

// The second line under a target: how it stands this month.
function targetStatus(c, cf) {
    if (!c || !c.goal_type || c.goal_snoozed_at) return "";
    if (c.goal_under_funded > 0) return money(c.goal_under_funded, cf) + " more needed this month";
    if (c.goal_overall_left > 0 && (c.goal_type === "TB" || c.goal_type === "TBD"))
        return money(c.goal_overall_left, cf) + " left to save overall";
    return "Funded";
}

// ------------------------------------------------------------------ delta merging

// Merge a delta list into a full one by id; items marked deleted are dropped.
function merge(full, delta) {
    var idx = {}, out = (full || []).slice();
    for (var i = 0; i < out.length; i++) idx[out[i].id] = i;
    var gone = {};
    (delta || []).forEach(function (d) {
        if (d.deleted) { gone[d.id] = true; return; }
        if (idx[d.id] !== undefined) out[idx[d.id]] = d;
        else { idx[d.id] = out.length; out.push(d); }
    });
    return out.filter(function (x) { return !gone[x.id] && !x.deleted; });
}

// Drop transactions older than `since` (YYYY-MM-DD).
function trim(txns, since) {
    return (txns || []).filter(function (t) { return t.date >= since; });
}

// ------------------------------------------------------------------ plan

var SKIP_GROUPS = { "Internal Master Category": 1, "Hidden Categories": 1 };

// month.categories -> [{ id, name, available, budgeted, activity, cats:[category] }] in YNAB's order.
function groups(month) {
    var out = [], byId = {};
    ((month && month.categories) || []).forEach(function (c) {
        if (c.deleted || c.hidden) return;
        var gname = c.category_group_name || "";
        if (SKIP_GROUPS[gname]) return;
        if (c.internal && gname !== "Credit Card Payments") return;
        var g = byId[c.category_group_id];
        if (!g) {
            g = byId[c.category_group_id] = { id: c.category_group_id, name: gname, available: 0, budgeted: 0, activity: 0, cats: [], over: 0 };
            out.push(g);
        }
        g.cats.push(c);
        g.available += c.balance;
        g.budgeted += c.budgeted;
        g.activity += c.activity;
        if (c.balance < 0) g.over++;
    });
    return out;
}

// Flat rows for the Plan list: a head per group, then its categories unless folded.
function planRows(gs, folded) {
    var rows = [];
    gs.forEach(function (g) {
        var f = !!(folded && folded[g.id]);
        rows.push({ head: g.name, group: g, folded: f });
        if (!f) g.cats.forEach(function (c) { rows.push({ cat: c }); });
    });
    return rows;
}

// Groups folded the first time a plan is opened.
function defaultFolded(gs) {
    var f = {};
    gs.forEach(function (g) { if (g.name === "Credit Card Payments") f[g.id] = true; });
    return f;
}

// ------------------------------------------------------------------ accounts

var KIND = {
    checking: "cash", savings: "cash", cash: "cash",
    creditCard: "credit", lineOfCredit: "credit",
    otherAsset: "tracking", otherLiability: "tracking",
    mortgage: "loan", autoLoan: "loan", studentLoan: "loan", personalLoan: "loan",
    medicalDebt: "loan", otherDebt: "loan"
};
var KIND_NAME = { cash: "Cash", credit: "Credit", loan: "Loans", tracking: "Tracking" };

function accountGroups(accounts) {
    var order = ["cash", "credit", "loan", "tracking"], by = {};
    (accounts || []).forEach(function (a) {
        if (a.closed || a.deleted) return;
        var k = KIND[a.type] || (a.on_budget ? "cash" : "tracking");
        if (!a.on_budget && k !== "loan") k = "tracking";
        (by[k] = by[k] || []).push(a);
    });
    var out = [];
    order.forEach(function (k) {
        if (!by[k]) return;
        var total = 0;
        by[k].forEach(function (a) { total += a.balance; });
        out.push({ key: k, name: KIND_NAME[k], total: total, accounts: by[k] });
    });
    return out;
}

function accountRows(ags) {
    var rows = [];
    ags.forEach(function (g) {
        rows.push({ head: g.name, total: g.total });
        g.accounts.forEach(function (a) { rows.push({ account: a }); });
    });
    return rows;
}

// ------------------------------------------------------------------ transactions

function newestFirst(a, b) {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    return a.id < b.id ? 1 : -1;
}

// Rows with a date head before each new day.
function dayRows(txns, today) {
    var rows = [], last = "";
    txns.slice().sort(newestFirst).forEach(function (t) {
        if (t.date !== last) { rows.push({ head: dayLabel(t.date, today) }); last = t.date; }
        rows.push({ txn: t });
    });
    return rows;
}

function unapproved(txns) {
    return (txns || []).filter(function (t) { return t.approved === false && !t.deleted; });
}

function forAccount(txns, accountId) {
    return (txns || []).filter(function (t) { return t.account_id === accountId; });
}

// Transactions (or split lines) in a category during a month. Split lines come back as
// pseudo-transactions carrying the parent's date, payee and account.
function forCategory(txns, catId, isoMonth) {
    var end = addMonths(isoMonth, 1), out = [];
    (txns || []).forEach(function (t) {
        if (t.date < isoMonth || t.date >= end) return;
        if (t.category_id === catId) { out.push(t); return; }
        (t.subtransactions || []).forEach(function (s) {
            if (s.deleted || s.category_id !== catId) return;
            out.push({ id: t.id + "/" + s.id, parent: t, date: t.date, amount: s.amount,
                       payee_name: s.payee_name || t.payee_name, memo: s.memo || t.memo,
                       account_name: t.account_name, account_id: t.account_id,
                       category_name: s.category_name, category_id: s.category_id,
                       cleared: t.cleared, approved: t.approved, flag_color: t.flag_color, subtransactions: [] });
        });
    });
    return out;
}

function payeeOf(t) {
    if (!t) return "";
    if (t.payee_name) return t.payee_name;
    if (t.import_payee_name) return t.import_payee_name;
    return "No payee";
}

function categoryOf(t) {
    if (!t) return "";
    if (t.subtransactions && t.subtransactions.length) return "Split (" + t.subtransactions.length + ")";
    if (t.transfer_account_id) return "Transfer";
    if (!t.category_id || t.category_name === "Uncategorized") return "";
    if (t.category_name === "Inflow: Ready to Assign") return "Ready to Assign";
    return t.category_name || "";
}

// ------------------------------------------------------------------ pages

// Split rows into pages that fit `avail` design px; a head never ends a page.
function paginate(rows, avail, headH, rowH) {
    var out = [], cur = [], used = 0;
    for (var i = 0; i < rows.length; i++) {
        var r = rows[i], h = r.head ? headH : rowH;
        if (r.head && cur.length && used + headH + rowH > avail) { out.push(cur); cur = []; used = 0; }
        else if (cur.length && used + h > avail) { out.push(cur); cur = []; used = 0; }
        cur.push(r); used += h;
    }
    if (cur.length) out.push(cur);
    return out;
}

// The page holding a given row (by predicate), or 0.
function pageOf(pages, pred) {
    for (var p = 0; p < pages.length; p++)
        for (var i = 0; i < pages[p].length; i++) if (pred(pages[p][i])) return p;
    return 0;
}

// ------------------------------------------------------------------ token

function cleanToken(s) { return String(s || "").replace(/^\s*(Bearer\s+)?/i, "").replace(/\s+/g, ""); }
function tokenLooksRight(s) { return /^[A-Za-z0-9_\-]{20,128}$/.test(cleanToken(s)); }

// node: export for tests
if (typeof module !== "undefined") module.exports = {
    money: money, tone: tone, iso: iso, parseIso: parseIso, monthStart: monthStart, addMonths: addMonths,
    monthName: monthName, monthLabel: monthLabel, dayLabel: dayLabel, shortDate: shortDate, clock: clock,
    targetText: targetText, targetStatus: targetStatus, merge: merge, trim: trim, groups: groups,
    planRows: planRows, defaultFolded: defaultFolded, accountGroups: accountGroups, accountRows: accountRows,
    dayRows: dayRows, unapproved: unapproved, forAccount: forAccount, forCategory: forCategory,
    payeeOf: payeeOf, categoryOf: categoryOf, paginate: paginate, pageOf: pageOf,
    cleanToken: cleanToken, tokenLooksRight: tokenLooksRight, ordinal: ordinal
};
