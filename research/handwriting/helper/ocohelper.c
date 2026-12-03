/* ocohelper: research prototype of Ocotillo's on-tablet helper (NOT a shipping package).
 *
 *   ocohelper snapshot <live rm-search-index.db> <copy.db>
 *       Copy the native index with the SQLite backup API in small steps (never holds a long lock).
 *   ocohelper dump <page.rm>
 *       Print stroke counts and the CRDT id range of a v6 page.
 *   ocohelper concordance <copy.db> <rm root> <word> [--fuzzy]
 *       Every place <word> was written: one JSON line per hit with the page, the word's position,
 *       its ink bounding box, its line's bounding box and the stroke ids, read from the .rm files
 *       (<rm root>/<entryId>/<pageId>.rm). This is what the ink concordance needs to cut strips.
 *
 * Reads only. The copy is opened with immutable=1 because it is ours; the live file is only ever
 * opened by `snapshot`, read-only.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <time.h>
#include "sqlite3.h"
#include "rmlines.h"

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

/* ---- snapshot ---------------------------------------------------------------------------- */
static int cmd_snapshot(const char *src, const char *dst) {
    sqlite3 *in = NULL, *out = NULL; char uri[4096];
    snprintf(uri, sizeof uri, "file:%s?mode=ro", src);
    if (sqlite3_open_v2(uri, &in, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { fprintf(stderr, "open %s: %s\n", src, sqlite3_errmsg(in)); return 1; }
    if (sqlite3_open(dst, &out) != SQLITE_OK) { fprintf(stderr, "open %s\n", dst); return 1; }
    double t0 = now_ms();
    sqlite3_backup *b = sqlite3_backup_init(out, "main", in, "main");
    if (!b) { fprintf(stderr, "backup: %s\n", sqlite3_errmsg(out)); return 1; }
    int rc, steps = 0;
    do { rc = sqlite3_backup_step(b, 64); steps++; if (rc == SQLITE_BUSY || rc == SQLITE_LOCKED) sqlite3_sleep(20); }
    while (rc == SQLITE_OK || rc == SQLITE_BUSY || rc == SQLITE_LOCKED);
    sqlite3_backup_finish(b);
    printf("{\"snapshot\":\"%s\",\"steps\":%d,\"ms\":%.1f,\"ok\":%s}\n", dst, steps, now_ms() - t0, rc == SQLITE_DONE ? "true" : "false");
    sqlite3_close(in); sqlite3_close(out);
    return rc == SQLITE_DONE ? 0 : 1;
}

/* ---- dump -------------------------------------------------------------------------------- */
static int cmd_dump(const char *path) {
    rm_page pg; double t0 = now_ms();
    if (rm_read_file(path, &pg)) { fprintf(stderr, "%s: %s\n", path, pg.err); return 1; }
    size_t pts = 0, anch = 0; uint32_t lo = 0xffffffff, hi = 0;
    for (size_t i = 0; i < pg.nlines; i++) {
        pts += pg.lines[i].npts; anch += pg.lines[i].anchored;
        if (pg.lines[i].c < lo) lo = pg.lines[i].c; if (pg.lines[i].c > hi) hi = pg.lines[i].c;
    }
    printf("{\"lines\":%zu,\"points\":%zu,\"anchored_lines\":%zu,\"anchored_groups\":%d,\"counter_min\":%u,\"counter_max\":%u,\"ms\":%.2f}\n",
           pg.nlines, pts, anch, pg.ngroups_anchored, pg.nlines ? lo : 0, hi, now_ms() - t0);
    rm_free(&pg); return 0;
}

/* ---- concordance ------------------------------------------------------------------------- */
/* Same rules as norm() in lab/ocotillo_index.py, so the C and Python concordances agree: lowercase,
 * strip .,;:!?()[]"' at both ends (the native tokenizer keeps them, so "troponin," and "troponin" would
 * otherwise differ), then fold simple plurals (-ies -> -y; -s, except -ss -is -us) on words over 4 letters. */
static int strip_ch(char ch) { return ch && strchr(".,;:!?()[]\"'", ch) != NULL; }
static void norm(const char *s, size_t n, char *out, size_t outsz) {
    size_t a = 0, b = n;
    while (a < b && strip_ch(s[a])) a++;
    while (b > a && strip_ch(s[b - 1])) b--;
    size_t k = 0;
    for (size_t i = a; i < b && k + 1 < outsz; i++) out[k++] = (unsigned char)s[i] < 128 ? (char)tolower((unsigned char)s[i]) : s[i];
    out[k] = 0;
    if (k > 4 && !strcmp(out + k - 3, "ies")) { strcpy(out + k - 3, "y"); }
    else if (k > 4 && out[k - 1] == 's' && strcmp(out + k - 2, "ss") && strcmp(out + k - 2, "is") && strcmp(out + k - 2, "us")) out[k - 1] = 0;
}
static int lev(const char *a, const char *b, int cap) {
    size_t n = strlen(a), m = strlen(b); if (n > 63 || m > 63) return cap + 1;
    int d[64], p[64];
    for (size_t j = 0; j <= m; j++) p[j] = (int)j;
    for (size_t i = 1; i <= n; i++) {
        d[0] = (int)i; int best = d[0];
        for (size_t j = 1; j <= m; j++) {
            int c = p[j - 1] + (a[i - 1] != b[j - 1]); if (p[j] + 1 < c) c = p[j] + 1; if (d[j - 1] + 1 < c) c = d[j - 1] + 1;
            d[j] = c; if (c < best) best = c;
        }
        if (best > cap) return cap + 1;
        memcpy(p, d, sizeof(int) * (m + 1));
    }
    return p[m];
}

typedef struct { uint32_t a, c; } sid;
typedef struct { const char *s; size_t n; int line; sid *ids; size_t nids; } word;

/* Split text into whitespace words (with line numbers) and wordStrokes into one id list per word. */
static size_t split_words(const char *text, word **out) {
    size_t cap = 64, n = 0; word *w = malloc(cap * sizeof *w); int line = 0;
    for (const char *p = text; *p;) {
        if (*p == '\n') { line++; p++; continue; }
        if (isspace((unsigned char)*p)) { p++; continue; }
        const char *q = p; while (*q && !isspace((unsigned char)*q)) q++;
        if (n == cap) { cap *= 2; w = realloc(w, cap * sizeof *w); }
        w[n++] = (word){ p, (size_t)(q - p), line, NULL, 0 }; p = q;
    }
    *out = w; return n;
}
static void attach_strokes(const char *ws, word *w, size_t nw) {
    size_t i = 0; const char *p = ws;
    while (p && *p && i < nw) {
        const char *bar = strchr(p, '|'); if (!bar) break;
        size_t cap = 8; w[i].ids = malloc(cap * sizeof(sid));
        for (const char *q = p; q < bar;) {           /* runs "a:c;n," */
            unsigned a, c, k; int used = 0;
            if (sscanf(q, "%u:%u;%u,%n", &a, &c, &k, &used) != 3 || used == 0) break;
            for (unsigned j = 0; j < k; j++) {
                if (w[i].nids == cap) { cap *= 2; w[i].ids = realloc(w[i].ids, cap * sizeof(sid)); }
                w[i].ids[w[i].nids++] = (sid){ a, c + j };
            }
            q += used;
        }
        i++; p = bar + 1;
    }
}
/* Bounding box of a word's resolved, non-anchored strokes. Returns number of strokes found. */
static int word_box(const rm_page *pg, const word *w, float b[4], int *missing) {
    int found = 0; *missing = 0; b[0] = b[1] = 1e30f; b[2] = b[3] = -1e30f;
    for (size_t k = 0; k < w->nids; k++) {
        const rm_line *l = rm_find(pg, w->ids[k].a, w->ids[k].c);
        if (!l) { (*missing)++; continue; }
        if (l->anchored) continue;
        found++;
        for (size_t j = 0; j < l->npts; j++) {
            if (l->pts[j].x < b[0]) b[0] = l->pts[j].x; if (l->pts[j].y < b[1]) b[1] = l->pts[j].y;
            if (l->pts[j].x > b[2]) b[2] = l->pts[j].x; if (l->pts[j].y > b[3]) b[3] = l->pts[j].y;
        }
    }
    return found;
}
static void json_str(const char *s, size_t n) {
    putchar('"');
    for (size_t i = 0; i < n; i++) { unsigned char c = (unsigned char)s[i]; if (c == '"' || c == '\\') { putchar('\\'); putchar(c); } else if (c < 32) printf("\\u%04x", c); else putchar(c); }
    putchar('"');
}

static int cmd_concordance(const char *dbpath, const char *root, const char *term, int fuzzy) {
    sqlite3 *db; char uri[4096], q[256];
    snprintf(uri, sizeof uri, "file:%s?mode=ro&immutable=1", dbpath);
    if (sqlite3_open_v2(uri, &db, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { fprintf(stderr, "open: %s\n", sqlite3_errmsg(db)); return 1; }
    norm(term, strlen(term), q, sizeof q);
    double t0 = now_ms(), t_rm = 0;
    /* exact: let FTS5 prefilter with a prefix query (punctuation-sticky tokens still match the prefix);
       fuzzy: scan every page row (fine for thousands of pages; the derived index replaces this). */
    const char *sql = fuzzy ? "SELECT entryId, pageId, handwrittenText, wordStrokes FROM search WHERE type=1"
                            : "SELECT entryId, pageId, handwrittenText, wordStrokes FROM search WHERE type=1 AND search MATCH ?";
    sqlite3_stmt *st;
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) != SQLITE_OK) { fprintf(stderr, "prepare: %s\n", sqlite3_errmsg(db)); return 1; }
    char match[300]; snprintf(match, sizeof match, "handwrittenText : \"%s\"*", q);
    if (!fuzzy) sqlite3_bind_text(st, 1, match, -1, SQLITE_STATIC);
    int hits = 0, pages = 0;
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char *doc = (const char *)sqlite3_column_text(st, 0), *pid = (const char *)sqlite3_column_text(st, 1);
        const char *text = (const char *)sqlite3_column_text(st, 2), *ws = (const char *)sqlite3_column_text(st, 3);
        if (!text || !ws) continue;
        word *w; size_t nw = split_words(text, &w); attach_strokes(ws, w, nw);
        int any = 0; char nb[256];
        for (size_t i = 0; i < nw; i++) {
            norm(w[i].s, w[i].n, nb, sizeof nb);
            int d = strcmp(nb, q) == 0 ? 0 : (fuzzy && strlen(q) >= 5 ? lev(nb, q, strlen(q) >= 8 ? 2 : 1) : 99);
            if (d > (strlen(q) >= 8 ? 2 : 1)) continue;
            if (!any) {                                   /* load the page's ink once, on first hit */
                any = 1; pages++;
            }
            static rm_page pg; static char loaded[4096];
            char path[4096]; snprintf(path, sizeof path, "%s/%s/%s.rm", root, doc, pid);
            if (strcmp(loaded, path) != 0) {
                if (loaded[0]) rm_free(&pg);
                double t1 = now_ms();
                if (rm_read_file(path, &pg)) { fprintf(stderr, "%s: %s\n", path, pg.err); loaded[0] = 0; continue; }
                t_rm += now_ms() - t1; snprintf(loaded, sizeof loaded, "%s", path);
            }
            float b[4], lb[4] = { 1e30f, 1e30f, -1e30f, -1e30f }; int miss, lmiss;
            int found = word_box(&pg, &w[i], b, &miss);
            for (size_t j = 0; j < nw; j++) if (w[j].line == w[i].line) {
                float wb[4]; if (word_box(&pg, &w[j], wb, &lmiss) == 0) continue;
                if (wb[0] < lb[0]) lb[0] = wb[0]; if (wb[1] < lb[1]) lb[1] = wb[1]; if (wb[2] > lb[2]) lb[2] = wb[2]; if (wb[3] > lb[3]) lb[3] = wb[3];
            }
            printf("{\"doc\":\"%s\",\"page\":\"%s\",\"word\":%zu,\"line\":%d,\"text\":", doc, pid, i, w[i].line);
            json_str(w[i].s, w[i].n);
            printf(",\"distance\":%d,\"strokes\":%zu,\"found\":%d,\"missing\":%d", d, w[i].nids, found, miss);
            if (found) printf(",\"bbox\":[%.1f,%.1f,%.1f,%.1f],\"line_bbox\":[%.1f,%.1f,%.1f,%.1f]", b[0], b[1], b[2], b[3], lb[0], lb[1], lb[2], lb[3]);
            printf(",\"ids\":[");
            for (size_t k = 0; k < w[i].nids; k++) printf("%s\"%u:%u\"", k ? "," : "", w[i].ids[k].a, w[i].ids[k].c);
            printf("]}\n"); hits++;
        }
        for (size_t i = 0; i < nw; i++) free(w[i].ids);
        free(w);
    }
    sqlite3_finalize(st);
    fprintf(stderr, "{\"term\":\"%s\",\"hits\":%d,\"pages\":%d,\"total_ms\":%.2f,\"rm_parse_ms\":%.2f}\n", q, hits, pages, now_ms() - t0, t_rm);
    sqlite3_close(db); return 0;
}

int main(int argc, char **argv) {
    if (argc >= 4 && !strcmp(argv[1], "snapshot")) return cmd_snapshot(argv[2], argv[3]);
    if (argc >= 3 && !strcmp(argv[1], "dump")) return cmd_dump(argv[2]);
    if (argc >= 5 && !strcmp(argv[1], "concordance")) return cmd_concordance(argv[2], argv[3], argv[4], argc >= 6 && !strcmp(argv[5], "--fuzzy"));
    fprintf(stderr, "usage:\n  ocohelper snapshot <live.db> <copy.db>\n  ocohelper dump <page.rm>\n  ocohelper concordance <copy.db> <rm root> <word> [--fuzzy]\n");
    return 2;
}
