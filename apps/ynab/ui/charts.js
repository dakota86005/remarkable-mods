// Drawing for the five reports, on a QML Canvas (Context2D). Each takes the canvas size in pixels,
// the report's numbers from logic.js, and a style: { u (px per design px), ink, g5, g8, label, body,
// head (font families), fmt (milliunits -> short text), water, green, ochre, ochreInk, red }.
.pragma library

var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function monthIdx(isoDate) { return parseInt(isoDate.slice(5, 7), 10) - 1; }
function dayIdx(isoDate) { return parseInt(isoDate.slice(8, 10), 10); }

function label(ctx, st, size, bold) {
    ctx.font = (bold ? "bold " : "500 ") + Math.round(size * st.u) + "px '" + st.label + "'";
}
function body(ctx, st, size, italic) {
    ctx.font = (italic ? "italic " : "") + Math.round(size * st.u) + "px '" + st.body + "'";
}
function text(ctx, s, x, y, align, base) {
    ctx.textAlign = align || "left"; ctx.textBaseline = base || "alphabetic";
    ctx.fillText(s, x, y);
}
function spaced(s) { return String(s).toUpperCase().split("").join(String.fromCharCode(8202)); }
function line(ctx, x1, y1, x2, y2, w, c) {
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.lineWidth = w; ctx.strokeStyle = c; ctx.stroke();
}

// ---------------------------------------------------------------- Rain and river
// Rain falls from the top rule, one column of streaks a day, its depth the day's spending. Below, the
// river: the money in checking and cash at each day's end, its banks drawn as a filled band.
function rainRiver(ctx, w, h, d, st) {
    ctx.clearRect(0, 0, w, h);
    var u = st.u, n = d.days.length, col = w / n;
    var rainH = h * 0.46, riverTop = h * 0.56, riverBot = h - 70 * u;
    line(ctx, 0, 0, w, 0, 2 * u, st.ink);
    // rain: streaks of equal length, more of them on heavier days
    d.days.forEach(function (x, i) {
        if (!x.spent || !d.maxSpent) return;
        var depth = rainH * Math.sqrt(x.spent / d.maxSpent), cx = i * col + col / 2;
        var drops = Math.max(1, Math.round(depth / (34 * u)));
        for (var k = 0; k < drops; k++) {
            var y = 18 * u + k * (depth / drops), jit = ((i * 7 + k * 3) % 5 - 2) * col * 0.08;
            line(ctx, cx + jit, y, cx + jit - 3 * u, y + 20 * u, 3 * u, st.ink);
        }
        if (x === d.wettest) {
            label(ctx, st, 24, true); ctx.fillStyle = st.ink;
            text(ctx, st.fmt(x.spent), Math.min(w - 4, Math.max(4, cx)), 18 * u + depth + 34 * u, cx < 80 * u ? "left" : cx > w - 80 * u ? "right" : "center");
        }
    });
    // the river's band, with its range noted at the left
    var lo = Math.min(0, d.lo), hi = Math.max(0, d.hi), span = Math.max(1, hi - lo);       // zero always inside the band
    function yOf(v) { return riverBot - (v - lo) / span * (riverBot - riverTop); }
    ctx.beginPath();
    d.days.forEach(function (x, i) { var X = i * col + col / 2; if (i === 0) ctx.moveTo(X, yOf(x.balance)); else ctx.lineTo(X, yOf(x.balance)); });
    ctx.lineTo((n - 0.5) * col, riverBot); ctx.lineTo(col / 2, riverBot); ctx.closePath();
    ctx.fillStyle = st.waterLight; ctx.fill();
    ctx.beginPath();
    d.days.forEach(function (x, i) { var X = i * col + col / 2; if (i === 0) ctx.moveTo(X, yOf(x.balance)); else ctx.lineTo(X, yOf(x.balance)); });
    ctx.lineWidth = 5 * u; ctx.strokeStyle = st.water; ctx.stroke();
    if (lo < 0) { line(ctx, 0, yOf(0), w, yOf(0), 2 * u, st.red); label(ctx, st, 22, true); ctx.fillStyle = st.red; text(ctx, "ZERO", 0, yOf(0) - 8 * u); }
    // paydays: a small green spring under the river
    d.days.forEach(function (x, i) {
        if (!x.income) return;
        var X = i * col + col / 2;
        ctx.beginPath(); ctx.arc(X, riverBot + 22 * u, 9 * u, 0, Math.PI * 2); ctx.fillStyle = st.green; ctx.fill();
    });
    line(ctx, 0, riverBot, w, riverBot, 2 * u, st.ink);
    // dates: the 1st of a month, and every fifth day (not crowding a month's name)
    function near(i) { for (var j = i - 2; j <= i + 2; j++) if (d.days[j] && dayIdx(d.days[j].date) === 1) return true; return false; }
    label(ctx, st, 24, false); ctx.fillStyle = st.g5;
    d.days.forEach(function (x, i) {
        var dd = dayIdx(x.date), X = i * col + col / 2;
        if (dd === 1) { label(ctx, st, 24, true); ctx.fillStyle = st.ink; text(ctx, spaced(MON[monthIdx(x.date)]), X, riverBot + 62 * u, "center"); label(ctx, st, 24, false); ctx.fillStyle = st.g5; }
        else if (dd % 5 === 0 && i > 0 && i < n - 1 && !near(i)) text(ctx, "" + dd, X, riverBot + 62 * u, "center");
    });
    // the river's two ends
    body(ctx, st, 34, true); ctx.fillStyle = st.ink;
    var a = d.days[0], z = d.days[n - 1];
    text(ctx, st.fmt(a.balance), col / 2, yOf(a.balance) - 18 * u, "left");
    text(ctx, st.fmt(z.balance), w - col / 2, yOf(z.balance) - 18 * u, "right");
}

// ---------------------------------------------------------------- Strata
// Twelve month-ends. Above the ground line what you own, in layers; below it what you owe.
function strata(ctx, w, h, d, st) {
    ctx.clearRect(0, 0, w, h);
    var u = st.u, n = d.cols.length, left = 24 * u, right = w - 230 * u, col = (right - left) / (n - 1);
    var top = 30 * u, bot = h - 80 * u, scale = (bot - top) / Math.max(1, d.up + d.down), ground = top + d.up * scale;
    function X(i) { return left + i * col; }
    var fills = { cash: st.ink, savings: st.g5, assets: st.g8, cards: st.ochre, loans: st.ochreInk, debts: st.ochreLight };
    var names = { cash: "Cash", savings: "Savings", assets: "Assets", cards: "Cards", loans: "Loans", debts: "Other debts" };
    function band(keys, sign) {
        var base = d.cols.map(function () { return 0; });
        keys.forEach(function (k) {
            if (d.layers.indexOf(k) < 0) return;
            var next = d.cols.map(function (c, i) { return base[i] + Math.max(0, sign * c[k]); });
            ctx.beginPath();
            next.forEach(function (v, i) { var y = ground - sign * v * scale; if (i === 0) ctx.moveTo(X(i), y); else ctx.lineTo(X(i), y); });
            for (var i = n - 1; i >= 0; i--) ctx.lineTo(X(i), ground - sign * base[i] * scale);
            ctx.closePath(); ctx.fillStyle = fills[k]; ctx.fill();
            ctx.strokeStyle = "white"; ctx.lineWidth = 2 * u; ctx.stroke();
            // its name at the right, level with the layer's last thickness
            var mid = ground - sign * (base[n - 1] + next[n - 1]) / 2 * scale, thick = (next[n - 1] - base[n - 1]) * scale;
            if (thick > 14 * u) {
                label(ctx, st, 24, true); ctx.fillStyle = st.ink;
                text(ctx, spaced(names[k]), right + 24 * u, mid - 4 * u, "left", "bottom");
                label(ctx, st, 24, false); ctx.fillStyle = st.g5;
                text(ctx, st.fmt(Math.abs(d.cols[n - 1][k])), right + 24 * u, mid + 4 * u, "left", "top");
            }
            base = next;
        });
    }
    band(["cash", "savings", "assets"], 1);
    band(["cards", "loans", "debts"], -1);
    line(ctx, left, ground, right, ground, 6 * u, st.ink);
    // net worth: a thread across the layers
    ctx.beginPath();
    d.cols.forEach(function (c, i) { var y = ground - c.net * scale; if (i === 0) ctx.moveTo(X(i), y); else ctx.lineTo(X(i), y); });
    ctx.setLineDash([10 * u, 8 * u]); ctx.lineWidth = 4 * u; ctx.strokeStyle = st.red; ctx.stroke(); ctx.setLineDash([]);
    d.cols.forEach(function (c, i) { ctx.beginPath(); ctx.arc(X(i), ground - c.net * scale, 7 * u, 0, Math.PI * 2); ctx.fillStyle = "white"; ctx.fill(); ctx.lineWidth = 3 * u; ctx.strokeStyle = st.red; ctx.stroke(); });
    label(ctx, st, 24, false); ctx.fillStyle = st.g5;
    d.cols.forEach(function (c, i) { text(ctx, spaced(MON[monthIdx(c.date)].charAt(0)), X(i), bot + 50 * u, "center"); });
}

// ---------------------------------------------------------------- Canal map
// The month's income is a reservoir on the left; canals carry what was spent to each group, widest
// first; what wasn't spent flows on into the green basin at the foot.
function canal(ctx, w, h, d, st) {
    ctx.clearRect(0, 0, w, h);
    var u = st.u, total = Math.max(d.income + d.drawn, d.spent + d.kept, 1);
    var resW = 120 * u, resX = 0, endX = w - 420 * u, gap = 18 * u;
    var rows = d.flows.slice(0, 9), rest = d.flows.slice(9);
    if (rest.length) rows.push({ name: rest.length + " more groups", amount: rest.reduce(function (a, f) { return a + f.amount; }, 0), cats: [] });
    if (d.kept) rows.push({ name: "Not spent", amount: d.kept, kept: true, cats: [] });
    var avail = h - 40 * u - gap * (rows.length - 1), minH = 74 * u, k = avail / total;
    for (var pass = 0; pass < 4; pass++) {          // small groups take a fixed slot; the rest share what's left
        var smallN = 0, bigSum = 0;
        rows.forEach(function (r) { if (r.amount * k < minH) smallN++; else bigSum += r.amount; });
        if (!smallN || !bigSum) break;
        k = Math.min(k, (avail - smallN * minH) / bigSum);
    }
    // reservoir: the income, and anything drawn from what was there before
    var y0 = 20 * u, inH = d.income * k, drawnH = d.drawn * k;
    ctx.fillStyle = st.water; ctx.fillRect(resX, y0, resW, inH);
    if (drawnH > 0) { ctx.fillStyle = st.g8; ctx.fillRect(resX, y0 + inH, resW, drawnH); }
    ctx.save(); ctx.translate(resX + resW / 2, y0 + (inH + drawnH) / 2); ctx.rotate(-Math.PI / 2);
    label(ctx, st, 26, true); ctx.fillStyle = "white"; text(ctx, spaced("Came in"), 0, 0, "center", "middle"); ctx.restore();
    // canals
    var srcY = y0, dstY = 20 * u;
    rows.forEach(function (r) {
        var t = r.amount * k, x1 = resX + resW, x2 = endX;
        ctx.beginPath();
        ctx.moveTo(x1, srcY);
        ctx.bezierCurveTo((x1 + x2) / 2, srcY, (x1 + x2) / 2, dstY, x2, dstY);
        ctx.lineTo(x2, dstY + t);
        ctx.bezierCurveTo((x1 + x2) / 2, dstY + t, (x1 + x2) / 2, srcY + t, x1, srcY + t);
        ctx.closePath();
        ctx.fillStyle = r.kept ? st.greenLight : st.waterLight; ctx.fill();
        ctx.fillStyle = r.kept ? st.green : st.water; ctx.fillRect(x2, dstY, 14 * u, Math.max(2 * u, t));
        // the group, its amount, and its biggest categories in small type
        var ly = dstY + Math.max(t, minH) / 2;
        body(ctx, st, 36, false); ctx.fillStyle = st.ink; text(ctx, r.name, x2 + 34 * u, ly - 2 * u, "left", "bottom");
        label(ctx, st, 24, false); ctx.fillStyle = r.kept ? st.green : st.g5;
        var sub = st.fmt(r.amount) + (r.cats && r.cats.length ? "  ·  " + r.cats.map(function (c) { return c.name; }).join(", ") : "");
        ctx.textAlign = "left"; ctx.textBaseline = "top";
        var max = w - x2 - 40 * u, cut = false;
        while (sub.length > 4 && ctx.measureText(sub + (cut ? "…" : "")).width > max) { sub = sub.slice(0, -1); cut = true; }
        ctx.fillText(sub + (cut ? "…" : ""), x2 + 34 * u, ly + 2 * u);
        srcY += t; dstY += Math.max(t, minH) + gap;
    });
}

// ---------------------------------------------------------------- Twelve petals
// A rose of twelve petals, January at the top, clockwise. A petal's length is the month's spending;
// a fine green outline is what came in. This month's petal is drawn open, still growing.
function petals(ctx, w, h, d, st) {
    ctx.clearRect(0, 0, w, h);
    var u = st.u, cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2 - 90 * u, r0 = 40 * u;
    var max = Math.max(1, d.max);
    function petal(i, len, fill, stroke, lw, dash) {
        var a = -Math.PI / 2 + i * Math.PI / 6, half = Math.PI / 6 * 0.42, L = r0 + (R - r0) * Math.sqrt(len / max);
        ctx.beginPath();
        ctx.moveTo(cx + r0 * Math.cos(a - half * 0.6), cy + r0 * Math.sin(a - half * 0.6));
        ctx.quadraticCurveTo(cx + L * 0.75 * Math.cos(a - half), cy + L * 0.75 * Math.sin(a - half), cx + L * Math.cos(a), cy + L * Math.sin(a));
        ctx.quadraticCurveTo(cx + L * 0.75 * Math.cos(a + half), cy + L * 0.75 * Math.sin(a + half), cx + r0 * Math.cos(a + half * 0.6), cy + r0 * Math.sin(a + half * 0.6));
        ctx.closePath();
        if (fill) { ctx.fillStyle = fill; ctx.fill(); }
        if (stroke) { if (dash) ctx.setLineDash([8 * u, 6 * u]); ctx.lineWidth = lw; ctx.strokeStyle = stroke; ctx.stroke(); ctx.setLineDash([]); }
        return L;
    }
    // rings for scale: the average month
    if (d.avg) {
        var ra = r0 + (R - r0) * Math.sqrt(d.avg / max);
        ctx.beginPath(); ctx.arc(cx, cy, ra, 0, Math.PI * 2); ctx.setLineDash([4 * u, 8 * u]); ctx.lineWidth = 2 * u; ctx.strokeStyle = st.g5; ctx.stroke(); ctx.setLineDash([]);
        label(ctx, st, 22, false); ctx.fillStyle = st.g5; text(ctx, spaced("Average") + "  " + st.fmt(d.avg), cx + 10 * u, cy - ra - 10 * u, "left");
    }
    d.months.forEach(function (m) {
        var i = monthIdx(m.month);
        if (m.spent) petal(i, m.spent, m.now ? "white" : (d.top && m.month === d.top.month ? st.ink : st.g5), m.now ? st.ink : null, 3 * u, m.now);
        if (m.income) petal(i, m.income, null, st.green, 3 * u, false);
    });
    ctx.beginPath(); ctx.arc(cx, cy, r0 - 6 * u, 0, Math.PI * 2); ctx.fillStyle = "white"; ctx.fill(); ctx.lineWidth = 2 * u; ctx.strokeStyle = st.ink; ctx.stroke();
    // month names around the rim
    label(ctx, st, 26, true);
    for (var i = 0; i < 12; i++) {
        var a = -Math.PI / 2 + i * Math.PI / 6, rr = R + 50 * u;
        ctx.fillStyle = st.ink;
        text(ctx, spaced(MON[i]), cx + rr * Math.cos(a), cy + rr * Math.sin(a), "center", "middle");
    }
}

// ---------------------------------------------------------------- A year of days
// One row a month, one dot a day; a dot's size is the day's spending. A day with nothing spent is a
// small ring. Days past the cap are ringed twice.
function yearOfDays(ctx, w, h, d, st) {
    ctx.clearRect(0, 0, w, h);
    var u = st.u, labW = 110 * u, cols = 31, cw = (w - labW) / cols, rh = h / 12.6, R = Math.min(cw, rh) * 0.44;
    label(ctx, st, 22, false); ctx.fillStyle = st.g5;
    [1, 10, 20, 31].forEach(function (dd) { text(ctx, "" + dd, labW + (dd - 0.5) * cw, rh * 0.42, "center", "middle"); });
    d.rows.forEach(function (r, ri) {
        var y = rh * (ri + 1.1);
        label(ctx, st, 24, true); ctx.fillStyle = st.ink;
        text(ctx, spaced(MON[monthIdx(r.month)]), 0, y, "left", "middle");
        r.cells.forEach(function (c, ci) {
            if (c.future) return;
            var x = labW + (ci + 0.5) * cw;
            if (!c.spent) {
                ctx.beginPath(); ctx.arc(x, y, R * 0.28, 0, Math.PI * 2); ctx.lineWidth = 1.5 * u; ctx.strokeStyle = st.g8; ctx.stroke();
                return;
            }
            ctx.beginPath(); ctx.arc(x, y, Math.max(R * 0.22, R * c.size), 0, Math.PI * 2); ctx.fillStyle = st.ink; ctx.fill();
            if (c.over) { ctx.beginPath(); ctx.arc(x, y, R * 1.18, 0, Math.PI * 2); ctx.lineWidth = 2 * u; ctx.strokeStyle = st.ink; ctx.stroke(); }
        });
    });
}
