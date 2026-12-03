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
        for (size_t k = 0; k < w->nids; k++) {
            const rm_line *l = visible(pg, w->ids[k]); if (!l) continue;
            w->found++;
            double lb[4]; line_box(l, lb); double sw = lb[2] - lb[0], sh = lb[3] - lb[1], L = ink_len(l);
            double fh = .5 * H > .2 * sw ? .5 * H : .2 * sw, fv = .5 * H > .2 * sh ? .5 * H : .2 * sh;
            if ((sw > 4 * H && sh < fh && L < 1.3 * sw) || (sh > 4 * H && sw < fv && L < 1.3 * sh)) continue;
            grow(b, lb); w->has_box = 1;
        }
        if (w->has_box) memcpy(w->box, b, sizeof b);
    }
    assign_rows(out);
    return 0;
}

void oc_page_free(oc_page *p) {
    for (size_t i = 0; i < p->nw; i++) free(p->w[i].ids);
    free(p->w); free(p->rowbox); free(p->rowhas);
    memset(p, 0, sizeof *p);
}
