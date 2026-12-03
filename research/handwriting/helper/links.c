/* links.c: the concept lexicon and related pages, for Ocotillo's research helper.
 *
 * Everything here is computed from the derived index's words table, not from the ink, so it can be
 * redone at any time (for example when the lexicon changes) without reading a single .rm file.
 *
 *   concept hits   where a lexicon term was written: greedy longest match over the page's tokens.
 *                  An ambiguous term ("MI", "bp") counts only on a page that already holds two or
 *                  more unambiguous concepts, so "MI" beside "Detroit" stays Michigan.
 *   page vectors   content words plus concept tokens (C:x once per hit, P:parent once per page),
 *                  sublinear TF-IDF, L2 norm. This is "shared words + concept lexicon" from
 *                  ../linking (09-note-linking.md), without the fuzzy step.
 *   related        the pages most like one page, kept only when the link can explain itself: a shared
 *                  concept, two shared rare words, or one rare word of 4+ letters written on these two
 *                  pages only ("no explanation, no slip"). A word common in everyday English (Zipf 4.5+,
 *                  table tz, kept by register.c from common-en.txt) is never rare. Pages with fewer than
 *                  three content words never link; a page in the same notebook scores x0.6 (the
 *                  surprise is elsewhere). E13's rules, as tests/compare_links.py re-implements them.
 *   concept        every row where a concept was written, in any of its written forms.
 *   errata         words that look misread, with the reading the library suggests: a word written
 *                  more often elsewhere, or a lexicon term, a single edit away (lab fuzzy_groups rules).
 *                  "Strong" ones (letters mixed with digits: metoprolo1) are also read as their
 *                  suggestion when tagging concepts; $OCO_FUZZY=0 turns that off, 2 uses every one.
 *
 * The lexicon is a text file in the format of ../linking/data/lexicon.txt:
 *   CONCEPT | parents | term; term; =canonical long name; ?ambiguous term
 */
#include <ctype.h>
#include <math.h>
#include <stdint.h>
#include <sys/stat.h>
#include <time.h>
#include "links.h"

const char *OC_LINKS_SCHEMA =
    "CREATE TABLE IF NOT EXISTS concepts(cid TEXT PRIMARY KEY, name TEXT, parents TEXT) WITHOUT ROWID;"
    "CREATE TABLE IF NOT EXISTS lexterms(key TEXT NOT NULL, cid TEXT NOT NULL, amb INT, PRIMARY KEY(key, cid)) WITHOUT ROWID;"
    "CREATE TABLE IF NOT EXISTS chits(pid INT NOT NULL, cid TEXT NOT NULL, row INT, i0 INT, i1 INT, surface TEXT, form TEXT,"
    "  amb INT, x0 REAL, y0 REAL, x1 REAL, y1 REAL);"
    "CREATE INDEX IF NOT EXISTS chits_cid ON chits(cid);"
    "CREATE INDEX IF NOT EXISTS chits_pid ON chits(pid);"
    "CREATE TABLE IF NOT EXISTS pterms(pid INT NOT NULL, t TEXT NOT NULL, c INT, PRIMARY KEY(pid, t)) WITHOUT ROWID;"
    "CREATE INDEX IF NOT EXISTS pterms_t ON pterms(t, pid, c);"
    "CREATE TABLE IF NOT EXISTS tdf(t TEXT PRIMARY KEY, df INT) WITHOUT ROWID;"
    "CREATE TABLE IF NOT EXISTS pvec(pid INTEGER PRIMARY KEY, nrm REAL, ncontent INT);"
    "CREATE TABLE IF NOT EXISTS errata(norm TEXT PRIMARY KEY, suggest TEXT, why TEXT, strong INT, n INT) WITHOUT ROWID;";
const char *OC_LINKS_DROP =
    "DROP TABLE IF EXISTS concepts; DROP TABLE IF EXISTS lexterms; DROP TABLE IF EXISTS chits;"
    "DROP TABLE IF EXISTS pterms; DROP TABLE IF EXISTS tdf; DROP TABLE IF EXISTS pvec; DROP TABLE IF EXISTS errata;";

static double lk_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

#include "smap.h"

/* ---- word lists ------------------------------------------------------------------------------- */
/* linking/scripts/common.py STOP: never a term of a page vector */
static const char *STOP_WORDS =
    "a an and the of to in for on with at by from as is are was were be been it its this that these those "
    "or if then than so not no do does did done can could should would will may might must i me my we our you your he she "
    "they them his her their there here what which who whom when where why how all any some each other more most less very "
    "just also only about into over after before up down out off again further once both few own same too s t re ll ve d m "
    "w/ w x vs per via get got go went one two three four five";
/* lab/ocotillo_index.py LINK_STOP + GENERIC: hedges, dates and everyday verbs never explain a link */
static const char *QUIET_WORDS =
    "probably maybe really those seem seems may dont don't next consider also still just very much "
    "thing things something today tomorrow yesterday week weeks month months year years time "
    "january february march april may june july august september october november december "
    "monday tuesday wednesday thursday friday saturday sunday "
    "ask call line draft evening art first start check read make need keep find use small good hard plan list";
static smap g_stop, g_quiet;
static void words_into(smap *m, const char *s) {
    char w[64]; size_t n = 0;
    for (const char *p = s;; p++) {
        if (*p && *p != ' ') { if (n < sizeof w - 1) w[n++] = *p; continue; }
        if (n) { w[n] = 0; smap_put(m, w, 1); n = 0; }
        if (!*p) break;
    }
}
static void lists_init(void) { if (!g_stop.cap) { words_into(&g_stop, STOP_WORDS); words_into(&g_quiet, QUIET_WORDS); } }
static int all_digits(const char *t) { for (; *t; t++) if (!isdigit((unsigned char)*t)) return 0; return 1; }
/* recogniser junk: tokens that are mostly not letters */
static int junk(const char *t) { size_t a = 0, n = strlen(t); for (size_t i = 0; i < n; i++) a += isalpha((unsigned char)t[i]) != 0; return a < .6 * (n ? n : 1); }
static int content(const char *t) { return !all_digits(t) && smap_get(&g_stop, t) < 0; }
static int quiet(const char *t) { return smap_get(&g_quiet, t) >= 0 || junk(t); }
int oc_not_a_term(const char *t) { lists_init(); return !content(t) || quiet(t); }

/* ---- tokens: Python's re.findall(r"[a-z0-9]+", text.lower()); any other byte separates ---------- */
typedef struct { char **t; int *w; int n, cap; } toks;
static void toks_add(toks *L, const char *s, size_t n, int w) {
    if (L->n == L->cap) { L->cap = L->cap ? L->cap * 2 : 64; L->t = realloc(L->t, L->cap * sizeof *L->t); L->w = realloc(L->w, L->cap * sizeof *L->w); }
    char *c = malloc(n + 1); memcpy(c, s, n); c[n] = 0; L->t[L->n] = c; L->w[L->n++] = w;
}
static void tokenize(const char *text, int w, toks *L) {
    char buf[128]; size_t n = 0;
    for (const char *p = text ? text : "";; p++) {
        unsigned char c = (unsigned char)*p;
        if (c && c < 128 && isalnum(c)) { if (n < sizeof buf - 1) buf[n++] = (char)tolower(c); continue; }
        if (n) { toks_add(L, buf, n, w); n = 0; }
        if (!c) break;
    }
}
static void toks_free(toks *L) { for (int i = 0; i < L->n; i++) free(L->t[i]); free(L->t); free(L->w); memset(L, 0, sizeof *L); }
static void join_key(toks *L, int a, int b, sb *k) {   /* tokens a..b-1 joined by spaces */
    k->n = 0; if (k->s) k->s[0] = 0;
    for (int i = a; i < b; i++) { if (i > a) sb_put(k, " ", 1); sb_put(k, L->t[i], strlen(L->t[i])); }
    if (!k->s) sb_put(k, "", 0);
}

/* ---- the lexicon ------------------------------------------------------------------------------ */
typedef struct { char *id, *name, *parents; int par[16], npar; } concept;
typedef struct { int c[8], nc, amb; } term;
typedef struct { concept *c; int nc; smap cidx; term *t; int nt; smap tidx; int maxn; uint64_t hash; } lexicon;

static char *trim(char *s) { while (*s && isspace((unsigned char)*s)) s++; char *e = s + strlen(s); while (e > s && isspace((unsigned char)e[-1])) *--e = 0; return s; }
static int lex_load(const char *path, lexicon *L) {
    memset(L, 0, sizeof *L);
    FILE *f = path ? fopen(path, "rb") : NULL; if (!f) return -1;
    char line[8192]; L->hash = 1469598103934665603ULL;
    sb key = { 0 };
    while (fgets(line, sizeof line, f)) {
        for (char *p = line; *p; p++) { L->hash ^= (unsigned char)*p; L->hash *= 1099511628211ULL; }
        char *s = trim(line); if (!*s || *s == '#') continue;
        char *b1 = strchr(s, '|'); if (!b1) continue; *b1 = 0;
        char *b2 = strchr(b1 + 1, '|'); if (!b2) continue; *b2 = 0;
        char *id = trim(s), *par = trim(b1 + 1), *terms = trim(b2 + 1);
        if (!*id || smap_get(&L->cidx, id) >= 0) continue;
        L->c = realloc(L->c, (L->nc + 1) * sizeof *L->c);
        concept *c = &L->c[L->nc]; memset(c, 0, sizeof *c);
        c->id = strdup(id); c->parents = strdup(par); smap_put(&L->cidx, id, L->nc);
        /* name: the =canonical term, else the first term with a space, else the first term */
        char *first = NULL, *spaced = NULL, *canon = NULL;
        for (char *t = strtok(terms, ";"); t; t = strtok(NULL, ";")) {
            t = trim(t); if (!*t) continue;
            if (*t == '=' && !canon) canon = t + 1;
            while (*t == '=') t++;
            int amb = *t == '?'; while (*t == '?') t++;
            if (!first) first = t;
            if (!spaced && strchr(t, ' ')) spaced = t;
            toks tk = { 0 }; tokenize(t, 0, &tk);
            if (tk.n) {
                join_key(&tk, 0, tk.n, &key);
                int ti = smap_get(&L->tidx, key.s);
                if (ti < 0) { L->t = realloc(L->t, (L->nt + 1) * sizeof *L->t); memset(&L->t[L->nt], 0, sizeof *L->t); ti = L->nt++; smap_put(&L->tidx, key.s, ti); }
                term *e = &L->t[ti]; int dup = 0;
                for (int k = 0; k < e->nc; k++) dup |= e->c[k] == L->nc;
                if (!dup && e->nc < 8) e->c[e->nc++] = L->nc;
                e->amb |= amb;
                if (tk.n > L->maxn) L->maxn = tk.n;
            }
            toks_free(&tk);
        }
        c->name = strdup(canon ? canon : spaced ? spaced : first ? first : id);
        L->nc++;
    }
    fclose(f); free(key.s);
    for (int i = 0; i < L->nc; i++) {          /* parents may be defined further down the file */
        char *p = strdup(L->c[i].parents);
        for (char *t = strtok(p, ","); t; t = strtok(NULL, ",")) {
            int k = smap_get(&L->cidx, trim(t));
            if (k >= 0 && L->c[i].npar < 16) L->c[i].par[L->c[i].npar++] = k;
        }
        free(p);
    }
    return 0;
}
static void lex_free(lexicon *L) {
    for (int i = 0; i < L->nc; i++) { free(L->c[i].id); free(L->c[i].name); free(L->c[i].parents); }
    free(L->c); free(L->t); smap_free(&L->cidx); smap_free(&L->tidx); memset(L, 0, sizeof *L);
}

/* ---- tagging one page ------------------------------------------------------------------------- */
typedef struct { int i, row, has; char *text, *norm; double box[4]; } lword;
typedef struct { int a, b, term; } match;
typedef struct { sqlite3_stmt *words, *hit, *pterm, *pvec; smap fix; char **fixed; int cap_fixed; } tagger;   /* fix: norm -> reading */

/* the written words a..b, joined, without punctuation at either end */
static void surface(const lword *w, int a, int b, sb *o) {
    o->n = 0; if (o->s) o->s[0] = 0;
    for (int i = a; i <= b; i++) { if (i > a) sb_put(o, " ", 1); sb_put(o, w[i].text, strlen(w[i].text)); }
    if (!o->s) { sb_put(o, "", 0); return; }
    size_t s = 0, e = o->n;
    while (s < e && strchr(".,;:!?()[]\"'", o->s[s])) s++;
    while (e > s && strchr(".,;:!?()[]\"'", o->s[e - 1])) e--;
    memmove(o->s, o->s + s, e - s); o->n = e - s; o->s[o->n] = 0;
}

static int tag_page(sqlite3 *db, const lexicon *L, tagger *T, sqlite3_int64 pid) {
    (void)db;
    lword *w = NULL; int nw = 0, cap = 0;
    sqlite3_bind_int64(T->words, 1, pid);
    while (sqlite3_step(T->words) == SQLITE_ROW) {
        if (nw == cap) { cap = cap ? cap * 2 : 128; w = realloc(w, cap * sizeof *w); }
        lword *x = &w[nw++]; x->i = sqlite3_column_int(T->words, 0); x->row = sqlite3_column_int(T->words, 1);
        const char *t = (const char *)sqlite3_column_text(T->words, 2); x->text = strdup(t ? t : "");
        x->has = sqlite3_column_type(T->words, 3) != SQLITE_NULL;
        for (int k = 0; k < 4; k++) x->box[k] = sqlite3_column_double(T->words, 3 + k);
        const char *nm = (const char *)sqlite3_column_text(T->words, 7); x->norm = strdup(nm ? nm : "");
    }
    sqlite3_reset(T->words);
    toks tk = { 0 };
    for (int i = 0; i < nw; i++) {          /* a misread word is matched as its suggested reading */
        int f = T->fix.cap ? smap_get(&T->fix, w[i].norm) : -1;
        tokenize(f >= 0 ? T->fixed[f] : w[i].text, i, &tk);
    }

    /* greedy longest match, as linking/scripts/common.py Lexicon.match */
    match *m = NULL; int nm = 0; sb key = { 0 };
    if (L->nt) {
        m = malloc((tk.n + 1) * sizeof *m);
        for (int i = 0; i < tk.n;) {
            int hit = 0;
            for (int n = L->maxn < tk.n - i ? L->maxn : tk.n - i; n >= 1; n--) {
                join_key(&tk, i, i + n, &key); int ti = smap_get(&L->tidx, key.s);
                if (ti >= 0) { m[nm].a = i; m[nm].b = i + n; m[nm].term = ti; nm++; i += n; hit = 1; break; }
            }
            if (!hit) i++;
        }
    }
    /* the context gate: ambiguous terms count only beside two or more unambiguous concepts */
    char *sure = L->nc ? calloc(L->nc, 1) : NULL; int nsure = 0, *got = L->nc ? calloc(L->nc, sizeof(int)) : NULL;
    for (int j = 0; j < nm; j++) if (!L->t[m[j].term].amb)
        for (int k = 0; k < L->t[m[j].term].nc; k++) { int c = L->t[m[j].term].c[k]; if (!sure[c]) { sure[c] = 1; nsure++; } }
    sb sf = { 0 };
    for (int j = 0; j < nm; j++) {
        const term *e = &L->t[m[j].term];
        if (e->amb && nsure < 2) continue;
        int a = tk.w[m[j].a], b = tk.w[m[j].b - 1];
        double bx[4] = { 1e9, 1e9, -1e9, -1e9 }; int has = 0;
        for (int i = a; i <= b; i++) if (w[i].has) {
            has = 1; if (w[i].box[0] < bx[0]) bx[0] = w[i].box[0]; if (w[i].box[1] < bx[1]) bx[1] = w[i].box[1];
            if (w[i].box[2] > bx[2]) bx[2] = w[i].box[2]; if (w[i].box[3] > bx[3]) bx[3] = w[i].box[3];
        }
        surface(w, a, b, &sf); join_key(&tk, m[j].a, m[j].b, &key);
        for (int k = 0; k < e->nc; k++) {
            got[e->c[k]]++;
            sqlite3_stmt *h = T->hit;
            sqlite3_bind_int64(h, 1, pid); sqlite3_bind_text(h, 2, L->c[e->c[k]].id, -1, SQLITE_STATIC);
            sqlite3_bind_int(h, 3, w[a].row); sqlite3_bind_int(h, 4, w[a].i); sqlite3_bind_int(h, 5, w[b].i);
            sqlite3_bind_text(h, 6, sf.s, -1, SQLITE_TRANSIENT); sqlite3_bind_text(h, 7, key.s, -1, SQLITE_TRANSIENT);
            sqlite3_bind_int(h, 8, e->amb);
            for (int q = 0; q < 4; q++) { if (has) sqlite3_bind_double(h, 9 + q, bx[q]); else sqlite3_bind_null(h, 9 + q); }
            sqlite3_step(h); sqlite3_reset(h);
        }
    }
    /* the page's terms: content words, C:<concept> per hit, P:<parent> once */
    smap tf = { 0 }; char **order = NULL; int nt = 0, ncontent = 0; smap seenq = { 0 };
    for (int i = 0; i < tk.n; i++) {
        const char *t = tk.t[i]; if (!content(t)) continue;
        int v = smap_get(&tf, t);
        if (v < 0) { order = realloc(order, (nt + 1) * sizeof *order); order[nt++] = strdup(t); v = 0; }
        smap_put(&tf, t, v + 1);
        if (!quiet(t) && smap_get(&seenq, t) < 0) { smap_put(&seenq, t, 1); ncontent++; }
    }
    char tmp[96];
    if (got) {
        int *par = calloc(L->nc, sizeof(int));
        for (int c = 0; c < L->nc; c++) if (got[c]) {
            snprintf(tmp, sizeof tmp, "C:%s", L->c[c].id); order = realloc(order, (nt + 1) * sizeof *order); order[nt++] = strdup(tmp); smap_put(&tf, tmp, got[c]);
            for (int k = 0; k < L->c[c].npar; k++) par[L->c[c].par[k]] = 1;
        }
        for (int c = 0; c < L->nc; c++) if (par[c]) {
            snprintf(tmp, sizeof tmp, "P:%s", L->c[c].id); order = realloc(order, (nt + 1) * sizeof *order); order[nt++] = strdup(tmp); smap_put(&tf, tmp, 1);
        }
        free(par);
    }
    for (int j = 0; j < nt; j++) {
        sqlite3_bind_int64(T->pterm, 1, pid); sqlite3_bind_text(T->pterm, 2, order[j], -1, SQLITE_STATIC);
        sqlite3_bind_int(T->pterm, 3, smap_get(&tf, order[j])); sqlite3_step(T->pterm); sqlite3_reset(T->pterm); free(order[j]);
    }
    sqlite3_bind_int64(T->pvec, 1, pid); sqlite3_bind_int(T->pvec, 2, ncontent); sqlite3_step(T->pvec); sqlite3_reset(T->pvec);
    free(order); smap_free(&tf); smap_free(&seenq); free(sf.s); free(key.s); free(sure); free(got); free(m);
    toks_free(&tk); for (int i = 0; i < nw; i++) { free(w[i].text); free(w[i].norm); } free(w);
    return nm;
}

static int lk_exec(sqlite3 *db, const char *sql) {
    char *err = NULL;
    if (sqlite3_exec(db, sql, NULL, NULL, &err) != SQLITE_OK) { fprintf(stderr, "links sql: %s\n", err ? err : "?"); sqlite3_free(err); return 1; }
    return 0;
}
static int lk_int(sqlite3 *db, const char *sql) {
    sqlite3_stmt *st; int v = 0;
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) == SQLITE_OK) { if (sqlite3_step(st) == SQLITE_ROW) v = sqlite3_column_int(st, 0); sqlite3_finalize(st); }
    return v;
}
static double idf(int N, int df) { return log((1.0 + N) / (1.0 + df)) + 1.0; }

/* ---- misreadings ------------------------------------------------------------------------------ */
static int lk_lev(const char *a, const char *b, int cap) {
    size_t n = strlen(a), m = strlen(b); int prev[128], cur[128];
    if (n >= 127 || m >= 127 || (n > m ? n - m : m - n) > (size_t)cap) return cap + 1;
    for (size_t j = 0; j <= m; j++) prev[j] = (int)j;
    for (size_t i = 1; i <= n; i++) {
        cur[0] = (int)i; int best = cur[0];
        for (size_t j = 1; j <= m; j++) {
            int c = prev[j - 1] + (a[i - 1] != b[j - 1]);
            if (prev[j] + 1 < c) c = prev[j] + 1;
            if (cur[j - 1] + 1 < c) c = cur[j - 1] + 1;
            cur[j] = c; if (c < best) best = c;
        }
        if (best > cap) return cap + 1;
        memcpy(prev, cur, (m + 1) * sizeof(int));
    }
    return prev[m];
}
/* letters mixed with digits, the recogniser's commonest slip (l/1, o/0, s/5): [a-z][0-9] or [0-9][a-z]{2} */
static int mixed(const char *t) {
    for (size_t i = 0; t[i] && t[i + 1]; i++) {
        if (islower((unsigned char)t[i]) && isdigit((unsigned char)t[i + 1])) return 1;
        if (isdigit((unsigned char)t[i]) && islower((unsigned char)t[i + 1]) && t[i + 2] && islower((unsigned char)t[i + 2])) return 1;
    }
    return 0;
}
/* one word is the other plus a letter at the end (deliver/delivery): inflection, not a misreading */
static int extends(const char *a, const char *b) { size_t n = strlen(a), m = strlen(b); return n != m && !strncmp(a, b, n < m ? n : m); }
/* the same word written with or without hyphens or other punctuation (HAS-BLED/hasbled) */
static int same_alnum(const char *a, const char *b) {
    for (;;) {
        while (*a && !isalnum((unsigned char)*a)) a++;
        while (*b && !isalnum((unsigned char)*b)) b++;
        if (!*a || !*b) return !*a && !*b;
        if (tolower((unsigned char)*a++) != tolower((unsigned char)*b++)) return 0;
    }
}
static int letters(const char *t) { int a = 0; for (; *t; t++) a += isalpha((unsigned char)*t) != 0; return a; }
/* edits allowed: difflib's ratio >= r is about edits <= (1 - r) * length */
static int edits(size_t a, size_t b, double r) { size_t L = a > b ? a : b; return (int)((1 - r) * L + 1e-9); }

typedef struct { char *t; int cf, len; } vword;
/* Rebuild the errata table from the vocabulary; pages holding a word whose reading changed go into
   temp.redone. Library rule: a word with letters and digits mixed, or of 9+ letters, reads as a word
   written more often, within ~12% edits (one edit up to 16 letters); without a digit, only a one-off
   against a word written 3+ times. Lexicon rule: a one-off or mixed word of 8+ letters reads as a
   one-word lexicon term within ~14% edits. A word that only adds a final letter to the other
   (deliver/delivery) is inflection and never an erratum. Returns the number of errata. */
static int compute_errata(sqlite3 *db, const lexicon *L) {
    lk_exec(db, "CREATE TEMP TABLE IF NOT EXISTS errata_old(norm TEXT PRIMARY KEY, suggest TEXT); DELETE FROM temp.errata_old;"
                "INSERT INTO temp.errata_old SELECT norm, suggest FROM errata; DELETE FROM errata;");
    vword *V = NULL; int nv = 0; sqlite3_stmt *st;
    sqlite3_prepare_v2(db, "SELECT t, cf FROM vocab WHERE length(t) >= 4", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char *t = (const char *)sqlite3_column_text(st, 0); if (!t || letters(t) < 2) continue;
        V = realloc(V, (nv + 1) * sizeof *V); V[nv].t = strdup(t); V[nv].cf = sqlite3_column_int(st, 1); V[nv].len = (int)strlen(t); nv++;
    }
    sqlite3_finalize(st);
    /* one-edit neighbours through shared deletion keys (a word and each of its one-letter deletions) */
    smap head = { 0 }; int *nxt = NULL, *val = NULL, ne = 0; char key[128];
    #define ADDKEY(k, v) do { int h_ = smap_get(&head, k); nxt = realloc(nxt, (ne + 1) * sizeof *nxt); val = realloc(val, (ne + 1) * sizeof *val); \
                              nxt[ne] = h_; val[ne] = v; smap_put(&head, k, ne); ne++; } while (0)
    for (int i = 0; i < nv; i++) {
        if (V[i].len < 8 || V[i].len >= 120) continue;
        ADDKEY(V[i].t, i);
        for (int d = 0; d < V[i].len; d++) { memcpy(key, V[i].t, d); strcpy(key + d, V[i].t + d + 1); ADDKEY(key, i); }
    }
    char **K = NULL; int nk = 0;                     /* one-word lexicon terms */
    for (size_t s = 0; s < L->tidx.cap; s++) if (L->tidx.k[s] && !strchr(L->tidx.k[s], ' ') && strlen(L->tidx.k[s]) >= 7) { K = realloc(K, (nk + 1) * sizeof *K); K[nk++] = L->tidx.k[s]; }
    sqlite3_stmt *ins; sqlite3_prepare_v2(db, "INSERT INTO errata VALUES(?1,?2,?3,?4,?5)", -1, &ins, NULL);
    int count = 0; int *cand = malloc((nv + 1) * sizeof *cand); char *seen = calloc(nv + 1, 1);
    for (int i = 0; i < nv; i++) {
        const vword *u = &V[i];
        if (L->tidx.cap && smap_get(&L->tidx, u->t) >= 0) continue;          /* a lexicon term is never a misreading */
        int mix = mixed(u->t), best = -1, bd = 99; const char *sugg = NULL, *why = NULL;
        if ((mix || u->len >= 9) && u->len < 120) {
            int nc = 0;
            /* candidates sharing a deletion key */
            for (int d = -1; d < u->len; d++) {
                if (d < 0) strcpy(key, u->t); else { memcpy(key, u->t, d); strcpy(key + d, u->t + d + 1); }
                for (int e = smap_get(&head, key); e >= 0; e = nxt[e]) if (!seen[val[e]]) { seen[val[e]] = 1; cand[nc++] = val[e]; }
            }
            for (int c = 0; c < nc; c++) {
                const vword *t = &V[cand[c]]; seen[cand[c]] = 0;
                if (cand[c] == i || t->cf <= u->cf || abs(t->len - u->len) > 1 || extends(u->t, t->t) || same_alnum(u->t, t->t)) continue;
                if (!mix && (u->cf > 1 || t->cf < 3)) continue;      /* without a digit, only a one-off against a word written 3+ times */
                int cap = edits(u->len, t->len, .88); if (cap < 1) continue;
                int d = lk_lev(u->t, t->t, cap);
                if (d <= cap && (d < bd || (d == bd && t->cf > V[best].cf))) { bd = d; best = cand[c]; }
            }
            /* two edits only for very long words: check those directly */
            if (best < 0 && u->len >= 16)
                for (int j = 0; j < nv; j++) {
                    const vword *t = &V[j];
                    if (j == i || t->cf <= u->cf || abs(t->len - u->len) > 1 || extends(u->t, t->t) || same_alnum(u->t, t->t)) continue;
                    if (!mix && (u->cf > 1 || t->cf < 3)) continue;
                    int cap = edits(u->len, t->len, .88), d = lk_lev(u->t, t->t, cap);
                    if (d <= cap && (d < bd || (d == bd && t->cf > V[best].cf))) { bd = d; best = j; }
                }
            if (best >= 0) { sugg = V[best].t; why = "library"; }
        }
        if (!sugg && (mix || u->cf == 1) && u->len >= 8)
            for (int k = 0; k < nk; k++) {
                int kl = (int)strlen(K[k]); if (abs(kl - u->len) > 1 || extends(u->t, K[k]) || same_alnum(u->t, K[k])) continue;
                int cap = edits(u->len, kl, .86); if (cap < 1) continue;
                int d = lk_lev(u->t, K[k], cap);
                if (d <= cap && d < bd) { bd = d; sugg = K[k]; why = "lexicon"; }
            }
        if (!sugg) continue;
        sqlite3_bind_text(ins, 1, u->t, -1, SQLITE_STATIC); sqlite3_bind_text(ins, 2, sugg, -1, SQLITE_STATIC);
        sqlite3_bind_text(ins, 3, why, -1, SQLITE_STATIC); sqlite3_bind_int(ins, 4, mix); sqlite3_bind_int(ins, 5, u->cf);
        sqlite3_step(ins); sqlite3_reset(ins); count++;
    }
    #undef ADDKEY
    sqlite3_finalize(ins); free(cand); free(seen); free(K); free(nxt); free(val); smap_free(&head);
    for (int i = 0; i < nv; i++) free(V[i].t);
    free(V);
    lk_exec(db, "INSERT OR IGNORE INTO temp.redone SELECT DISTINCT pid FROM words WHERE norm IN ("
                " SELECT norm FROM (SELECT norm, suggest FROM temp.errata_old EXCEPT SELECT norm, suggest FROM errata)"
                " UNION SELECT norm FROM (SELECT norm, suggest FROM errata EXCEPT SELECT norm, suggest FROM temp.errata_old))");
    return count;
}

int oc_links_update(sqlite3 *db, const char *lexicon_path, int any_change, sb *summary) {
    double t0 = lk_ms(); lists_init();
    lexicon L; int have = lex_load(lexicon_path, &L) == 0;
    const char *fz = getenv("OCO_FUZZY"); int fuzzy = fz ? atoi(fz) : 1;
    char hx[40]; if (have) snprintf(hx, sizeof hx, "%016llx/f%d", (unsigned long long)L.hash, fuzzy); else snprintf(hx, sizeof hx, "none/f%d", fuzzy);
    int lexchanged = 1;
    { sqlite3_stmt *st; if (sqlite3_prepare_v2(db, "SELECT v FROM meta WHERE k='lexicon'", -1, &st, NULL) == SQLITE_OK) {
          if (sqlite3_step(st) == SQLITE_ROW && sqlite3_column_text(st, 0)) lexchanged = strcmp((const char *)sqlite3_column_text(st, 0), hx) != 0;
          sqlite3_finalize(st); } }
    if (!any_change && !lexchanged) { lex_free(&L); sb_printf(summary, "{\"skipped\":true}"); return 0; }
    if (lexchanged) {
        lk_exec(db, "DELETE FROM concepts; DELETE FROM lexterms;");
        sqlite3_stmt *ic, *it;
        sqlite3_prepare_v2(db, "INSERT INTO concepts VALUES(?1,?2,?3)", -1, &ic, NULL);
        sqlite3_prepare_v2(db, "INSERT OR IGNORE INTO lexterms VALUES(?1,?2,?3)", -1, &it, NULL);
        for (int c = 0; c < L.nc; c++) {
            sqlite3_bind_text(ic, 1, L.c[c].id, -1, SQLITE_STATIC); sqlite3_bind_text(ic, 2, L.c[c].name, -1, SQLITE_STATIC);
            sqlite3_bind_text(ic, 3, L.c[c].parents, -1, SQLITE_STATIC); sqlite3_step(ic); sqlite3_reset(ic);
        }
        for (size_t s = 0; s < L.tidx.cap; s++) if (L.tidx.k[s]) {
            const term *e = &L.t[L.tidx.v[s]];
            for (int k = 0; k < e->nc; k++) {
                sqlite3_bind_text(it, 1, L.tidx.k[s], -1, SQLITE_STATIC); sqlite3_bind_text(it, 2, L.c[e->c[k]].id, -1, SQLITE_STATIC);
                sqlite3_bind_int(it, 3, e->amb); sqlite3_step(it); sqlite3_reset(it);
            }
        }
        sqlite3_finalize(ic); sqlite3_finalize(it);
        sqlite3_stmt *ms; sqlite3_prepare_v2(db, "INSERT INTO meta(k,v) VALUES('lexicon',?1) ON CONFLICT(k) DO UPDATE SET v=excluded.v", -1, &ms, NULL);
        sqlite3_bind_text(ms, 1, hx, -1, SQLITE_STATIC); sqlite3_step(ms); sqlite3_finalize(ms);
    }
    lk_exec(db, "DELETE FROM chits WHERE pid NOT IN (SELECT pid FROM pages); DELETE FROM pterms WHERE pid NOT IN (SELECT pid FROM pages);"
                "DELETE FROM pvec WHERE pid NOT IN (SELECT pid FROM pages);");
    double te = lk_ms(); int nerr = compute_errata(db, &L); te = lk_ms() - te;
    tagger T = { 0 }; sqlite3_stmt *sel, *dc, *dt;
    if (fuzzy) {
        sqlite3_stmt *fx; int nf = 0;
        sqlite3_prepare_v2(db, "SELECT norm, suggest FROM errata WHERE strong>=?1", -1, &fx, NULL);
        sqlite3_bind_int(fx, 1, fuzzy >= 2 ? 0 : 1);
        while (sqlite3_step(fx) == SQLITE_ROW) {
            T.fixed = realloc(T.fixed, (nf + 1) * sizeof *T.fixed); T.fixed[nf] = strdup((const char *)sqlite3_column_text(fx, 1));
            smap_put(&T.fix, (const char *)sqlite3_column_text(fx, 0), nf); nf++;
        }
        sqlite3_finalize(fx);
        T.cap_fixed = nf;
    }
    sqlite3_prepare_v2(db, "SELECT i, row, text, x0, y0, x1, y1, norm FROM words WHERE pid=?1 ORDER BY i", -1, &T.words, NULL);
    sqlite3_prepare_v2(db, "INSERT INTO chits VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12)", -1, &T.hit, NULL);
    sqlite3_prepare_v2(db, "INSERT INTO pterms VALUES(?1,?2,?3)", -1, &T.pterm, NULL);
    sqlite3_prepare_v2(db, "INSERT OR REPLACE INTO pvec(pid, nrm, ncontent) VALUES(?1, 0, ?2)", -1, &T.pvec, NULL);
    sqlite3_prepare_v2(db, lexchanged ? "SELECT pid FROM pages" : "SELECT pid FROM temp.redone WHERE pid IN (SELECT pid FROM pages)", -1, &sel, NULL);
    sqlite3_prepare_v2(db, "DELETE FROM chits WHERE pid=?1", -1, &dc, NULL);
    sqlite3_prepare_v2(db, "DELETE FROM pterms WHERE pid=?1", -1, &dt, NULL);
    int tagged = 0;
    if (sel) while (sqlite3_step(sel) == SQLITE_ROW) {
        sqlite3_int64 pid = sqlite3_column_int64(sel, 0);
        sqlite3_bind_int64(dc, 1, pid); sqlite3_step(dc); sqlite3_reset(dc);
        sqlite3_bind_int64(dt, 1, pid); sqlite3_step(dt); sqlite3_reset(dt);
        tag_page(db, &L, &T, pid); tagged++;
    }
    sqlite3_finalize(sel); sqlite3_finalize(dc); sqlite3_finalize(dt);
    sqlite3_finalize(T.words); sqlite3_finalize(T.hit); sqlite3_finalize(T.pterm); sqlite3_finalize(T.pvec);
    for (int i = 0; i < T.cap_fixed; i++) free(T.fixed[i]);
    free(T.fixed); smap_free(&T.fix);
    double t1 = lk_ms();
    /* document frequencies and norms move with every page, so they are redone whole (cheap) */
    lk_exec(db, "DELETE FROM tdf; INSERT INTO tdf SELECT t, count(*) FROM pterms GROUP BY t;");
    int N = lk_int(db, "SELECT count(*) FROM pages");
    sqlite3_stmt *it, *up;
    sqlite3_prepare_v2(db, "SELECT p.pid, p.c, d.df FROM pterms p JOIN tdf d ON d.t=p.t ORDER BY p.pid", -1, &it, NULL);
    sqlite3_prepare_v2(db, "UPDATE pvec SET nrm=?2 WHERE pid=?1", -1, &up, NULL);
    sqlite3_int64 cur = -1; double acc = 0;
    for (int more = 1; more;) {
        more = sqlite3_step(it) == SQLITE_ROW;
        sqlite3_int64 pid = more ? sqlite3_column_int64(it, 0) : -2;
        if (pid != cur && cur >= 0) { sqlite3_bind_int64(up, 1, cur); sqlite3_bind_double(up, 2, sqrt(acc)); sqlite3_step(up); sqlite3_reset(up); acc = 0; }
        if (!more) break;
        cur = pid; double x = (1 + log(sqlite3_column_int(it, 1))) * idf(N, sqlite3_column_int(it, 2)); acc += x * x;
    }
    sqlite3_finalize(it); sqlite3_finalize(up);
    sb_printf(summary, "{\"lexicon\":\"%s\",\"concepts\":%d,\"errata\":%d,\"errata_ms\":%.1f,\"tagged\":%d,\"hits\":%d,\"tag_ms\":%.1f,\"ms\":%.1f}",
              hx, L.nc, nerr, te, tagged, lk_int(db, "SELECT count(*) FROM chits"), t1 - t0, lk_ms() - t0);
    lex_free(&L);
    return 0;
}

/* ---- queries ---------------------------------------------------------------------------------- */
static void lk_where(sb *b, sqlite3_stmt *st, int col) {   /* ,"title","n","modified" */
    sb_put(b, ",\"title\":", 9); sb_jsonz(b, (const char *)sqlite3_column_text(st, col));
    if (sqlite3_column_type(st, col + 1) != SQLITE_NULL) sb_printf(b, ",\"n\":%d", sqlite3_column_int(st, col + 1));
    if (sqlite3_column_type(st, col + 2) != SQLITE_NULL) sb_printf(b, ",\"modified\":%lld", (long long)sqlite3_column_int64(st, col + 2));
}
static void lk_box(sb *b, sqlite3_stmt *st, int col, const char *key) {
    if (sqlite3_column_type(st, col) == SQLITE_NULL) return;
    double x[4]; for (int k = 0; k < 4; k++) x[k] = sqlite3_column_double(st, col + k);
    sb_box(b, key, x);
}

/* The row of a page holding most of the given tokens; *form gets the first written word that holds one. */
static int best_row(sqlite3 *db, sqlite3_int64 pid, char **want, int nwant, sb *form) {
    sqlite3_stmt *st; int best = -1, bestn = 0, currow = -1, curn = 0;
    sqlite3_prepare_v2(db, "SELECT row, text FROM words WHERE pid=?1 ORDER BY row, i", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid);
    for (int more = 1; more;) {
        more = sqlite3_step(st) == SQLITE_ROW;
        int row = more ? sqlite3_column_int(st, 0) : -2;
        if (row != currow) { if (curn > bestn) { bestn = curn; best = currow; } currow = row; curn = 0; }
        if (!more) break;
        const char *text = (const char *)sqlite3_column_text(st, 1);
        toks tk = { 0 }; tokenize(text, 0, &tk);
        for (int i = 0; i < tk.n; i++) for (int j = 0; j < nwant; j++) if (!strcmp(tk.t[i], want[j])) {
            curn++;
            if (form && !form->n && text) {
                lword w = { 0 }; w.text = (char *)text; surface(&w, 0, 0, form);
            }
        }
        toks_free(&tk);
    }
    sqlite3_finalize(st); return best;
}
static void row_text(sqlite3 *db, sqlite3_int64 pid, int row, sb *b) {
    sqlite3_stmt *st; sqlite3_prepare_v2(db, "SELECT text FROM rows WHERE pid=?1 AND row=?2", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid); sqlite3_bind_int(st, 2, row);
    sb_put(b, ",\"text\":", 8);
    sb_jsonz(b, sqlite3_step(st) == SQLITE_ROW ? (const char *)sqlite3_column_text(st, 0) : "");
    sqlite3_finalize(st);
}
static int first_hit(sqlite3 *db, sqlite3_int64 pid, const char *cid, sb *form) {
    sqlite3_stmt *st; int row = -1;
    sqlite3_prepare_v2(db, "SELECT row, surface FROM chits WHERE pid=?1 AND cid=?2 ORDER BY row, i0 LIMIT 1", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, pid); sqlite3_bind_text(st, 2, cid, -1, SQLITE_STATIC);
    if (sqlite3_step(st) == SQLITE_ROW) { row = sqlite3_column_int(st, 0); const char *s = (const char *)sqlite3_column_text(st, 1); sb_put(form, s ? s : "", s ? strlen(s) : 0); }
    sqlite3_finalize(st); return row;
}

typedef struct { int q; double s, cos; int concept, rare[3], nrare, nsolo, same; } cand;
static int cand_cmp(const void *a, const void *b) { double x = ((const cand *)a)->s, y = ((const cand *)b)->s; return x < y ? 1 : x > y ? -1 : 0; }

#define SLIP_RARE_MIN 2       /* two shared rare words explain a link, or one found on these two pages only */
#define SAME_NOTEBOOK 0.6
#define SLIP_MIN 0.16        /* 95% of slips right on the synthetic eval set (tests/compare_links.py); $OCO_SLIP_MIN */
#define EVERYDAY 450         /* Zipf 4.5 and up (meeting, finish, have) never explains a link: table tz, register.c */
static double slip_min(void) { const char *e = getenv("OCO_SLIP_MIN"); double v = e ? atof(e) : 0; return v > 0 ? v : SLIP_MIN; }
int oc_q_related(sqlite3 *db, const char *page, int k, sink *out) {
    lists_init();
    if (k <= 0) k = 3;
    sqlite3_stmt *st; sqlite3_int64 P = -1; char *doc = NULL;
    sqlite3_prepare_v2(db, "SELECT pid, doc FROM pages WHERE page=?1", -1, &st, NULL);
    sqlite3_bind_text(st, 1, page, -1, SQLITE_STATIC);
    if (sqlite3_step(st) == SQLITE_ROW) { P = sqlite3_column_int64(st, 0); doc = strdup((const char *)sqlite3_column_text(st, 1)); }
    sqlite3_finalize(st);
    if (P < 0) return 3;
    int N = lk_int(db, "SELECT count(*) FROM pages"), maxpid = lk_int(db, "SELECT max(pid) FROM pages");
    double rare_df = N * 0.03 > 2 ? N * 0.03 : 2;
    double *nrm = calloc(maxpid + 1, sizeof *nrm), *dot = calloc(maxpid + 1, sizeof *dot);
    int *ncont = calloc(maxpid + 1, sizeof *ncont), *same = calloc(maxpid + 1, sizeof *same);
    cand *cs = calloc(maxpid + 1, sizeof *cs);
    sqlite3_prepare_v2(db, "SELECT pid, nrm, ncontent FROM pvec", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) { int q = sqlite3_column_int(st, 0); if (q <= maxpid) { nrm[q] = sqlite3_column_double(st, 1); ncont[q] = sqlite3_column_int(st, 2); } }
    sqlite3_finalize(st);
    sqlite3_prepare_v2(db, "SELECT pid FROM pages WHERE doc=?1", -1, &st, NULL); sqlite3_bind_text(st, 1, doc, -1, SQLITE_STATIC);
    while (sqlite3_step(st) == SQLITE_ROW) { int q = sqlite3_column_int(st, 0); if (q <= maxpid) same[q] = 1; }
    sqlite3_finalize(st);
    /* pages you marked "not related" to this one (ocohelper.c attaches yours.db; without it, none) */
    char *gone = calloc(maxpid + 1, 1);
    if (sqlite3_prepare_v2(db, "SELECT p.pid FROM yours.unlinked u JOIN pages p ON p.page = CASE WHEN u.a=?1 THEN u.b ELSE u.a END"
                               " WHERE u.a=?1 OR u.b=?1", -1, &st, NULL) == SQLITE_OK) {
        sqlite3_bind_text(st, 1, page, -1, SQLITE_STATIC);
        while (sqlite3_step(st) == SQLITE_ROW) { int q = sqlite3_column_int(st, 0); if (q >= 0 && q <= maxpid) gone[q] = 1; }
        sqlite3_finalize(st);
    }
    int rc = 0;
    if (P > maxpid || ncont[P] < 3 || nrm[P] <= 0) goto done;   /* a scribble never links */
    /* this page's terms, then each term's postings */
    char **T = NULL; double *wt = NULL, *id = NULL; int nt = 0, *Z = NULL;
    sqlite3_prepare_v2(db, "SELECT p.t, p.c, d.df, coalesce(z.z, -1) FROM pterms p JOIN tdf d ON d.t=p.t LEFT JOIN tz z ON z.t=p.t"
                           " WHERE p.pid=?1", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, P);
    while (sqlite3_step(st) == SQLITE_ROW) {
        T = realloc(T, (nt + 1) * sizeof *T); wt = realloc(wt, (nt + 1) * sizeof *wt); id = realloc(id, (nt + 1) * sizeof *id);
        Z = realloc(Z, (nt + 1) * sizeof *Z);
        T[nt] = strdup((const char *)sqlite3_column_text(st, 0)); id[nt] = idf(N, sqlite3_column_int(st, 2));
        wt[nt] = (1 + log(sqlite3_column_int(st, 1))) * id[nt]; Z[nt] = sqlite3_column_int(st, 3); nt++;
    }
    sqlite3_finalize(st);
    for (int q = 0; q <= maxpid; q++) cs[q].concept = -1;
    sqlite3_prepare_v2(db, "SELECT pid, c FROM pterms WHERE t=?1", -1, &st, NULL);
    for (int j = 0; j < nt; j++) {
        int isc = !strncmp(T[j], "C:", 2), isp = !strncmp(T[j], "P:", 2);
        int rare = !isc && !isp && strlen(T[j]) >= 3 && !quiet(T[j]) && Z[j] < EVERYDAY;
        sqlite3_bind_text(st, 1, T[j], -1, SQLITE_STATIC);
        int df = 0; sqlite3_int64 qs[4096]; int nq = 0;
        while (sqlite3_step(st) == SQLITE_ROW) {
            int q = sqlite3_column_int(st, 0); df++;
            if (q == P || q > maxpid) continue;
            dot[q] += wt[j] * (1 + log(sqlite3_column_int(st, 1))) * id[j];
            if (isc && (cs[q].concept < 0 || id[j] > id[cs[q].concept])) cs[q].concept = j;
            if (rare && nq < 4096) qs[nq++] = q;
        }
        sqlite3_reset(st);
        if (rare && df <= rare_df) {
            int solo = df <= 2 && strlen(T[j]) >= 4;        /* "trunk", written on this page and one other */
            for (int i = 0; i < nq; i++) { cand *c = &cs[qs[i]]; if (c->nrare < 3) c->rare[c->nrare] = j; c->nrare++; c->nsolo += solo; }
        }
    }
    sqlite3_finalize(st);
    cand *pick = NULL; int np = 0;
    for (int q = 1; q <= maxpid; q++) {
        if (q == P || gone[q] || dot[q] <= 0 || ncont[q] < 3 || nrm[q] <= 0) continue;
        if (cs[q].concept < 0 && cs[q].nrare < SLIP_RARE_MIN && !cs[q].nsolo) continue;   /* no explanation, no slip */
        cand c = cs[q]; c.q = q; c.cos = dot[q] / (nrm[P] * nrm[q]); c.same = same[q]; c.s = c.cos * (c.same ? SAME_NOTEBOOK : 1);
        pick = realloc(pick, (np + 1) * sizeof *pick); pick[np++] = c;
    }
    if (np) qsort(pick, np, sizeof *pick, cand_cmp);
    sqlite3_stmt *where;
    sqlite3_prepare_v2(db, "SELECT p.page, p.doc, d.title, p.n, d.modified FROM pages p LEFT JOIN docs d ON d.doc=p.doc WHERE p.pid=?1", -1, &where, NULL);
    sb b = { 0 }, here = { 0 }, there = { 0 }; double smin = slip_min();
    for (int i = 0; i < np && i < k; i++) {
        cand *c = &pick[i]; int line = -1, hline = -1;
        sqlite3_bind_int(where, 1, c->q);
        if (sqlite3_step(where) != SQLITE_ROW) { sqlite3_reset(where); continue; }
        sb_put(&b, "{\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(where, 0));
        sb_put(&b, ",\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(where, 1));
        lk_where(&b, where, 2); sqlite3_reset(where);
        sb_printf(&b, ",\"score\":%.4f,\"cos\":%.4f,\"same_notebook\":%s,\"slip\":%s", c->s, c->cos, c->same ? "true" : "false", c->s >= smin ? "true" : "false");
        if (c->concept >= 0) {
            const char *cid = T[c->concept] + 2; here.n = 0; there.n = 0;
            hline = first_hit(db, P, cid, &here); line = first_hit(db, c->q, cid, &there);
            sqlite3_stmt *nm; sqlite3_prepare_v2(db, "SELECT name FROM concepts WHERE cid=?1", -1, &nm, NULL);
            sqlite3_bind_text(nm, 1, cid, -1, SQLITE_STATIC);
            sb_put(&b, ",\"why\":\"concept\",\"concept\":", 27); sb_jsonz(&b, cid);
            sb_put(&b, ",\"name\":", 8); sb_jsonz(&b, sqlite3_step(nm) == SQLITE_ROW ? (const char *)sqlite3_column_text(nm, 0) : cid);
            sqlite3_finalize(nm);
            sb_put(&b, ",\"here\":", 8); sb_json(&b, here.s ? here.s : "", here.n);
            sb_put(&b, ",\"there\":", 9); sb_json(&b, there.s ? there.s : "", there.n);
        } else {
            char *want[3]; int nw = c->nrare < 3 ? c->nrare : 3;
            for (int j = 0; j < nw; j++) want[j] = T[c->rare[j]];
            line = best_row(db, c->q, want, nw, NULL); hline = best_row(db, P, want, nw, NULL);
            sb_put(&b, ",\"why\":\"words\",\"words\":[", 24);
            for (int j = 0; j < nw; j++) {
                there.n = 0; if (there.s) there.s[0] = 0;
                best_row(db, c->q, &want[j], 1, &there);
                if (j) sb_put(&b, ",", 1);
                sb_json(&b, there.s && there.n ? there.s : want[j], there.s && there.n ? there.n : strlen(want[j]));
            }
            sb_put(&b, "]", 1);
        }
        sb_printf(&b, ",\"line\":%d,\"here_line\":%d", line, hline);
        if (line >= 0) row_text(db, c->q, line, &b);
        sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(where);
    for (int j = 0; j < nt; j++) free(T[j]);
    free(T); free(wt); free(id); free(Z); free(pick); free(b.s); free(here.s); free(there.s);
done:
    free(nrm); free(dot); free(ncont); free(same); free(cs); free(doc); free(gone);
    return rc;
}

/* links: counts only, to tune the slip threshold on a real library without printing a word of it. For every
   page, its best explained link: how many pages have one, how many would show a slip at the current cut
   ($OCO_SLIP_MIN), by explanation, and the best scores in bins of 0.04. */
typedef struct { int linked, slips, concept, words, hist[8]; } lcount;
static void count_line(void *ctx, const char *line, size_t n) {
    (void)n; lcount *c = ctx; c->linked++;
    if (strstr(line, "\"slip\":true")) c->slips++;
    if (strstr(line, "\"why\":\"concept\"")) c->concept++; else c->words++;
    const char *s = strstr(line, "\"score\":");
    if (s) { int k = (int)(atof(s + 8) / 0.04); c->hist[k < 0 ? 0 : k > 7 ? 7 : k]++; }
}
int oc_q_links(sqlite3 *db, sink *out) {
    double t0 = lk_ms(); lcount c = { 0 }; int N = 0; sink k = { count_line, &c };
    sqlite3_stmt *st;
    if (sqlite3_prepare_v2(db, "SELECT page FROM pages ORDER BY pid", -1, &st, NULL) != SQLITE_OK) return 1;
    while (sqlite3_step(st) == SQLITE_ROW) {
        char *p = strdup((const char *)sqlite3_column_text(st, 0)); N++;
        oc_q_related(db, p, 1, &k); free(p);
    }
    sqlite3_finalize(st);
    sb b = { 0 };
    sb_printf(&b, "{\"pages\":%d,\"linked\":%d,\"slips\":%d,\"slip_min\":%.3f,\"concept\":%d,\"words\":%d,\"best_score_bins\":[",
              N, c.linked, c.slips, slip_min(), c.concept, c.words);
    for (int i = 0; i < 8; i++) sb_printf(&b, "%s%d", i ? "," : "", c.hist[i]);
    sb_printf(&b, "],\"bin\":0.04,\"ms\":%.1f}", lk_ms() - t0);
    emit(out, &b); free(b.s);
    return 0;
}

int oc_q_concept(sqlite3 *db, char **words, int nwords, sink *out) {
    toks tk = { 0 }; for (int i = 0; i < nwords; i++) tokenize(words[i], 0, &tk);
    if (!tk.n) { toks_free(&tk); return 2; }
    sb key = { 0 }; join_key(&tk, 0, tk.n, &key); toks_free(&tk);
    /* the written form, then its plural or singular, as the concordance folds a final -s */
    char *tries[3]; int nt = 0; tries[nt++] = strdup(key.s);
    { sb k2 = { 0 }; sb_printf(&k2, "%ss", key.s); tries[nt++] = k2.s; }
    if (key.n > 3 && key.s[key.n - 1] == 's') { tries[nt] = strdup(key.s); tries[nt][key.n - 1] = 0; nt++; }
    sqlite3_stmt *st; char *cid = NULL, *form = NULL; int amb = 0, bestn = -1;
    /* a concept id itself ("STATIN"), as a related-page slip names it */
    if (nwords == 1 && sqlite3_prepare_v2(db, "SELECT cid FROM concepts WHERE cid=?1", -1, &st, NULL) == SQLITE_OK) {
        sqlite3_bind_text(st, 1, words[0], -1, SQLITE_STATIC);
        if (sqlite3_step(st) == SQLITE_ROW) { cid = strdup(words[0]); form = strdup(tries[0]); bestn = 0; }
        sqlite3_finalize(st);
    }
    sqlite3_prepare_v2(db, "SELECT l.cid, l.amb, (SELECT count(*) FROM chits c WHERE c.cid=l.cid) FROM lexterms l WHERE l.key=?1", -1, &st, NULL);
    for (int i = 0; i < nt && !cid; i++) {
        sqlite3_bind_text(st, 1, tries[i], -1, SQLITE_STATIC);
        while (sqlite3_step(st) == SQLITE_ROW) {
            int n = sqlite3_column_int(st, 2);
            if (n > bestn) { bestn = n; free(cid); cid = strdup((const char *)sqlite3_column_text(st, 0)); amb = sqlite3_column_int(st, 1); free(form); form = strdup(tries[i]); }
        }
        sqlite3_reset(st);
    }
    sqlite3_finalize(st);
    for (int i = 0; i < nt; i++) free(tries[i]);
    free(key.s);
    if (!cid) return 3;
    sb b = { 0 };
    sb_put(&b, "{\"concept\":", 11); sb_jsonz(&b, cid);
    sqlite3_prepare_v2(db, "SELECT name, (SELECT count(*) FROM (SELECT DISTINCT pid, row FROM chits WHERE cid=?1)),"
                           " (SELECT count(DISTINCT pid) FROM chits WHERE cid=?1),"
                           " (SELECT count(DISTINCT p.doc) FROM chits c JOIN pages p ON p.pid=c.pid WHERE c.cid=?1) FROM concepts WHERE cid=?1", -1, &st, NULL);
    sqlite3_bind_text(st, 1, cid, -1, SQLITE_STATIC);
    if (sqlite3_step(st) == SQLITE_ROW) {
        sb_put(&b, ",\"name\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
        sb_printf(&b, ",\"rows\":%d,\"pages\":%d,\"notebooks\":%d", sqlite3_column_int(st, 1), sqlite3_column_int(st, 2), sqlite3_column_int(st, 3));
    }
    sqlite3_finalize(st);
    sb_put(&b, ",\"query\":", 9); sb_jsonz(&b, form); sb_printf(&b, ",\"amb\":%s,\"forms\":[", amb ? "true" : "false");
    /* each lexicon form written, with its most common written spelling */
    sqlite3_prepare_v2(db, "SELECT form, surface, count(*) AS n FROM chits WHERE cid=?1 GROUP BY form, surface ORDER BY form, n DESC", -1, &st, NULL);
    sqlite3_bind_text(st, 1, cid, -1, SQLITE_STATIC);
    char last[256] = ""; int first = 1, total = 0; sb shown = { 0 };
    for (int more = 1; more;) {
        more = sqlite3_step(st) == SQLITE_ROW;
        const char *f = more ? (const char *)sqlite3_column_text(st, 0) : NULL;
        if ((!more || strcmp(f, last)) && last[0]) {
            if (!first) sb_put(&b, ",", 1);
            first = 0; sb_put(&b, "{\"form\":", 8); sb_jsonz(&b, last); sb_put(&b, ",\"text\":", 8); sb_json(&b, shown.s, shown.n);
            sb_printf(&b, ",\"count\":%d}", total);
        }
        if (!more) break;
        if (strcmp(f, last)) {
            snprintf(last, sizeof last, "%s", f); total = 0; shown.n = 0;
            const char *s = (const char *)sqlite3_column_text(st, 1); sb_put(&shown, s ? s : "", s ? strlen(s) : 0);
        }
        total += sqlite3_column_int(st, 2);
    }
    sqlite3_finalize(st); free(shown.s);
    sb_put(&b, "]}", 2); emit(out, &b);
    /* one line per written row, with a box for each place on it */
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, c.pid, c.row, c.surface, c.x0, c.y0, c.x1, c.y1, r.text, r.x0, r.y0, r.x1, r.y1,"
                           " d.title, p.n, d.modified, p.modified FROM chits c JOIN pages p ON p.pid=c.pid LEFT JOIN rows r ON r.pid=c.pid AND r.row=c.row"
                           " LEFT JOIN docs d ON d.doc=p.doc WHERE c.cid=?1 ORDER BY d.modified DESC, p.doc, p.n, c.row, c.i0", -1, &st, NULL);
    sqlite3_bind_text(st, 1, cid, -1, SQLITE_STATIC);
    sqlite3_int64 cpid = -1; int crow = -1; sb forms = { 0 }, boxes = { 0 };
    for (int more = 1; more;) {
        more = sqlite3_step(st) == SQLITE_ROW;
        sqlite3_int64 pid = more ? sqlite3_column_int64(st, 2) : -2; int row = more ? sqlite3_column_int(st, 3) : -2;
        if ((pid != cpid || row != crow) && b.n) {
            sb_printf(&b, ",\"forms\":[%s],\"boxes\":[%s]}", forms.s ? forms.s : "", boxes.s ? boxes.s : ""); emit(out, &b);
            forms.n = 0; boxes.n = 0; if (forms.s) forms.s[0] = 0; if (boxes.s) boxes.s[0] = 0;
        }
        if (!more) break;
        if (pid != cpid || row != crow) {
            cpid = pid; crow = row;
            sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
            sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
            sb_printf(&b, ",\"line\":%d", row);
            sb_put(&b, ",\"text\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 9));
            lk_box(&b, st, 5, "bbox"); lk_box(&b, st, 10, "line_bbox"); lk_where(&b, st, 14);
            if (sqlite3_column_int64(st, 17) > 0) sb_printf(&b, ",\"t\":%lld", (long long)sqlite3_column_int64(st, 17));   /* the page's own date */
        }
        if (forms.n) sb_put(&forms, ",", 1);
        sb_jsonz(&forms, (const char *)sqlite3_column_text(st, 4));
        if (sqlite3_column_type(st, 5) != SQLITE_NULL) {
            if (boxes.n) sb_put(&boxes, ",", 1);
            sb_printf(&boxes, "[%.1f,%.1f,%.1f,%.1f]", sqlite3_column_double(st, 5), sqlite3_column_double(st, 6), sqlite3_column_double(st, 7), sqlite3_column_double(st, 8));
        }
    }
    sqlite3_finalize(st); free(forms.s); free(boxes.s); free(b.s); free(cid); free(form);
    return 0;
}

/* errata: every place a word that looks misread was written, with the suggested reading. */
int oc_q_errata(sqlite3 *db, sink *out) {
    sqlite3_stmt *st; sb b = { 0 };
    sqlite3_prepare_v2(db, "SELECT p.doc, p.page, w.row, w.i, w.text, e.suggest, e.why, e.strong, w.x0, w.y0, w.x1, w.y1,"
                           " r.text, r.x0, r.y0, r.x1, r.y1, d.title, p.n, d.modified FROM errata e JOIN words w ON w.norm=e.norm"
                           " JOIN pages p ON p.pid=w.pid LEFT JOIN rows r ON r.pid=w.pid AND r.row=w.row LEFT JOIN docs d ON d.doc=p.doc"
                           " ORDER BY e.strong DESC, d.modified DESC, p.doc, p.n, w.row, w.i", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        sb_put(&b, "{\"doc\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
        sb_put(&b, ",\"page\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
        sb_printf(&b, ",\"line\":%d,\"word\":%d,\"read\":", sqlite3_column_int(st, 2), sqlite3_column_int(st, 3));
        { lword w = { 0 }; sb r = { 0 }; const char *t = (const char *)sqlite3_column_text(st, 4); w.text = (char *)(t ? t : "");
          surface(&w, 0, 0, &r); sb_json(&b, r.s ? r.s : "", r.n); free(r.s); }
        sb_put(&b, ",\"suggest\":", 11); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 5));
        sb_put(&b, ",\"why\":", 7); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 6));
        sb_printf(&b, ",\"strong\":%s", sqlite3_column_int(st, 7) ? "true" : "false");
        sb_put(&b, ",\"text\":", 8); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 12));
        lk_box(&b, st, 8, "bbox"); lk_box(&b, st, 13, "line_bbox"); lk_where(&b, st, 17);
        sb_put(&b, "}", 1); emit(out, &b);
    }
    sqlite3_finalize(st); free(b.s); return 0;
}
