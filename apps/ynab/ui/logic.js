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
    if (cad === 13 || cad === 14) {                                    // yearly, or every 2 years
        var yrs = cad === 14 ? 2 : every;
        var when = yrs > 1 ? "every " + yrs + " years" : "each year";
        return c.goal_target_date ? "by " + shortDate(c.goal_target_date, today) + " " + when : when;
    }
    if (cad === 1 || (cad >= 3 && cad <= 12)) {                        // monthly kinds; 3..12 = every 2..11 months
        var by = day ? "by the " + ordinal(day) : "by month end";
        var n = cad === 1 ? every : cad - 1;
        if (n === 1) return by + " each month";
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
    var subs = (t.subtransactions || []).filter(function (x) { return !x.deleted; });
    if (subs.length) return "Split (" + subs.length + ")";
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


// ================================================================== 1.1: the Folio ledger

function daysInMonth(isoMonth) { var d = parseIso(isoMonth); return new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(); }
// Days left in the month, today included; the whole month for a future month, 0 for a past one.
function daysLeft(today, isoMonth) {
    var cur = monthStart(today);
    if (isoMonth > cur) return daysInMonth(isoMonth);
    if (isoMonth < cur) return 0;
    return daysInMonth(isoMonth) - today.getDate() + 1;
}
function lastDay(isoMonth) { var d = parseIso(isoMonth); return MONTHS[d.getMonth()] + " " + daysInMonth(isoMonth); }
function longDate(d) { return DAYS[d.getDay()] + ", " + MONTHS[d.getMonth()] + " " + d.getDate() + ", " + d.getFullYear(); }
function dayOf(isoDate) { var d = parseIso(isoDate); return d ? d.getDate() : 0; }

// plain numbers for ledger columns: 1,234.56 (no symbol), "–" for zero
function num(milli, cf) {
    if (!milli) return "–";
    var s = money(Math.abs(milli), cf);
    var sym = (cf || USD).currency_symbol || "";
    if (sym) s = s.replace(sym, "");
    return s;
}

// A target with a day of the month (weekly targets keep a weekday in goal_day: 0 = Sunday).
function hasDueDay(c) { return !!c && c.goal_cadence !== 2 && c.goal_day !== null && c.goal_day !== undefined && c.goal_day > 0; }
// That day in a given month, never past its end (a "31st" bill falls on the 30th in November).
function dueDay(c, isoMonth) { return hasDueDay(c) ? Math.min(c.goal_day, daysInMonth(isoMonth)) : 0; }
// "by Wednesday", "by the 9th", or "by the 31st" (month end).
function byWhen(c, isoMonth) {
    if (c.goal_cadence === 2 && c.goal_day !== null && c.goal_day !== undefined) return " by " + DAYS[c.goal_day];
    if (hasDueDay(c)) return " by the " + ordinal(dueDay(c, isoMonth));
    return isoMonth ? " by the " + ordinal(daysInMonth(isoMonth)) : "";
}

function isBillGroup(g) {
    var n = 0;
    g.cats.forEach(function (c) { if (hasDueDay(c)) n++; });
    return n * 2 >= g.cats.length && n > 0;
}

// Next scheduled date for a category within [from, to), or "".
function schedIn(c, sched, from, to) {
    var next = "";
    (sched || []).forEach(function (s) {
        if (s.deleted || s.category_id !== c.id || s.amount >= 0) return;
        occurrences(s, from, addDays(to, -1)).forEach(function (d) { if (!next || d < next) next = d; });
    });
    return next;
}
// Paid this month: something was spent and nothing is left (even if next month's payment is
// already scheduled), or nothing more is scheduled this month and the spending covers at least
// half the target or assigned amount (a $140 bill paid $138 counts).
function isPaid(c, sched, isoMonth) {
    if (!c || !(c.activity < 0)) return false;
    if (c.balance <= 0) return true;
    if (sched && schedIn(c, sched, isoMonth, addMonths(isoMonth, 1))) return false;
    var want = Math.max(c.budgeted || 0, c.goal_target || 0);
    return -c.activity * 2 >= want;
}

// Last column for a bill: "✓ 3rd" once paid this month, else the due day.
function dueCell(c, txns, sched, isoMonth) {
    var end = addMonths(isoMonth, 1);
    if (isPaid(c, sched, isoMonth)) {
        var last = "";
        forCategory(txns, c.id, isoMonth).forEach(function (t) { if (t.amount < 0 && t.date > last) last = t.date; });
        return { text: "✓" + (last ? " " + ordinal(dayOf(last)) : ""), paid: true };
    }
    var next = schedIn(c, sched, isoMonth, end);
    if (next) return { text: ordinal(dayOf(next)), paid: false };
    if (hasDueDay(c)) return { text: ordinal(dueDay(c, isoMonth)), paid: false };
    return { text: "–", paid: false };
}

function perDay(c, left) { return c && c.balance > 0 && left > 0 ? Math.floor(c.balance / left / 10) * 10 : 0; }

// What wants a decision, one action each. Overspending first, then a negative Ready to Assign,
// then approvals, then targets, then money waiting to be assigned.
function needsYou(month, unapprovedCount, cf, max) {
    max = max || 4;
    var out = [], gs = groups(month), targets = [];
    gs.forEach(function (g) {
        g.cats.forEach(function (c) {
            if (c.balance < 0) out.push({ kind: "cover", cat: c, text: c.name + " is " + money(-c.balance, cf) + " over.", action: "Cover it" });
            else if (c.goal_under_funded > 0 && !c.goal_snoozed_at) targets.push(c);
        });
    });
    if (month && month.to_be_budgeted < 0)
        out.push({ kind: "takeback", text: "You’ve assigned " + money(-month.to_be_budgeted, cf) + " more than you have.", action: "Fix it" });
    if (unapprovedCount > 0)
        out.push({ kind: "approve", text: (unapprovedCount === 1 ? "One purchase is" : words(unapprovedCount) + " purchases are") + " waiting to be approved.", action: "Look" });
    targets.forEach(function (c) {
        var by = byWhen(c, month ? month.month : "");
        out.push({ kind: "fund", cat: c, text: c.name + " wants " + money(c.goal_under_funded, cf) + " more" + by + ".", action: "Fund it" });
    });
    if (month && month.to_be_budgeted > 0)
        out.push({ kind: "assign", text: money(month.to_be_budgeted, cf) + " is ready to assign.", action: "Assign it" });
    if (out.length > max) {
        // keep "ready to assign" in view: nothing else on the page marks it
        var assign = out[out.length - 1].kind === "assign" ? out.pop() : null;
        var room = max - 1 - (assign ? 1 : 0);
        var rest = out.length - room;
        out = out.slice(0, room);
        if (assign) out.push(assign);
        out.push({ kind: "more", text: "And " + rest + " more below, marked in red or with a dot.", action: "" });
    }
    return out;
}
function words(n) { return ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"][n] || String(n); }

// The next bill from today: scheduled outflows first, else unpaid bill categories by their due day.
function nextBill(sched, gs, today) {
    var t = iso(today), best = null;
    (sched || []).forEach(function (s) {
        if (s.deleted || s.amount >= 0 || s.date_next < t || s.transfer_account_id) return;
        if (!best || s.date_next < best.date) best = { name: s.category_name || s.payee_name || "A bill", amount: -s.amount, date: s.date_next };
    });
    if (best) return best;
    var day = today.getDate(), mon = monthStart(today);
    (gs || []).forEach(function (g) {
        g.cats.forEach(function (c) {
            var d = dueDay(c, mon);
            if (!d || d < day || isPaid(c, sched, mon)) return;
            if (!best || d < dayOf(best.date)) best = { name: c.name, amount: c.goal_target || c.balance, date: mon.slice(0, 8) + pad(d) };
        });
    });
    return best;
}

function addDays(isoDate, n) { var d = parseIso(isoDate); return iso(new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)); }
// Same day n months on, kept inside the month (Jan 31 + 1 month = Feb 28).
function addMonthsDay(isoDate, n, day) {
    var d = parseIso(isoDate), y = d.getFullYear(), m = d.getMonth() + n;
    var last = new Date(y, m + 1, 0).getDate();
    return iso(new Date(y, m, Math.min(day || d.getDate(), last)));
}
// Every date a scheduled transaction falls on between from and to (inclusive), from its next date on.
function occurrences(s, from, to) {
    var out = [], d = s.date_next, day = dayOf(s.date_first || s.date_next), guard = 0;
    var months = { monthly: 1, everyOtherMonth: 2, every3Months: 3, every4Months: 4, twiceAYear: 6, yearly: 12, everyOtherYear: 24 };
    var days = { daily: 1, weekly: 7, everyOtherWeek: 14, every4Weeks: 28 };
    while (d && d <= to && guard++ < 400) {
        if (d >= from) out.push(d);
        var f = s.frequency;
        if (!f || f === "never") break;
        if (days[f]) d = addDays(d, days[f]);
        else if (months[f]) d = addMonthsDay(d, months[f], day);
        else if (f === "twiceAMonth") { var dd = dayOf(d); d = dd <= 15 ? addDays(d, 15) : addMonthsDay(d, 1, dd - 15); }
        else break;
    }
    return out;
}

// Register rows: what's coming (scheduled), then each month newest first with a running balance,
// closed by the balance brought forward from the month before.
function registerRows(account, txns, sched, today, cf) {
    var rows = [], t0 = iso(today), horizon = iso(new Date(today.getFullYear(), today.getMonth(), today.getDate() + 31));
    var coming = [];
    (sched || []).forEach(function (s) {
        if (s.deleted) return;
        var mine = s.account_id === account.id, inward = s.transfer_account_id === account.id && !mine;
        if (!mine && !inward) return;
        occurrences(s, t0, horizon).forEach(function (d) {
            coming.push({ date: d, s: s, amount: inward ? -s.amount : s.amount,
                          payee: inward ? "Transfer : " + (s.account_name || "") : s.payee_name || "", cat: inward ? "" : s.category_name || "" });
        });
    });
    coming.sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
    var proj = account.balance;
    if (coming.length) {
        rows.push({ head: "Coming" });
        coming.forEach(function (x) {
            proj += x.amount;
            rows.push({ coming: true, day: dayOf(x.date), date: x.date, payee: x.payee, cat: x.cat, amount: x.amount, balance: proj, s: x.s });
        });
    }
    var bal = account.balance, cur = "", list = (txns || []).slice().sort(newestFirst);
    for (var i = 0; i < list.length; i++) {
        var t = list[i], m = t.date.slice(0, 7) + "-01";
        if (m !== cur) {
            if (cur) rows.push({ brought: "Brought forward from " + monthName(m), balance: bal });
            rows.push({ head: monthName(m) });
            cur = m;
        }
        rows.push({ txn: t, day: dayOf(t.date), balance: bal });
        bal -= t.amount;
    }
    if (cur) rows.push({ brought: "Brought forward from " + monthName(addMonths(cur, -1)), balance: bal });
    return { rows: rows, afterBills: coming.length ? { balance: proj, date: coming[coming.length - 1].date } : null };
}

// A category's month as a running "left": carried over, assigned, then each purchase.
// When the listed transactions don't account for the month's activity (card spending moved into a
// payment category, or a month older than the saved transactions), one closing line makes up the difference.
function categoryLedger(c, txns, isoMonth, isCard) {
    var rows = [], carry = c.balance - c.budgeted - c.activity, left = carry;
    if (carry) rows.push({ day: 1, label: "Carried over", amount: carry, left: left });
    left += c.budgeted;
    rows.push({ day: 1, label: "Assigned", amount: c.budgeted, left: left });
    var seen = 0, listed = forCategory(txns, c.id, isoMonth).slice()
        .sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : (a.id < b.id ? -1 : 1); });
    listed.forEach(function (t) { left += t.amount; seen += t.amount; rows.push({ day: dayOf(t.date), txn: t, amount: t.amount, left: left }); });
    var rest = (c.activity || 0) - seen;
    if (rest) {
        left += rest;
        rows.push({ day: daysInMonth(isoMonth), amount: rest, left: left,
                    label: isCard ? "Card spending moved here" : listed.length ? "Other activity" : "Activity this month" });
    }
    return rows;
}

// Twelve months of spending in one category, ending with this month (from a by-category transaction list).
function yearStrip(txns, catId, isoMonth) {
    var months = [], by = {};
    for (var i = 11; i >= 0; i--) { var m = addMonths(isoMonth, -i); months.push(m); by[m] = 0; }
    (txns || []).forEach(function (t) {
        if (t.deleted) return;
        var m = t.date.slice(0, 7) + "-01";
        if (by[m] === undefined) return;
        by[m] -= t.amount;                     // the list is already this category's (YNAB's by-category endpoint)
    });
    var bars = months.map(function (m) { return { month: m, letter: monthName(m).charAt(0), spent: Math.max(0, by[m]), now: m === isoMonth }; });
    var past = bars.filter(function (b) { return !b.now && b.spent > 0; });
    var sum = 0, top = null;
    past.forEach(function (b) { sum += b.spent; if (!top || b.spent > top.spent) top = b; });
    return { bars: bars, avg: past.length ? Math.round(sum / past.length) : 0, top: top, months: past.length,
             from: past.length ? past[0].month : "", to: past.length ? past[past.length - 1].month : "" };
}

// The till: digits fill from the right, so 4 2 5 0 is 42.50. Values are in the plan's minor units
// (cents for dollars, whole yen for yen, 1/1000 for three-decimal currencies), at most 9 digits.
function digits(cf) { var d = (cf || USD).decimal_digits; return d === undefined || d === null ? 2 : Math.max(0, Math.min(3, d)); }
function unit(cf) { return Math.pow(10, 3 - digits(cf)); }                 // milliunits per minor unit
function toMinor(milli, cf) { return Math.round((milli || 0) / unit(cf)); }
function toMilli(minor, cf) { return (minor || 0) * unit(cf); }
function till(v, key, fresh) {
    if (fresh && key !== "del") v = 0;
    if (key === "del") return Math.floor(v / 10);
    if (key === "00") return v * 100 > 999999999 ? v : v * 100;
    var n = v * 10 + parseInt(key, 10);
    return n > 999999999 ? v : n;
}
function tillText(v, cf) {
    cf = cf || USD;
    var dd = digits(cf), p = Math.pow(10, dd), w = Math.floor(v / p), f = String(v % p);
    while (f.length < dd) f = "0" + f;
    var g = cf.group_separator === undefined ? "," : cf.group_separator;
    var ws = String(w).replace(/\B(?=(\d{3})+(?!\d))/g, g);
    return dd ? ws + (cf.decimal_separator || ".") + f : ws;
}

// Choices for the entry slip. Each is { id, name, left } ("rta" = Ready to Assign).
// Where to take money from first: everyday spending money, then money set aside for true
// expenses, and savings goals last, so the suggestion never raids the emergency fund.
function keep(c) { return c.goal_type === "TBD" || c.goal_target_date ? 2 : c.goal_type === "MF" ? 1 : 0; }

function slipChoices(kind, target, month, n) {
    n = n || 3;
    var gs = groups(month), cats = [];
    gs.forEach(function (g) { if (g.name !== "Credit Card Payments") g.cats.forEach(function (c) { cats.push(c); }); });
    var rta = month ? month.to_be_budgeted : 0;
    var R = { id: "rta", name: "Ready to Assign", left: rta };
    var tid = target ? target.id : "";
    if (kind === "cover" || kind === "fund") {
        var src = cats.filter(function (c) { return c.id !== tid && c.balance > 0 && !(c.goal_under_funded > 0) && !hasDueDay(c); })
                      .sort(function (a, b) { return keep(a) - keep(b) || b.balance - a.balance; }).slice(0, n)
                      .map(function (c) { return { id: c.id, name: c.name, left: c.balance }; });
        if (rta > 0) { if (kind === "fund") src.unshift(R); else src.push(R); }
        return src;
    }
    if (kind === "moveout" || kind === "assign" || kind === "takeback") {
        if (kind === "takeback")
            return cats.filter(function (c) { return c.balance > 0; }).sort(function (a, b) { return keep(a) - keep(b) || b.balance - a.balance; }).slice(0, n + 1)
                       .map(function (c) { return { id: c.id, name: c.name, left: c.balance }; });
        var need = cats.filter(function (c) { return c.id !== tid && (c.balance < 0 || (c.goal_under_funded > 0 && !c.goal_snoozed_at)); })
                       .sort(function (a, b) { return a.balance - b.balance; }).slice(0, n)
                       .map(function (c) { return { id: c.id, name: c.name, left: c.balance, want: c.balance < 0 ? -c.balance : c.goal_under_funded }; });
        if (kind === "moveout") need.unshift(R);
        return need;
    }
    return [];
}

// ================================================================== 1.2: reconcile, new transactions, schedules

// Accounts where the bank shows what you owe as a positive number.
var OWED = { creditCard: 1, lineOfCredit: 1, otherLiability: 1, mortgage: 1, autoLoan: 1, studentLoan: 1,
             personalLoan: 1, medicalDebt: 1, otherDebt: 1 };
function owed(a) { return !!a && !!OWED[a.type]; }
// The bank's balance as YNAB counts it: typed as shown by the bank, a card's "owed" turned negative.
function bankBalance(a, typedMilli) { return owed(a) ? -typedMilli : typedMilli; }
// Reconciling: how far the cleared balance is from the bank's, in YNAB's sign (positive = YNAB is short).
function reconcileDiff(a, bankMilli) { return bankMilli - (a ? a.cleared_balance : 0); }

// Payees for a new transaction: what you've used most lately, the transfer payees for other
// accounts, filtered by what you've typed (any word may start the match).
function payeeChoices(txns, accounts, query, accountId, max) {
    max = max || 8;
    var q = String(query || "").trim().toLowerCase(), seen = {}, out = [];          // keys carry a prefix: "Constructor" is a payee too
    (txns || []).slice().sort(newestFirst).forEach(function (t) {
        var n = t.payee_name;
        if (!n || t.transfer_account_id || /^(Starting Balance|Reconciliation Balance Adjustment)$/.test(n)) return;
        var k = "p:" + n.toLowerCase();
        if (!seen[k]) { seen[k] = { name: n, count: 0, last: t.date, category_id: t.category_id, category_name: t.category_name, amount: t.amount }; out.push(seen[k]); }
        seen[k].count++;
    });
    (accounts || []).forEach(function (a) {
        if (a.closed || a.deleted || a.id === accountId || !a.transfer_payee_id) return;
        out.push({ name: "Transfer : " + a.name, transfer: a.id, payee_id: a.transfer_payee_id, count: 0, last: "" });
    });
    function hit(n) { var l = n.toLowerCase(); return !q || l.indexOf(q) === 0 || l.split(/[\s:&\-]+/).some(function (w) { return w.indexOf(q) === 0; }); }
    var list = out.filter(function (p) { return hit(p.name); });
    list.sort(function (a, b) { return (b.count - a.count) || (b.last < a.last ? -1 : b.last > a.last ? 1 : 0) || (a.name < b.name ? -1 : 1); });
    return list.slice(0, max);
}

// An id YNAB keeps per account to refuse a second copy of the same new transaction (at most 36 characters).
function importId(opId) { return ("RM:" + String(opId).replace(/[^A-Za-z0-9_]/g, "")).slice(0, 36); }

// The date after a scheduled transaction's next one, for "skip" and "enter now".
function nextAfter(s) {
    var after = occurrences(s, addDays(s.date_next, 1), addMonthsDay(s.date_next, 25, dayOf(s.date_next)));
    return after.length ? after[0] : "";
}
function nextFuture(s, todayIso) {
    var x = { date_first: s.date_first || s.date_next, date_next: s.date_next, frequency: s.frequency }, guard = 0;
    var nx = nextAfter(x);
    while (nx && nx <= todayIso && guard++ < 1000) { x.date_next = nx; nx = nextAfter(x); }
    return nx;
}
var FREQS = [["never", "Once"], ["weekly", "Every week"], ["everyOtherWeek", "Every other week"], ["twiceAMonth", "Twice a month"],
             ["every4Weeks", "Every 4 weeks"], ["monthly", "Every month"], ["everyOtherMonth", "Every other month"],
             ["every3Months", "Every 3 months"], ["every4Months", "Every 4 months"], ["twiceAYear", "Twice a year"],
             ["yearly", "Every year"], ["everyOtherYear", "Every other year"], ["daily", "Every day"]];
function freqName(f) { for (var i = 0; i < FREQS.length; i++) if (FREQS[i][0] === f) return FREQS[i][1]; return f || "Once"; }


// ================================================================== reports
// Spending, as the reports count it: money leaving an on-budget account that isn't a transfer to
// another on-budget account, and isn't filed to Ready to Assign. Returned as a positive number.
function onBudgetMap(accounts) { var m = {}; (accounts || []).forEach(function (a) { if (a.on_budget) m[a.id] = true; }); return m; }
function liveSubs(t) { return (t.subtransactions || []).filter(function (x) { return !x.deleted; }); }
function spentOf(t, onb, rta) {
    if (!onb[t.account_id]) return 0;
    var subs = liveSubs(t);
    if (subs.length) return subs.reduce(function (a, x) {
        return a + spentOf({ account_id: t.account_id, amount: x.amount, category_id: x.category_id, transfer_account_id: x.transfer_account_id }, onb, rta);
    }, 0);
    if (t.amount >= 0) return 0;
    if (t.transfer_account_id && onb[t.transfer_account_id]) return 0;
    if (rta && t.category_id === rta) return 0;
    return -t.amount;
}
function incomeOf(t, onb, rta) {
    if (!onb[t.account_id]) return 0;
    var subs = liveSubs(t);
    if (subs.length) return subs.reduce(function (a, x) {
        return a + incomeOf({ account_id: t.account_id, amount: x.amount, category_id: x.category_id, transfer_account_id: x.transfer_account_id }, onb, rta);
    }, 0);
    if (t.amount <= 0 || t.transfer_account_id) return 0;
    return rta && t.category_id && t.category_id !== rta ? 0 : t.amount;
}

// Rain and river: each day's spending falls as rain over the last `n` days; the river is the money in
// checking and cash, run backwards from today's balance.
function rainRiver(txns, accounts, today, n, rta) {
    n = n || 30;
    var onb = onBudgetMap(accounts), river = {}, now = 0, t0 = iso(today);
    (accounts || []).forEach(function (a) {
        if (!a.on_budget || a.closed || a.deleted || KIND[a.type] !== "cash" || a.type === "savings") return;
        river[a.id] = true; now += a.balance;
    });
    var from = addDays(t0, -(n - 1)), byDay = {}, after = {};
    (txns || []).forEach(function (t) {
        if (t.deleted || t.date > t0) return;
        if (t.date >= from) {
            var d = byDay[t.date] = byDay[t.date] || { spent: 0, income: 0 };
            d.spent += spentOf(t, onb, rta); d.income += incomeOf(t, onb, rta);
        }
        if (river[t.account_id]) after[t.date] = (after[t.date] || 0) + t.amount;
    });
    var days = [], bal = now, maxSpent = 0, lo = now, hi = now;
    for (var i = 0; i < n; i++) {
        var d = addDays(t0, -i), x = byDay[d] || { spent: 0, income: 0 };
        days.unshift({ date: d, spent: x.spent, income: x.income, balance: bal });
        if (x.spent > maxSpent) maxSpent = x.spent;
        if (bal < lo) lo = bal; if (bal > hi) hi = bal;
        bal -= after[d] || 0;                      // the balance at the end of the day before
    }
    var total = 0, wet = 0, big = null;
    days.forEach(function (d) { total += d.spent; if (d.spent) wet++; if (!big || d.spent > big.spent) big = d; });
    return { days: days, maxSpent: maxSpent, lo: lo, hi: hi, total: total, dry: n - wet, wettest: big && big.spent ? big : null, start: days[0].balance - 0, now: now };
}

// A year of days: one row a month, one dot a day, its size the day's spending.
function yearOfDays(txns, accounts, today, rta) {
    var onb = onBudgetMap(accounts), by = {}, t0 = iso(today);
    var first = addMonths(monthStart(today), -11);
    (txns || []).forEach(function (t) { if (!t.deleted && t.date >= first && t.date <= t0) by[t.date] = (by[t.date] || 0) + spentOf(t, onb, rta); });
    var rows = [], vals = [];
    for (var m = 0; m < 12; m++) {
        var ms = addMonths(first, m), n = daysInMonth(ms), cells = [];
        for (var d = 1; d <= n; d++) {
            var ds = ms.slice(0, 8) + pad(d), v = by[ds] || 0, future = ds > t0;
            cells.push({ date: ds, spent: v, future: future });
            if (!future && v > 0) vals.push(v);
        }
        rows.push({ month: ms, cells: cells });
    }
    vals.sort(function (a, b) { return a - b; });
    // dots grow with spending up to the 85th percentile, so rent and other big days don't shrink the rest
    var cap = vals.length ? vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.85))] : 0;
    var still = 0, days = 0;
    rows.forEach(function (r) { r.cells.forEach(function (c) { if (c.future) return; days++; if (!c.spent) still++; c.size = cap ? Math.min(1, Math.sqrt(c.spent / cap)) : 0; c.over = c.spent > cap; }); });
    return { rows: rows, cap: cap, still: still, days: days };
}

// Twelve petals: the last twelve months from YNAB's month list (activity, income, assigned).
function petals(monthList, today) {
    var last = monthStart(today), by = {};
    (monthList || []).forEach(function (m) { if (!m.deleted) by[m.month] = m; });
    var out = [], max = 0;
    for (var i = 11; i >= 0; i--) {
        var k = addMonths(last, -i), m = by[k] || {};
        var p = { month: k, spent: Math.max(0, -(m.activity || 0)), income: m.income || 0, assigned: m.budgeted || 0, now: i === 0 };
        out.push(p);
        max = Math.max(max, p.spent, p.income);
    }
    var full = out.filter(function (p) { return !p.now && p.spent; });
    var avg = full.length ? Math.round(full.reduce(function (a, p) { return a + p.spent; }, 0) / full.length) : 0;
    var top = null; full.forEach(function (p) { if (!top || p.spent > top.spent) top = p; });
    var calm = null; full.forEach(function (p) { if (!calm || p.spent < calm.spent) calm = p; });
    return { months: out, max: max, avg: avg, top: top, calm: calm };
}

// Strata: what's owned and owed at each month's end, run backwards from today's balances.
// Layers from the ground up: cash, savings, other assets; below ground: cards, loans, other debts.
var STRATA = [["cash", "Cash"], ["savings", "Savings"], ["assets", "Assets"], ["cards", "Cards"], ["loans", "Loans"], ["debts", "Other debts"]];
function layerOf(a) {
    var k = KIND[a.type] || "tracking";
    if (a.type === "savings") return "savings";
    if (k === "cash") return "cash";
    if (k === "credit") return "cards";
    if (k === "loan") return "loans";
    return a.type === "otherLiability" ? "debts" : "assets";
}
function strata(txns, accounts, today) {
    var t0 = iso(today), now = {}, layer = {};
    STRATA.forEach(function (l) { now[l[0]] = 0; });
    (accounts || []).forEach(function (a) { if (a.deleted) return; layer[a.id] = layerOf(a); now[layer[a.id]] += a.balance; });
    var ends = [];
    for (var i = 11; i >= 0; i--) ends.push(i === 0 ? t0 : addDays(addMonths(monthStart(today), -i + 1), -1));
    var cols = ends.map(function (e) { var c = { date: e }; STRATA.forEach(function (l) { c[l[0]] = now[l[0]]; }); return c; });
    (txns || []).forEach(function (t) {
        if (t.deleted || !layer[t.account_id] || t.date > t0) return;
        cols.forEach(function (c) { if (t.date > c.date) c[layer[t.account_id]] -= t.amount; });
    });
    var up = 0, down = 0;
    cols.forEach(function (c) {
        c.own = c.cash + c.savings + c.assets; c.owe = -(c.cards + c.loans + c.debts); c.net = c.own - c.owe;
        var drawnUp = Math.max(0, c.cash) + Math.max(0, c.savings) + Math.max(0, c.assets);
        var drawnDown = Math.max(0, -c.cards) + Math.max(0, -c.loans) + Math.max(0, -c.debts);
        up = Math.max(up, drawnUp, c.net); down = Math.max(down, drawnDown, -c.net);
    });
    var used = STRATA.filter(function (l) { return cols.some(function (c) { return c[l[0]] !== 0; }); }).map(function (l) { return l[0]; });
    return { cols: cols, up: up, down: down, layers: used, change: cols[cols.length - 1].net - cols[0].net };
}

// Canal map: a month's income, and where it went by group; what wasn't spent stays in the reservoir.
function canal(month) {
    var gs = groups(month).filter(function (g) { return g.name !== "Credit Card Payments"; });
    var flows = [];
    gs.forEach(function (g) {
        var s = 0; g.cats.forEach(function (c) { if (c.activity < 0) s -= c.activity; });
        if (s > 0) flows.push({ name: g.name, amount: s, cats: g.cats.filter(function (c) { return c.activity < 0; }).sort(function (a, b) { return a.activity - b.activity; }).slice(0, 3).map(function (c) { return { name: c.name, amount: -c.activity }; }) });
    });
    flows.sort(function (a, b) { return b.amount - a.amount; });
    var spent = flows.reduce(function (a, f) { return a + f.amount; }, 0), income = month ? month.income || 0 : 0;
    return { income: income, spent: spent, flows: flows, kept: Math.max(0, income - spent), drawn: Math.max(0, spent - income) };
}


// ================================================================== the month's cover
// A few sentences chosen by rule. A month in progress says what needs you first and leaves what's fine
// unsaid; a closed month is told in the past tense. Each line: { parts: [string | { t, c }], kind, cat }
// where c is "red" (wants a decision), "green" (money in or waiting) or "ochre" (a target).
function coverLines(month, o) {
    o = o || {};
    var cf = o.cf, out = [], gs = groups(month), m = function (v) { return money(v, cf, { whole: true }); };
    if (!month) return out;
    var over = [];
    gs.forEach(function (g) { g.cats.forEach(function (c) { if (c.balance < 0) over.push(c); }); });
    over.sort(function (a, b) { return a.balance - b.balance; });
    if (o.closed) {
        var spent = Math.max(0, -(month.activity || 0));
        out.push({ kind: "", parts: [{ t: m(month.income || 0), c: "green" }, " came in and ", m(spent), " went out."] });
        over.slice(0, 2).forEach(function (c) { out.push({ kind: "", parts: [c.name + " ended ", { t: m(-c.balance) + " over", c: "red" }, "."] }); });
        if (over.length > 2) out.push({ kind: "", parts: ["And " + words(over.length - 2).toLowerCase() + " more ended over."] });
        if (!over.length) out.push({ kind: "", parts: ["Every category ended the month above zero."] });
        if (o.still >= 0) out.push({ kind: "", parts: [(o.still === 1 ? "One day" : words(o.still) + " days") + " with nothing spent."] });
        return out;
    }
    if (month.to_be_budgeted > 0) out.push({ kind: "assign", parts: [{ t: m(month.to_be_budgeted), c: "green" }, " is waiting for a job."] });
    else if (month.to_be_budgeted < 0) out.push({ kind: "takeback", parts: ["You’ve assigned ", { t: m(-month.to_be_budgeted), c: "red" }, " more than you have."] });
    over.slice(0, 2).forEach(function (c) { out.push({ kind: "cover", cat: c, parts: [c.name + " ran ", { t: m(-c.balance) + " over", c: "red" }, "."] }); });
    if (over.length > 2) out.push({ kind: "plan", parts: ["And " + words(over.length - 2).toLowerCase() + " more ran over."] });
    if (o.approve > 0) out.push({ kind: "approve", parts: [(o.approve === 1 ? "One purchase" : words(o.approve) + " purchases") + " to look over."] });
    var want = null;
    gs.forEach(function (g) { g.cats.forEach(function (c) { if (c.goal_under_funded > 0 && !c.goal_snoozed_at && c.balance >= 0 && (!want || c.goal_under_funded > want.goal_under_funded)) want = c; }); });
    if (want) out.push({ kind: "fund", cat: want, parts: [want.name + " wants ", { t: m(want.goal_under_funded) + " more", c: "ochre" }, byWhen(want, month.month) + "."] });
    if (!out.length) out.push({ kind: "", parts: ["Nothing needs you this month."] });
    // the everyday group with the most spending: what it has for the days ahead
    var left = o.daysLeft || 0, best = null;
    gs.forEach(function (g) { if (!isBillGroup(g) && g.name !== "Credit Card Payments" && (!best || g.activity < best.activity)) best = g; });
    if (best && left > 0) {
        var have = 0; best.cats.forEach(function (c) { if (c.balance > 0) have += c.balance; });
        out.push({ kind: "plan", parts: [best.name + " has " + m(have) + " for the " + (left === 1 ? "last day." : left + " days ahead.")] });
    }
    return out.slice(0, 5);
}
// plates/captions.json as written by hand: { "12": "…" } or { "1": "…" }; anything else is ignored.
function cleanCaptions(o) {
    var out = {};
    if (!o || typeof o !== "object" || Array.isArray(o)) return out;
    for (var k in o) {
        var n = parseInt(k, 10), v = o[k];
        if (String(n) !== String(k).replace(/^0+(?=\d)/, "") || n < 1 || n > 12 || typeof v !== "string") continue;
        out[pad(n)] = v.slice(0, 300);
    }
    return out;
}
// Days in a month (up to today) with nothing spent; -1 when the lines don't reach back that far.
function stillDays(txns, accounts, isoMonth, today, rta, since) {
    if (!since || isoMonth < since) return -1;
    var onb = onBudgetMap(accounts), t0 = iso(today), n = daysInMonth(isoMonth), wet = {}, count = 0;
    (txns || []).forEach(function (t) { if (!t.deleted && t.date.slice(0, 7) === isoMonth.slice(0, 7) && spentOf(t, onb, rta) > 0) wet[t.date] = true; });
    for (var d = 1; d <= n; d++) { var ds = isoMonth.slice(0, 8) + pad(d); if (ds <= t0 && !wet[ds]) count++; }
    return count;
}

// node: export for tests
// What is still to be split: the amount typed, less every line so far (all in minor units, so it is exact).
function splitLeft(total, lines) {
    var n = total || 0;
    (lines || []).forEach(function (l) { n -= l.cents || 0; });
    return n;
}

if (typeof module !== "undefined") module.exports = {
    money: money, tone: tone, iso: iso, parseIso: parseIso, monthStart: monthStart, addMonths: addMonths,
    monthName: monthName, monthLabel: monthLabel, dayLabel: dayLabel, shortDate: shortDate, clock: clock,
    targetText: targetText, targetStatus: targetStatus, merge: merge, trim: trim, groups: groups,
    planRows: planRows, defaultFolded: defaultFolded, accountGroups: accountGroups, accountRows: accountRows,
    dayRows: dayRows, unapproved: unapproved, forAccount: forAccount, forCategory: forCategory,
    payeeOf: payeeOf, categoryOf: categoryOf, paginate: paginate, pageOf: pageOf,
    cleanToken: cleanToken, tokenLooksRight: tokenLooksRight, ordinal: ordinal,
    daysInMonth: daysInMonth, daysLeft: daysLeft, lastDay: lastDay, longDate: longDate, dayOf: dayOf, num: num,
    isBillGroup: isBillGroup, dueCell: dueCell, perDay: perDay, needsYou: needsYou, nextBill: nextBill,
    registerRows: registerRows, categoryLedger: categoryLedger, yearStrip: yearStrip, till: till, tillText: tillText,
    slipChoices: slipChoices, hasDueDay: hasDueDay, dueDay: dueDay, byWhen: byWhen, isPaid: isPaid, occurrences: occurrences,
    addDays: addDays, owed: owed, bankBalance: bankBalance, reconcileDiff: reconcileDiff, payeeChoices: payeeChoices,
    coverLines: coverLines, stillDays: stillDays, rainRiver: rainRiver, yearOfDays: yearOfDays, petals: petals, strata: strata, canal: canal, spentOf: spentOf, STRATA: STRATA,
    importId: importId, nextAfter: nextAfter, nextFuture: nextFuture, cleanCaptions: cleanCaptions, incomeOf: incomeOf, newestFirst: newestFirst, FREQS: FREQS, freqName: freqName, digits: digits, unit: unit, toMinor: toMinor, toMilli: toMilli, cadenceText: cadenceText, splitLeft: splitLeft
};
