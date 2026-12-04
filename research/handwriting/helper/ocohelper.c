/* ocohelper: research prototype of Ocotillo's on-tablet helper (NOT a shipping package).
 *
 *   ocohelper snapshot <live rm-search-index.db> <copy.db>
 *       Copy the native index with the SQLite backup API in small steps (never holds a long lock).
 *   ocohelper dump <page.rm>
 *       Print stroke counts and the CRDT id range of a v6 page.
 *   ocohelper concordance <copy.db> <rm root> <word> [--fuzzy]
 *       Straight from the copy and the .rm files, no derived index: one JSON line per place <word> was
 *       written, with its ink box, its written row's box, KWIC context and stroke ids.
 *   ocohelper build <copy.db> <rm root> <derived.db>
 *       Build or update Ocotillo's own index: clean words with ink boxes, written rows, a vocabulary
 *       and a trigram index over it for fuzzy lookup. Incremental: a page is redone only when its text,
 *       its stroke ids or its .rm file changed.
 *   ocohelper q <derived.db> [--rm <rm root>] <verb> [args...]
 *       Run one query the way the UI would: status | concordance <word> [fuzzy] | search <words...>
 *       [fuzzy] | page <pageId> | contents | loose_ends [all] | strip <pageId> <row> (needs --rm: the
 *       ink of one written row, simplified, for drawing a cutting) | related <pageId> [k] | concept
 *       <written form...> | errata (see links.c) | unread (inked pages the recogniser has not read) |
 *       register [<letter>|all] (the back-of-book index, see register.c).
 *       One JSON line per result.
 *       $OCO_LEXICON names the concept lexicon used by build (format: ../linking/data/lexicon.txt);
 *       $OCO_COMMON an everyday-English word list (word<TAB>Zipf) the Register weighs words against.
 *   ocohelper serve <socket>          (also: AppLoad starts it as backend/entry <socket>)
 *       AppLoad backend. Request (type 1): "<id>\n<verb>\n<arg>...". Replies: type 2 "<id>\n<json>"
 *       per result, then type 3 "<id>\n<exit code>". Extra verb: refresh (snapshot + build).
 *       Paths: $OCO_XOCHITL (default /home/root/.local/share/remarkable/xochitl) for the live index and
 *       the .rm files; $OCO_STATE (default /home/root/.local/share/ocotillo/ink) for our copy and index.
 *
 * Reads only, as far as xochitl's data goes: the live file is only ever opened read-only by the backup
 * API; the copy is opened with immutable=1; the .rm files are read into memory. All writes go to
 * Ocotillo's own state directory.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#include "sqlite3.h"
#include "rmlines.h"
#include "pagegeom.h"
#include "jsonl.h"
#include "links.h"
#include "register.h"

/* The concept lexicon (see links.c): $OCO_LEXICON; when serving, else <state>/lexicon.txt, else lexicon.txt beside the binary. */
static const char *g_lexicon = NULL;
/* Everyday English for the Register (see register.c): $OCO_COMMON, else common-en.txt in the same places. */
static const char *g_common = NULL;
/* What you told Ocotillo: pairs of pages marked "not related". Kept in its own file (yours.db, beside the
   index or $OCO_YOURS), because the derived index is only a cache and is dropped when its schema changes. */
static char g_yours[4200];
static char g_self_dir[4096];

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

/* ---- snapshot ---------------------------------------------------------------------------------- */
static int snapshot(const char *src, const char *dst, int *steps_out, double *ms_out) {
    sqlite3 *in = NULL, *out = NULL; char uri[4096];
    snprintf(uri, sizeof uri, "file:%s?mode=ro", src);
    if (sqlite3_open_v2(uri, &in, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { sqlite3_close(in); return 1; }
    if (sqlite3_open(dst, &out) != SQLITE_OK) { sqlite3_close(in); sqlite3_close(out); return 1; }
    double t0 = now_ms();
    sqlite3_backup *b = sqlite3_backup_init(out, "main", in, "main");
    if (!b) { sqlite3_close(in); sqlite3_close(out); return 1; }
    int rc, steps = 0;
    do { rc = sqlite3_backup_step(b, 64); steps++; if (rc == SQLITE_BUSY || rc == SQLITE_LOCKED) sqlite3_sleep(20); }
    while (rc == SQLITE_OK || rc == SQLITE_BUSY || rc == SQLITE_LOCKED);
    sqlite3_backup_finish(b);
    if (steps_out) *steps_out = steps;
    if (ms_out) *ms_out = now_ms() - t0;
    sqlite3_close(in); sqlite3_close(out);
    return rc == SQLITE_DONE ? 0 : 1;
}
static int cmd_snapshot(const char *src, const char *dst) {
    int steps = 0; double ms = 0; int rc = snapshot(src, dst, &steps, &ms);
    printf("{\"snapshot\":\"%s\",\"steps\":%d,\"ms\":%.1f,\"ok\":%s}\n", dst, steps, ms, rc ? "false" : "true");
    return rc;
}

/* ---- dump -------------------------------------------------------------------------------------- */
static int cmd_dump(const char *path) {
    rm_page pg; double t0 = now_ms();
    if (rm_read_file(path, &pg)) { fprintf(stderr, "%s: %s\n", path, pg.err); return 1; }
    size_t pts = 0, anch = 0; uint32_t lo = 0xffffffff, hi = 0;
    for (size_t i = 0; i < pg.nlines; i++) {
        pts += pg.lines[i].npts; anch += pg.lines[i].anchored;
        if (pg.lines[i].c < lo) lo = pg.lines[i].c;
        if (pg.lines[i].c > hi) hi = pg.lines[i].c;
    }
    printf("{\"lines\":%zu,\"points\":%zu,\"anchored_lines\":%zu,\"anchored_groups\":%d,\"counter_min\":%u,\"counter_max\":%u,\"ms\":%.2f}\n",
           pg.nlines, pts, anch, pg.ngroups_anchored, pg.nlines ? lo : 0, hi, now_ms() - t0);
    rm_free(&pg); return 0;
}

/* ---- shared matching rules --------------------------------------------------------------------- */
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
/* Fuzzy only for words of 5+ letters: one edit, two from 8 letters (same rule as the Python prototype). */
static int fuzzy_cap(const char *q) { size_t L = strlen(q); return L >= 8 ? 2 : L >= 5 ? 1 : 0; }

/* KWIC: up to 5 words either side within the written row. */
static void kwic(sb *b, const oc_page *p, size_t i) {
    const oc_word *w = &p->w[i]; size_t idx[512]; size_t n = 0, k = 0;
    for (size_t j = 0; j < p->nw && n < 512; j++) if (p->w[j].row == w->row) { if (j == i) k = n; idx[n++] = j; }
    sb l = { 0 }, r = { 0 };
    for (size_t j = k >= 5 ? k - 5 : 0; j < k; j++) { if (l.n) sb_put(&l, " ", 1); sb_put(&l, p->w[idx[j]].s, p->w[idx[j]].n); }
    for (size_t j = k + 1; j < n && j <= k + 5; j++) { if (r.n) sb_put(&r, " ", 1); sb_put(&r, p->w[idx[j]].s, p->w[idx[j]].n); }
    sb_put(b, ",\"left\":", 8); sb_json(b, l.s ? l.s : "", l.n);
    sb_put(b, ",\"right\":", 9); sb_json(b, r.s ? r.s : "", r.n);
    free(l.s); free(r.s);
}

/* ---- concordance straight from the sources (no derived index) ---------------------------------- */
static int cmd_concordance(const char *dbpath, const char *root, const char *term, int fuzzy) {
    sqlite3 *db; char uri[4096], q[96];
    snprintf(uri, sizeof uri, "file:%s?mode=ro&immutable=1", dbpath);
    if (sqlite3_open_v2(uri, &db, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { fprintf(stderr, "open: %s\n", sqlite3_errmsg(db)); return 1; }
    oc_norm(term, strlen(term), q, sizeof q);
    double t0 = now_ms(), t_rm = 0;
    /* exact: FTS5 prefilters with a prefix query (punctuation-sticky tokens still match the prefix);
       fuzzy: every page row (fine for thousands of pages; the derived index replaces this). */
    const char *sql = fuzzy ? "SELECT entryId, pageId, handwrittenText, wordStrokes FROM search WHERE type=1"
                            : "SELECT entryId, pageId, handwrittenText, wordStrokes FROM search WHERE type=1 AND search MATCH ?";
    sqlite3_stmt *st;
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) != SQLITE_OK) { fprintf(stderr, "prepare: %s\n", sqlite3_errmsg(db)); return 1; }
    char match[300]; snprintf(match, sizeof match, "handwrittenText : \"%s\"*", q);
    if (!fuzzy) sqlite3_bind_text(st, 1, match, -1, SQLITE_STATIC);
    int hits = 0, pages = 0, cap = fuzzy ? fuzzy_cap(q) : 0; sb b = { 0 }; sink out = { out_stdout, NULL };
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char *doc = (const char *)sqlite3_column_text(st, 0), *pid = (const char *)sqlite3_column_text(st, 1);
        const char *text = (const char *)sqlite3_column_text(st, 2), *ws = (const char *)sqlite3_column_text(st, 3);
        if (!text || !ws) continue;
        /* cheap text-only pass first: is the word on this page at all? */
        oc_page p; oc_page_build(text, ws, NULL, &p); int any = 0;
        for (size_t i = 0; i < p.nw && !any; i++) any = !strcmp(p.w[i].norm, q) || (cap && lev(p.w[i].norm, q, cap) <= cap);
        oc_page_free(&p);
        if (!any) continue;
        pages++;
        char path[4096]; snprintf(path, sizeof path, "%s/%s/%s.rm", root, doc, pid);
        rm_page pg; double t1 = now_ms(); int have = rm_read_file(path, &pg) == 0; t_rm += now_ms() - t1;
        if (!have) fprintf(stderr, "%s: %s\n", path, pg.err);
        oc_page_build(text, ws, have ? &pg : NULL, &p);
        for (size_t i = 0; i < p.nw; i++) {
            const oc_word *w = &p.w[i];
            int d = !strcmp(w->norm, q) ? 0 : cap ? lev(w->norm, q, cap) : 99;
            if (d > cap) continue;
            sb_printf(&b, "{\"doc\":\"%s\",\"page\":\"%s\",\"word\":%zu,\"line\":%d,\"rline\":%d,\"text\":", doc, pid, i, w->row, w->rline);
            sb_json(&b, w->s, w->n);
            sb_printf(&b, ",\"distance\":%d,\"strokes\":%zu,\"found\":%d,\"missing\":%d", d, w->nids, w->found, w->missing);
            if (w->has_box) { sb_box(&b, "bbox", w->box); if (w->row >= 0 && p.rowhas[w->row]) sb_box(&b, "line_bbox", p.rowbox[w->row]); }
            kwic(&b, &p, i);
            sb_put(&b, ",\"ids\":", 7); sb_json(&b, w->ws ? w->ws : "", w->wsn);
            sb_put(&b, "}", 1); emit(&out, &b); hits++;
        }
        oc_page_free(&p);
        if (have) rm_free(&pg);
    }
    sqlite3_finalize(st);
    fprintf(stderr, "{\"term\":\"%s\",\"hits\":%d,\"pages\":%d,\"total_ms\":%.2f,\"rm_parse_ms\":%.2f}\n", q, hits, pages, now_ms() - t0, t_rm);
    free(b.s); sqlite3_close(db); return 0;
}

/* ---- the derived index ------------------------------------------------------------------------- */
#define SCHEMA_VERSION 11
static const char *SCHEMA =
    "PRAGMA journal_mode=WAL;"
    "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);"
    "CREATE TABLE IF NOT EXISTS pages(pid INTEGER PRIMARY KEY, page TEXT UNIQUE NOT NULL, doc TEXT NOT NULL, hash TEXT NOT NULL,"
    "  H REAL, nwords INT, nrows INT, ids_total INT, ids_missing INT, has_ink INT, n INT, modified INT);"
    "CREATE INDEX IF NOT EXISTS pages_doc ON pages(doc);"
    "CREATE TABLE IF NOT EXISTS docs(doc TEXT PRIMARY KEY, title TEXT, modified INT, hash TEXT);"
    "CREATE TABLE IF NOT EXISTS words(pid INT NOT NULL, i INT NOT NULL, rline INT, row INT, text TEXT, norm TEXT,"
    "  x0 REAL, y0 REAL, x1 REAL, y1 REAL, found INT, missing INT, ord INT, ids TEXT, PRIMARY KEY(pid, i)) WITHOUT ROWID;"
    "CREATE INDEX IF NOT EXISTS words_norm ON words(norm);"
    "CREATE TABLE IF NOT EXISTS rows(pid INT NOT NULL, row INT NOT NULL, x0 REAL, y0 REAL, x1 REAL, y1 REAL, text TEXT,"
    "  heading INT DEFAULT 0, PRIMARY KEY(pid, row)) WITHOUT ROWID;"
    "CREATE TABLE IF NOT EXISTS marks(pid INT NOT NULL, k INT NOT NULL, type TEXT, x0 REAL, y0 REAL, x1 REAL, y1 REAL,"
    "  line INT, ticked INT, glyph INT, done INT, words TEXT, strokes TEXT, PRIMARY KEY(pid, k)) WITHOUT ROWID;"
    "CREATE INDEX IF NOT EXISTS marks_type ON marks(type, done);"
    "CREATE TABLE IF NOT EXISTS vocab(id INTEGER PRIMARY KEY, t TEXT UNIQUE, df INT, cf INT);"
    "CREATE VIRTUAL TABLE IF NOT EXISTS vocab_tri USING fts5(t, content='vocab', content_rowid='id', tokenize='trigram', detail='none');"
    "CREATE TABLE IF NOT EXISTS docscan(doc TEXT PRIMARY KEY, hash TEXT) WITHOUT ROWID;"
    "CREATE TABLE IF NOT EXISTS unread(doc TEXT NOT NULL, page TEXT NOT NULL, n INT, title TEXT, modified INT, strokes INT,"
    "  PRIMARY KEY(doc, page)) WITHOUT ROWID;";

static int exec(sqlite3 *db, const char *sql) {
    char *err = NULL;
    if (sqlite3_exec(db, sql, NULL, NULL, &err) != SQLITE_OK) { fprintf(stderr, "sql: %s\n", err ? err : "?"); sqlite3_free(err); return 1; }
    return 0;
}
static int open_derived(const char *path, sqlite3 **db) {
    if (sqlite3_open(path, db) != SQLITE_OK) { fprintf(stderr, "open %s: %s\n", path, sqlite3_errmsg(*db)); return 1; }
    sqlite3_busy_timeout(*db, 2000);
    /* an index written by an older helper is dropped and rebuilt: it is only a cache of the sources */
    sqlite3_stmt *v; int cur = -1;
    if (sqlite3_prepare_v2(*db, "SELECT v FROM meta WHERE k='schema'", -1, &v, NULL) == SQLITE_OK) {
        cur = sqlite3_step(v) == SQLITE_ROW ? sqlite3_column_int(v, 0) : 0; sqlite3_finalize(v);
    }
    if (cur >= 0 && cur != SCHEMA_VERSION)
        exec(*db, "DROP TABLE IF EXISTS unread; DROP TABLE IF EXISTS docscan; DROP TABLE IF EXISTS vocab_tri; DROP TABLE IF EXISTS vocab; DROP TABLE IF EXISTS marks; DROP TABLE IF EXISTS rows;"
                  "DROP TABLE IF EXISTS words; DROP TABLE IF EXISTS pages; DROP TABLE IF EXISTS docs; DROP TABLE IF EXISTS meta;"),
        exec(*db, OC_LINKS_DROP), exec(*db, OC_REG_DROP);
    return exec(*db, SCHEMA) || exec(*db, OC_LINKS_SCHEMA) || exec(*db, OC_REG_SCHEMA);
}
#define YOURS_TABLE "unlinked(a TEXT, b TEXT, at INT, PRIMARY KEY(a, b)) WITHOUT ROWID"
#define TIDES_TABLE "tides(page TEXT NOT NULL, upto INT NOT NULL, at INT NOT NULL, n INT, PRIMARY KEY(page, upto)) WITHOUT ROWID"
static void attach_yours(sqlite3 *db, int ro) {    /* related() reads yours.unlinked when it is there */
    if (!g_yours[0] || (ro && access(g_yours, R_OK) != 0)) return;
    char *sql = ro ? sqlite3_mprintf("ATTACH 'file:%q?mode=ro' AS yours", g_yours) : sqlite3_mprintf("ATTACH %Q AS yours", g_yours);
    if (sqlite3_exec(db, sql, NULL, NULL, NULL) == SQLITE_OK && !ro)
        exec(db, "CREATE TABLE IF NOT EXISTS yours." YOURS_TABLE "; CREATE TABLE IF NOT EXISTS yours." TIDES_TABLE ";");
    sqlite3_free(sql);
}
/* unlink A B / relink A B: mark two pages "not related", or take the mark back. Its own connection, so it
   also works beside a read-only query connection. */
static int q_unlink(const char *a, const char *b, int on, sink *out) {
    if (!g_yours[0] || !strcmp(a, b)) return 2;
    if (strcmp(a, b) > 0) { const char *t = a; a = b; b = t; }
    sqlite3 *y; if (sqlite3_open(g_yours, &y) != SQLITE_OK) { sqlite3_close(y); return 1; }
    sqlite3_busy_timeout(y, 2000);
    int rc = exec(y, "CREATE TABLE IF NOT EXISTS " YOURS_TABLE ";");
    sqlite3_stmt *st;
    if (!rc && sqlite3_prepare_v2(y, on ? "INSERT OR REPLACE INTO unlinked VALUES(?1, ?2, strftime('%s','now'))"
                                        : "DELETE FROM unlinked WHERE a=?1 AND b=?2", -1, &st, NULL) == SQLITE_OK) {
        sqlite3_bind_text(st, 1, a, -1, SQLITE_STATIC); sqlite3_bind_text(st, 2, b, -1, SQLITE_STATIC);
        rc = sqlite3_step(st) == SQLITE_DONE ? 0 : 1; sqlite3_finalize(st);
    } else rc = 1;
    int n = 0;
    if (!rc && sqlite3_prepare_v2(y, "SELECT count(*) FROM unlinked", -1, &st, NULL) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) n = sqlite3_column_int(st, 0); sqlite3_finalize(st);
    }
    sqlite3_close(y);
    if (rc) return 1;
    sb o = { 0 }; sb_printf(&o, "{\"unlinked\":%s,\"pairs\":%d}", on ? "true" : "false", n); emit(out, &o); free(o.s);
    return 0;
}
static uint64_t fnv(uint64_t h, const void *p, size_t n) {
    const unsigned char *s = p; for (size_t i = 0; i < n; i++) { h ^= s[i]; h *= 1099511628211ULL; } return h;
}
static void meta_set(sqlite3 *db, const char *k, const char *v) {
    sqlite3_stmt *st; sqlite3_prepare_v2(db, "INSERT INTO meta(k,v) VALUES(?1,?2) ON CONFLICT(k) DO UPDATE SET v=excluded.v", -1, &st, NULL);
    sqlite3_bind_text(st, 1, k, -1, SQLITE_STATIC); sqlite3_bind_text(st, 2, v, -1, SQLITE_TRANSIENT);
    sqlite3_step(st); sqlite3_finalize(st);
}

/* ---- notebook names and page numbers, from xochitl's own .metadata and .content (read only) --------- */
static char *slurp(const char *path, size_t *n) {
    FILE *f = fopen(path, "rb"); if (!f) return NULL;
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    if (sz < 0 || sz > (64 << 20)) { fclose(f); return NULL; }
    char *b = malloc((size_t)sz + 1); if (!b) { fclose(f); return NULL; }
    size_t got = fread(b, 1, (size_t)sz, f); fclose(f); b[got] = 0; if (n) *n = got; return b;
}
static size_t utf8_put(char *o, unsigned cp) {
    if (cp < 0x80) { o[0] = (char)cp; return 1; }
    if (cp < 0x800) { o[0] = (char)(0xC0 | cp >> 6); o[1] = (char)(0x80 | (cp & 63)); return 2; }
    if (cp < 0x10000) { o[0] = (char)(0xE0 | cp >> 12); o[1] = (char)(0x80 | (cp >> 6 & 63)); o[2] = (char)(0x80 | (cp & 63)); return 3; }
    o[0] = (char)(0xF0 | cp >> 18); o[1] = (char)(0x80 | (cp >> 12 & 63)); o[2] = (char)(0x80 | (cp >> 6 & 63)); o[3] = (char)(0x80 | (cp & 63)); return 4;
}
/* The string value of "key" (first occurrence), with JSON escapes decoded (\uXXXX and surrogate pairs included). */
static int json_value(const char *buf, const char *key, char *out, size_t outsz) {
    char pat[64]; snprintf(pat, sizeof pat, "\"%s\"", key);
    const char *p = strstr(buf, pat); if (!p) return 0;
    p += strlen(pat); while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r' || *p == ':') p++;
    if (*p != '"') return 0;
    size_t k = 0;
    for (p++; *p && *p != '"' && k + 5 < outsz; p++) {
        if (*p != '\\' || !p[1]) { out[k++] = *p; continue; }
        p++;
        switch (*p) {
        case 'n': out[k++] = '\n'; break; case 't': out[k++] = '\t'; break; case 'r': out[k++] = '\r'; break;
        case 'b': out[k++] = '\b'; break; case 'f': out[k++] = '\f'; break;
        case 'u': {
            unsigned cp = 0; if (sscanf(p + 1, "%4x", &cp) != 1) break; p += 4;
            if (cp >= 0xD800 && cp < 0xDC00 && p[1] == '\\' && p[2] == 'u') {
                unsigned lo = 0; if (sscanf(p + 3, "%4x", &lo) == 1 && lo >= 0xDC00 && lo < 0xE000) { cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00); p += 6; }
            }
            k += utf8_put(out + k, cp); break;
        }
        default: out[k++] = *p;
        }
    }
    out[k] = 0; return 1;
}
/* Page ids in reading order: each object in cPages.pages (format 2), skipping pages marked deleted, with
   its "modifed" time in ms when present (else 0); else the "pages" list of format 1. Returns how many were
   found; ids is a malloc'd array of 37-byte strings, times (if not NULL) a malloc'd array of ms. */
static long long num_value(const char *v) {                 /* "123" or 123 */
    while (*v == ' ' || *v == ':' || *v == '\t' || *v == '\n' || *v == '\r') v++;
    if (*v == '"') v++;
    return atoll(v);
}
static int content_pages_t(const char *buf, char (**ids)[37], long long **times) {
    int n = 0, cap = 64; *ids = malloc(cap * sizeof **ids); if (times) *times = malloc(cap * sizeof **times);
    const char *p = strstr(buf, "\"cPages\""); int v2 = p != NULL;
    p = strstr(p ? p : buf, "\"pages\""); if (!p) return 0;
    p = strchr(p, '['); if (!p) return 0;
    int depth = 0, deleted = 0; char cur[37] = ""; long long t = 0;
    for (const char *q = p; *q; q++) {
        if (*q == '[' || *q == '{') { depth++; if (v2 && depth == 2) { cur[0] = 0; t = 0; deleted = 0; } }
        else if (*q == ']' || *q == '}') {
            if (v2 && depth == 2 && cur[0] && !deleted) {
                if (n == cap) { cap *= 2; *ids = realloc(*ids, cap * sizeof **ids); if (times) *times = realloc(*times, cap * sizeof **times); }
                memcpy((*ids)[n], cur, 37); if (times) (*times)[n] = t; n++;
            }
            if (--depth == 0) break;
        }
        else if (*q == '"') {
            const char *e = strchr(q + 1, '"'); if (!e) break;
            size_t kl = (size_t)(e - q - 1);
            if (v2 && depth == 2) {
                const char *v = e + 1; while (*v == ' ' || *v == ':') v++;
                if (kl == 2 && !strncmp(q + 1, "id", 2) && *v == '"') {
                    const char *ve = strchr(v + 1, '"');
                    if (ve && ve - v - 1 == 36) { memcpy(cur, v + 1, 36); cur[36] = 0; }
                    q = ve ? ve : e; continue;
                }
                if (kl == 7 && !strncmp(q + 1, "modifed", 7)) t = num_value(e + 1);
                if (kl == 7 && !strncmp(q + 1, "deleted", 7)) deleted = 1;
            } else if (!v2 && depth == 1 && kl == 36) {
                if (n == cap) { cap *= 2; *ids = realloc(*ids, cap * sizeof **ids); if (times) *times = realloc(*times, cap * sizeof **times); }
                memcpy((*ids)[n], q + 1, 36); (*ids)[n][36] = 0; if (times) (*times)[n] = 0; n++;
            }
            q = e;
        }
    }
    return n;
}
static int content_pages(const char *buf, char (**ids)[37]) { return content_pages_t(buf, ids, NULL); }

static void update_docs(sqlite3 *out, const char *root) {
    sqlite3_stmt *ls, *get, *up, *pn;
    sqlite3_prepare_v2(out, "SELECT DISTINCT doc FROM pages", -1, &ls, NULL);
    sqlite3_prepare_v2(out, "SELECT hash FROM docs WHERE doc=?1", -1, &get, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO docs(doc,title,modified,hash) VALUES(?1,?2,?3,?4) ON CONFLICT(doc) DO UPDATE SET "
                            "title=excluded.title, modified=excluded.modified, hash=excluded.hash", -1, &up, NULL);
    sqlite3_prepare_v2(out, "UPDATE pages SET n=?1, modified=?4 WHERE doc=?2 AND page=?3", -1, &pn, NULL);
    while (sqlite3_step(ls) == SQLITE_ROW) {
        const char *doc = (const char *)sqlite3_column_text(ls, 0); char mp[4096], cp[4096];
        snprintf(mp, sizeof mp, "%s/%s.metadata", root, doc); snprintf(cp, sizeof cp, "%s/%s.content", root, doc);
        struct stat a, b; uint64_t h = 1469598103934665603ULL; long long z[4] = { -1, -1, -1, -1 };
        if (!stat(mp, &a)) { z[0] = (long long)a.st_mtim.tv_sec * 1000000000LL + a.st_mtim.tv_nsec; z[1] = a.st_size; }
        if (!stat(cp, &b)) { z[2] = (long long)b.st_mtim.tv_sec * 1000000000LL + b.st_mtim.tv_nsec; z[3] = b.st_size; }
        h = fnv(h, z, sizeof z); char hx[17]; snprintf(hx, sizeof hx, "%016llx", (unsigned long long)h);
        sqlite3_bind_text(get, 1, doc, -1, SQLITE_STATIC);
        int same = sqlite3_step(get) == SQLITE_ROW && !strcmp((const char *)sqlite3_column_text(get, 0), hx);
        sqlite3_reset(get);
        if (same) continue;
        char title[512] = "", mod[32] = "";
        char *m = slurp(mp, NULL);
        if (m) { json_value(m, "visibleName", title, sizeof title); json_value(m, "lastModified", mod, sizeof mod); free(m); }
        sqlite3_bind_text(up, 1, doc, -1, SQLITE_STATIC); sqlite3_bind_text(up, 2, title, -1, SQLITE_TRANSIENT);
        sqlite3_bind_int64(up, 3, atoll(mod)); sqlite3_bind_text(up, 4, hx, -1, SQLITE_TRANSIENT);
        sqlite3_step(up); sqlite3_reset(up);
        char *c = slurp(cp, NULL);
        if (c) {
            char (*ids)[37] = NULL; long long *tm = NULL; int np = content_pages_t(c, &ids, &tm);
            for (int i = 0; i < np; i++) {
                sqlite3_bind_int(pn, 1, i + 1); sqlite3_bind_text(pn, 2, doc, -1, SQLITE_STATIC); sqlite3_bind_text(pn, 3, ids[i], -1, SQLITE_STATIC);
                if (tm[i] > 0) sqlite3_bind_int64(pn, 4, tm[i]); else sqlite3_bind_null(pn, 4);
                sqlite3_step(pn); sqlite3_reset(pn);
            }
            free(ids); free(tm); free(c);
        }
    }
    sqlite3_finalize(ls); sqlite3_finalize(get); sqlite3_finalize(up); sqlite3_finalize(pn);
    exec(out, "DELETE FROM docs WHERE doc NOT IN (SELECT doc FROM pages)");
}

/* "key": true, with any spacing */
static int json_true(const char *buf, const char *key) {
    char pat[64]; snprintf(pat, sizeof pat, "\"%s\"", key);
    const char *p = strstr(buf, pat); if (!p) return 0;
    p += strlen(pat); while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r' || *p == ':') p++;
    return !strncmp(p, "true", 4);
}
/* Pages with ink the recogniser has not read yet: listed in a notebook's .content, with a .rm file that
   holds strokes, but absent from the index. A notebook is rescanned only when its .metadata, .content
   or page folder changes; a page leaves this list as soon as it is indexed. Trashed and deleted
   notebooks are skipped. Returns how many pages are unread. */
/* Tide marks: Ocotillo's own record of when ink arrived. A v6 page keeps no clock time per stroke, only each
   stroke's CRDT counter, which only grows. Whenever a page is read with ink past its last mark, the page's
   highest counter and the file's mtime are kept: the strokes between two marks were written between their
   two times, and those up to the first mark at or before it. Dates accrue from the first run on; nothing
   earlier can be recovered, which is why this starts before anything uses it (the Strata plate, the Annual).
   Kept in yours.db, which survives the derived index being rebuilt. No text, only ids, counters and times. */
static struct { sqlite3_stmt *last, *put; int on, marked; } T;
static void tides_begin(sqlite3 *out) {
    memset(&T, 0, sizeof T);
    T.on = sqlite3_prepare_v2(out, "SELECT coalesce(max(upto), -1) FROM yours.tides WHERE page=?1", -1, &T.last, NULL) == SQLITE_OK
        && sqlite3_prepare_v2(out, "INSERT OR IGNORE INTO yours.tides(page, upto, at, n) VALUES(?1, ?2, ?3, ?4)", -1, &T.put, NULL) == SQLITE_OK;
}
static void tides_end(void) { sqlite3_finalize(T.last); sqlite3_finalize(T.put); T.last = T.put = NULL; T.on = 0; }
static void tide(const char *page, const rm_page *pg, long long mtime_s) {
    if (!T.on || !pg || mtime_s <= 0) return;
    long long prev = -1, top = -1; int n = 0;
    sqlite3_bind_text(T.last, 1, page, -1, SQLITE_STATIC);
    if (sqlite3_step(T.last) == SQLITE_ROW) prev = sqlite3_column_int64(T.last, 0);
    sqlite3_reset(T.last);
    for (size_t k = 0; k < pg->nlines; k++) {
        const rm_line *l = &pg->lines[k]; if (!l->npts) continue;
        if ((long long)l->c > top) top = l->c;
        if ((long long)l->c > prev) n++;
    }
    if (top <= prev || !n) return;
    sqlite3_bind_text(T.put, 1, page, -1, SQLITE_STATIC); sqlite3_bind_int64(T.put, 2, top);
    sqlite3_bind_int64(T.put, 3, mtime_s); sqlite3_bind_int(T.put, 4, n);
    if (sqlite3_step(T.put) == SQLITE_DONE) T.marked++;
    sqlite3_reset(T.put);
}
static int update_unread(sqlite3 *out, const char *root) {
    DIR *dir = opendir(root); if (!dir) return 0;
    exec(out, "CREATE TEMP TABLE IF NOT EXISTS scanned(doc TEXT PRIMARY KEY); DELETE FROM temp.scanned;");
    sqlite3_stmt *get, *setd, *del, *ins, *known, *mark;
    sqlite3_prepare_v2(out, "SELECT hash FROM docscan WHERE doc=?1", -1, &get, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO docscan(doc,hash) VALUES(?1,?2) ON CONFLICT(doc) DO UPDATE SET hash=excluded.hash", -1, &setd, NULL);
    sqlite3_prepare_v2(out, "DELETE FROM unread WHERE doc=?1", -1, &del, NULL);
    sqlite3_prepare_v2(out, "INSERT OR REPLACE INTO unread VALUES(?1,?2,?3,?4,?5,?6)", -1, &ins, NULL);
    sqlite3_prepare_v2(out, "SELECT 1 FROM pages WHERE page=?1", -1, &known, NULL);
    sqlite3_prepare_v2(out, "INSERT OR IGNORE INTO temp.scanned VALUES(?1)", -1, &mark, NULL);
    struct dirent *e;
    while ((e = readdir(dir))) {
        size_t L = strlen(e->d_name);
        if (L < 9 || L > 200 || strcmp(e->d_name + L - 8, ".content")) continue;
        char doc[256]; snprintf(doc, sizeof doc, "%.*s", (int)(L - 8), e->d_name);
        sqlite3_bind_text(mark, 1, doc, -1, SQLITE_STATIC); sqlite3_step(mark); sqlite3_reset(mark);
        char mp[4400], cp[4400], dp[4400]; struct stat a; long long z[6] = { -1, -1, -1, -1, -1, -1 };
        snprintf(mp, sizeof mp, "%s/%s.metadata", root, doc); snprintf(cp, sizeof cp, "%s/%s.content", root, doc); snprintf(dp, sizeof dp, "%s/%s", root, doc);
        if (!stat(mp, &a)) { z[0] = (long long)a.st_mtim.tv_sec * 1000000000LL + a.st_mtim.tv_nsec; z[1] = a.st_size; }
        if (!stat(cp, &a)) { z[2] = (long long)a.st_mtim.tv_sec * 1000000000LL + a.st_mtim.tv_nsec; z[3] = a.st_size; }
        if (!stat(dp, &a)) { z[4] = (long long)a.st_mtim.tv_sec * 1000000000LL + a.st_mtim.tv_nsec; z[5] = a.st_size; }
        uint64_t h = fnv(1469598103934665603ULL, z, sizeof z); char hx[17]; snprintf(hx, sizeof hx, "%016llx", (unsigned long long)h);
        sqlite3_bind_text(get, 1, doc, -1, SQLITE_STATIC);
        int same = sqlite3_step(get) == SQLITE_ROW && !strcmp((const char *)sqlite3_column_text(get, 0), hx);
        sqlite3_reset(get);
        if (same) continue;
        sqlite3_bind_text(del, 1, doc, -1, SQLITE_STATIC); sqlite3_step(del); sqlite3_reset(del);
        sqlite3_bind_text(setd, 1, doc, -1, SQLITE_STATIC); sqlite3_bind_text(setd, 2, hx, -1, SQLITE_TRANSIENT); sqlite3_step(setd); sqlite3_reset(setd);
        char *m = slurp(mp, NULL), title[512] = "", mod[32] = "", parent[64] = "";
        if (!m) continue;
        json_value(m, "visibleName", title, sizeof title); json_value(m, "lastModified", mod, sizeof mod); json_value(m, "parent", parent, sizeof parent);
        int gone = json_true(m, "deleted") || !strcmp(parent, "trash"); free(m);
        if (gone || stat(dp, &a)) continue;
        char *c = slurp(cp, NULL); if (!c) continue;
        char (*ids)[37] = NULL; int np = content_pages(c, &ids);
        for (int i = 0; i < np; i++) {
            sqlite3_bind_text(known, 1, ids[i], -1, SQLITE_STATIC);
            int indexed = sqlite3_step(known) == SQLITE_ROW; sqlite3_reset(known);
            if (indexed) continue;
            char rp[4500]; snprintf(rp, sizeof rp, "%s/%s.rm", dp, ids[i]);
            rm_page pg; if (stat(rp, &a) || rm_read_file(rp, &pg)) continue;
            size_t ink = 0; for (size_t k = 0; k < pg.nlines; k++) ink += pg.lines[k].npts > 0 && !pg.lines[k].anchored;
            tide(ids[i], &pg, (long long)a.st_mtim.tv_sec);
            rm_free(&pg);
            if (!ink) continue;
            sqlite3_bind_text(ins, 1, doc, -1, SQLITE_STATIC); sqlite3_bind_text(ins, 2, ids[i], -1, SQLITE_STATIC);
            sqlite3_bind_int(ins, 3, i + 1); sqlite3_bind_text(ins, 4, title, -1, SQLITE_STATIC);
            sqlite3_bind_int64(ins, 5, atoll(mod)); sqlite3_bind_int(ins, 6, (int)ink); sqlite3_step(ins); sqlite3_reset(ins);
        }
        free(ids); free(c);
    }
    closedir(dir);
    sqlite3_finalize(get); sqlite3_finalize(setd); sqlite3_finalize(del); sqlite3_finalize(ins); sqlite3_finalize(known); sqlite3_finalize(mark);
    exec(out, "DELETE FROM unread WHERE page IN (SELECT page FROM pages);"
              "DELETE FROM unread WHERE doc NOT IN (SELECT doc FROM temp.scanned); DELETE FROM docscan WHERE doc NOT IN (SELECT doc FROM temp.scanned);");
    sqlite3_stmt *c; int n = 0;
    if (sqlite3_prepare_v2(out, "SELECT count(*) FROM unread", -1, &c, NULL) == SQLITE_OK) { if (sqlite3_step(c) == SQLITE_ROW) n = sqlite3_column_int(c, 0); sqlite3_finalize(c); }
    return n;
}

/* Build or update. Writes a one-line JSON summary into *summary. */
static int build(sqlite3 *out, const char *copy, const char *root, sb *summary) {
    double t0 = now_ms(), t_rm = 0; sqlite3 *src; char uri[4096];
    snprintf(uri, sizeof uri, "file:%s?mode=ro&immutable=1", copy);
    if (sqlite3_open_v2(uri, &src, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { fprintf(stderr, "open %s\n", copy); sqlite3_close(src); return 1; }
    long long generation = -1;
    { sqlite3_stmt *g; if (sqlite3_prepare_v2(src, "SELECT max(value) FROM generation", -1, &g, NULL) == SQLITE_OK) {
          if (sqlite3_step(g) == SQLITE_ROW) generation = sqlite3_column_int64(g, 0); sqlite3_finalize(g); } }
    sqlite3_stmt *rd;
    if (sqlite3_prepare_v2(src, "SELECT entryId, pageId, handwrittenText, wordStrokes FROM search WHERE type=1", -1, &rd, NULL) != SQLITE_OK) {
        fprintf(stderr, "source schema: %s\n", sqlite3_errmsg(src)); sqlite3_close(src); return 1;
    }
    exec(out, "BEGIN; CREATE TEMP TABLE IF NOT EXISTS seen(page TEXT PRIMARY KEY); DELETE FROM temp.seen;"
              "CREATE TEMP TABLE IF NOT EXISTS redone(pid INTEGER PRIMARY KEY); DELETE FROM temp.redone;");
    sqlite3_stmt *get, *up, *dw, *dr, *dm, *iw, *ir, *im, *mark;
    sqlite3_prepare_v2(out, "SELECT pid, hash FROM pages WHERE page=?1", -1, &get, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO pages(page,doc,hash,H,nwords,nrows,ids_total,ids_missing,has_ink) VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9) "
                            "ON CONFLICT(page) DO UPDATE SET doc=excluded.doc, hash=excluded.hash, H=excluded.H, nwords=excluded.nwords, "
                            "nrows=excluded.nrows, ids_total=excluded.ids_total, ids_missing=excluded.ids_missing, has_ink=excluded.has_ink RETURNING pid", -1, &up, NULL);
    sqlite3_prepare_v2(out, "DELETE FROM words WHERE pid=?1", -1, &dw, NULL);
    sqlite3_prepare_v2(out, "DELETE FROM rows WHERE pid=?1", -1, &dr, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO words VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14)", -1, &iw, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO rows VALUES(?1,?2,?3,?4,?5,?6,?7,?8)", -1, &ir, NULL);
    sqlite3_prepare_v2(out, "DELETE FROM marks WHERE pid=?1", -1, &dm, NULL);
    sqlite3_prepare_v2(out, "INSERT INTO marks VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13)", -1, &im, NULL);
    sqlite3_prepare_v2(out, "INSERT OR IGNORE INTO temp.seen VALUES(?1)", -1, &mark, NULL);
    int total = 0, redone = 0, noink = 0, rereading = 0;
    tides_begin(out);
    while (sqlite3_step(rd) == SQLITE_ROW) {
        const char *doc = (const char *)sqlite3_column_text(rd, 0), *pid = (const char *)sqlite3_column_text(rd, 1);
        const char *text = (const char *)sqlite3_column_text(rd, 2), *ws = (const char *)sqlite3_column_text(rd, 3);
        if (!doc || !pid) continue;
        text = text ? text : ""; ws = ws ? ws : ""; total++;
        sqlite3_bind_text(mark, 1, pid, -1, SQLITE_STATIC); sqlite3_step(mark); sqlite3_reset(mark);
        char path[4096]; snprintf(path, sizeof path, "%s/%s/%s.rm", root, doc, pid);
        struct stat sst; long long mt = -1, sz = -1;
        if (stat(path, &sst) == 0) { mt = (long long)sst.st_mtim.tv_sec * 1000000000LL + sst.st_mtim.tv_nsec; sz = (long long)sst.st_size; }
        uint64_t h = 1469598103934665603ULL;
        h = fnv(h, doc, strlen(doc)); h = fnv(h, "\x1f", 1); h = fnv(h, text, strlen(text)); h = fnv(h, "\x1f", 1);
        h = fnv(h, ws, strlen(ws)); h = fnv(h, &mt, sizeof mt); h = fnv(h, &sz, sizeof sz);
        char hx[17]; snprintf(hx, sizeof hx, "%016llx", (unsigned long long)h);
        sqlite3_bind_text(get, 1, pid, -1, SQLITE_STATIC);
        int same = sqlite3_step(get) == SQLITE_ROW && !strcmp((const char *)sqlite3_column_text(get, 1), hx);
        sqlite3_reset(get);
        if (same) continue;
        redone++;
        rm_page pg; double t1 = now_ms(); int have = mt >= 0 && rm_read_file(path, &pg) == 0; t_rm += now_ms() - t1;
        if (!have) noink++;
        else tide(pid, &pg, mt / 1000000000LL);
        oc_page p; oc_page_build(text, ws, have ? &pg : NULL, &p);
        if (p.ids_total && p.ids_missing * 2 > p.ids_total) rereading++;
        sqlite3_bind_text(up, 1, pid, -1, SQLITE_STATIC); sqlite3_bind_text(up, 2, doc, -1, SQLITE_STATIC);
        sqlite3_bind_text(up, 3, hx, -1, SQLITE_STATIC); sqlite3_bind_double(up, 4, p.H);
        sqlite3_bind_int(up, 5, (int)p.nw); sqlite3_bind_int(up, 6, p.nrows);
        sqlite3_bind_int64(up, 7, (sqlite3_int64)p.ids_total); sqlite3_bind_int64(up, 8, (sqlite3_int64)p.ids_missing); sqlite3_bind_int(up, 9, have);
        sqlite3_int64 key = -1;
        if (sqlite3_step(up) == SQLITE_ROW) key = sqlite3_column_int64(up, 0);
        sqlite3_reset(up);
        if (key < 0) { fprintf(stderr, "upsert failed: %s\n", sqlite3_errmsg(out)); oc_page_free(&p); if (have) rm_free(&pg); continue; }
        { char q[64]; snprintf(q, sizeof q, "INSERT OR IGNORE INTO temp.redone VALUES(%lld)", (long long)key); exec(out, q); }
        sqlite3_bind_int64(dw, 1, key); sqlite3_step(dw); sqlite3_reset(dw);
        sqlite3_bind_int64(dr, 1, key); sqlite3_step(dr); sqlite3_reset(dr);
        sqlite3_bind_int64(dm, 1, key); sqlite3_step(dm); sqlite3_reset(dm);
        /* headings: rows holding an underlined word; struck rows close their checkbox */
        char *heading = calloc((size_t)p.nrows + 1, 1), *struck = calloc((size_t)p.nrows + 1, 1);
        for (size_t m = 0; m < p.nmarks; m++) for (int k = 0; k < p.marks[m].nwords; k++) {
            int row = p.w[p.marks[m].words[k]].row; if (row < 0) continue;
            if (p.marks[m].type == OC_UNDERLINE) heading[row] = 1;
            if (p.marks[m].type == OC_STRIKE) struck[row] = 1;
        }
        for (size_t m = 0; m < p.nmarks; m++) {
            const oc_mark *mk = &p.marks[m]; sb ws_ = { 0 }, st_ = { 0 };
            for (int k = 0; k < mk->nwords; k++) sb_printf(&ws_, "%s%d", k ? "," : "", mk->words[k]);
            for (int k = 0; k < mk->nstrokes; k++) sb_printf(&st_, "%s%u:%u", k ? " " : "", pg.lines[mk->strokes[k]].a, pg.lines[mk->strokes[k]].c);
            sqlite3_bind_int64(im, 1, key); sqlite3_bind_int(im, 2, (int)m); sqlite3_bind_text(im, 3, OC_MARK_NAMES[mk->type], -1, SQLITE_STATIC);
            for (int k = 0; k < 4; k++) sqlite3_bind_double(im, 4 + k, mk->box[k]);
            sqlite3_bind_int(im, 8, mk->line); sqlite3_bind_int(im, 9, mk->ticked); sqlite3_bind_int(im, 10, mk->glyph);
            if (mk->type == OC_CHECKBOX) sqlite3_bind_int(im, 11, mk->ticked || (mk->line >= 0 && struck[mk->line])); else sqlite3_bind_null(im, 11);
            sqlite3_bind_text(im, 12, ws_.s ? ws_.s : "", -1, SQLITE_TRANSIENT); sqlite3_bind_text(im, 13, st_.s ? st_.s : "", -1, SQLITE_TRANSIENT);
            sqlite3_step(im); sqlite3_reset(im); free(ws_.s); free(st_.s);
        }
        for (size_t i = 0; i < p.nw; i++) {
            const oc_word *w = &p.w[i];
            sqlite3_bind_int64(iw, 1, key); sqlite3_bind_int(iw, 2, (int)i); sqlite3_bind_int(iw, 3, w->rline); sqlite3_bind_int(iw, 4, w->row);
            sqlite3_bind_text(iw, 5, w->s, (int)w->n, SQLITE_STATIC); sqlite3_bind_text(iw, 6, w->norm, -1, SQLITE_STATIC);
            for (int k = 0; k < 4; k++) { if (w->has_box) sqlite3_bind_double(iw, 7 + k, w->box[k]); else sqlite3_bind_null(iw, 7 + k); }
            sqlite3_bind_int(iw, 11, w->found); sqlite3_bind_int(iw, 12, w->missing); sqlite3_bind_int64(iw, 13, w->order);
            sqlite3_bind_text(iw, 14, w->ws ? w->ws : "", (int)w->wsn, SQLITE_STATIC);
            sqlite3_step(iw); sqlite3_reset(iw);
        }
        for (int r = 0; r < p.nrows; r++) {
            sb t = { 0 };
            for (size_t i = 0; i < p.nw; i++) if (p.w[i].row == r) { if (t.n) sb_put(&t, " ", 1); sb_put(&t, p.w[i].s, p.w[i].n); }
            sqlite3_bind_int64(ir, 1, key); sqlite3_bind_int(ir, 2, r);
            for (int k = 0; k < 4; k++) { if (p.rowhas[r]) sqlite3_bind_double(ir, 3 + k, p.rowbox[r][k]); else sqlite3_bind_null(ir, 3 + k); }
            sqlite3_bind_text(ir, 7, t.s ? t.s : "", (int)t.n, SQLITE_TRANSIENT); sqlite3_bind_int(ir, 8, heading[r]);
            sqlite3_step(ir); sqlite3_reset(ir); free(t.s);
        }
        free(heading); free(struck);
        oc_page_free(&p);
        if (have) rm_free(&pg);
    }
    int removed = 0;
    { sqlite3_stmt *c; sqlite3_prepare_v2(out, "SELECT count(*) FROM pages WHERE page NOT IN (SELECT page FROM temp.seen)", -1, &c, NULL);
      if (sqlite3_step(c) == SQLITE_ROW) removed = sqlite3_column_int(c, 0); sqlite3_finalize(c); }
    if (removed) exec(out, "DELETE FROM words WHERE pid IN (SELECT pid FROM pages WHERE page NOT IN (SELECT page FROM temp.seen));"
                           "DELETE FROM rows WHERE pid IN (SELECT pid FROM pages WHERE page NOT IN (SELECT page FROM temp.seen));"
                           "DELETE FROM marks WHERE pid IN (SELECT pid FROM pages WHERE page NOT IN (SELECT page FROM temp.seen));"
                           "DELETE FROM pages WHERE page NOT IN (SELECT page FROM temp.seen);");
    if (redone) exec(out, "UPDATE docs SET hash='' WHERE doc IN (SELECT doc FROM pages WHERE n IS NULL)");
    update_docs(out, root);
    double tu = now_ms(); int unread = update_unread(out, root); tu = now_ms() - tu;
    char tv[16]; if (T.on) snprintf(tv, sizeof tv, "%d", T.marked); else snprintf(tv, sizeof tv, "null");
    tides_end();
    if (redone || removed)
        exec(out, "DELETE FROM vocab; INSERT INTO vocab(t, df, cf) SELECT norm, count(DISTINCT pid), count(*) FROM words WHERE norm<>'' GROUP BY norm;"
                  "INSERT INTO vocab_tri(vocab_tri) VALUES('rebuild');");
    sb links = { 0 }; oc_links_update(out, g_lexicon, redone || removed, &links);
    sb reg = { 0 }; oc_register_update(out, g_common, redone || removed || !strstr(links.s ? links.s : "", "skipped"), &reg);
    char v[64];
    snprintf(v, sizeof v, "%lld", generation); meta_set(out, "source_generation", v);
    snprintf(v, sizeof v, "%lld", (long long)time(NULL)); meta_set(out, "built_at", v);
    snprintf(v, sizeof v, "%d", SCHEMA_VERSION); meta_set(out, "schema", v);
    exec(out, "COMMIT");
    sqlite3_finalize(rd); sqlite3_finalize(get); sqlite3_finalize(up); sqlite3_finalize(dw); sqlite3_finalize(dr);
    sqlite3_finalize(iw); sqlite3_finalize(ir); sqlite3_finalize(dm); sqlite3_finalize(im); sqlite3_finalize(mark); sqlite3_close(src);
    sb_printf(summary, "{\"pages\":%d,\"redone\":%d,\"removed\":%d,\"no_ink\":%d,\"rereading\":%d,\"generation\":%lld,\"ms\":%.1f,\"rm_parse_ms\":%.1f,\"unread\":%d,\"unread_ms\":%.1f,\"tides\":%s,\"links\":%s,\"register\":%s}",
              total, redone, removed, noink, rereading, generation, now_ms() - t0, t_rm, unread, tu, tv, links.s ? links.s : "null", reg.s ? reg.s : "null");
    free(links.s); free(reg.s);
    return 0;
}
static void yours_beside(const char *derived) {   /* $OCO_YOURS, else yours.db beside the derived index */
    const char *y = getenv("OCO_YOURS"), *sl = strrchr(derived, '/');
    if (y) snprintf(g_yours, sizeof g_yours, "%s", y);
    else snprintf(g_yours, sizeof g_yours, "%.*syours.db", sl ? (int)(sl - derived + 1) : 0, derived);
}
static int cmd_build(const char *copy, const char *root, const char *derived) {
    sqlite3 *db; if (open_derived(derived, &db)) return 1;
    yours_beside(derived); attach_yours(db, 0);
    sb s = { 0 }; int rc = build(db, copy, root, &s);
    if (!rc) puts(s.s);
    free(s.s); sqlite3_close(db); return rc;
}

/* ---- queries on the derived index ---------------------------------------------------------------- */
/* Terms the query word may stand for: itself, plus (fuzzy) vocabulary words within the edit cap that
   share a trigram with it. Returns a malloc'd array of strings; *dist gets each one's distance. */
static char **expand(sqlite3 *db, const char *q, int fuzzy, int **dist, int *n) {
    int cap = fuzzy ? fuzzy_cap(q) : 0, m = 1, alloc = 16;
    char **t = malloc(alloc * sizeof *t); *dist = malloc(alloc * sizeof **dist);
    t[0] = strdup(q); (*dist)[0] = 0;
    if (cap) {
        /* trigrams by character, so non-ASCII words are not cut mid-letter */
        sb m3 = { 0 }; const char *s = q; size_t cs[96], nc = 0;
        for (size_t i = 0; s[i] && nc < 96;) { cs[nc++] = i; i++; while (s[i] && ((unsigned char)s[i] & 0xC0) == 0x80) i++; }
        cs[nc < 96 ? nc : 95] = strlen(s);
        for (size_t i = 0; i + 3 <= nc; i++) {
            size_t a = cs[i], b = (i + 3 < nc) ? cs[i + 3] : strlen(s);
            if (m3.n) sb_put(&m3, " OR ", 4);
            sb_put(&m3, "\"", 1);
            for (size_t j = a; j < b; j++) { if (s[j] == '"') sb_put(&m3, "\"", 1); sb_put(&m3, s + j, 1); }
            sb_put(&m3, "\"", 1);
        }
        sqlite3_stmt *st;
        if (m3.n && sqlite3_prepare_v2(db, "SELECT vocab.t FROM vocab_tri JOIN vocab ON vocab.id=vocab_tri.rowid "
                                           "WHERE vocab_tri MATCH ?1 AND abs(length(vocab.t)-?2) <= ?3", -1, &st, NULL) == SQLITE_OK) {
            sqlite3_bind_text(st, 1, m3.s, -1, SQLITE_STATIC); sqlite3_bind_int(st, 2, (int)strlen(q)); sqlite3_bind_int(st, 3, cap);
            while (sqlite3_step(st) == SQLITE_ROW) {
                const char *v = (const char *)sqlite3_column_text(st, 0);
                if (!v || !strcmp(v, q)) continue;
                int d = lev(v, q, cap); if (d > cap) continue;
                if (m == alloc) { alloc *= 2; t = realloc(t, alloc * sizeof *t); *dist = realloc(*dist, alloc * sizeof **dist); }
                t[m] = strdup(v); (*dist)[m++] = d;
            }
            sqlite3_finalize(st);
        }
        free(m3.s);
    }
    /* likely misreadings of this word (errata, see links.c) are found under it too, as one edit away */
    sqlite3_stmt *er;
    if (sqlite3_prepare_v2(db, "SELECT norm FROM errata WHERE suggest=?1", -1, &er, NULL) == SQLITE_OK) {
        sqlite3_bind_text(er, 1, q, -1, SQLITE_STATIC);
        while (sqlite3_step(er) == SQLITE_ROW) {
            const char *v = (const char *)sqlite3_column_text(er, 0); int dup = 0;
            for (int i = 0; i < m; i++) dup |= !strcmp(t[i], v);
            if (dup) continue;
            if (m == alloc) { alloc *= 2; t = realloc(t, alloc * sizeof *t); *dist = realloc(*dist, alloc * sizeof **dist); }
            t[m] = strdup(v); (*dist)[m++] = 1;
        }
        sqlite3_finalize(er);
    }
    *n = m; return t;
}
static void free_terms(char **t, int *d, int n) { for (int i = 0; i < n; i++) free(t[i]); free(t); free(d); }

static void put_row_box(sb *b, sqlite3_stmt *st, int col, const char *key) {
    if (sqlite3_column_type(st, col) == SQLITE_NULL) return;
    double x[4]; for (int k = 0; k < 4; k++) x[k] = sqlite3_column_double(st, col + k);
    sb_box(b, key, x);
}

/* ,"title":..,"n":..,"modified":.. from three columns starting at col */
static void put_where(sb *b, sqlite3_stmt *st, int col) {
    sb_put(b, ",\"title\":", 9); sb_jsonz(b, (const char *)sqlite3_column_text(st, col));
    if (sqlite3_column_type(st, col + 1) != SQLITE_NULL) sb_printf(b, ",\"n\":%d", sqlite3_column_int(st, col + 1));
    if (sqlite3_column_type(st, col + 2) != SQLITE_NULL) sb_printf(b, ",\"modified\":%lld", (long long)sqlite3_column_int64(st, col + 2));
}

static int q_status(sqlite3 *db, sink *out) {
    sb b = { 0 }; sqlite3_stmt *st;
    sqlite3_prepare_v2(db, "SELECT (SELECT count(*) FROM pages), (SELECT count(*) FROM words), (SELECT count(*) FROM vocab),"
                           " (SELECT count(*) FROM pages WHERE ids_total>0 AND ids_missing*2>ids_total),"
                           " (SELECT v FROM meta WHERE k='source_generation'), (SELECT v FROM meta WHERE k='built_at'),"
                           " (SELECT count(*) FROM unread), (SELECT count(DISTINCT doc) FROM unread)", -1, &st, NULL);
    if (sqlite3_step(st) == SQLITE_ROW)
        sb_printf(&b, "{\"pages\":%d,\"words\":%d,\"vocab\":%d,\"rereading\":%d,\"source_generation\":%s,\"built_at\":%s,\"unread\":%d,\"unread_notebooks\":%d}",
                  sqlite3_column_int(st, 0), sqlite3_column_int(st, 1), sqlite3_column_int(st, 2), sqlite3_column_int(st, 3),
                  sqlite3_column_text(st, 4) ? (const char *)sqlite3_column_text(st, 4) : "null",
                  sqlite3_column_text(st, 5) ? (const char *)sqlite3_column_text(st, 5) : "null", sqlite3_column_int(st, 6), sqlite3_column_int(st, 7));
    sqlite3_finalize(st); emit(out, &b); free(b.s); return 0;
}

static void ctx_words(sqlite3 *db, sqlite3_int64 pid, int row, int i, sb *b) {
    sqlite3_stmt *st; sb l = { 0 }, r = { 0 }; const char *ws[512]; int is[512], n = 0, k = -1;
    sqlite3_prepare_v2(db, "SELECT i, text FROM words WHERE pid=?1 AND row=?2 ORDER BY i", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid); sqlite3_bind_int(st, 2, row);
    while (sqlite3_step(st) == SQLITE_ROW && n < 512) { is[n] = sqlite3_column_int(st, 0); ws[n] = strdup((const char *)sqlite3_column_text(st, 1)); if (is[n] == i) k = n; n++; }
    sqlite3_finalize(st);
    if (k >= 0) {
        for (int j = k >= 5 ? k - 5 : 0; j < k; j++) { if (l.n) sb_put(&l, " ", 1); sb_put(&l, ws[j], strlen(ws[j])); }
        for (int j = k + 1; j < n && j <= k + 5; j++) { if (r.n) sb_put(&r, " ", 1); sb_put(&r, ws[j], strlen(ws[j])); }
    }
    for (int j = 0; j < n; j++) free((void *)ws[j]);
    sb_put(b, ",\"left\":", 8); sb_json(b, l.s ? l.s : "", l.n);
    sb_put(b, ",\"right\":", 9); sb_json(b, r.s ? r.s : "", r.n);
    free(l.s); free(r.s);
}

static int q_concordance(sqlite3 *db, const char *word, int fuzzy, sink *out) {
    char q[96]; oc_norm(word, strlen(word), q, sizeof q);
    if (!q[0]) return 2;
    int n, *dist; char **terms = expand(db, q, fuzzy, &dist, &n); sb b = { 0 }; int hits = 0;
    sqlite3_stmt *st;
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, w.i, w.row, w.rline, w.text, w.found, w.missing, w.ids, w.x0, w.y0, w.x1, w.y1,"
                           " r.x0, r.y0, r.x1, r.y1, w.pid, d.title, p.n, d.modified, p.modified FROM words w JOIN pages p ON p.pid=w.pid"
                           " LEFT JOIN rows r ON r.pid=w.pid AND r.row=w.row LEFT JOIN docs d ON d.doc=p.doc WHERE w.norm=?1"
                           " ORDER BY d.modified DESC, p.doc, p.n, w.i", -1, &st, NULL);
    for (int t = 0; t < n; t++) {
        sqlite3_bind_text(st, 1, terms[t], -1, SQLITE_STATIC);
        while (sqlite3_step(st) == SQLITE_ROW) {
            sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
            sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
            sb_printf(&b, ",\"word\":%d,\"line\":%d,\"rline\":%d,\"text\":", sqlite3_column_int(st, 2), sqlite3_column_int(st, 3), sqlite3_column_int(st, 4));
            sb_jsonz(&b, (const char *)sqlite3_column_text(st, 5));
            sb_printf(&b, ",\"distance\":%d,\"found\":%d,\"missing\":%d", dist[t], sqlite3_column_int(st, 6), sqlite3_column_int(st, 7));
            put_row_box(&b, st, 9, "bbox"); put_row_box(&b, st, 13, "line_bbox"); put_where(&b, st, 18);
            ctx_words(db, sqlite3_column_int64(st, 17), sqlite3_column_int(st, 3), sqlite3_column_int(st, 2), &b);
            sb_put(&b, ",\"ids\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 8));
            if (sqlite3_column_int64(st, 21) > 0) sb_printf(&b, ",\"t\":%lld", (long long)sqlite3_column_int64(st, 21));   /* the page's own date */
            sb_put(&b, "}", 1); emit(out, &b); hits++;
        }
        sqlite3_reset(st);
    }
    sqlite3_finalize(st); free_terms(terms, dist, n); free(b.s);
    return 0;
}

/* Pages holding every query word (each may be fuzzy-expanded), most hits first. */
static int q_search(sqlite3 *db, char **words, int nwords, int fuzzy, sink *out) {
    exec(db, "CREATE TEMP TABLE IF NOT EXISTS qterms(k INT, t TEXT); DELETE FROM temp.qterms;");
    sqlite3_stmt *ins; sqlite3_prepare_v2(db, "INSERT INTO temp.qterms VALUES(?1, ?2)", -1, &ins, NULL);
    int k = 0;
    for (int i = 0; i < nwords; i++) {
        char q[96]; oc_norm(words[i], strlen(words[i]), q, sizeof q); if (!q[0]) continue;
        int n, *dist; char **terms = expand(db, q, fuzzy, &dist, &n);
        for (int t = 0; t < n; t++) { sqlite3_bind_int(ins, 1, k); sqlite3_bind_text(ins, 2, terms[t], -1, SQLITE_STATIC); sqlite3_step(ins); sqlite3_reset(ins); }
        free_terms(terms, dist, n); k++;
    }
    sqlite3_finalize(ins);
    if (!k) return 2;
    sqlite3_stmt *st; sb b = { 0 };
    sqlite3_prepare_v2(db, "WITH h AS (SELECT w.pid, count(*) AS hits, count(DISTINCT q.k) AS terms, min(w.i) AS first FROM words w"
                           " JOIN temp.qterms q ON q.t=w.norm GROUP BY w.pid HAVING terms=?1)"
                           " SELECT p.doc, p.page, h.hits, w.row, r.text, r.x0, r.y0, r.x1, r.y1, d.title, p.n, d.modified FROM h JOIN pages p ON p.pid=h.pid"
                           " LEFT JOIN docs d ON d.doc=p.doc"
                           " JOIN words w ON w.pid=h.pid AND w.i=h.first LEFT JOIN rows r ON r.pid=h.pid AND r.row=w.row"
                           " ORDER BY h.hits DESC, p.doc, p.page LIMIT 200", -1, &st, NULL);
    sqlite3_bind_int(st, 1, k);
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
        sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
        sb_printf(&b, ",\"hits\":%d,\"line\":%d,\"line_text\":", sqlite3_column_int(st, 2), sqlite3_column_int(st, 3));
        sb_jsonz(&b, (const char *)sqlite3_column_text(st, 4));
        put_row_box(&b, st, 5, "line_bbox"); put_where(&b, st, 9);
        sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(st); free(b.s); return 0;
}

/* Everything the page view needs to wash words: one header line, then one line per word. */
static int q_page(sqlite3 *db, const char *page, sink *out) {
    sqlite3_stmt *st; sb b = { 0 }; sqlite3_int64 pid = -1;
    sqlite3_prepare_v2(db, "SELECT pid, doc, H, nwords, nrows, ids_total, ids_missing, has_ink FROM pages WHERE page=?1", -1, &st, NULL);
    sqlite3_bind_text(st, 1, page, -1, SQLITE_STATIC);
    if (sqlite3_step(st) == SQLITE_ROW) {
        pid = sqlite3_column_int64(st, 0);
        int tot = sqlite3_column_int(st, 5), miss = sqlite3_column_int(st, 6);
        sb_put(&b, "{\"page\":", 8); sb_jsonz(&b, page); sb_put(&b, ",\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
        sb_printf(&b, ",\"H\":%.1f,\"words\":%d,\"rows\":%d,\"ink\":%s,\"status\":\"%s\"}", sqlite3_column_double(st, 2),
                  sqlite3_column_int(st, 3), sqlite3_column_int(st, 4), sqlite3_column_int(st, 7) ? "true" : "false",
                  !sqlite3_column_int(st, 7) ? "no_ink" : (tot && miss * 2 > tot) ? "rereading" : "ok");
        emit(out, &b);
    }
    sqlite3_finalize(st);
    if (pid < 0) { free(b.s); return 3; }
    sqlite3_prepare_v2(db, "SELECT i, row, rline, text, norm, x0, y0, x1, y1, ids FROM words WHERE pid=?1 ORDER BY i", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid);
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_printf(&b, "{\"word\":%d,\"line\":%d,\"rline\":%d,\"text\":", sqlite3_column_int(st, 0), sqlite3_column_int(st, 1), sqlite3_column_int(st, 2));
        sb_jsonz(&b, (const char *)sqlite3_column_text(st, 3)); sb_put(&b, ",\"n\":", 5); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 4));
        put_row_box(&b, st, 5, "bbox"); sb_put(&b, ",\"ids\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 9));
        sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(st);
    sqlite3_prepare_v2(db, "SELECT type, x0, y0, x1, y1, line, ticked, glyph, done, words, strokes FROM marks WHERE pid=?1 ORDER BY k", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid);
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_put(&b, "{\"mark\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0)); put_row_box(&b, st, 1, "bbox");
        if (sqlite3_column_int(st, 5) >= 0) sb_printf(&b, ",\"line\":%d", sqlite3_column_int(st, 5));
        if (sqlite3_column_type(st, 8) != SQLITE_NULL) sb_printf(&b, ",\"ticked\":%s,\"done\":%s,\"glyph\":%s", sqlite3_column_int(st, 6) ? "true" : "false",
                                                               sqlite3_column_int(st, 8) ? "true" : "false", sqlite3_column_int(st, 7) ? "true" : "false");
        sb_printf(&b, ",\"words\":[%s],\"strokes\":", sqlite3_column_text(st, 9) ? (const char *)sqlite3_column_text(st, 9) : "");
        sb_jsonz(&b, (const char *)sqlite3_column_text(st, 10)); sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(st); free(b.s); return 0;
}

/* Headings (rows with an underlined word), page by page: the raw material of a contents page. */
static int q_contents(sqlite3 *db, sink *out) {
    sqlite3_stmt *st; sb b = { 0 };
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, r.row, r.text, r.x0, r.y0, r.x1, r.y1, d.title, p.n, d.modified FROM rows r"
                           " JOIN pages p ON p.pid=r.pid LEFT JOIN docs d ON d.doc=p.doc"
                           " WHERE r.heading=1 ORDER BY d.title, p.doc, p.n, r.row", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
        sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
        sb_printf(&b, ",\"line\":%d,\"text\":", sqlite3_column_int(st, 2)); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 3));
        put_row_box(&b, st, 4, "line_bbox"); put_where(&b, st, 8); sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(st); free(b.s); return 0;
}

/* Echoes: a line from a page written this week in an earlier year (within 3 days of the date, 1 to 5 years
   back), nearest year and nearest day first, at most `k` pages, one line each: the page's underlined heading
   if it has one, else its fullest line of three or more words. `today` is a day number (days since 1970);
   pages are dated by their own time from .content. Header {"echoes":N,"today":D}, then rows shaped like a
   cutting, with "t" (the page's date) and "years" (how long ago). Nothing when no page is that old. */
typedef struct { sqlite3_int64 pid; int years; double off; } echo;
static int echo_cmp(const void *a, const void *b) {
    const echo *x = a, *y = b;
    if (x->years != y->years) return x->years - y->years;
    return x->off < y->off ? -1 : x->off > y->off;
}
/* tides [page]: the tide marks kept so far (see tide()). Without a page, counts: pages marked, marks, the
   first and last times, and how many marks came after a page's first (each one dates a band of strokes at
   both ends). With a page, its marks oldest first: {"upto": counter, "at": unix seconds, "n": strokes}. */
static int q_tides(sqlite3 *db, const char *page, sink *out) {
    sqlite3_stmt *st; sb b = { 0 };
    if (!page) {
        if (sqlite3_prepare_v2(db, "SELECT count(DISTINCT page), count(*), coalesce(min(at),0), coalesce(max(at),0),"
                                   " (SELECT count(*) FROM yours.tides t WHERE upto > (SELECT min(upto) FROM yours.tides u WHERE u.page=t.page))"
                                   " FROM yours.tides", -1, &st, NULL) != SQLITE_OK) {
            sb_printf(&b, "{\"kept\":false,\"pages\":0,\"marks\":0}"); emit(out, &b); free(b.s); return 0;
        }
        if (sqlite3_step(st) == SQLITE_ROW)
            sb_printf(&b, "{\"kept\":true,\"pages\":%d,\"marks\":%d,\"first\":%lld,\"last\":%lld,\"later\":%d}", sqlite3_column_int(st, 0),
                      sqlite3_column_int(st, 1), sqlite3_column_int64(st, 2), sqlite3_column_int64(st, 3), sqlite3_column_int(st, 4));
        sqlite3_finalize(st); emit(out, &b); free(b.s); return 0;
    }
    if (sqlite3_prepare_v2(db, "SELECT upto, at, n FROM yours.tides WHERE page=?1 ORDER BY upto", -1, &st, NULL) != SQLITE_OK) {
        sb_printf(&b, "{\"kept\":false,\"marks\":0}"); emit(out, &b); free(b.s); return 0;
    }
    sqlite3_bind_text(st, 1, page, -1, SQLITE_STATIC);
    sb rows = { 0 }; int n = 0;
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_printf(&rows, "{\"upto\":%lld,\"at\":%lld,\"n\":%d}\n", sqlite3_column_int64(st, 0), sqlite3_column_int64(st, 1), sqlite3_column_int(st, 2)); n++;
    }
    sqlite3_finalize(st);
    sb_printf(&b, "{\"kept\":true,\"marks\":%d}\n", n); if (rows.s) sb_put(&b, rows.s, rows.n);
    emit(out, &b); free(b.s); free(rows.s); return 0;
}
static int q_echoes(sqlite3 *db, long long today, int k, sink *out) {
    if (today <= 0) today = (long long)time(NULL) / 86400;
    if (k < 1) k = 1;
    sqlite3_stmt *st; sb b = { 0 }; echo *E = NULL; int ne = 0;
    sqlite3_prepare_v2(db, "SELECT pid, modified/86400000 FROM pages WHERE modified>0 AND has_ink", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        long long ago = today - sqlite3_column_int64(st, 1);
        int y = (int)floor(ago / 365.25 + 0.5); double off = fabs(ago - y * 365.25);
        if (y < 1 || y > 5 || off > 3.5) continue;
        E = realloc(E, (ne + 1) * sizeof *E); E[ne].pid = sqlite3_column_int64(st, 0); E[ne].years = y; E[ne].off = off; ne++;
    }
    sqlite3_finalize(st);
    if (ne) qsort(E, ne, sizeof *E, echo_cmp);
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, r.row, r.text, r.x0, r.y0, r.x1, r.y1, d.title, p.n, d.modified, p.modified,"
                           " (SELECT count(*) FROM words w WHERE w.pid=r.pid AND w.row=r.row) AS nw FROM rows r"
                           " JOIN pages p ON p.pid=r.pid LEFT JOIN docs d ON d.doc=p.doc WHERE r.pid=?1"
                           " AND (r.heading=1 OR nw>=3) ORDER BY r.heading DESC, nw DESC, r.row LIMIT 1", -1, &st, NULL);
    sb rows = { 0 }; int n = 0;
    for (int i = 0; i < ne && n < k; i++) {
        sqlite3_bind_int64(st, 1, E[i].pid);
        if (sqlite3_step(st) == SQLITE_ROW) {
            sb_put(&rows, "{\"doc\":", 7); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 0));
            sb_put(&rows, ",\"page\":", 8); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 1));
            sb_printf(&rows, ",\"line\":%d,\"text\":", sqlite3_column_int(st, 2)); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 3));
            put_row_box(&rows, st, 4, "line_bbox"); put_where(&rows, st, 8);
            sb_printf(&rows, ",\"t\":%lld,\"years\":%d}\n", (long long)sqlite3_column_int64(st, 11), E[i].years);
            n++;
        }
        sqlite3_reset(st);
    }
    sqlite3_finalize(st); free(E);
    sb_printf(&b, "{\"echoes\":%d,\"today\":%lld}", n, today); emit(out, &b);
    for (char *p = rows.s, *e; p && *p; p = e + 1) { e = strchr(p, '\n'); if (!e) break; sb_put(&b, p, (size_t)(e - p)); emit(out, &b); }
    free(rows.s); free(b.s); return 0;
}

/* Checkbox rows, as the lab's loose_ends(): a task written again on later pages is one task, shown at
   its latest page, with how many times it was carried and since when; it is done when ticked or struck
   there, or on any later page. Open ones by default, "all" for done ones too. Dates are the page's own
   time from .content ("modifed"), else the notebook's. Similar = edit distance within 18% of the
   longer text (lowercase letters and digits only), the counterpart of difflib's ratio > .82. */
typedef struct { char *doc, *page, *text, *title, *key; int line, done, n, hasn, carried; long long date, first, docmod; double box[4], lbox[4]; int hb, hl; } task;
static int lev_full(const char *a, const char *b, int cap) {
    size_t n = strlen(a), m = strlen(b); if ((n > m ? n - m : m - n) > (size_t)cap) return cap + 1;
    int *prev = malloc((m + 1) * sizeof(int)), *cur = malloc((m + 1) * sizeof(int)), r;
    for (size_t j = 0; j <= m; j++) prev[j] = (int)j;
    for (size_t i = 1; i <= n; i++) {
        cur[0] = (int)i; int best = cur[0];
        for (size_t j = 1; j <= m; j++) {
            int c = prev[j - 1] + (a[i - 1] != b[j - 1]);
            if (prev[j] + 1 < c) c = prev[j] + 1;
            if (cur[j - 1] + 1 < c) c = cur[j - 1] + 1;
            cur[j] = c; if (c < best) best = c;
        }
        if (best > cap) { free(prev); free(cur); return cap + 1; }
        int *t = prev; prev = cur; cur = t;
    }
    r = prev[m]; free(prev); free(cur); return r;
}
static int same_task(const task *x, const task *y) {
    size_t a = strlen(x->key), b = strlen(y->key), L = a > b ? a : b;
    if (!L) return 0;
    int cap = (int)(0.18 * L), d = lev_full(x->key, y->key, cap);
    return d <= cap && 1.0 - (double)d / L > .82;
}
static int task_cmp(const void *a, const void *b) {
    const task *x = a, *y = b;
    if (x->date != y->date) return x->date < y->date ? -1 : 1;
    int c = strcmp(x->doc, y->doc); if (c) return c;
    if (x->n != y->n) return x->n - y->n;
    return x->line - y->line;
}
static int q_loose_ends(sqlite3 *db, int all, sink *out) {
    sqlite3_stmt *st; sb b = { 0 };
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, m.line, r.text, m.done, m.x0, m.y0, m.x1, m.y1, r.x0, r.y0, r.x1, r.y1,"
                           " d.title, p.n, d.modified, p.modified FROM marks m"
                           " JOIN pages p ON p.pid=m.pid LEFT JOIN rows r ON r.pid=m.pid AND r.row=m.line LEFT JOIN docs d ON d.doc=p.doc"
                           " WHERE m.type='checkbox' AND m.line>=0", -1, &st, NULL);
    task *T = NULL; int nt = 0;
    while (sqlite3_step(st) == SQLITE_ROW) {
        T = realloc(T, (nt + 1) * sizeof *T); task *t = &T[nt++]; memset(t, 0, sizeof *t);
        const char *s0 = (const char *)sqlite3_column_text(st, 0), *s1 = (const char *)sqlite3_column_text(st, 1);
        const char *s3 = (const char *)sqlite3_column_text(st, 3), *s13 = (const char *)sqlite3_column_text(st, 13);
        t->doc = strdup(s0 ? s0 : ""); t->page = strdup(s1 ? s1 : ""); t->text = strdup(s3 ? s3 : ""); t->title = s13 ? strdup(s13) : NULL;
        t->line = sqlite3_column_int(st, 2); t->done = sqlite3_column_int(st, 4);
        t->hb = sqlite3_column_type(st, 5) != SQLITE_NULL; t->hl = sqlite3_column_type(st, 9) != SQLITE_NULL;
        for (int k = 0; k < 4; k++) { t->box[k] = sqlite3_column_double(st, 5 + k); t->lbox[k] = sqlite3_column_double(st, 9 + k); }
        t->hasn = sqlite3_column_type(st, 14) != SQLITE_NULL; t->n = sqlite3_column_int(st, 14);
        t->docmod = sqlite3_column_int64(st, 15);
        t->date = sqlite3_column_type(st, 16) != SQLITE_NULL ? sqlite3_column_int64(st, 16) : t->docmod;
        size_t L = strlen(t->text); t->key = malloc(L + 1); size_t k = 0; int sp = 0;
        for (size_t i = 0; i < L; i++) {
            unsigned char c = (unsigned char)t->text[i];
            if (c < 128 && isalnum(c)) { if (sp && k) t->key[k++] = ' '; t->key[k++] = (char)tolower(c); sp = 0; } else sp = 1;
        }
        t->key[k] = 0;
    }
    sqlite3_finalize(st);
    if (nt) qsort(T, nt, sizeof *T, task_cmp);
    char *sim = calloc((size_t)nt * nt + 1, 1);                     /* pairs, computed once */
    for (int i = 0; i < nt; i++) for (int j = i + 1; j < nt; j++) sim[(size_t)i * nt + j] = sim[(size_t)j * nt + i] = (char)same_task(&T[i], &T[j]);
    int *done = malloc((nt + 1) * sizeof(int));
    for (int i = 0; i < nt; i++) {
        T[i].first = T[i].date; done[i] = T[i].done;
        for (int j = 0; j < nt; j++) if (j != i && sim[(size_t)i * nt + j]) {
            T[i].carried++; if (T[j].date < T[i].first) T[i].first = T[j].date;
            if (T[j].done && T[j].date > T[i].date) done[i] = 1;      /* ticked on a later page */
        }
    }
    /* keep the latest occurrence of each task */
    char *keep = calloc(nt + 1, 1);
    for (int i = 0; i < nt; i++) { for (int j = 0; j < i; j++) if (keep[j] && sim[(size_t)i * nt + j]) keep[j] = 0; keep[i] = 1; }
    for (int i = nt - 1; i >= 0; i--) {                              /* newest first */
        task *t = &T[i];
        if (!keep[i] || (!all && done[i])) continue;
        sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, t->doc);
        sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, t->page);
        sb_printf(&b, ",\"line\":%d,\"text\":", t->line); sb_jsonz(&b, t->text);
        sb_printf(&b, ",\"done\":%s,\"carried\":%d,\"date\":%lld,\"since\":%lld", done[i] ? "true" : "false", t->carried, t->date, t->first);
        if (t->hb) sb_box(&b, "box", t->box);
        if (t->hl) sb_box(&b, "line_bbox", t->lbox);
        sb_put(&b, ",\"title\":", 9); sb_jsonz(&b, t->title);
        if (t->hasn) sb_printf(&b, ",\"n\":%d", t->n);
        sb_printf(&b, ",\"modified\":%lld}", t->docmod); emit(out, &b);
    }
    for (int i = 0; i < nt; i++) { free(T[i].doc); free(T[i].page); free(T[i].text); free(T[i].title); free(T[i].key); }
    free(T); free(sim); free(done); free(keep); free(b.s); return 0;
}

/* ---- ink for one written row (a concordance strip, a loose-end line, a heading) ------------------- */
/* Douglas-Peucker on one stroke, tolerance eps page units: keeps the shape, drops most points. */
static void dp(const rm_point *p, size_t a, size_t b, double eps, char *keep) {
    if (b <= a + 1) return;
    double dx = (double)p[b].x - p[a].x, dy = (double)p[b].y - p[a].y, L = hypot(dx, dy), best = -1; size_t k = a;
    for (size_t i = a + 1; i < b; i++) {
        double d = L > 0 ? fabs(dy * (p[i].x - p[a].x) - dx * (p[i].y - p[a].y)) / L : hypot(p[i].x - p[a].x, p[i].y - p[a].y);
        if (d > best) { best = d; k = i; }
    }
    if (best > eps) { keep[k] = 1; dp(p, a, k, eps, keep); dp(p, k, b, eps, keep); }
}
static int cmp_u16(const void *a, const void *b) { return (int)*(const uint16_t *)a - (int)*(const uint16_t *)b; }

/* Rebuild a page's geometry from the index (text and stroke ids) and its .rm file. */
static int load_page(sqlite3 *db, const char *root, const char *page, rm_page *pg, oc_page *p, char **text, char **ws) {
    sqlite3_stmt *st; char doc[256] = ""; sqlite3_int64 pid = -1;
    sqlite3_prepare_v2(db, "SELECT pid, doc FROM pages WHERE page=?1", -1, &st, NULL);
    sqlite3_bind_text(st, 1, page, -1, SQLITE_STATIC);
    if (sqlite3_step(st) == SQLITE_ROW) { pid = sqlite3_column_int64(st, 0); snprintf(doc, sizeof doc, "%s", sqlite3_column_text(st, 1)); }
    sqlite3_finalize(st);
    if (pid < 0 || !root) return 3;
    sb t = { 0 }, w = { 0 }; int prev = 0;
    sqlite3_prepare_v2(db, "SELECT rline, text, ids FROM words WHERE pid=?1 ORDER BY i", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid);
    while (sqlite3_step(st) == SQLITE_ROW) {
        int rl = sqlite3_column_int(st, 0);
        if (t.n) { if (rl != prev) for (int k = prev; k < rl; k++) sb_put(&t, "\n", 1); else sb_put(&t, " ", 1); }
        prev = rl;
        const char *x = (const char *)sqlite3_column_text(st, 1), *y = (const char *)sqlite3_column_text(st, 2);
        sb_put(&t, x ? x : "", x ? strlen(x) : 0); sb_put(&w, y ? y : "", y ? strlen(y) : 0); sb_put(&w, "|", 1);
    }
    sqlite3_finalize(st);
    char path[4096]; snprintf(path, sizeof path, "%s/%s/%s.rm", root, doc, page);
    if (rm_read_file(path, pg)) { free(t.s); free(w.s); return 3; }
    *text = t.s ? t.s : strdup(""); *ws = w.s ? w.s : strdup("");
    oc_page_build(*text, *ws, pg, p);
    return 0;
}

static int q_strip(sqlite3 *db, const char *root, const char *page, int row, sink *out) {
    rm_page pg; oc_page p; char *text = NULL, *ws = NULL;
    int rc = load_page(db, root, page, &pg, &p, &text, &ws);
    if (rc) return rc;
    if (row < 0 || row >= p.nrows) { oc_page_free(&p); rm_free(&pg); free(text); free(ws); return 3; }
    /* the row's words, and the marks that belong to it (its checkbox, its underline or strike, a box around it) */
    char *take = calloc(pg.nlines + 1, 1);
    for (size_t i = 0; i < p.nw; i++) if (p.w[i].row == row) for (int k = 0; k < p.w[i].ncore; k++) take[p.w[i].core[k]] = 1;
    for (size_t m = 0; m < p.nmarks; m++) {
        const oc_mark *mk = &p.marks[m]; int mine = mk->type == OC_CHECKBOX && mk->line == row;
        if (mk->type != OC_RULE && mk->type != OC_VRULE)
            for (int k = 0; k < mk->nwords && !mine; k++) mine = p.w[mk->words[k]].row == row;
        if (mine) for (int k = 0; k < mk->nstrokes; k++) take[mk->strokes[k]] = 1;
    }
    /* loose ink (dots, arrows, doodles) lying wholly beside the row, as the mockups' cuttings keep it */
    if (p.rowhas[row]) {
        char *used = calloc(pg.nlines + 1, 1); const double *rb = p.rowbox[row];
        for (size_t i = 0; i < p.nw; i++) for (int k = 0; k < p.w[i].ncore; k++) used[p.w[i].core[k]] = 1;
        for (size_t li = 0; li < pg.nlines; li++) {
            const rm_line *l = &pg.lines[li]; if (used[li] || take[li] || l->anchored || !l->npts) continue;
            int in = 1;
            for (size_t j = 0; j < l->npts && in; j++)
                in = l->pts[j].x >= rb[0] - 14 && l->pts[j].x <= rb[2] + 14 && l->pts[j].y >= rb[1] - 44 && l->pts[j].y <= rb[3] + 44;
            if (in) take[li] = 1;
        }
        free(used);
    }
    double box[4] = { 1e300, 1e300, -1e300, -1e300 }; int n = 0;
    for (size_t li = 0; li < pg.nlines; li++) if (take[li]) {
        const rm_line *l = &pg.lines[li]; n++;
        for (size_t j = 0; j < l->npts; j++) {
            if (l->pts[j].x < box[0]) box[0] = l->pts[j].x; if (l->pts[j].y < box[1]) box[1] = l->pts[j].y;
            if (l->pts[j].x > box[2]) box[2] = l->pts[j].x; if (l->pts[j].y > box[3]) box[3] = l->pts[j].y;
        }
    }
    sb b = { 0 };
    sb_put(&b, "{\"page\":", 8); sb_jsonz(&b, page); sb_printf(&b, ",\"line\":%d,\"H\":%.1f,\"strokes\":%d", row, p.H, n);
    if (n) sb_box(&b, "bbox", box);
    sb_put(&b, ",\"words\":[", 10); int fw = 1;          /* so a tap on the ink can name the word under it */
    for (size_t i = 0; i < p.nw; i++) if (p.w[i].row == row && p.w[i].has_box) {
        sb_printf(&b, "%s{\"i\":%zu,\"text\":", fw ? "" : ",", i); sb_json(&b, p.w[i].s, p.w[i].n);
        sb_put(&b, ",\"n\":", 5); sb_jsonz(&b, p.w[i].norm); sb_box(&b, "bbox", p.w[i].box); sb_put(&b, "}", 1); fw = 0;
    }
    sb_put(&b, "]}", 2); emit(out, &b);
    for (size_t li = 0; li < pg.nlines; li++) if (take[li]) {
        const rm_line *l = &pg.lines[li];
        char *keep = calloc(l->npts + 1, 1); keep[0] = 1; if (l->npts) keep[l->npts - 1] = 1;
        if (l->npts > 2) dp(l->pts, 0, l->npts - 1, 0.6, keep);
        uint16_t *wd = malloc((l->npts + 1) * sizeof *wd);
        for (size_t j = 0; j < l->npts; j++) wd[j] = l->pts[j].width;
        qsort(wd, l->npts, sizeof *wd, cmp_u16);
        sb_printf(&b, "{\"id\":\"%u:%u\",\"tool\":%u,\"color\":%u,\"w\":%.2f,\"pts\":[", l->a, l->c, l->tool, l->color, l->npts ? wd[l->npts / 2] / 4.0 : 0);
        int first = 1;
        for (size_t j = 0; j < l->npts; j++) if (keep[j]) { sb_printf(&b, "%s%.1f,%.1f", first ? "" : ",", l->pts[j].x, l->pts[j].y); first = 0; }
        sb_put(&b, "]}", 2); emit(out, &b); free(keep); free(wd);
    }
    free(b.s); free(take); oc_page_free(&p); rm_free(&pg); free(text); free(ws);
    return 0;
}

/* One request: argv[0] is the verb. Returns an exit code (0 ok, 2 bad request, 3 not found). */
static int dispatch(sqlite3 *db, const char *root, int argc, char **argv, sink *out) {
    if (argc < 1) return 2;
    int fuzzy = argc >= 2 && !strcmp(argv[argc - 1], "fuzzy");
    if (!strcmp(argv[0], "ping")) { sb b = { 0 }; sb_printf(&b, "{\"pong\":true}"); emit(out, &b); free(b.s); return 0; }
    if (!strcmp(argv[0], "status")) return q_status(db, out);
    if (!strcmp(argv[0], "tides")) return q_tides(db, argc >= 2 ? argv[1] : NULL, out);
    if (!strcmp(argv[0], "concordance") && argc >= 2) return q_concordance(db, argv[1], fuzzy, out);
    if (!strcmp(argv[0], "search") && argc >= 2) return q_search(db, argv + 1, argc - 1 - fuzzy, fuzzy, out);
    if (!strcmp(argv[0], "page") && argc >= 2) return q_page(db, argv[1], out);
    if (!strcmp(argv[0], "contents")) return q_contents(db, out);
    if (!strcmp(argv[0], "loose_ends")) return q_loose_ends(db, argc >= 2 && !strcmp(argv[1], "all"), out);
    if (!strcmp(argv[0], "strip") && argc >= 3) return q_strip(db, root, argv[1], atoi(argv[2]), out);
    if (!strcmp(argv[0], "related") && argc >= 2) return oc_q_related(db, argv[1], argc >= 3 ? atoi(argv[2]) : 3, out);
    if (!strcmp(argv[0], "links")) return oc_q_links(db, out);
    if ((!strcmp(argv[0], "unlink") || !strcmp(argv[0], "relink")) && argc >= 3) return q_unlink(argv[1], argv[2], argv[0][0] == 'u', out);
    if (!strcmp(argv[0], "concept") && argc >= 2) return oc_q_concept(db, argv + 1, argc - 1, out);
    if (!strcmp(argv[0], "errata")) return oc_q_errata(db, out);
    if (!strcmp(argv[0], "register")) return oc_q_register(db, argc >= 2 ? argv[1] : NULL, out);
    if (!strcmp(argv[0], "catalog")) return oc_q_catalog(db, out);
    if (!strcmp(argv[0], "heads")) return oc_q_heads(db, argc > 1 ? atoi(argv[1]) : 3, out);
    if (!strcmp(argv[0], "almanac")) return oc_q_almanac(db, argc > 1 ? atoi(argv[1]) : 0, out);
    if (!strcmp(argv[0], "echoes")) return q_echoes(db, argc > 1 ? atoll(argv[1]) : 0, argc > 2 ? atoi(argv[2]) : 3, out);
    if (!strcmp(argv[0], "unread")) {
        sqlite3_stmt *st; sb b = { 0 };
        sqlite3_prepare_v2(db, "SELECT doc, page, n, title, modified, strokes FROM unread ORDER BY modified DESC, doc, n", -1, &st, NULL);
        while (sqlite3_step(st) == SQLITE_ROW) {
            sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
            sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
            sb_printf(&b, ",\"n\":%d,\"title\":", sqlite3_column_int(st, 2)); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 3));
            sb_printf(&b, ",\"modified\":%lld,\"strokes\":%d}", (long long)sqlite3_column_int64(st, 4), sqlite3_column_int(st, 5)); emit(out, &b);
        }
        sqlite3_finalize(st); free(b.s); return 0;
    }
    return 2;
}
static int cmd_query(const char *derived, int argc, char **argv) {
    const char *root = NULL;
    if (argc >= 2 && !strcmp(argv[0], "--rm")) { root = argv[1]; argc -= 2; argv += 2; }
    if (argc < 1) return 2;
    sqlite3 *db; char uri[4096]; snprintf(uri, sizeof uri, "file:%s?mode=ro", derived);
    if (sqlite3_open_v2(uri, &db, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, NULL) != SQLITE_OK) { fprintf(stderr, "open %s\n", derived); return 1; }
    yours_beside(derived); attach_yours(db, 1);
    /* search uses a TEMP table, which a read-only connection may still create */
    sink out = { out_stdout, NULL }; double t0 = now_ms();
    int rc = dispatch(db, root, argc, argv, &out);
    fprintf(stderr, "{\"verb\":\"%s\",\"rc\":%d,\"ms\":%.2f}\n", argv[0], rc, now_ms() - t0);
    sqlite3_close(db); return rc;
}

/* ---- AppLoad backend ----------------------------------------------------------------------------- */
#define MSG_REQUEST 1
#define MSG_OUTPUT 2
#define MSG_DONE 3
#define MSG_TERMINATE -1
#define MAX_MSG (1 << 20)
struct header { int type; int length; };
typedef struct { int sock; const char *id; } reply;

static int send_msg(int sock, int type, const char *id, const char *data, size_t len) {
    size_t idlen = strlen(id), total = idlen + 1 + len; char *buf = malloc(total);
    if (!buf) return -1;
    memcpy(buf, id, idlen); buf[idlen] = '\n'; if (len) memcpy(buf + idlen + 1, data, len);
    struct header h = { type, (int)total };
    int ok = send(sock, &h, sizeof h, MSG_NOSIGNAL) == (ssize_t)sizeof h && send(sock, buf, total, MSG_NOSIGNAL) == (ssize_t)total;
    free(buf); return ok ? 0 : -1;
}
/* Each result is one type-2 message ending in a newline, so a frontend that concatenates chunks
   (as the Mods app does) still gets JSON lines. */
static void out_socket(void *ctx, const char *line, size_t n) {
    reply *r = ctx; char *buf = malloc(n + 1); if (!buf) return;
    memcpy(buf, line, n); buf[n] = '\n'; send_msg(r->sock, MSG_OUTPUT, r->id, buf, n + 1); free(buf);
}

typedef struct { char live[4096], root[4096], copy[4096], derived[4096]; long long seen_mtime; double last_refresh; } state;
static long long mtime_ns(const char *p) { struct stat s; return stat(p, &s) ? -1 : (long long)s.st_mtim.tv_sec * 1000000000LL + s.st_mtim.tv_nsec; }

static int refresh(state *S, sqlite3 *db, sb *summary) {
    long long mt = mtime_ns(S->live);
    char tmp[4200]; snprintf(tmp, sizeof tmp, "%s.tmp", S->copy); unlink(tmp);
    int steps = 0; double ms = 0;
    if (snapshot(S->live, tmp, &steps, &ms)) { unlink(tmp); sb_printf(summary, "{\"refresh\":false,\"error\":\"snapshot\"}"); return 1; }
    rename(tmp, S->copy);
    sb_printf(summary, "{\"refresh\":true,\"snapshot_ms\":%.1f,\"build\":", ms);
    int rc = build(db, S->copy, S->root, summary);
    sb_put(summary, "}", 1);
    S->seen_mtime = mt; S->last_refresh = now_ms();
    return rc;
}
/* Debounced: refresh when the live index changed and the last refresh is at least 30 s old. */
static void maybe_refresh(state *S, sqlite3 *db) {
    long long mt = mtime_ns(S->live);
    if (mt < 0 || mt == S->seen_mtime || now_ms() - S->last_refresh < 30000) return;
    sb s = { 0 }; refresh(S, db, &s); fprintf(stderr, "%s\n", s.s ? s.s : ""); free(s.s);
}

static int cmd_serve(const char *sockpath) {
    signal(SIGPIPE, SIG_IGN);
    state S = { 0 }; const char *x = getenv("OCO_XOCHITL"), *st = getenv("OCO_STATE");
    x = x ? x : "/home/root/.local/share/remarkable/xochitl"; st = st ? st : "/home/root/.local/share/ocotillo/ink";
    { char up[4096]; snprintf(up, sizeof up, "%s", st); char *sl = strrchr(up, '/'); if (sl && sl != up) { *sl = 0; mkdir(up, 0755); } }
    mkdir(st, 0755);   /* its own folder: /home/root/.local/share/ocotillo also holds ocotillo-screens' plates */
    static char lexpath[4200];
    if (!g_lexicon) {
        snprintf(lexpath, sizeof lexpath, "%s/lexicon.txt", st);
        if (access(lexpath, R_OK) == 0) g_lexicon = lexpath;
        else if (g_self_dir[0]) { snprintf(lexpath, sizeof lexpath, "%s/lexicon.txt", g_self_dir); if (access(lexpath, R_OK) == 0) g_lexicon = lexpath; }
    }
    static char compath[4200];
    if (!g_common) {
        snprintf(compath, sizeof compath, "%s/common-en.txt", st);
        if (access(compath, R_OK) == 0) g_common = compath;
        else if (g_self_dir[0]) { snprintf(compath, sizeof compath, "%s/common-en.txt", g_self_dir); if (access(compath, R_OK) == 0) g_common = compath; }
    }
    snprintf(S.live, sizeof S.live, "%s/rm-search-index.db", x); snprintf(S.root, sizeof S.root, "%s", x);
    snprintf(S.copy, sizeof S.copy, "%s/index-copy.db", st); snprintf(S.derived, sizeof S.derived, "%s/ocotillo.db", st);
    S.seen_mtime = -2; S.last_refresh = -1e12;
    sqlite3 *db; if (open_derived(S.derived, &db)) return 1;
    snprintf(g_yours, sizeof g_yours, "%s/yours.db", st); attach_yours(db, 0);
    int sock = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (sock < 0) { perror("socket"); return 1; }
    struct sockaddr_un addr = { 0 }; addr.sun_family = AF_UNIX; snprintf(addr.sun_path, sizeof addr.sun_path, "%s", sockpath);
    if (connect(sock, (struct sockaddr *)&addr, sizeof addr) < 0) { perror("connect"); return 1; }
    maybe_refresh(&S, db);
    char *msg = malloc(MAX_MSG + 1); if (!msg) return 1;
    for (;;) {
        struct pollfd pf = { sock, POLLIN, 0 };
        int pr = poll(&pf, 1, 60000);
        if (pr < 0) { if (errno == EINTR) continue; break; }
        if (pr == 0) { maybe_refresh(&S, db); continue; }
        struct header h; ssize_t r = recv(sock, &h, sizeof h, 0);
        if (r < (ssize_t)sizeof h || h.length < 0 || h.length > MAX_MSG) break;
        size_t got = 0;
        if (h.length > 0) { r = recv(sock, msg, (size_t)h.length, 0); if (r <= 0) break; got = (size_t)r; }
        msg[got] = 0;
        if (h.type == MSG_TERMINATE) break;
        if (h.type != MSG_REQUEST) continue;
        /* "<id>\n<verb>\n<arg>..." */
        char *argv[64]; int argc = 0; char *id = msg, *p = strchr(msg, '\n');
        if (p) { *p++ = 0; while (p && argc < 64) { char *nl = strchr(p, '\n'); if (nl) *nl++ = 0; argv[argc++] = p; p = nl; } }
        if (strlen(id) > 64) continue;
        reply rp = { sock, id }; sink out = { out_socket, &rp }; int rc;
        if (argc >= 1 && !strcmp(argv[0], "refresh")) {
            sb s = { 0 }; rc = refresh(&S, db, &s); emit(&out, &s); free(s.s);
        } else { maybe_refresh(&S, db); rc = dispatch(db, S.root, argc, argv, &out); }
        char num[16]; snprintf(num, sizeof num, "%d", rc);
        if (send_msg(sock, MSG_DONE, id, num, strlen(num)) < 0) break;
    }
    free(msg); sqlite3_close(db); return 0;
}

int main(int argc, char **argv) {
    const char *self = strrchr(argv[0], '/'); self = self ? self + 1 : argv[0];
    if (self != argv[0]) snprintf(g_self_dir, sizeof g_self_dir, "%.*s", (int)(self - 1 - argv[0]), argv[0]);
    g_lexicon = getenv("OCO_LEXICON"); g_common = getenv("OCO_COMMON");
    if (!strcmp(self, "entry") && argc == 2) return cmd_serve(argv[1]);   /* started by AppLoad */
    if (argc >= 4 && !strcmp(argv[1], "snapshot")) return cmd_snapshot(argv[2], argv[3]);
    if (argc >= 3 && !strcmp(argv[1], "dump")) return cmd_dump(argv[2]);
    if (argc >= 5 && !strcmp(argv[1], "concordance")) return cmd_concordance(argv[2], argv[3], argv[4], argc >= 6 && !strcmp(argv[5], "--fuzzy"));
    if (argc >= 5 && !strcmp(argv[1], "build")) return cmd_build(argv[2], argv[3], argv[4]);
    if (argc >= 4 && !strcmp(argv[1], "q")) return cmd_query(argv[2], argc - 3, argv + 3);
    if (argc >= 3 && !strcmp(argv[1], "serve")) return cmd_serve(argv[2]);
    fprintf(stderr, "usage:\n  ocohelper snapshot <live.db> <copy.db>\n  ocohelper dump <page.rm>\n"
                    "  ocohelper concordance <copy.db> <rm root> <word> [--fuzzy]\n  ocohelper build <copy.db> <rm root> <derived.db>\n"
                    "  ocohelper q <derived.db> [--rm <root>] status | concordance <word> [fuzzy] | search <words...> [fuzzy] | page <pageId> | contents | loose_ends [all] | strip <pageId> <row> | related <pageId> [k] | concept <word...> | errata | unread | register [<letter>|all]\n"
                    "  ocohelper serve <socket>\n");
    return 2;
}
