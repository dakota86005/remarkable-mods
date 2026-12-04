/* register.c: the Register, a back-of-book index to everything written, for Ocotillo's research helper.
 *
 * Rebuilt from the derived index after any build that changed something, stored as one JSON line per
 * entry in `reg`, and served a letter at a time, like the thumb index of a dictionary. The rules are a
 * human indexer's, after lab/ocotillo_index.py register() and 03-product-concepts.md section 1:
 *
 *   word     a written word, folded (lower case, no plural -s). A likely misreading counts as its reading
 *            and its locator carries a dagger. It earns a place on two or more pages, in a heading, as an
 *            acronym (ECG), as a misreading, or as a one-word lexicon term. Words of everyday English
 *            (common-en.txt, optional: word<TAB>Zipf frequency, see tools/make_common_en.py) weigh less,
 *            and the most common ones (Zipf >= 5.5: think, people, today) never index alone. Likely
 *            misreadings of everyday words stay out too: "m0re" (digits read as letters), and a short
 *            word English does not know one edit from a very common one ("maay"). The best
 *            max(60, 3 x pages) are kept.
 *   concept  a lexicon concept under its name, wherever any of its forms was written.
 *   see      a written form of a concept that is not its name: "ASCVD, see atherosclerotic cardiovascular
 *            disease". A word that is mostly that concept becomes the cross-reference instead of an entry.
 *   heading  an underlined row of two to eight words, as written ("DKA vs HHS").
 *   pair     two words written side by side on two or more pages that mostly occur together ("prickly
 *            pear"); a word found only inside the pair gives way to it.
 *
 * Locators are notebook and page, bold where the word sits in a heading. See also: up to three entries
 * written on the same pages, most associated first (a concept's broader concepts come first).
 */
#include <ctype.h>
#include <math.h>
#include <time.h>
#include "register.h"
#include "links.h"
#include "pagegeom.h"
#include "smap.h"

const char *OC_REG_SCHEMA =
    "CREATE TABLE IF NOT EXISTS reg(k INTEGER PRIMARY KEY, letter TEXT, kind TEXT, json TEXT);"
    "CREATE INDEX IF NOT EXISTS reg_letter ON reg(letter, k);"
    "CREATE TABLE IF NOT EXISTS reg_docs(d INTEGER PRIMARY KEY, doc TEXT);"
    /* a catalog card's subjects, contents and see-also for each notebook (cards_build) */
    "CREATE TABLE IF NOT EXISTS cards(d INTEGER PRIMARY KEY, json TEXT);"
    /* everyday English (Zipf x 100) for each indexed term that the list knows; links.c related() reads it */
    "CREATE TABLE IF NOT EXISTS tz(t TEXT PRIMARY KEY, z INT) WITHOUT ROWID;";
const char *OC_REG_DROP = "DROP TABLE IF EXISTS reg; DROP TABLE IF EXISTS reg_docs; DROP TABLE IF EXISTS tz; DROP TABLE IF EXISTS cards;";

#define LOC_MAX 12          /* locators kept per entry; the rest are counted in "more" */
#define SEE_ALSO 3
#define SBL(b, lit) sb_put((b), lit, sizeof(lit) - 1)
/* never an entry alone, beside links.c's stop and everyday words: dates and clock words, abbreviated, and the
   words of note-taking and task lists themselves (a to-do list's "finish notes, email, meeting" is not a subject) */
static const char *REG_STOP[] = { "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    "mon", "tue", "tues", "wed", "thu", "thur", "thurs", "fri", "sat", "sun", "am", "pm", "ok", "us", "etc",
    "note", "notes", "page", "pages", "write", "email", "emails", "meeting", "meetings", "review", "finish", "send",
    "schedule", "complete", "update", "follow", "todo", "pending", NULL };
static smap g_regstop;
static int not_indexed(const char *t) {
    if (!g_regstop.cap) for (int i = 0; REG_STOP[i]; i++) smap_put(&g_regstop, REG_STOP[i], 1);
    return oc_not_a_term(t) || smap_get(&g_regstop, t) >= 0;
}
static double rg_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static char *xstrdup(const char *s) { return strdup(s ? s : ""); }

/* ---- everyday English: word -> Zipf x 100 (folded like the index; the larger value wins) -------- */
typedef struct { smap z; uint64_t hash; int n; } common;
static void common_load(const char *path, common *C) {
    memset(C, 0, sizeof *C); C->hash = 1469598103934665603ULL;
    FILE *f = path ? fopen(path, "rb") : NULL; if (!f) return;
    char line[256], w[96];
    while (fgets(line, sizeof line, f)) {
        for (char *p = line; *p; p++) { C->hash ^= (unsigned char)*p; C->hash *= 1099511628211ULL; }
        char *tab = strchr(line, '\t'); if (line[0] == '#' || !tab) continue; *tab = 0;
        oc_norm(line, strlen(line), w, sizeof w); if (!*w) continue;
        int z = (int)(atof(tab + 1) * 100 + .5);
        if (smap_get(&C->z, w) < z) smap_put(&C->z, w, z);
        C->n++;
    }
    fclose(f);
}

/* ---- likely misreadings of everyday words ------------------------------------------------------- */
/* "m0re", "wh0", "ha5": letters and digits that read as a stop word or an everyday word once the digits
   are taken as the letters they resemble. A1c, sglt2 and d50 do not. */
static int digit_misread(const char *t, const common *C) {
    int dig = 0, let = 0; for (const char *p = t; *p; p++) { dig += isdigit((unsigned char)*p) != 0; let += isalpha((unsigned char)*p) != 0; }
    if (!dig || !let) return 0;
    for (int v = 0; v < 2; v++) {
        char m[96]; size_t k = 0;
        for (const char *p = t; *p && k + 1 < sizeof m; p++) {
            char c = *p;
            switch (c) { case '0': c = 'o'; break; case '1': c = v ? 'i' : 'l'; break; case '3': c = 'e'; break; case '5': c = 's'; break;
                         case '8': c = 'b'; break; case '9': c = 'g'; break; default: break; }
            if (isdigit((unsigned char)c)) return 0;
            m[k++] = c;
        }
        m[k] = 0;
        if (oc_not_a_term(m) || (C->z.cap && smap_get(&C->z, m) >= 300)) return 1;
    }
    return 0;
}
/* one edit apart (substitution, insertion or deletion) */
static int one_edit(const char *a, const char *b) {
    size_t n = strlen(a), m = strlen(b);
    if (n > m) { const char *t = a; a = b; b = t; size_t x = n; n = m; m = x; }
    if (m - n > 1) return 0;
    size_t i = 0; while (i < n && a[i] == b[i]) i++;
    if (n == m) return i < n && !strcmp(a + i + 1, b + i + 1);
    return !strcmp(a + i, b + i + 1);
}
/* the very common words (Zipf >= 5), for "maay", "mahy": a short word the list does not know, one edit
   from a very common one, is more likely a misreading than a subject */
typedef struct { char **w; int n; } vlist;
static void very_common(const common *C, vlist *V) {
    memset(V, 0, sizeof *V);
    for (size_t i = 0; i < C->z.cap; i++) if (C->z.k[i] && C->z.v[i] >= 500) { V->w = realloc(V->w, (V->n + 1) * sizeof *V->w); V->w[V->n++] = C->z.k[i]; }
}
static int near_common(const char *t, const vlist *V) {
    for (int i = 0; i < V->n; i++) if (one_edit(t, V->w[i])) return 1;
    return 0;
}

/* ---- small helpers ----------------------------------------------------------------------------- */
typedef struct { int pid, row, c, head, unc; } rloc;
typedef struct { char *f; int c; } rform;
static void form_add(rform **F, int *n, const char *f) {
    for (int i = 0; i < *n; i++) if (!strcmp((*F)[i].f, f)) { (*F)[i].c++; return; }
    *F = realloc(*F, (*n + 1) * sizeof **F); (*F)[*n].f = xstrdup(f); (*F)[*n].c = 1; (*n)++;
}
static void forms_free(rform *F, int n) { for (int i = 0; i < n; i++) free(F[i].f); free(F); }
/* the same page again extends the last locator (callers add in page order) */
static void loc_add(rloc **L, int *n, int *cap, int pid, int row, int head, int unc) {
    if (*n && (*L)[*n - 1].pid == pid) { rloc *l = &(*L)[*n - 1]; l->c++; l->head |= head; l->unc &= unc; return; }
    if (*n == *cap) { *cap = *cap ? *cap * 2 : 4; *L = realloc(*L, *cap * sizeof **L); }
    (*L)[(*n)++] = (rloc){ pid, row, 1, head, unc };
}
static void strip_form(const char *s, char *out, size_t sz) {
    size_t a = 0, b = strlen(s);
    while (a < b && strchr(".,;:!?()[]\"'", s[a])) a++;
    while (b > a && strchr(".,;:!?()[]\"'", s[b - 1])) b--;
    size_t n = b - a < sz - 1 ? b - a : sz - 1; memcpy(out, s + a, n); out[n] = 0;
}
static int is_upper(const char *s) {          /* Python str.isupper(), ASCII letters */
    int up = 0; for (; *s; s++) { if (islower((unsigned char)*s)) return 0; up |= isupper((unsigned char)*s) != 0; } return up;
}
static int acronym(const char *f) {            /* ECG, DKA: two to six capital letters */
    size_t n = strlen(f); if (n < 2 || n > 6) return 0;
    for (size_t i = 0; i < n; i++) if (!isupper((unsigned char)f[i])) return 0;
    return 1;
}
static void lower_into(const char *s, char *out, size_t sz) {
    size_t k = 0; for (; *s && k + 1 < sz; s++) out[k++] = (unsigned char)*s < 128 ? (char)tolower((unsigned char)*s) : *s; out[k] = 0;
}
/* lexicon-style key: lower-case letter/digit runs joined by one space */
static void tok_key(const char *s, char *out, size_t sz) {
    size_t k = 0; int gap = 0;
    for (; *s && k + 2 < sz; s++) {
        unsigned char c = (unsigned char)*s;
        if (c < 128 && isalnum(c)) { if (gap && k) out[k++] = ' '; gap = 0; out[k++] = (char)tolower(c); }
        else gap = 1;
    }
    out[k] = 0;
}
/* the index's display form (lab display_form): keep capitals for acronyms, lower case for words seen
   in lower case anywhere; F holds forms written mid-row or lower case, S capitalised row starts */
static char *display(const char *t, rform *F, int nf, rform *S, int ns) {
    char buf[160];
    if (!nf && !ns) return xstrdup(t);
    rform *P = nf ? F : S; int n = nf ? nf : ns, b = 0, anylow = 0;
    for (int i = 0; i < n; i++) {
        if (P[i].c > P[b].c) b = i;
        anylow |= nf ? islower((unsigned char)P[i].f[0]) != 0 : !is_upper(P[i].f);   /* a row start lowered unless all capitals */
    }
    const char *best = P[b].f;
    if (!nf && !is_upper(best)) { lower_into(best, buf, sizeof buf); return xstrdup(buf); }
    if (is_upper(best) && strlen(best) <= 6) return xstrdup(best);
    if (anylow) { lower_into(best, buf, sizeof buf); return xstrdup(buf); }
    return xstrdup(best);
}
/* a written concept form: lower case when only its first letter is a capital (a row start) */
static char *display_surface(rform *S, int n, const char *fallback) {
    if (!n) return xstrdup(fallback);
    int b = 0; for (int i = 1; i < n; i++) if (S[i].c > S[b].c) b = i;
    const char *s = S[b].f; int caps = 0; for (const char *p = s; *p; p++) caps += isupper((unsigned char)*p) != 0;
    char buf[160];
    if (caps == 1 && isupper((unsigned char)s[0])) { lower_into(s, buf, sizeof buf); return xstrdup(buf); }
    return xstrdup(s);
}

/* ---- u64 -> int map, for co-occurrence counts ---------------------------------------------------- */
typedef struct { uint64_t *k; int *v; size_t cap, n; } umap;
static int *umap_at(umap *m, uint64_t key) {
    key++;                                     /* 0 marks an empty slot */
    if ((m->n + 1) * 2 > m->cap) {
        umap o = *m; m->cap = o.cap ? o.cap * 2 : 1024; m->n = 0;
        m->k = calloc(m->cap, sizeof *m->k); m->v = calloc(m->cap, sizeof *m->v);
        for (size_t i = 0; i < o.cap; i++) if (o.k[i]) { *umap_at(m, o.k[i] - 1) = o.v[i]; }
        free(o.k); free(o.v);
    }
    for (size_t i = (key * 0x9E3779B97F4A7C15ULL >> 20) & (m->cap - 1);; i = (i + 1) & (m->cap - 1)) {
        if (m->k[i] == key) return &m->v[i];
        if (!m->k[i]) { m->k[i] = key; m->v[i] = 0; m->n++; return &m->v[i]; }
    }
}
typedef struct { int o, c; double a; } cand;
static int cand_cmp(const void *x, const void *y) {
    const cand *a = x, *b = y;
    if (a->a != b->a) return a->a < b->a ? 1 : -1;
    if (a->c != b->c) return b->c - a->c;
    return a->o - b->o;
}
/* co-occurrence over pages: for each item, up to SEE_ALSO others on 2+ shared pages, most associated
   first (shared / sqrt(pages a x pages b)), then most shared, then the earlier key */
static void see_also(int nitems, rloc **L, const int *nl, int maxpid, int (*out)[SEE_ALSO], int *nout) {
    int **pl = calloc(maxpid + 1, sizeof *pl), *pn = calloc(maxpid + 1, sizeof *pn);
    for (int a = 0; a < nitems; a++) for (int j = 0; j < nl[a]; j++) {
        int p = L[a][j].pid; pl[p] = realloc(pl[p], (pn[p] + 1) * sizeof **pl); pl[p][pn[p]++] = a;
    }
    umap M = { 0 };
    for (int p = 0; p <= maxpid; p++)
        for (int x = 0; x < pn[p]; x++) for (int y = x + 1; y < pn[p]; y++) {
            int a = pl[p][x], b = pl[p][y]; if (a > b) { int t = a; a = b; b = t; }
            (*umap_at(&M, (uint64_t)a << 32 | (uint64_t)b))++;
        }
    cand **C = calloc(nitems, sizeof *C); int *nc = calloc(nitems, sizeof *nc);
    for (size_t i = 0; i < M.cap; i++) if (M.k[i] && M.v[i] >= 2) {
        uint64_t key = M.k[i] - 1; int a = (int)(key >> 32), b = (int)(key & 0xffffffffu), c = M.v[i];
        double s = c / sqrt((double)nl[a] * nl[b]);
        C[a] = realloc(C[a], (nc[a] + 1) * sizeof **C); C[a][nc[a]++] = (cand){ b, c, s };
        C[b] = realloc(C[b], (nc[b] + 1) * sizeof **C); C[b][nc[b]++] = (cand){ a, c, s };
    }
    for (int a = 0; a < nitems; a++) {
        if (nc[a]) qsort(C[a], nc[a], sizeof **C, cand_cmp);
        nout[a] = nc[a] < SEE_ALSO ? nc[a] : SEE_ALSO;
        for (int j = 0; j < nout[a]; j++) out[a][j] = C[a][j].o;
        free(C[a]);
    }
    for (int p = 0; p <= maxpid; p++) free(pl[p]);
    free(pl); free(pn); free(C); free(nc); free(M.k); free(M.v);
}

/* ---- the entries ------------------------------------------------------------------------------- */
typedef struct {
    char *t; double score; int df, head, unc, acr, lex, z;
    rloc *L; int nl, capl;
    rform *F; int nf; rform *S; int ns;
    int keep;            /* 1 an entry; 0 not indexed; 2 its concept's entry stands for it; 3 a see-reference */
    int also_c;          /* a concept to name first under "see also", or -1 */
    char *disp;
} rterm;
typedef struct { char *f; int single, pages, lastpid; rform *S; int ns; } cform;
typedef struct { char *cid, *name, *disp, *parents, key[160]; rloc *L; int nl, capl; cform *F; int nf; int entry; } rconcept;
typedef struct { char *key, *disp; int c[4], nc; } rsee;
typedef struct { char *key, *disp; rloc *L; int nl, capl; } rphrase;
typedef struct { int a, b, P, lastpid; rloc *L; int nl, capl; } rpair;
typedef struct { char *sort; int kind; char *json; } rout;
enum { K_CONCEPT, K_SEE, K_HEADING, K_PAIR, K_WORD };
static const char *KIND[] = { "concept", "see", "heading", "pair", "word" };

static int *g_rank;
static int loc_cmp(const void *x, const void *y) { const rloc *a = x, *b = y; return g_rank[a->pid] - g_rank[b->pid]; }
static int out_cmp(const void *x, const void *y) {
    const rout *a = x, *b = y; int c = strcmp(a->sort, b->sort); return c ? c : a->kind - b->kind;
}
static int score_cmp_terms;   /* unused marker to keep qsort helpers together */
static rterm *g_terms;
static int idx_by_score(const void *x, const void *y) {
    const rterm *a = &g_terms[*(const int *)x], *b = &g_terms[*(const int *)y];
    if (a->score != b->score) return a->score < b->score ? 1 : -1;
    return strcmp(a->t, b->t);
}

typedef struct { int *d, *n; char **page; int maxpid; } pageinfo;
static void put_locs(sb *b, rloc *L, int nl, const pageinfo *P, int with_page) {
    if (nl) qsort(L, nl, sizeof *L, loc_cmp);
    SBL(b, ",\"loc\":[");
    for (int j = 0; j < nl && j < LOC_MAX; j++) {
        const rloc *l = &L[j];
        sb_printf(b, "%s{\"d\":%d,\"n\":%d", j ? "," : "", P->d[l->pid], P->n[l->pid]);
        if (l->head) SBL(b, ",\"h\":1");
        if (l->unc) SBL(b, ",\"u\":1");
        if (with_page) { SBL(b, ",\"page\":"); sb_jsonz(b, P->page[l->pid]); sb_printf(b, ",\"line\":%d", l->row); }
        SBL(b, "}");
    }
    sb_printf(b, "],\"pages\":%d", nl);
    if (nl > LOC_MAX) sb_printf(b, ",\"more\":%d", nl - LOC_MAX);
}
/* "also" names the entries; "ak" says what each opens: "c:<cid>" a concept page, "w:<key>" a word's concordance */
static void put_also(sb *b, char **names, char **keys, const char *kinds, int n) {
    if (!n) return;
    SBL(b, ",\"also\":[");
    for (int j = 0; j < n; j++) { if (j) SBL(b, ","); sb_jsonz(b, names[j]); }
    SBL(b, "],\"ak\":[");
    for (int j = 0; j < n; j++) { char r[260]; snprintf(r, sizeof r, "%c:%s", kinds[j], keys[j]); if (j) SBL(b, ","); sb_jsonz(b, r); }
    SBL(b, "]");
}
static void out_add(rout **O, int *n, const char *term, int kind, sb *json) {
    char low[200]; lower_into(term, low, sizeof low);
    const char *s = low; while (*s && !isalnum((unsigned char)*s) && (unsigned char)*s < 128) s++;
    *O = realloc(*O, (*n + 1) * sizeof **O);
    const char *k = *s ? s : low;
    /* the entry's letter in the thumb index, as its last field */
    if (json->n && json->s[json->n - 1] == '}') { json->n--; sb_printf(json, ",\"L\":\"%c\"}", islower((unsigned char)k[0]) ? toupper((unsigned char)k[0]) : '#'); }
    (*O)[*n].sort = xstrdup(k); (*O)[*n].kind = kind; (*O)[*n].json = xstrdup(json->s); (*n)++;
    json->n = 0; if (json->s) json->s[0] = 0;
}

static int rg_int(sqlite3 *db, const char *sql) {
    sqlite3_stmt *st; int v = 0;
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) == SQLITE_OK) { if (sqlite3_step(st) == SQLITE_ROW) v = sqlite3_column_int(st, 0); sqlite3_finalize(st); }
    return v;
}

/* ---- catalog cards: one per notebook, like a library's shelf list. Its subjects are the entries most its
   own (pages here x share of all their pages here; a concept, being a subject heading already, weighs more,
   and an everyday word less), its contents note the underlined headings in page order, and its "see also" the
   notebooks that share the most entries with it. Stored per notebook in `cards` as JSON fields. ---- */
#define CARD_SUBJ 4
#define CARD_HEADS 4
#define CARD_ALSO 2
typedef struct { double s; int kind, i, n; } csub;          /* kind 0 a concept, 1 a word */
typedef struct { int d, rank, row, h, pid; } chead;
static void card_offer(csub *b, int *nb, csub c) {
    int k = *nb;
    if (k == CARD_SUBJ) { if (b[k - 1].s >= c.s) return; k--; } else (*nb)++;
    while (k > 0 && b[k - 1].s < c.s) { b[k] = b[k - 1]; k--; }
    b[k] = c;
}
static int chead_cmp(const void *x, const void *y) {
    const chead *a = x, *b = y;
    return a->d != b->d ? a->d - b->d : a->rank != b->rank ? a->rank - b->rank : a->row - b->row;
}
static void cards_build(sqlite3 *db, const pageinfo *P, rconcept *K, int nk, rterm *T, int nt, rphrase *H, int nh) {
    sqlite3_exec(db, "DELETE FROM cards", NULL, NULL, NULL);
    int nd = rg_int(db, "SELECT count(*) FROM reg_docs");
    if (nd <= 0) return;
    int *npages = calloc(nd, sizeof *npages), *cnt = calloc(nd, sizeof *cnt), *touched = malloc(nd * sizeof *touched);
    int *seen = calloc(P->maxpid + 1, sizeof *seen), stamp = 0, *share = calloc((size_t)nd * nd, sizeof *share);
    csub (*best)[CARD_SUBJ] = calloc(nd, sizeof *best), (*loose)[CARD_SUBJ] = calloc(nd, sizeof *loose);
    int *nbest = calloc(nd, sizeof *nbest), *nloose = calloc(nd, sizeof *nloose);
    for (int p = 0; p <= P->maxpid; p++) if (P->page[p] && P->d[p] >= 0 && P->d[p] < nd) npages[P->d[p]]++;
    for (int pass = 0; pass < 2; pass++) {
        int n = pass ? nt : nk;
        for (int i = 0; i < n; i++) {
            const rloc *L; int nl; double w;
            if (pass == 0) { L = K[i].L; nl = K[i].nl; w = 1.3; }
            else { if (T[i].keep != 1) continue; L = T[i].L; nl = T[i].nl; w = T[i].z >= 450 ? 0.4 : T[i].z >= 350 ? 0.7 : 1.0; }
            if (!nl) continue;
            int tot = 0, nt2 = 0; stamp++;
            for (int j = 0; j < nl; j++) {
                int p = L[j].pid; if (p < 0 || p > P->maxpid || seen[p] == stamp) continue;
                seen[p] = stamp; tot++; int d = P->d[p]; if (d < 0 || d >= nd) continue;
                if (!cnt[d]++) touched[nt2++] = d;
            }
            for (int a = 0; a < nt2; a++) {
                int d = touched[a], nd_ = cnt[d];
                csub c = { nd_ * sqrt((double)nd_ / tot) * w, pass, i, nd_ };
                if (nd_ >= (npages[d] >= 4 ? 2 : 1)) card_offer(best[d], &nbest[d], c);
                else card_offer(loose[d], &nloose[d], c);     /* a notebook of many single subjects: the best of those */
                for (int b2 = 0; b2 < nt2; b2++) if (b2 != a) share[d * nd + touched[b2]]++;
            }
            for (int a = 0; a < nt2; a++) cnt[touched[a]] = 0;
        }
    }
    /* headings, in page order within each notebook */
    int nc = 0, cap = 0; chead *C = NULL;
    for (int h = 0; h < nh; h++) for (int j = 0; j < H[h].nl; j++) {
        int p = H[h].L[j].pid; if (p < 0 || p > P->maxpid || P->d[p] < 0 || P->d[p] >= nd) continue;
        if (nc == cap) { cap = cap ? cap * 2 : 64; C = realloc(C, cap * sizeof *C); }
        C[nc++] = (chead){ P->d[p], g_rank[p], H[h].L[j].row, h, p };
    }
    if (nc) qsort(C, nc, sizeof *C, chead_cmp);
    sqlite3_stmt *ins; sqlite3_prepare_v2(db, "INSERT INTO cards(d, json) VALUES(?1, ?2)", -1, &ins, NULL);
    sb js = { 0 }; int c0 = 0;
    for (int d = 0; d < nd; d++) {
        js.n = 0; if (js.s) js.s[0] = 0;
        if (!nbest[d]) { memcpy(best[d], loose[d], sizeof best[d]); nbest[d] = nloose[d]; }
        SBL(&js, "\"subjects\":[");
        for (int k = 0; k < nbest[d]; k++) {
            csub *x = &best[d][k]; char r[260];
            if (x->kind == 0) snprintf(r, sizeof r, "c:%s", K[x->i].cid); else snprintf(r, sizeof r, "w:%s", T[x->i].t);
            if (k) SBL(&js, ","); SBL(&js, "{\"t\":"); sb_jsonz(&js, x->kind == 0 ? K[x->i].disp : T[x->i].disp);
            SBL(&js, ",\"r\":"); sb_jsonz(&js, r); sb_printf(&js, ",\"n\":%d}", x->n);
        }
        SBL(&js, "],\"contents\":[");
        int nh_d = 0, shown = 0;
        while (c0 < nc && C[c0].d < d) c0++;
        for (int j = c0; j < nc && C[j].d == d; j++) {
            int dup = 0; for (int q = c0; q < j; q++) dup |= C[q].h == C[j].h;
            if (dup) continue;
            nh_d++;
            if (shown >= CARD_HEADS) continue;
            if (shown++) SBL(&js, ","); SBL(&js, "{\"t\":"); sb_jsonz(&js, H[C[j].h].disp);
            SBL(&js, ",\"page\":"); sb_jsonz(&js, P->page[C[j].pid]); sb_printf(&js, ",\"line\":%d,\"n\":%d}", C[j].row, P->n[C[j].pid]);
        }
        sb_printf(&js, "],\"headings\":%d,\"also\":[", nh_d);
        for (int k = 0, out = 0; k < CARD_ALSO; k++) {      /* the notebooks sharing the most entries, two at most */
            int bi = -1; for (int e = 0; e < nd; e++) if (e != d && share[d * nd + e] >= 2 && (bi < 0 || share[d * nd + e] > share[d * nd + bi])) bi = e;
            if (bi < 0) break;
            sb_printf(&js, "%s{\"d\":%d,\"n\":%d}", out++ ? "," : "", bi, share[d * nd + bi]); share[d * nd + bi] = -share[d * nd + bi];
        }
        SBL(&js, "]");
        sqlite3_bind_int(ins, 1, d); sqlite3_bind_text(ins, 2, js.s, (int)js.n, SQLITE_TRANSIENT); sqlite3_step(ins); sqlite3_reset(ins);
    }
    sqlite3_finalize(ins);
    free(js.s); free(C); free(npages); free(cnt); free(touched); free(seen); free(share); free(best); free(nbest); free(loose); free(nloose);
}

int oc_register_update(sqlite3 *db, const char *common_path, int changed, sb *summary) {
    double t0 = rg_ms();
    common C; common_load(common_path, &C);
    char src[40]; snprintf(src, sizeof src, "%016llx/%d", (unsigned long long)C.hash, C.n);
    int same = 0;
    { sqlite3_stmt *st; if (sqlite3_prepare_v2(db, "SELECT v FROM meta WHERE k='register_src'", -1, &st, NULL) == SQLITE_OK) {
          if (sqlite3_step(st) == SQLITE_ROW && sqlite3_column_text(st, 0)) same = !strcmp((const char *)sqlite3_column_text(st, 0), src);
          sqlite3_finalize(st); } }
    if (!changed && same) { smap_free(&C.z); sb_printf(summary, "{\"skipped\":true}"); return 0; }

    /* the index's terms as everyday English: a word common in English never explains a related page alone */
    sqlite3_exec(db, "DELETE FROM tz", NULL, NULL, NULL);
    if (C.n) {
        sqlite3_stmt *tt, *ti;
        sqlite3_prepare_v2(db, "SELECT t FROM tdf", -1, &tt, NULL);
        sqlite3_prepare_v2(db, "INSERT INTO tz(t, z) VALUES(?1, ?2)", -1, &ti, NULL);
        while (tt && sqlite3_step(tt) == SQLITE_ROW) {
            const char *t = (const char *)sqlite3_column_text(tt, 0); int z = t ? smap_get(&C.z, t) : -1;
            if (z < 0) continue;
            sqlite3_bind_text(ti, 1, t, -1, SQLITE_STATIC); sqlite3_bind_int(ti, 2, z); sqlite3_step(ti); sqlite3_reset(ti);
        }
        sqlite3_finalize(tt); sqlite3_finalize(ti);
    }

    /* pages: notebook order (by title), page numbers, ranks for locator order */
    pageinfo P = { 0 }; P.maxpid = rg_int(db, "SELECT coalesce(max(pid),0) FROM pages");
    int N = rg_int(db, "SELECT count(*) FROM pages");
    P.d = calloc(P.maxpid + 1, sizeof *P.d); P.n = calloc(P.maxpid + 1, sizeof *P.n); P.page = calloc(P.maxpid + 1, sizeof *P.page);
    g_rank = calloc(P.maxpid + 1, sizeof *g_rank);
    sqlite3_exec(db, "DELETE FROM reg; DELETE FROM reg_docs;", NULL, NULL, NULL);
    sqlite3_stmt *st, *ins;
    sqlite3_prepare_v2(db, "SELECT p.pid, p.doc, coalesce(p.n,0), p.page FROM pages p LEFT JOIN docs d ON d.doc=p.doc"
                           " ORDER BY lower(coalesce(d.title,'')), p.doc, p.n, p.pid", -1, &st, NULL);
    sqlite3_prepare_v2(db, "INSERT INTO reg_docs(d, doc) VALUES(?1, ?2)", -1, &ins, NULL);
    { char last[64] = ""; int nd = -1, r = 0;
      while (sqlite3_step(st) == SQLITE_ROW) {
          int pid = sqlite3_column_int(st, 0); const char *doc = (const char *)sqlite3_column_text(st, 1);
          if (strcmp(doc, last)) { snprintf(last, sizeof last, "%s", doc); nd++;
              sqlite3_bind_int(ins, 1, nd); sqlite3_bind_text(ins, 2, doc, -1, SQLITE_STATIC); sqlite3_step(ins); sqlite3_reset(ins); }
          P.d[pid] = nd; P.n[pid] = sqlite3_column_int(st, 2); P.page[pid] = xstrdup((const char *)sqlite3_column_text(st, 3)); g_rank[pid] = r++;
      } }
    sqlite3_finalize(st); sqlite3_finalize(ins);

    /* one-word lexicon terms that are never ambiguous ("metoprolol"; not "failure") */
    smap lex = { 0 }; char w[96];
    if (sqlite3_prepare_v2(db, "SELECT key FROM lexterms WHERE key NOT LIKE '% %' GROUP BY key HAVING max(amb)=0", -1, &st, NULL) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) { const char *k = (const char *)sqlite3_column_text(st, 0); oc_norm(k, strlen(k), w, sizeof w); smap_put(&lex, w, 1); }
        sqlite3_finalize(st);
    }

    /* ---- words: one pass in writing order ---- */
    smap tidx = { 0 }; rterm *T = NULL; int nt = 0;
    smap pidx = { 0 }; rpair *PR = NULL; int npr = 0;
    sqlite3_prepare_v2(db, "SELECT w.pid, w.i, w.row, w.text, w.norm, coalesce(r.heading,0), e.suggest FROM words w"
                           " LEFT JOIN rows r ON r.pid=w.pid AND r.row=w.row LEFT JOIN errata e ON e.norm=w.norm ORDER BY w.pid, w.i", -1, &st, NULL);
    int ppid = -1, pi = -9, prow = -9, pterm = -1;
    while (sqlite3_step(st) == SQLITE_ROW) {
        int pid = sqlite3_column_int(st, 0), i = sqlite3_column_int(st, 1), row = sqlite3_column_int(st, 2), head = sqlite3_column_int(st, 5);
        const char *text = (const char *)sqlite3_column_text(st, 3), *norm = (const char *)sqlite3_column_text(st, 4);
        const char *sug = (const char *)sqlite3_column_text(st, 6);
        int start = !(pid == ppid && i == pi + 1 && row == prow), unc = sug != NULL, ti = -1;
        char t[96], form[160];
        if (sug) oc_norm(sug, strlen(sug), t, sizeof t); else snprintf(t, sizeof t, "%s", norm ? norm : "");
        strip_form(text ? text : "", form, sizeof form);
        size_t L = strlen(t);
        int ok = pid <= P.maxpid && !not_indexed(t) && (L >= 3 || (L == 2 && !unc && acronym(form)));
        if (ok) {
            ti = smap_get(&tidx, t);
            if (ti < 0) { T = realloc(T, (nt + 1) * sizeof *T); memset(&T[nt], 0, sizeof *T); T[nt].t = xstrdup(t); T[nt].also_c = -1; smap_put(&tidx, t, nt); ti = nt++; }
            rterm *x = &T[ti];
            loc_add(&x->L, &x->nl, &x->capl, pid, row, head, unc);
            x->head |= head;
            if (!unc) {
                if (start && isupper((unsigned char)form[0])) form_add(&x->S, &x->ns, form); else form_add(&x->F, &x->nf, form);
                x->acr |= acronym(form);
            }
            /* side by side with the previous word, on the same row */
            if (pterm >= 0 && pid == ppid && i == pi + 1 && row == prow && pterm != ti && strlen(T[pterm].t) > 2 && L > 2) {
                char pk[200]; snprintf(pk, sizeof pk, "%s %s", T[pterm].t, t);
                int k = smap_get(&pidx, pk);
                if (k < 0) { PR = realloc(PR, (npr + 1) * sizeof *PR); memset(&PR[npr], 0, sizeof *PR); PR[npr].a = pterm; PR[npr].b = ti; PR[npr].lastpid = -1; smap_put(&pidx, pk, npr); k = npr++; }
                if (PR[k].lastpid != pid) { PR[k].P++; PR[k].lastpid = pid; }
                loc_add(&PR[k].L, &PR[k].nl, &PR[k].capl, pid, row, 0, 0);
            }
        }
        ppid = pid; pi = i; prow = row; pterm = ti;
    }
    sqlite3_finalize(st);

    /* ---- which words earn a place ---- */
    vlist VC; very_common(&C, &VC); int misread_words = 0;
    for (int k = 0; k < nt; k++) {
        rterm *x = &T[k]; x->df = x->nl;
        for (int j = 0; j < x->nl; j++) x->unc |= x->L[j].unc;
        x->lex = smap_get(&lex, x->t) >= 0;
        x->z = C.z.cap ? smap_get(&C.z, x->t) : -1;
        if (x->acr && strlen(x->t) >= 3 && x->z >= 400) x->acr = 0;   /* FLY, NOTE: a common word in capitals is emphasis */
        double idf = log((1.0 + N) / (1.0 + x->df)) + 1.0, s = 0;
        for (int j = 0; j < x->nl; j++) s += (1 + log(x->L[j].c)) * idf * (x->L[j].head ? 2 : 1);
        double key = x->z > 400 ? (600 - x->z) / 200.0 : 1; if (key < .25) key = .25;
        x->score = s * key;
        int common_word = x->z >= 550 || (N >= 40 && x->df * 4 > N);
        if (!common_word && !x->lex && (digit_misread(x->t, &C)
                || (x->z < 0 && VC.n && strlen(x->t) <= 5 && !x->acr && near_common(x->t, &VC)))) { common_word = 1; misread_words++; }
        x->disp = display(x->t, x->F, x->nf, x->S, x->ns);
        int name = isupper((unsigned char)x->disp[0]) != 0;      /* Gawande, Okafor: a heading word on one page stays only as a name */
        x->keep = !common_word && (x->df >= 2 || (x->head && name) || x->acr || x->unc || x->lex);
    }

    /* ---- concepts and their written forms ---- */
    rconcept *K = NULL; int nk = 0; smap kidx = { 0 };
    if (sqlite3_prepare_v2(db, "SELECT c.cid, k.name, k.parents, c.pid, c.row, c.form, c.surface, coalesce(r.heading,0), c.i0=c.i1 FROM chits c"
                               " JOIN concepts k ON k.cid=c.cid LEFT JOIN rows r ON r.pid=c.pid AND r.row=c.row ORDER BY c.cid, c.pid, c.i0", -1, &st, NULL) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const char *cid = (const char *)sqlite3_column_text(st, 0);
            int pid = sqlite3_column_int(st, 3); if (pid > P.maxpid) continue;
            int c = smap_get(&kidx, cid);
            if (c < 0) {
                K = realloc(K, (nk + 1) * sizeof *K); memset(&K[nk], 0, sizeof *K);
                K[nk].cid = xstrdup(cid); K[nk].name = xstrdup((const char *)sqlite3_column_text(st, 1)); K[nk].parents = xstrdup((const char *)sqlite3_column_text(st, 2));
                tok_key(K[nk].name, K[nk].key, sizeof K[nk].key); K[nk].entry = 1; smap_put(&kidx, cid, nk); c = nk++;
            }
            rconcept *x = &K[c];
            loc_add(&x->L, &x->nl, &x->capl, pid, sqlite3_column_int(st, 4), sqlite3_column_int(st, 7), 0);
            const char *f = (const char *)sqlite3_column_text(st, 5); int fi = -1;
            for (int j = 0; j < x->nf; j++) if (!strcmp(x->F[j].f, f)) { fi = j; break; }
            if (fi < 0) { x->F = realloc(x->F, (x->nf + 1) * sizeof *x->F); memset(&x->F[x->nf], 0, sizeof *x->F);
                          x->F[x->nf].f = xstrdup(f); x->F[x->nf].single = !strchr(f, ' '); x->F[x->nf].lastpid = -1; fi = x->nf++; }
            cform *cf = &x->F[fi];
            if (cf->lastpid != pid) { cf->pages++; cf->lastpid = pid; }
            char sf[160], sk[160]; strip_form((const char *)sqlite3_column_text(st, 6), sf, sizeof sf); tok_key(sf, sk, sizeof sk);
            if (*sf && !strcmp(sk, f)) form_add(&cf->S, &cf->ns, sf);      /* a misread surface would print the misreading */
        }
        sqlite3_finalize(st);
    }
    /* a concept is printed as written when one of its forms is its name: COPD, not copd */
    for (int c = 0; c < nk; c++) {
        K[c].disp = NULL;
        for (int j = 0; j < K[c].nf && !K[c].disp; j++) if (!strcmp(K[c].F[j].f, K[c].key) && K[c].F[j].ns) K[c].disp = display_surface(K[c].F[j].S, K[c].F[j].ns, K[c].name);
        if (!K[c].disp) {                       /* a short name that is its own id, with at most one vowel, is an acronym */
            char lc[64]; lower_into(K[c].cid, lc, sizeof lc);
            K[c].disp = xstrdup(K[c].name);
            int vow = 0; for (const char *q = lc; *q; q++) vow += strchr("aeiou", *q) != NULL;      /* copd, htn; not statin */
            if (!strcmp(lc, K[c].name) && strlen(lc) <= 5 && vow <= 1) for (char *q = K[c].disp; *q; q++) *q = (char)toupper((unsigned char)*q);
        }
    }
    rsee *SE = NULL; int nse = 0; smap sidx = { 0 };
    #define SEE_ADD(KEYDISP, CI) do { char lk_[200]; lower_into(KEYDISP, lk_, sizeof lk_); int s_ = smap_get(&sidx, lk_); \
        if (s_ < 0) { SE = realloc(SE, (nse + 1) * sizeof *SE); memset(&SE[nse], 0, sizeof *SE); SE[nse].key = xstrdup(lk_); SE[nse].disp = xstrdup(KEYDISP); \
                      smap_put(&sidx, lk_, nse); s_ = nse++; } \
        int dup_ = 0; for (int q_ = 0; q_ < SE[s_].nc; q_++) dup_ |= SE[s_].c[q_] == (CI); \
        if (!dup_ && SE[s_].nc < 4) SE[s_].c[SE[s_].nc++] = (CI); } while (0)
    /* A written word counts as read for a concept on a page where a hit of that concept is the word
       itself, or holds it and the word is one of the concept's unambiguous one-word terms (metoprolol in
       "metoprolol succinate"; not "failure" in "heart failure"). Read so on 4 pages in 5, the word becomes
       a cross-reference to the concept (or gives way to it, when it is the concept's name); less often,
       the concept leads its see-also. */
    smap lexc = { 0 }; char ck[200];
    if (sqlite3_prepare_v2(db, "SELECT key, cid, amb FROM lexterms WHERE key NOT LIKE '% %'", -1, &st, NULL) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const char *k = (const char *)sqlite3_column_text(st, 0); oc_norm(k, strlen(k), w, sizeof w);
            snprintf(ck, sizeof ck, "%s\x01%s", w, (const char *)sqlite3_column_text(st, 1)); smap_put(&lexc, ck, sqlite3_column_int(st, 2));
        }
        sqlite3_finalize(st);
    }
    smap cov = { 0 }; int *cpages = NULL, *clast = NULL, *cterm = NULL, *ccon = NULL, ncov = 0;
    if (sqlite3_prepare_v2(db, "SELECT c.cid, c.pid, c.i0=c.i1, w.norm, e.suggest FROM chits c JOIN words w ON w.pid=c.pid AND w.i BETWEEN c.i0 AND c.i1"
                               " LEFT JOIN errata e ON e.norm=w.norm ORDER BY c.cid, c.pid", -1, &st, NULL) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            const char *cid = (const char *)sqlite3_column_text(st, 0), *nm = (const char *)sqlite3_column_text(st, 3), *sg = (const char *)sqlite3_column_text(st, 4);
            int pid = sqlite3_column_int(st, 1), whole = sqlite3_column_int(st, 2), c = smap_get(&kidx, cid);
            if (sg) oc_norm(sg, strlen(sg), w, sizeof w); else snprintf(w, sizeof w, "%s", nm ? nm : "");
            int ti = smap_get(&tidx, w); if (ti < 0 || c < 0) continue;
            snprintf(ck, sizeof ck, "%s\x01%s", w, cid);
            if (!whole && smap_get(&lexc, ck) != 0) continue;
            int v = smap_get(&cov, ck);
            if (v < 0) { cpages = realloc(cpages, (ncov + 1) * sizeof *cpages); clast = realloc(clast, (ncov + 1) * sizeof *clast);
                         cterm = realloc(cterm, (ncov + 1) * sizeof *cterm); ccon = realloc(ccon, (ncov + 1) * sizeof *ccon);
                         cpages[ncov] = 0; clast[ncov] = -1; cterm[ncov] = ti; ccon[ncov] = c; smap_put(&cov, ck, ncov); v = ncov++; }
            if (clast[v] != pid) { cpages[v]++; clast[v] = pid; }
        }
        sqlite3_finalize(st);
    }
    for (int v = 0; v < ncov; v++) {
        rconcept *x = &K[ccon[v]]; rterm *y = &T[cterm[v]]; char nn[96] = "";
        if (!strchr(x->key, ' ')) oc_norm(x->key, strlen(x->key), nn, sizeof nn);
        if (*nn && !strcmp(y->t, nn)) { if (y->keep) y->keep = 2; continue; }
        if (cpages[v] * 5 >= y->df * 4) { if (y->keep != 2) { y->keep = 3; SEE_ADD(y->disp, ccon[v]); } }
        else if (y->also_c < 0) y->also_c = ccon[v];
    }
    free(cpages); free(clast); free(cterm); free(ccon); smap_free(&cov); smap_free(&lexc);
    /* the other written forms: phrases, and words too short or plain to index alone ("k+", "bp") */
    for (int c = 0; c < nk; c++) {
        rconcept *x = &K[c];
        for (int j = 0; j < x->nf; j++) {
            cform *cf = &x->F[j]; char ft[96] = "";
            if (!strcmp(cf->f, x->key)) continue;
            if (cf->single) { oc_norm(cf->f, strlen(cf->f), ft, sizeof ft); if (smap_get(&tidx, ft) >= 0) continue; }
            char *d = display_surface(cf->S, cf->ns, cf->f); SEE_ADD(d, c); free(d);
        }
    }

    /* ---- the strongest words, then pairs that read as one term ---- */
    int *order = malloc((nt + 1) * sizeof *order), nkeep = 0;
    for (int k = 0; k < nt; k++) if (T[k].keep == 1) order[nkeep++] = k;
    g_terms = T; qsort(order, nkeep, sizeof *order, idx_by_score); (void)score_cmp_terms;
    int cap = 3 * N > 60 ? 3 * N : 60;
    for (int j = cap; j < nkeep; j++) T[order[j]].keep = 0;
    int words_dropped = nkeep > cap ? nkeep - cap : 0;
    int *pair_ok = calloc(npr + 1, sizeof *pair_ok);
    for (int k = 0; k < npr; k++) {
        rpair *p = &PR[k];
        if (p->P < 2 || 2.0 * p->P < .5 * (T[p->a].df + T[p->b].df)) continue;
        pair_ok[k] = 1;
        if (T[p->a].keep == 1 && T[p->a].df == p->P) T[p->a].keep = 0;
        if (T[p->b].keep == 1 && T[p->b].df == p->P) T[p->b].keep = 0;
    }

    /* ---- headings ---- */
    rphrase *H = NULL; int nh = 0; smap hidx = { 0 };
    sqlite3_prepare_v2(db, "SELECT pid, row, text FROM rows WHERE heading=1 ORDER BY pid, row", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        int pid = sqlite3_column_int(st, 0); if (pid > P.maxpid) continue;
        const char *s = (const char *)sqlite3_column_text(st, 2); if (!s) continue;
        char buf[400]; size_t a = 0, b = strlen(s), n = 0; int words = 0, gap = 1;
        while (a < b && strchr(" .,:;-", s[a])) a++;
        while (b > a && strchr(" .,:;-", s[b - 1])) b--;
        for (size_t i = a; i < b && n + 1 < sizeof buf; i++) {
            if (s[i] == ' ') { if (!gap) buf[n++] = ' '; gap = 1; continue; }
            if (gap) words++;
            gap = 0; buf[n++] = s[i];
        }
        buf[n] = 0;
        if (words < 2 || words > 8) continue;
        char key[400]; lower_into(buf, key, sizeof key);
        int content = 0; { char tk[400], *sv = NULL; snprintf(tk, sizeof tk, "%s", key);
            for (char *x = strtok_r(tk, " ,.;:-", &sv); x; x = strtok_r(NULL, " ,.;:-", &sv)) { oc_norm(x, strlen(x), w, sizeof w); content |= *w && !not_indexed(w); } }
        if (!content) continue;                                 /* a date: "Sunday, November 8", "Week of Nov 2" */
        int h = smap_get(&hidx, key);
        if (h < 0) { H = realloc(H, (nh + 1) * sizeof *H); memset(&H[nh], 0, sizeof *H); H[nh].key = xstrdup(key); H[nh].disp = xstrdup(buf); smap_put(&hidx, key, nh); h = nh++; }
        loc_add(&H[h].L, &H[h].nl, &H[h].capl, pid, sqlite3_column_int(st, 1), 1, 0);
    }
    sqlite3_finalize(st);

    /* ---- write out: concept, see, heading, pair, word; a later kind never repeats an earlier key ---- */
    rout *O = NULL; int no = 0; smap taken = { 0 }; sb js = { 0 }; char low[400];
    int count[5] = { 0 };
    /* concepts' see-also: broader concepts with entries first, then the most associated */
    int (*kal)[SEE_ALSO] = calloc(nk + 1, sizeof *kal), *nkal = calloc(nk + 1, sizeof *nkal);
    { rloc **LL = malloc((nk + 1) * sizeof *LL); int *NL = malloc((nk + 1) * sizeof *NL);
      for (int c = 0; c < nk; c++) { LL[c] = K[c].L; NL[c] = K[c].nl; }
      see_also(nk, LL, NL, P.maxpid, kal, nkal); free(LL); free(NL); }
    for (int c = 0; c < nk; c++) {
        rconcept *x = &K[c]; lower_into(x->name, low, sizeof low);
        if (smap_get(&taken, low) >= 0) continue;
        smap_put(&taken, low, 1);
        char *names[SEE_ALSO], *keys[SEE_ALSO], kinds[SEE_ALSO]; int na = 0;
        char *pp = xstrdup(x->parents);
        for (char *tk = strtok(pp, ", "); tk && na < SEE_ALSO; tk = strtok(NULL, ", ")) { int q = smap_get(&kidx, tk); if (q >= 0 && q != c) { keys[na] = K[q].cid; kinds[na] = 'c'; names[na++] = K[q].disp; } }
        free(pp);
        for (int j = 0; j < nkal[c] && na < SEE_ALSO; j++) {
            int q = kal[c][j], dup = 0; for (int r = 0; r < na; r++) dup |= names[r] == K[q].disp;
            if (!dup) { keys[na] = K[q].cid; kinds[na] = 'c'; names[na++] = K[q].disp; }
        }
        SBL(&js, "{\"kind\":\"concept\",\"term\":"); sb_jsonz(&js, x->disp);
        SBL(&js, ",\"cid\":"); sb_jsonz(&js, x->cid);
        put_locs(&js, x->L, x->nl, &P, 0); put_also(&js, names, keys, kinds, na); SBL(&js, "}");
        out_add(&O, &no, x->disp, K_CONCEPT, &js); count[K_CONCEPT]++;
    }
    for (int s = 0; s < nse; s++) {
        if (smap_get(&taken, SE[s].key) >= 0) continue;
        smap_put(&taken, SE[s].key, 1);
        SBL(&js, "{\"kind\":\"see\",\"term\":"); sb_jsonz(&js, SE[s].disp);
        SBL(&js, ",\"see\":[");
        for (int j = 0; j < SE[s].nc; j++) { if (j) SBL(&js, ","); sb_jsonz(&js, K[SE[s].c[j]].disp); }
        SBL(&js, "],\"cid\":[");
        for (int j = 0; j < SE[s].nc; j++) { if (j) SBL(&js, ","); sb_jsonz(&js, K[SE[s].c[j]].cid); }
        SBL(&js, "]}");
        out_add(&O, &no, SE[s].disp, K_SEE, &js); count[K_SEE]++;
    }
    for (int h = 0; h < nh; h++) {
        if (smap_get(&taken, H[h].key) >= 0) continue;
        smap_put(&taken, H[h].key, 1);
        SBL(&js, "{\"kind\":\"heading\",\"term\":"); sb_jsonz(&js, H[h].disp);
        put_locs(&js, H[h].L, H[h].nl, &P, 1); SBL(&js, "}");
        out_add(&O, &no, H[h].disp, K_HEADING, &js); count[K_HEADING]++;
    }
    for (int k = 0; k < npr; k++) if (pair_ok[k]) {
        rpair *p = &PR[k]; char d[400]; snprintf(d, sizeof d, "%s %s", T[p->a].disp, T[p->b].disp);
        lower_into(d, low, sizeof low); if (smap_get(&taken, low) >= 0) continue;
        smap_put(&taken, low, 1);
        SBL(&js, "{\"kind\":\"pair\",\"term\":"); sb_jsonz(&js, d);
        { char pk[200]; snprintf(pk, sizeof pk, "%s %s", T[p->a].t, T[p->b].t); SBL(&js, ",\"key\":"); sb_jsonz(&js, pk); }
        put_locs(&js, p->L, p->nl, &P, 1); SBL(&js, "}");
        out_add(&O, &no, d, K_PAIR, &js); count[K_PAIR]++;
    }
    /* words: see-also among the kept words */
    int nw = 0, *wi = malloc((nt + 1) * sizeof *wi);
    for (int k = 0; k < nt; k++) if (T[k].keep == 1) { lower_into(T[k].disp, low, sizeof low); if (smap_get(&taken, low) < 0) wi[nw++] = k; }
    { rloc **LL = malloc((nw + 1) * sizeof *LL); int *NL = malloc((nw + 1) * sizeof *NL), (*al)[SEE_ALSO] = calloc(nw + 1, sizeof *al), *nal = calloc(nw + 1, sizeof *nal);
      for (int j = 0; j < nw; j++) { LL[j] = T[wi[j]].L; NL[j] = T[wi[j]].nl; }
      see_also(nw, LL, NL, P.maxpid, al, nal);
      for (int j = 0; j < nw; j++) {
          rterm *x = &T[wi[j]]; char *names[SEE_ALSO + 1], *keys[SEE_ALSO + 1], kinds[SEE_ALSO + 1]; int na = 0;
          if (x->also_c >= 0) { keys[na] = K[x->also_c].cid; kinds[na] = 'c'; names[na++] = K[x->also_c].disp; }
          for (int q = 0; q < nal[j] && na < SEE_ALSO; q++) { keys[na] = T[wi[al[j][q]]].t; kinds[na] = 'w'; names[na++] = T[wi[al[j][q]]].disp; }
          lower_into(x->disp, low, sizeof low); smap_put(&taken, low, 1);
          SBL(&js, "{\"kind\":\"word\",\"term\":"); sb_jsonz(&js, x->disp);
          SBL(&js, ",\"key\":"); sb_jsonz(&js, x->t);
          put_locs(&js, x->L, x->nl, &P, 0); put_also(&js, names, keys, kinds, na); SBL(&js, "}");
          out_add(&O, &no, x->disp, K_WORD, &js); count[K_WORD]++;
      }
      free(LL); free(NL); free(al); free(nal); }

    if (no) qsort(O, no, sizeof *O, out_cmp);
    sqlite3_prepare_v2(db, "INSERT INTO reg(k, letter, kind, json) VALUES(?1, ?2, ?3, ?4)", -1, &ins, NULL);
    for (int j = 0; j < no; j++) {
        char L[2] = { islower((unsigned char)O[j].sort[0]) ? (char)toupper((unsigned char)O[j].sort[0]) : '#', 0 };
        sqlite3_bind_int(ins, 1, j); sqlite3_bind_text(ins, 2, L, -1, SQLITE_TRANSIENT);
        sqlite3_bind_text(ins, 3, KIND[O[j].kind], -1, SQLITE_STATIC); sqlite3_bind_text(ins, 4, O[j].json, -1, SQLITE_STATIC);
        sqlite3_step(ins); sqlite3_reset(ins);
    }
    sqlite3_finalize(ins);
    cards_build(db, &P, K, nk, T, nt, H, nh);
    { sqlite3_stmt *ms; sqlite3_prepare_v2(db, "INSERT INTO meta(k,v) VALUES('register_src',?1) ON CONFLICT(k) DO UPDATE SET v=excluded.v", -1, &ms, NULL);
      sqlite3_bind_text(ms, 1, src, -1, SQLITE_STATIC); sqlite3_step(ms); sqlite3_finalize(ms); }
    sb_printf(summary, "{\"entries\":%d,\"words\":%d,\"concepts\":%d,\"see\":%d,\"headings\":%d,\"pairs\":%d,\"words_over_cap\":%d,\"misread_words\":%d,\"common\":%d,\"ms\":%.1f}",
              no, count[K_WORD], count[K_CONCEPT], count[K_SEE], count[K_HEADING], count[K_PAIR], words_dropped, misread_words, C.n, rg_ms() - t0);
    free(VC.w);

    /* ---- free ---- */
    for (int j = 0; j < no; j++) { free(O[j].sort); free(O[j].json); }
    free(O); free(js.s); smap_free(&taken);
    for (int k = 0; k < nt; k++) { free(T[k].t); free(T[k].L); forms_free(T[k].F, T[k].nf); forms_free(T[k].S, T[k].ns); free(T[k].disp); }
    free(T); smap_free(&tidx); free(order); free(wi);
    for (int k = 0; k < npr; k++) free(PR[k].L);
    free(PR); smap_free(&pidx); free(pair_ok);
    for (int c = 0; c < nk; c++) {
        for (int j = 0; j < K[c].nf; j++) { free(K[c].F[j].f); forms_free(K[c].F[j].S, K[c].F[j].ns); }
        free(K[c].F); free(K[c].L); free(K[c].cid); free(K[c].name); free(K[c].disp); free(K[c].parents);
    }
    free(K); smap_free(&kidx); free(kal); free(nkal);
    for (int s = 0; s < nse; s++) { free(SE[s].key); free(SE[s].disp); }
    free(SE); smap_free(&sidx);
    for (int h = 0; h < nh; h++) { free(H[h].key); free(H[h].disp); free(H[h].L); }
    free(H); smap_free(&hidx);
    for (int p = 0; p <= P.maxpid; p++) free(P.page[p]);
    free(P.d); free(P.n); free(P.page); free(g_rank); g_rank = NULL;
    smap_free(&lex); smap_free(&C.z);
    return 0;
}

/* ---- sigla: a short name for each notebook in a locator ("Wards 4", "Adv’25 1") ------------------ */
static void siglum(const char *title, int extra, char *out, size_t sz) {
    const char *s = title ? title : ""; char w0[40] = "", num[16] = "";
    for (const char *p = s; *p;) {
        unsigned char c = (unsigned char)*p;
        if (isalpha(c) || c >= 0x80) {
            const char *a = p; while (*p && (isalpha((unsigned char)*p) || (unsigned char)*p >= 0x80)) p++;
            if (!w0[0] && (isalpha((unsigned char)*a))) { size_t n = (size_t)(p - a) < sizeof w0 - 1 ? (size_t)(p - a) : sizeof w0 - 1; memcpy(w0, a, n); w0[n] = 0; }
        } else if (isdigit(c)) {
            const char *a = p; while (isdigit((unsigned char)*p)) p++;
            size_t n = (size_t)(p - a) < sizeof num - 1 ? (size_t)(p - a) : sizeof num - 1; memcpy(num, a, n); num[n] = 0;
        } else p++;
    }
    if (!w0[0]) snprintf(w0, sizeof w0, "Notebook");
    size_t L = strlen(w0), keep = L <= 6 ? L : 3 + (size_t)extra; if (keep > L) keep = L;
    char base[64]; memcpy(base, w0, keep); base[keep] = 0; base[0] = (char)toupper((unsigned char)base[0]);
    if (strlen(num) == 4) snprintf(out, sz, "%s\xe2\x80\x99%s", base, num + 2);
    else if (num[0]) snprintf(out, sz, "%s %s", base, num);
    else snprintf(out, sz, "%s", base);
}

/* the Register's notebooks in order, with sigla made unique by lengthening the shortened word, then by a number */
typedef struct { int nd; char **doc, **title; char (*sig)[96]; } sigla;
static void sigla_load(sqlite3 *db, sigla *G) {
    sqlite3_stmt *st; int nd = 0; char **doc = NULL, **title = NULL; char (*sig)[96] = NULL; int *ex = NULL;
    sqlite3_prepare_v2(db, "SELECT r.d, r.doc, coalesce(d.title,'') FROM reg_docs r LEFT JOIN docs d ON d.doc=r.doc ORDER BY r.d", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        doc = realloc(doc, (nd + 1) * sizeof *doc); title = realloc(title, (nd + 1) * sizeof *title);
        sig = realloc(sig, (nd + 1) * sizeof *sig); ex = realloc(ex, (nd + 1) * sizeof *ex);
        doc[nd] = xstrdup((const char *)sqlite3_column_text(st, 1)); title[nd] = xstrdup((const char *)sqlite3_column_text(st, 2)); ex[nd] = 0; nd++;
    }
    sqlite3_finalize(st);
    for (int round = 0; round < 8; round++) {
        for (int i = 0; i < nd; i++) siglum(title[i], ex[i], sig[i], sizeof sig[i]);
        int clash = 0;
        for (int i = 0; i < nd; i++) for (int j = i + 1; j < nd; j++) if (!strcmp(sig[i], sig[j])) { ex[i]++; ex[j]++; clash = 1; }
        if (!clash) break;
    }
    { char (*base)[96] = malloc((nd + 1) * sizeof *base);        /* still the same: number them */
      for (int i = 0; i < nd; i++) memcpy(base[i], sig[i], sizeof base[i]);
      for (int i = 0; i < nd; i++) {
          int k = 1, any = 0; for (int j = 0; j < nd; j++) if (j != i && !strcmp(base[i], base[j])) { any = 1; if (j < i) k++; }
          if (any) { size_t n = strlen(sig[i]); snprintf(sig[i] + n, sizeof sig[i] - n, " %d", k); }
      }
      free(base); }
    free(ex);
    G->nd = nd; G->doc = doc; G->title = title; G->sig = sig;
}
static void sigla_free(sigla *G) {
    for (int i = 0; i < G->nd; i++) { free(G->doc[i]); free(G->title[i]); }
    free(G->doc); free(G->title); free(G->sig);
}

int oc_q_register(sqlite3 *db, const char *letter, sink *out) {
    sb b = { 0 }; sqlite3_stmt *st;
    int all = letter && !strcmp(letter, "all");
    if (!letter || all) {
        sigla G; sigla_load(db, &G); int nd = G.nd; char **doc = G.doc, **title = G.title; char (*sig)[96] = G.sig;
        sb_printf(&b, "{\"entries\":%d,\"letters\":{", rg_int(db, "SELECT count(*) FROM reg"));
        sqlite3_prepare_v2(db, "SELECT letter, count(*) FROM reg GROUP BY letter ORDER BY letter", -1, &st, NULL);
        for (int first = 1; sqlite3_step(st) == SQLITE_ROW; first = 0) {
            sb_put(&b, first ? "" : ",", first ? 0 : 1); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0)); sb_printf(&b, ":%d", sqlite3_column_int(st, 1));
        }
        sqlite3_finalize(st);
        SBL(&b, "},\"kinds\":{");
        sqlite3_prepare_v2(db, "SELECT kind, count(*) FROM reg GROUP BY kind ORDER BY kind", -1, &st, NULL);
        for (int first = 1; sqlite3_step(st) == SQLITE_ROW; first = 0) {
            sb_put(&b, first ? "" : ",", first ? 0 : 1); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0)); sb_printf(&b, ":%d", sqlite3_column_int(st, 1));
        }
        sqlite3_finalize(st);
        sb_printf(&b, "},\"unsure\":%d,\"docs\":[", rg_int(db, "SELECT count(*) FROM reg WHERE json LIKE '%\"u\":1%'"));
        for (int i = 0; i < nd; i++) {
            sb_printf(&b, "%s{\"d\":%d,\"doc\":", i ? "," : "", i); sb_jsonz(&b, doc[i]);
            SBL(&b, ",\"title\":"); sb_jsonz(&b, title[i]); SBL(&b, ",\"sig\":"); sb_jsonz(&b, sig[i]); SBL(&b, "}");
        }
        SBL(&b, "]}"); emit(out, &b);
        sigla_free(&G);
        if (!all) { free(b.s); return 0; }
    }
    sqlite3_prepare_v2(db, all ? "SELECT json FROM reg ORDER BY k" : "SELECT json FROM reg WHERE letter=?1 ORDER BY k", -1, &st, NULL);
    if (!all) sqlite3_bind_text(st, 1, letter, -1, SQLITE_STATIC);
    while (sqlite3_step(st) == SQLITE_ROW) { const char *j = (const char *)sqlite3_column_text(st, 0); sb_put(&b, j, strlen(j)); emit(out, &b); }
    sqlite3_finalize(st); free(b.s);
    return 0;
}

/* catalog: a card for each notebook, in the Register's order, then one for each notebook not read yet at all */
int oc_q_catalog(sqlite3 *db, sink *out) {
    sigla G; sigla_load(db, &G); sb b = { 0 }; sqlite3_stmt *pg, *cd, *un, *st;
    sqlite3_prepare_v2(db, "SELECT count(*), coalesce(sum(has_ink),0), coalesce(min(nullif(modified,0)), (SELECT modified FROM docs WHERE doc=?1), 0),"
                           " coalesce(max(nullif(modified,0)), (SELECT modified FROM docs WHERE doc=?1), 0) FROM pages WHERE doc=?1", -1, &pg, NULL);
    sqlite3_prepare_v2(db, "SELECT json FROM cards WHERE d=?1", -1, &cd, NULL);
    sqlite3_prepare_v2(db, "SELECT count(*) FROM unread WHERE doc=?1", -1, &un, NULL);
    for (int d = 0; d < G.nd; d++) {
        sqlite3_bind_text(pg, 1, G.doc[d], -1, SQLITE_STATIC); sqlite3_bind_int(cd, 1, d); sqlite3_bind_text(un, 1, G.doc[d], -1, SQLITE_STATIC);
        sqlite3_step(pg); sqlite3_step(un);
        sb_printf(&b, "{\"d\":%d,\"doc\":", d); sb_jsonz(&b, G.doc[d]); SBL(&b, ",\"title\":"); sb_jsonz(&b, G.title[d]);
        SBL(&b, ",\"sig\":"); sb_jsonz(&b, G.sig[d]);
        sb_printf(&b, ",\"pages\":%d,\"inked\":%d,\"first\":%lld,\"last\":%lld,\"unread\":%d", sqlite3_column_int(pg, 0), sqlite3_column_int(pg, 1),
                  (long long)sqlite3_column_int64(pg, 2), (long long)sqlite3_column_int64(pg, 3), sqlite3_column_int(un, 0));
        if (sqlite3_step(cd) == SQLITE_ROW && sqlite3_column_text(cd, 0)) { SBL(&b, ","); const char *j = (const char *)sqlite3_column_text(cd, 0); sb_put(&b, j, strlen(j)); }
        SBL(&b, "}"); emit(out, &b);
        sqlite3_reset(pg); sqlite3_reset(cd); sqlite3_reset(un);
    }
    sqlite3_finalize(pg); sqlite3_finalize(cd); sqlite3_finalize(un);
    sqlite3_prepare_v2(db, "SELECT doc, max(title), count(*), coalesce(min(nullif(modified,0)),0), coalesce(max(nullif(modified,0)),0) FROM unread"
                           " WHERE doc NOT IN (SELECT doc FROM reg_docs) GROUP BY doc ORDER BY lower(max(title))", -1, &st, NULL);
    while (sqlite3_step(st) == SQLITE_ROW) {
        SBL(&b, "{\"d\":-1,\"doc\":"); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 0));
        SBL(&b, ",\"title\":"); sb_jsonz(&b, (const char *)sqlite3_column_text(st, 1));
        sb_printf(&b, ",\"sig\":\"\",\"pages\":0,\"inked\":0,\"first\":%lld,\"last\":%lld,\"unread\":%d}",
                  (long long)sqlite3_column_int64(st, 3), (long long)sqlite3_column_int64(st, 4), sqlite3_column_int(st, 2));
        emit(out, &b);
    }
    sqlite3_finalize(st);
    sigla_free(&G); free(b.s);
    return 0;
}

/* Heads, the commonplace book's: the Register's words and concepts you came back to, written on at least
 * `min_days` different days spread over two weeks or more (one busy afternoon is not a head). Most days first.
 * A header gives the library's own first and last written day, for drawing each head's days on one scale:
 *   {"heads":N,"min_days":3,"from":<day>,"to":<day>}
 *   {"term","kind":"word"|"concept","ref":"w:<key>"|"c:<cid>","days","pages","notebooks","first","last","when":[<day>,...]}
 * Days are whole days since 1970 (UTC), from each page's own date; first and last are milliseconds. */
int oc_q_heads(sqlite3 *db, int min_days, sink *out) {
    if (min_days < 2) min_days = 2;
    sqlite3_stmt *st; sb b = { 0 };
    long long from = 0, to = 0;
    if (sqlite3_prepare_v2(db, "SELECT min(modified/86400000), max(modified/86400000) FROM pages WHERE modified>0", -1, &st, NULL) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) { from = sqlite3_column_int64(st, 0); to = sqlite3_column_int64(st, 1); }
        sqlite3_finalize(st);
    }
    const char *sql =
        "WITH r AS (SELECT kind, json_extract(json,'$.term') AS term,"
        "  CASE kind WHEN 'concept' THEN 'C:'||json_extract(json,'$.cid') ELSE json_extract(json,'$.key') END AS t,"
        "  CASE kind WHEN 'concept' THEN 'c:'||json_extract(json,'$.cid') ELSE 'w:'||json_extract(json,'$.key') END AS ref"
        "  FROM reg WHERE kind IN ('word','concept')),"
        " h AS (SELECT r.term, r.kind, r.ref, count(DISTINCT p.modified/86400000) AS days, count(DISTINCT p.pid) AS pages,"
        "  count(DISTINCT p.doc) AS nbs, min(p.modified) AS a, max(p.modified) AS z"
        "  FROM r JOIN pterms pt ON pt.t=r.t JOIN pages p ON p.pid=pt.pid WHERE p.modified>0 GROUP BY r.ref)"
        " SELECT term, kind, ref, days, pages, nbs, a, z,"
        "  (SELECT group_concat(d) FROM (SELECT DISTINCT p.modified/86400000 AS d FROM pterms pt JOIN pages p ON p.pid=pt.pid"
        "    WHERE pt.t=CASE WHEN h.ref LIKE 'c:%' THEN 'C:'||substr(h.ref,3) ELSE substr(h.ref,3) END AND p.modified>0 ORDER BY d LIMIT 120))"
        " FROM h WHERE days>=?1 AND z-a>=14*86400000 ORDER BY days DESC, nbs DESC, z-a DESC, lower(term) LIMIT 60";
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) != SQLITE_OK) {
        sb_printf(&b, "{\"heads\":0,\"min_days\":%d,\"from\":%lld,\"to\":%lld,\"error\":", min_days, from, to);
        sb_jsonz(&b, sqlite3_errmsg(db)); SBL(&b, "}"); emit(out, &b); free(b.s); return 1;
    }
    sqlite3_bind_int(st, 1, min_days);
    int n = 0; sb rows = { 0 };
    while (sqlite3_step(st) == SQLITE_ROW) {
        SBL(&rows, "{\"term\":"); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 0));
        SBL(&rows, ",\"kind\":"); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 1));
        SBL(&rows, ",\"ref\":"); sb_jsonz(&rows, (const char *)sqlite3_column_text(st, 2));
        sb_printf(&rows, ",\"days\":%d,\"pages\":%d,\"notebooks\":%d,\"first\":%lld,\"last\":%lld,\"when\":[%s]}\n",
                  sqlite3_column_int(st, 3), sqlite3_column_int(st, 4), sqlite3_column_int(st, 5),
                  (long long)sqlite3_column_int64(st, 6), (long long)sqlite3_column_int64(st, 7),
                  sqlite3_column_text(st, 8) ? (const char *)sqlite3_column_text(st, 8) : "");
        n++;
    }
    sqlite3_finalize(st);
    sb_printf(&b, "{\"heads\":%d,\"min_days\":%d,\"from\":%lld,\"to\":%lld}", n, min_days, from, to); emit(out, &b);
    for (char *p = rows.s, *e; p && *p; p = e + 1) {   /* one line per head */
        e = strchr(p, '\n'); if (!e) break;
        sb_put(&b, p, (size_t)(e - p)); emit(out, &b);
    }
    free(rows.s); free(b.s);
    return 0;
}

/* The Almanac: a year as twelve months, each with how many pages were written in it, in how many notebooks,
 * and up to four subjects most its own (pages that month x sqrt(share of all the subject's dated pages);
 * a concept weighs 1.3, an everyday word 0.4-0.7, as on the catalog cards; two pages at least in a month
 * of four or more, topped up to three from single pages). Months by each page's own date, in the tablet's
 * local time. `year` 0 = the latest.
 *   {"year":Y,"years":[...],"pages":N,"most":<pages in the fullest month>}
 *   {"m":1..12,"pages","notebooks","subjects":[{"t","r":"w:<key>"|"c:<cid>","n"}]}   (twelve lines) */
typedef struct { double s; char *t, *r; int n; } alm_subj;
static void alm_put(alm_subj *L, double s, const char *t, const char *r, int n) {   /* into a best-four list */
    int at = 4;
    for (int i = 0; i < 4; i++)
        if (!L[i].t || s > L[i].s || (s == L[i].s && strcasecmp(t, L[i].t) < 0)) { at = i; break; }
    if (at == 4) return;
    free(L[3].t); free(L[3].r);
    memmove(&L[at + 1], &L[at], (3 - at) * sizeof *L);
    L[at].s = s; L[at].n = n; L[at].t = xstrdup(t); L[at].r = xstrdup(r);
}
int oc_q_almanac(sqlite3 *db, int year, sink *out) {
    sqlite3_stmt *st; sb b = { 0 }, ys = { 0 }; int latest = 0, ny = 0;
    if (sqlite3_prepare_v2(db, "SELECT DISTINCT CAST(strftime('%Y', modified/1000, 'unixepoch', 'localtime') AS INT) AS y"
                               " FROM pages WHERE modified>0 ORDER BY y", -1, &st, NULL) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) { int y = sqlite3_column_int(st, 0); sb_printf(&ys, "%s%d", ny ? "," : "", y); latest = y; ny++; }
        sqlite3_finalize(st);
    }
    if (year <= 0) year = latest;
    int mp[13] = { 0 }, mn[13] = { 0 }, total = 0, most = 0;
    if (sqlite3_prepare_v2(db, "SELECT CAST(strftime('%m', modified/1000, 'unixepoch', 'localtime') AS INT), count(*), count(DISTINCT doc)"
                               " FROM pages WHERE modified>0 AND CAST(strftime('%Y', modified/1000, 'unixepoch', 'localtime') AS INT)=?1 GROUP BY 1",
                           -1, &st, NULL) == SQLITE_OK) {
        sqlite3_bind_int(st, 1, year);
        while (sqlite3_step(st) == SQLITE_ROW) {
            int m = sqlite3_column_int(st, 0); if (m < 1 || m > 12) continue;
            mp[m] = sqlite3_column_int(st, 1); mn[m] = sqlite3_column_int(st, 2); total += mp[m]; if (mp[m] > most) most = mp[m];
        }
        sqlite3_finalize(st);
    }
    alm_subj S[13][4], F[13][4]; memset(S, 0, sizeof S); memset(F, 0, sizeof F);   /* F: single pages, to top up */
    const char *sql =
        "WITH r AS (SELECT kind, json_extract(json,'$.term') AS term,"
        "  CASE kind WHEN 'concept' THEN 'C:'||json_extract(json,'$.cid') ELSE json_extract(json,'$.key') END AS t,"
        "  CASE kind WHEN 'concept' THEN 'c:'||json_extract(json,'$.cid') ELSE 'w:'||json_extract(json,'$.key') END AS ref"
        "  FROM reg WHERE kind IN ('word','concept')),"
        " pm AS (SELECT pid, CAST(strftime('%m', modified/1000, 'unixepoch', 'localtime') AS INT) AS m FROM pages"
        "  WHERE modified>0 AND CAST(strftime('%Y', modified/1000, 'unixepoch', 'localtime') AS INT)=?1),"
        " x AS (SELECT r.term, r.ref, r.kind, r.t, pm.m, count(DISTINCT pm.pid) AS n FROM r JOIN pterms pt ON pt.t=r.t JOIN pm ON pm.pid=pt.pid GROUP BY r.ref, pm.m),"
        " tot AS (SELECT r.ref, count(DISTINCT pt.pid) AS tot FROM r JOIN pterms pt ON pt.t=r.t JOIN pages p ON p.pid=pt.pid WHERE p.modified>0 GROUP BY r.ref)"
        " SELECT x.m, x.term, x.ref, x.kind, x.n, tot.tot, coalesce(tz.z, -1) FROM x JOIN tot ON tot.ref=x.ref LEFT JOIN tz ON tz.t=x.t";
    if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) == SQLITE_OK) {
        sqlite3_bind_int(st, 1, year);
        while (sqlite3_step(st) == SQLITE_ROW) {
            int m = sqlite3_column_int(st, 0), n = sqlite3_column_int(st, 4), tot = sqlite3_column_int(st, 5), z = sqlite3_column_int(st, 6);
            if (m < 1 || m > 12 || tot <= 0 || n < 1) continue;
            int concept = !strcmp((const char *)sqlite3_column_text(st, 3), "concept");
            double w = concept ? 1.3 : z >= 450 ? 0.4 : z >= 350 ? 0.7 : 1.0, s = n * sqrt((double)n / tot) * w;
            alm_put(n >= (mp[m] >= 4 ? 2 : 1) ? S[m] : F[m], s, (const char *)sqlite3_column_text(st, 1), (const char *)sqlite3_column_text(st, 2), n);
        }
        sqlite3_finalize(st);
    }
    sb_printf(&b, "{\"year\":%d,\"years\":[%s],\"pages\":%d,\"most\":%d}", year, ys.s ? ys.s : "", total, most); emit(out, &b);
    for (int m = 1; m <= 12; m++) {
        sb_printf(&b, "{\"m\":%d,\"pages\":%d,\"notebooks\":%d,\"subjects\":[", m, mp[m], mn[m]);
        int k = 0;
        for (int i = 0; i < 4 && S[m][i].t; i++, k++) {
            if (k) SBL(&b, ",");
            SBL(&b, "{\"t\":"); sb_jsonz(&b, S[m][i].t); SBL(&b, ",\"r\":"); sb_jsonz(&b, S[m][i].r); sb_printf(&b, ",\"n\":%d}", S[m][i].n);
        }
        for (int i = 0; i < 4 && F[m][i].t && k < 3; i++, k++) {
            if (k) SBL(&b, ",");
            SBL(&b, "{\"t\":"); sb_jsonz(&b, F[m][i].t); SBL(&b, ",\"r\":"); sb_jsonz(&b, F[m][i].r); sb_printf(&b, ",\"n\":%d}", F[m][i].n);
        }
        for (int i = 0; i < 4; i++) { free(S[m][i].t); free(S[m][i].r); free(F[m][i].t); free(F[m][i].r); }
        SBL(&b, "]}"); emit(out, &b);
    }
    free(ys.s); free(b.s);
    return 0;
}
