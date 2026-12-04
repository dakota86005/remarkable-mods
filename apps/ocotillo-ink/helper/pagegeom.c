/* See pagegeom.h. Mirrors add_page(), _line_slope() and assign_rows() in lab/ocotillo_index.py. */
#include "pagegeom.h"
#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

static int strip_ch(char ch) { return ch && strchr(".,;:!?()[]\"'", ch) != NULL; }

void oc_norm(const char *s, size_t n, char *out, size_t outsz) {
    size_t a = 0, b = n;
    while (a < b && strip_ch(s[a])) a++;
    while (b > a && strip_ch(s[b - 1])) b--;
    size_t k = 0;
    for (size_t i = a; i < b && k + 1 < outsz; i++) out[k++] = (unsigned char)s[i] < 128 ? (char)tolower((unsigned char)s[i]) : s[i];
    out[k] = 0;
    if (k > 4 && !strcmp(out + k - 3, "ies")) strcpy(out + k - 3, "y");
    else if (k > 4 && out[k - 1] == 's' && strcmp(out + k - 2, "ss") && strcmp(out + k - 2, "is") && strcmp(out + k - 2, "us")) out[k - 1] = 0;
}

static int cmp_d(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }

static void line_box(const rm_line *l, double b[4]) {
    b[0] = b[1] = 1e300; b[2] = b[3] = -1e300;
    for (size_t j = 0; j < l->npts; j++) {
        double x = l->pts[j].x, y = l->pts[j].y;
        if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
    }
}
static double ink_len(const rm_line *l) {
    double L = 0;
    for (size_t j = 1; j < l->npts; j++) L += hypot((double)l->pts[j].x - l->pts[j - 1].x, (double)l->pts[j].y - l->pts[j - 1].y);
    return L;
}
static void grow(double b[4], const double o[4]) {
    if (o[0] < b[0]) b[0] = o[0]; if (o[1] < b[1]) b[1] = o[1]; if (o[2] > b[2]) b[2] = o[2]; if (o[3] > b[3]) b[3] = o[3];
}
/* A visible (non-anchored) stroke on the page, or NULL. */
static const rm_line *visible(const rm_page *pg, oc_sid s) {
    if (!pg) return NULL;
    const rm_line *l = rm_find(pg, s.a, s.c);
    return l && !l->anchored && l->npts ? l : NULL;
}

static double line_slope(const oc_page *p, int rline, double H) {
    double *d = malloc((p->nw + 1) * sizeof *d); size_t nd = 0; const oc_word *prev = NULL;
    for (size_t i = 0; i < p->nw; i++) {
        const oc_word *w = &p->w[i];
        if (w->rline != rline || !w->has_box) continue;
        if (prev) {
            double ax = (prev->box[0] + prev->box[2]) / 2, ay = (prev->box[1] + prev->box[3]) / 2;
            double bx = (w->box[0] + w->box[2]) / 2, by = (w->box[1] + w->box[3]) / 2;
            double dx = bx - ax, dy = by - ay;
            if (dx > H / 2 && fabs(dy) < dx) d[nd++] = dy / dx;
        }
        prev = w;
    }
    double m = 0;
    if (nd) { qsort(d, nd, sizeof *d, cmp_d); m = d[nd / 2]; if (m > .6) m = .6; if (m < -.6) m = -.6; }
    free(d); return m;
}

static void assign_rows(oc_page *p) {
    int maxl = -1;
    for (size_t i = 0; i < p->nw; i++) if (p->w[i].rline > maxl) maxl = p->w[i].rline;
    double *slope = calloc((size_t)maxl + 2, sizeof *slope);
    for (int li = 0; li <= maxl; li++) slope[li] = line_slope(p, li, p->H);
    int row = -1; const oc_word *prev = NULL;
    for (size_t i = 0; i < p->nw; i++) {
        oc_word *w = &p->w[i];
        int nw = prev == NULL || w->rline != prev->rline;
        if (!nw && w->has_box && prev->has_box) {
            const double *b = w->box, *pb = prev->box; double m = slope[w->rline];
            double sb = m * (b[0] + b[2]) / 2, sp = m * (pb[0] + pb[2]) / 2;
            double y0 = b[1] - sb, y1 = b[3] - sb, p0 = pb[1] - sp, p1 = pb[3] - sp;
            double overlap = (y1 < p1 ? y1 : p1) - (y0 > p0 ? y0 : p0);
            double small = (b[3] - b[1]) < (pb[3] - pb[1]) ? (b[3] - b[1]) : (pb[3] - pb[1]);
            if (small == 0) small = 1;
            int tiny = (b[3] - b[1]) < p->H / 3;
            if (b[0] < pb[0] - p->H || (overlap < small / 3 && !tiny)) nw = 1;
        }
        if (nw) row++;
        w->row = row;
        if (w->has_box || prev == NULL || w->rline != prev->rline) prev = w;
    }
    free(slope);
    p->nrows = row + 1;
    p->rowbox = calloc((size_t)p->nrows + 1, sizeof *p->rowbox);
    p->rowhas = calloc((size_t)p->nrows + 1, sizeof *p->rowhas);
    for (size_t i = 0; i < p->nw; i++) {
        oc_word *w = &p->w[i]; if (!w->has_box || w->row < 0) continue;
        if (!p->rowhas[w->row]) { memcpy(p->rowbox[w->row], w->box, sizeof w->box); p->rowhas[w->row] = 1; }
        else grow(p->rowbox[w->row], w->box);
    }
}

/* ---- marks (detect_marks in the prototype) ------------------------------------------------------ */
const char *const OC_MARK_NAMES[] = { "rule", "vrule", "strike", "underline", "overline", "checkbox", "box" };

/* A polyline made of several strokes joined end to start, in order, exactly as the prototype
   concatenates point lists (the jumps between strokes are part of it). */
typedef struct { const rm_page *pg; const int *idx; int n; } poly;
/* All points of a poly, in order, as x,y pairs. Caller frees. */
static double *poly_pts(poly P, size_t *n) {
    size_t tot = 0; for (int s = 0; s < P.n; s++) tot += P.pg->lines[P.idx[s]].npts;
    double *xy = malloc((tot + 1) * 2 * sizeof *xy); *n = 0;
    for (int s = 0; s < P.n; s++) { const rm_line *l = &P.pg->lines[P.idx[s]];
        for (size_t j = 0; j < l->npts; j++) { xy[2 * *n] = l->pts[j].x; xy[2 * *n + 1] = l->pts[j].y; (*n)++; } }
    return xy;
}

static void poly_box(poly P, double b[4]) {
    b[0] = b[1] = 1e300; b[2] = b[3] = -1e300;
    for (int s = 0; s < P.n; s++) { double lb[4]; line_box(&P.pg->lines[P.idx[s]], lb); grow(b, lb); }
}
/* Share of densified ink in the middle of a box: an empty square keeps its ink on the edges. */
static double interior_share(poly P, const double *b) {
    double mx = (b[2] - b[0]) * .22, my = (b[3] - b[1]) * .22; long in = 0, all = 0; size_t np;
    double *xy = poly_pts(P, &np);
    for (size_t j = 1; j < np; j++) {
        double ax = xy[2 * j - 2], ay = xy[2 * j - 1], cx = xy[2 * j], cy = xy[2 * j + 1];
        int n = (int)(hypot(cx - ax, cy - ay) / 2); if (n < 1) n = 1;
        for (int k = 0; k < n; k++) {
            double x = ax + (cx - ax) * k / n, y = ay + (cy - ay) * k / n; all++;
            if (b[0] + mx < x && x < b[2] - mx && b[1] + my < y && y < b[3] - my) in++;
        }
    }
    free(xy);
    return all ? (double)in / all : 0;
}
/* How many of the 4 sides carry ink along at least half their length (10 bins each). */
static int sides_covered(poly P, const double *b) {
    double w = b[2] - b[0], h = b[3] - b[1]; if (w < 1) w = 1; if (h < 1) h = 1;
    unsigned hit[4] = { 0, 0, 0, 0 }; size_t np;
    double *xy = poly_pts(P, &np);
    for (size_t j = 1; j < np; j++) {
        double ax = xy[2 * j - 2], ay = xy[2 * j - 1], cx = xy[2 * j], cy = xy[2 * j + 1];
        int n = (int)(hypot(cx - ax, cy - ay) / 2); if (n < 1) n = 1;
        for (int k = 0; k < n; k++) {
            double x = ax + (cx - ax) * k / n, y = ay + (cy - ay) * k / n;
            int bx = (int)((x - b[0]) / w * 10), by = (int)((y - b[1]) / h * 10);
            if (bx >= 0 && bx < 32) { if (y < b[1] + .2 * h) hit[0] |= 1u << bx; if (y > b[3] - .2 * h) hit[1] |= 1u << bx; }
            if (by >= 0 && by < 32) { if (x < b[0] + .2 * w) hit[2] |= 1u << by; if (x > b[2] - .2 * w) hit[3] |= 1u << by; }
        }
    }
    free(xy);
    int got = 0;
    for (int s = 0; s < 4; s++) got += __builtin_popcount(hit[s]) >= 5;
    return got;
}
static int frame_test(const rm_page *pg, const int *idx, int n, double H, double fb[4]) {
    poly P = { pg, idx, n }; poly_box(P, fb);
    double w = fb[2] - fb[0], h = fb[3] - fb[1];
    if (w < 1 || h < 1) return 0;
    double Pm = 2 * (w + h), FL = 0;
    for (int s = 0; s < n; s++) FL += ink_len(&pg->lines[idx[s]]);
    int square = .3 * H <= w && w <= 1.2 * H && .3 * H <= h && h <= 1.4 * H && .5 < w / h && w / h < 2.0;
    return square && .75 * Pm <= FL && FL <= 2.6 * Pm && sides_covered(P, fb) >= 4;
}

static oc_mark *add_mark(oc_page *p, size_t *cap, int type, const double *b) {
    if (p->nmarks == *cap) { *cap = *cap ? *cap * 2 : 8; p->marks = realloc(p->marks, *cap * sizeof *p->marks); }
    oc_mark *m = &p->marks[p->nmarks++]; memset(m, 0, sizeof *m);
    m->type = type; memcpy(m->box, b, sizeof m->box); m->line = -1; return m;
}
static void mark_word(oc_mark *m, int i) { m->words = realloc(m->words, (m->nwords + 1) * sizeof *m->words); m->words[m->nwords++] = i; }
static void mark_strokes(oc_mark *m, const int *idx, int n) {
    m->strokes = malloc((n + 1) * sizeof *m->strokes); memcpy(m->strokes, idx, n * sizeof *idx); m->nstrokes = n;
}

typedef struct { int *idx; int n; double b[4]; double L; } cluster;

static void detect_marks(oc_page *p, const rm_page *pg) {
    double H = p->H; size_t cap = 0;
    char *used = calloc(pg->nlines + 1, 1);
    for (size_t i = 0; i < p->nw; i++) for (int k = 0; k < p->w[i].ncore; k++) used[p->w[i].core[k]] = 1;
    int *rules = malloc((pg->nlines + 1) * sizeof *rules), nr = 0;
    cluster **cl = malloc((pg->nlines + 1) * sizeof *cl); int nc = 0;
    /* orphans, in page order: long flat strokes are rules, the rest is clustered */
    for (size_t li = 0; li < pg->nlines; li++) {
        const rm_line *l = &pg->lines[li];
        if (used[li] || l->anchored || l->npts < 2) continue;
        double b[4]; line_box(l, b); double w = b[2] - b[0], h = b[3] - b[1], L = ink_len(l);
        if (w > 2.5 * H && h < (.5 * H > .2 * w ? .5 * H : .2 * w) && L < 1.3 * w) { rules[nr++] = (int)li; continue; }
        if (h > 2.5 * H && w < (.5 * H > .2 * h ? .5 * H : .2 * h) && L < 1.3 * h) {
            int one = (int)li; mark_strokes(add_mark(p, &cap, OC_VRULE, b), &one, 1); continue;
        }
        /* single-link clustering on boxes grown by 0.3 H; merged clusters keep the prototype's order */
        cluster *nw = calloc(1, sizeof *nw); nw->idx = malloc(sizeof(int)); nw->idx[0] = (int)li; nw->n = 1;
        memcpy(nw->b, b, sizeof b); nw->L = L;
        int k = 0;
        for (int c = 0; c < nc; c++) {
            cluster *o = cl[c]; const double *cb = o->b;
            if (b[0] - .3 * H < cb[2] && b[2] + .3 * H > cb[0] && b[1] - .3 * H < cb[3] && b[3] + .3 * H > cb[1]) {
                nw->idx = realloc(nw->idx, (nw->n + o->n) * sizeof(int)); memcpy(nw->idx + nw->n, o->idx, o->n * sizeof(int));
                nw->n += o->n; nw->L += o->L; grow(nw->b, o->b); free(o->idx); free(o);
            } else cl[k++] = o;
        }
        nc = k; cl[nc++] = nw;
    }
    oc_word **ws = malloc((p->nw + 1) * sizeof *ws); int nws = 0;
    for (size_t i = 0; i < p->nw; i++) if (p->w[i].has_box) ws[nws++] = &p->w[i];
    for (int r = 0; r < nr; r++) {
        double b[4]; line_box(&pg->lines[rules[r]], b); double x0 = b[0], y0 = b[1], x1 = b[2], y1 = b[3];
        oc_word **over = malloc((nws + 1) * sizeof *over); int no = 0;
        for (int i = 0; i < nws; i++) {
            const double *wb = ws[i]->box;
            if (wb[0] < x1 && wb[2] > x0 && wb[1] - H < y0 && y0 < wb[3] + H) over[no++] = ws[i];
        }
        oc_mark *m;
        if (!no) { m = add_mark(p, &cap, OC_RULE, b); mark_strokes(m, &rules[r], 1); free(over); continue; }
        double mx = -1e300, mn = 1e300, mid = 0; int above = 0, below = 0;
        for (int i = 0; i < no; i++) {
            const double *wb = over[i]->box;
            if (wb[2] > mx) mx = wb[2]; if (wb[0] < mn) mn = wb[0];
            if (wb[3] <= y0 + .2 * H) above = 1; if (wb[1] >= y1 - .2 * H) below = 1;
            mid += (wb[1] + wb[3]) / 2;
        }
        double span = mx - mn; mid /= no;
        if ((above && below) || (x1 - x0) > 3 * (span > H ? span : H)) {
            m = add_mark(p, &cap, OC_RULE, b); mark_strokes(m, &rules[r], 1); free(over); continue;
        }
        int typ = fabs((y0 + y1) / 2 - mid) < .35 * H ? OC_STRIKE : y0 > mid ? OC_UNDERLINE : OC_OVERLINE;
        m = add_mark(p, &cap, typ, b); mark_strokes(m, &rules[r], 1);
        for (int i = 0; i < no; i++)
            if (over[i]->box[0] >= x0 - H && over[i]->box[2] <= x1 + H) mark_word(m, (int)(over[i] - p->w));
        free(over);
    }
    for (int c = 0; c < nc; c++) {
        cluster *C = cl[c]; double x0 = C->b[0], y0 = C->b[1], x1 = C->b[2], y1 = C->b[3], w = x1 - x0, h = y1 - y0;
        if (w < 1 || h < 1) continue;
        double Pm = 2 * (w + h), fb[4]; int tick = -1;
        int framed = frame_test(pg, C->idx, C->n, H, fb);
        if (!framed && C->n > 1) {          /* a tick usually overshoots its box: try without each stroke in turn */
            int *rest = malloc(C->n * sizeof *rest);
            for (int q = 0; q < C->n && !framed; q++) {
                int nrest = 0; for (int r = 0; r < C->n; r++) if (r != q) rest[nrest++] = C->idx[r];
                if (frame_test(pg, rest, nrest, H, fb)) {
                    poly Q = { pg, &C->idx[q], 1 };
                    if (interior_share(Q, fb) > .2) { tick = C->idx[q]; framed = 1; }
                }
            }
            free(rest);
        }
        double cy = framed ? (fb[1] + fb[3]) / 2 : (y0 + y1) / 2, rx = framed ? fb[2] : x1;
        oc_word *first = NULL;
        for (int i = 0; i < nws; i++) {
            const double *wb = ws[i]->box;
            if (wb[0] > rx - 2 && wb[0] < rx + 5 * H && fabs((wb[1] + wb[3]) / 2 - cy) < 1.2 * H)
                if (!first || wb[0] < first->box[0]) first = ws[i];
        }
        if (framed && first) {
            oc_mark *m = add_mark(p, &cap, OC_CHECKBOX, fb); mark_strokes(m, C->idx, C->n);
            m->line = first->row;
            poly A = { pg, C->idx, C->n };
            m->ticked = tick >= 0 || interior_share(A, fb) > .2;
        } else if (w > 2 * H && h > .8 * H && .8 * Pm <= C->L && C->L <= 1.6 * Pm) {
            oc_mark *m = NULL;
            for (int i = 0; i < nws; i++) {
                const double *wb = ws[i]->box;
                if (wb[0] >= x0 - 5 && wb[2] <= x1 + 5 && wb[1] >= y0 - 5 && wb[3] <= y1 + 5) {
                    if (!m) { m = add_mark(p, &cap, OC_BOX, C->b); mark_strokes(m, C->idx, C->n); }
                    mark_word(m, (int)(ws[i] - p->w));
                }
            }
        }
    }
    /* the recogniser turns a drawn checkbox into a glyph token (U+2610..2612): a word, not an orphan */
    for (int i = 0; i < nws; i++) {
        oc_word *w = ws[i];
        if (w->n != 3 || (unsigned char)w->s[0] != 0xE2 || (unsigned char)w->s[1] != 0x98 ||
            (unsigned char)w->s[2] < 0x90 || (unsigned char)w->s[2] > 0x92) continue;
        double bw = w->box[2] - w->box[0], bh = w->box[3] - w->box[1];
        if (bw > 1.2 * H || bh > 1.4 * H) continue;   /* a large frame the recogniser also calls a box */
        oc_mark *m = add_mark(p, &cap, OC_CHECKBOX, w->box); mark_strokes(m, w->core, w->ncore);
        m->line = w->row; m->glyph = 1;
        poly A = { pg, w->core, w->ncore };
        m->ticked = (unsigned char)w->s[2] != 0x90 || interior_share(A, w->box) > .2;
    }
    for (int c = 0; c < nc; c++) { free(cl[c]->idx); free(cl[c]); }
    free(cl); free(rules); free(used); free(ws);
}

int oc_page_build(const char *text, const char *ws, const rm_page *pg, oc_page *out) {
    memset(out, 0, sizeof *out);
    /* words, with their recogniser line */
    size_t cap = 64; out->w = calloc(cap, sizeof *out->w); int line = 0;
    for (const char *p = text ? text : ""; *p;) {
        if (*p == '\n') { line++; p++; continue; }
        if (isspace((unsigned char)*p)) { p++; continue; }
        const char *q = p; while (*q && !isspace((unsigned char)*q)) q++;
        if (out->nw == cap) { cap *= 2; out->w = realloc(out->w, cap * sizeof *out->w); }
        oc_word *w = &out->w[out->nw++]; memset(w, 0, sizeof *w);
        w->s = p; w->n = (size_t)(q - p); w->rline = line; w->row = -1;
        oc_norm(p, w->n, w->norm, sizeof w->norm);
        p = q;
    }
    /* stroke ids: one '|'-terminated entry per word, runs "a:c;n," */
    size_t i = 0;
    for (const char *p = ws ? ws : ""; *p && i < out->nw; i++) {
        const char *bar = strchr(p, '|'); if (!bar) break;
        oc_word *w = &out->w[i]; w->ws = p; w->wsn = (size_t)(bar - p);
        size_t c2 = 8; w->ids = malloc(c2 * sizeof *w->ids); w->order = UINT32_MAX;
        for (const char *q = p; q < bar;) {
            char *e; unsigned long a = strtoul(q, &e, 10); if (*e != ':') break;
            unsigned long c = strtoul(e + 1, &e, 10); if (*e != ';') break;
            unsigned long k = strtoul(e + 1, &e, 10); if (*e != ',') break;
            for (unsigned long j = 0; j < k && j < 100000; j++) {
                if (w->nids == c2) { c2 *= 2; w->ids = realloc(w->ids, c2 * sizeof *w->ids); }
                w->ids[w->nids++] = (oc_sid){ (uint32_t)a, (uint32_t)(c + j) };
            }
            if (k && c < w->order) w->order = (uint32_t)c;
            q = e + 1;
        }
        if (w->order == UINT32_MAX) w->order = 0;
        p = bar + 1;
    }
    /* H: median height of each word's ink (all its visible strokes) */
    double *hs = malloc((out->nw + 1) * sizeof *hs); size_t nh = 0;
    for (i = 0; i < out->nw; i++) {
        oc_word *w = &out->w[i]; double b[4] = { 1e300, 1e300, -1e300, -1e300 }; int any = 0;
        for (size_t k = 0; k < w->nids; k++) {
            out->ids_total++;
            const rm_line *l = pg ? rm_find(pg, w->ids[k].a, w->ids[k].c) : NULL;
            if (!l) { w->missing++; out->ids_missing++; continue; }
            if (l->anchored || !l->npts) continue;
            double lb[4]; line_box(l, lb); grow(b, lb); any = 1;
        }
        if (any) hs[nh++] = b[3] - b[1];
    }
    if (nh) { qsort(hs, nh, sizeof *hs, cmp_d); out->H = hs[nh / 2] > 8 ? hs[nh / 2] : 8; } else out->H = 30;
    free(hs);
    /* each word's own box, with rule-like strokes taken back out */
    double H = out->H;
    for (i = 0; i < out->nw; i++) {
        oc_word *w = &out->w[i]; double b[4] = { 1e300, 1e300, -1e300, -1e300 };
        w->core = malloc((w->nids + 1) * sizeof *w->core);
        for (size_t k = 0; k < w->nids; k++) {
            const rm_line *l = visible(pg, w->ids[k]); if (!l) continue;
            w->found++;
            double lb[4]; line_box(l, lb); double sw = lb[2] - lb[0], sh = lb[3] - lb[1], L = ink_len(l);
            double fh = .5 * H > .2 * sw ? .5 * H : .2 * sw, fv = .5 * H > .2 * sh ? .5 * H : .2 * sh;
            if ((sw > 4 * H && sh < fh && L < 1.3 * sw) || (sh > 4 * H && sw < fv && L < 1.3 * sh)) continue;
            grow(b, lb); w->has_box = 1; w->core[w->ncore++] = (int)(l - pg->lines);
        }
        if (w->has_box) memcpy(w->box, b, sizeof b);
    }
    assign_rows(out);
    if (pg) detect_marks(out, pg);
    return 0;
}

void oc_page_free(oc_page *p) {
    for (size_t i = 0; i < p->nw; i++) { free(p->w[i].ids); free(p->w[i].core); }
    for (size_t i = 0; i < p->nmarks; i++) { free(p->marks[i].words); free(p->marks[i].strokes); }
    free(p->marks);
    free(p->w); free(p->rowbox); free(p->rowhas);
    memset(p, 0, sizeof *p);
}
