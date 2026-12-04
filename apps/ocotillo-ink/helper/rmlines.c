/* See rmlines.h. Little-endian hosts only (x86-64, aarch64). */
#include "rmlines.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { const uint8_t *p; size_t pos, end; int bad; } rd;

static uint32_t u8(rd *r) { if (r->pos + 1 > r->end) { r->bad = 1; return 0; } return r->p[r->pos++]; }
static uint32_t u16(rd *r) { uint16_t v = 0; if (r->pos + 2 > r->end) { r->bad = 1; return 0; } memcpy(&v, r->p + r->pos, 2); r->pos += 2; return v; }
static uint32_t u32(rd *r) { uint32_t v = 0; if (r->pos + 4 > r->end) { r->bad = 1; return 0; } memcpy(&v, r->p + r->pos, 4); r->pos += 4; return v; }
static float f32(rd *r) { float v = 0; if (r->pos + 4 > r->end) { r->bad = 1; return 0; } memcpy(&v, r->p + r->pos, 4); r->pos += 4; return v; }
static uint64_t varuint(rd *r) {
    uint64_t v = 0; int shift = 0;
    for (;;) { uint32_t b = u8(r); if (r->bad) return 0; v |= (uint64_t)(b & 0x7F) << shift; shift += 7; if (!(b & 0x80) || shift > 63) break; }
    return v;
}
enum { T_ID = 0xF, T_LEN4 = 0xC, T_B8 = 0x8, T_B4 = 0x4, T_B1 = 0x1 };

/* Read a tag and check it is (idx, type). */
static int tag(rd *r, unsigned idx, unsigned type) {
    uint64_t x = varuint(r);
    if (r->bad || (x >> 4) != idx || (x & 0xF) != type) { r->bad = 1; return 0; }
    return 1;
}
/* Is the next tag (idx, type)? Does not consume. */
static int peek(rd *r, unsigned idx, unsigned type) {
    if (r->pos >= r->end) return 0;
    rd s = *r; uint64_t x = varuint(&s);
    return !s.bad && (x >> 4) == idx && (x & 0xF) == type;
}
static void crdt(rd *r, uint32_t *a, uint32_t *c) { *a = u8(r); *c = (uint32_t)varuint(r); }
static void id_at(rd *r, unsigned idx, uint32_t *a, uint32_t *c) { if (tag(r, idx, T_ID)) crdt(r, a, c); }
/* Skip one tagged value of any type. Returns its index, or -1. */
static int skip_any(rd *r) {
    uint64_t x = varuint(r); if (r->bad) return -1;
    switch (x & 0xF) {
    case T_ID: { uint32_t a, c; crdt(r, &a, &c); break; }
    case T_B1: r->pos += 1; break;
    case T_B4: r->pos += 4; break;
    case T_B8: r->pos += 8; break;
    case T_LEN4: { uint32_t n = u32(r); r->pos += n; break; }
    default: r->bad = 1; return -1;
    }
    if (r->pos > r->end) { r->bad = 1; return -1; }
    return (int)(x >> 4);
}

typedef struct { uint32_t a, c; } cid;
typedef struct { cid parent, child; } edge;

static int add_line(rm_page *pg, size_t *cap, const rm_line *l) {
    if (pg->nlines == *cap) {
        size_t n = *cap ? *cap * 2 : 256;
        rm_line *nl = realloc(pg->lines, n * sizeof *nl); if (!nl) return -1;
        pg->lines = nl; *cap = n;
    }
    pg->lines[pg->nlines++] = *l; return 0;
}

int rm_read_file(const char *path, rm_page *pg) {
    memset(pg, 0, sizeof *pg);
    FILE *f = fopen(path, "rb");
    if (!f) { snprintf(pg->err, sizeof pg->err, "cannot open"); return -1; }
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc(sz > 0 ? (size_t)sz : 1);
    if (!buf || fread(buf, 1, (size_t)sz, f) != (size_t)sz) { fclose(f); free(buf); snprintf(pg->err, sizeof pg->err, "read failed"); return -1; }
    fclose(f);
    static const char HDR[] = "reMarkable .lines file, version=6";
    if (sz < 43 || memcmp(buf, HDR, sizeof HDR - 1) != 0) { free(buf); snprintf(pg->err, sizeof pg->err, "not a v6 .rm file"); return -1; }

    size_t cap = 0, ncap = 0, ne = 0, nanch = 0, acap = 0;
    edge *edges = NULL; cid *anch = NULL;
    rd r = { buf, 43, (size_t)sz, 0 };
    while (r.pos + 8 <= (size_t)sz) {
        r.end = (size_t)sz;
        uint32_t len = u32(&r); u8(&r); u8(&r); uint32_t cur = u8(&r), type = u8(&r);
        size_t start = r.pos, end = start + len;
        if (end > (size_t)sz) { snprintf(pg->err, sizeof pg->err, "block overruns file"); break; }
        r.end = end; r.bad = 0;
        if (type == 0x02) {                      /* TreeNodeBlock: a group; tag 7 = anchored to typed text */
            cid node = {0}; id_at(&r, 1, &node.a, &node.c);
            while (!r.bad && r.pos < end) {
                int idx = skip_any(&r);
                if (idx == 7) {
                    if (nanch == acap) { acap = acap ? acap * 2 : 8; cid *n2 = realloc(anch, acap * sizeof *n2); if (!n2) break; anch = n2; }
                    anch[nanch++] = node; break;
                }
            }
        } else if (type == 0x04 || type == 0x05) { /* group item / line item */
            cid parent, item, left, right;
            id_at(&r, 1, &parent.a, &parent.c); id_at(&r, 2, &item.a, &item.c);
            id_at(&r, 3, &left.a, &left.c); id_at(&r, 4, &right.a, &right.c);
            if (tag(&r, 5, T_B4)) u32(&r);       /* deleted_length */
            if (!r.bad && peek(&r, 6, T_LEN4)) {
                tag(&r, 6, T_LEN4); uint32_t sl = u32(&r); size_t send = r.pos + sl;
                if (send > end) { r.bad = 1; }
                else {
                    r.end = send; u8(&r); /* item type */
                    if (type == 0x04) {
                        cid child; id_at(&r, 2, &child.a, &child.c);
                        if (!r.bad) {
                            if (ne == ncap) { ncap = ncap ? ncap * 2 : 16; edge *e2 = realloc(edges, ncap * sizeof *e2); if (!e2) break; edges = e2; }
                            edges[ne++] = (edge){ parent, child };
                        }
                    } else {
                        rm_line l = {0};
                        l.a = item.a; l.c = item.c; l.pa = parent.a; l.pc = parent.c;
                        if (tag(&r, 1, T_B4)) l.tool = u32(&r);
                        if (tag(&r, 2, T_B4)) l.color = u32(&r);
                        if (tag(&r, 3, T_B8)) r.pos += 8;   /* thickness scale */
                        if (tag(&r, 4, T_B4)) f32(&r);     /* starting length */
                        if (tag(&r, 5, T_LEN4)) {
                            uint32_t pl = u32(&r); size_t psz = cur >= 2 ? 14 : 24;
                            size_t n = pl / psz; size_t pend = r.pos + pl;
                            l.pts = malloc((n ? n : 1) * sizeof *l.pts); l.npts = n;
                            for (size_t k = 0; l.pts && k < n && !r.bad; k++) {
                                rm_point *q = &l.pts[k];
                                q->x = f32(&r); q->y = f32(&r);
                                if (cur >= 2) { q->speed = u16(&r); q->width = u16(&r); q->direction = u8(&r); q->pressure = u8(&r); }
                                else { q->speed = (uint16_t)(f32(&r) * 4); f32(&r); q->width = (uint16_t)(f32(&r) * 4); q->pressure = (uint8_t)(f32(&r) * 255); }
                            }
                            r.pos = pend;
                        }
                        if (!r.bad && l.pts) { if (add_line(pg, &cap, &l)) break; } else free(l.pts);
                    }
                }
            }
        }
        r.pos = end;                              /* every block is skipped to its declared end */
    }
    /* propagate "anchored" from anchored groups to their descendants, then to lines */
    int changed = 1;
    while (changed && nanch) {
        changed = 0;
        for (size_t i = 0; i < ne; i++) {
            int pin = 0, cin = 0;
            for (size_t j = 0; j < nanch; j++) {
                if (anch[j].a == edges[i].parent.a && anch[j].c == edges[i].parent.c) pin = 1;
                if (anch[j].a == edges[i].child.a && anch[j].c == edges[i].child.c) cin = 1;
            }
            if (pin && !cin) {
                if (nanch == acap) { acap *= 2; cid *n2 = realloc(anch, acap * sizeof *n2); if (!n2) break; anch = n2; }
                anch[nanch++] = edges[i].child; changed = 1;
            }
        }
    }
    for (size_t i = 0; i < pg->nlines; i++)
        for (size_t j = 0; j < nanch; j++)
            if (anch[j].a == pg->lines[i].pa && anch[j].c == pg->lines[i].pc) { pg->lines[i].anchored = 1; break; }
    pg->ngroups_anchored = (int)nanch;
    free(edges); free(anch); free(buf);
    return pg->err[0] ? -1 : 0;
}

void rm_free(rm_page *pg) {
    for (size_t i = 0; i < pg->nlines; i++) free(pg->lines[i].pts);
    free(pg->lines); memset(pg, 0, sizeof *pg);
}

const rm_line *rm_find(const rm_page *pg, uint32_t a, uint32_t c) {
    for (size_t i = 0; i < pg->nlines; i++) if (pg->lines[i].a == a && pg->lines[i].c == c) return &pg->lines[i];
    return NULL;
}
