/*
 * ftsbench: tiny, dependency-free SQLite/FTS5 benchmark meant to run unchanged on
 * x86-64 (dev box) and aarch64 (reMarkable Paper Pro, from /tmp, statically linked).
 *
 * Build (see build.sh): sqlite3.c amalgamation compiled in with FTS5 enabled.
 *
 * Usage:
 *   ftsbench query   <native.db> [table] [reps]     # query suite against the native FTS table (opened read-only)
 *   ftsbench build   <native.db> <derived.db> [table]# build derived index (trigram + clean unicode61 + vocab)
 *   ftsbench dquery  <derived.db> [reps]             # query suite against the derived index (substring, fuzzy)
 *   ftsbench snapshot <native.db> <copy.db>          # online-backup snapshot copy, timed
 *   ftsbench all     <native.db> <derived.db> [table] [reps]
 *
 * Native DB is opened with  file:<path>?mode=ro  (and PRAGMA query_only) by default;
 * set FTSBENCH_IMMUTABLE=1 to use  ?immutable=1  instead (no locking at all - only safe on a copy).
 * Output: one line per measurement, tab separated:  phase  label  n  median_ms  p95_ms  rows
 */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include <sys/stat.h>

static double now_ms(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6;
}
static int cmpd(const void *a, const void *b) { double x = *(double*)a, y = *(double*)b; return x < y ? -1 : x > y; }
static void die(sqlite3 *db, const char *what) { fprintf(stderr, "error %s: %s\n", what, db ? sqlite3_errmsg(db) : "?"); exit(1); }

static void exec(sqlite3 *db, const char *sql) {
    char *err = 0;
    if (sqlite3_exec(db, sql, 0, 0, &err) != SQLITE_OK) { fprintf(stderr, "SQL error: %s\n  in: %.200s\n", err, sql); exit(1); }
}

/* run sql (with optional single text bind) and step through all rows, touching every column; return rows */
static long run_sql(sqlite3 *db, const char *sql, const char *bind) {
    sqlite3_stmt *st;
    if (sqlite3_prepare_v2(db, sql, -1, &st, 0) != SQLITE_OK) die(db, sql);
    if (bind) sqlite3_bind_text(st, 1, bind, -1, SQLITE_TRANSIENT);
    long rows = 0; volatile size_t sink = 0;
    int rc;
    while ((rc = sqlite3_step(st)) == SQLITE_ROW) {
        rows++;
        int nc = sqlite3_column_count(st);
        for (int i = 0; i < nc; i++) sink += sqlite3_column_bytes(st, i);
    }
    if (rc != SQLITE_DONE) die(db, sql);
    sqlite3_finalize(st);
    return rows;
}

static void timeit(const char *phase, const char *label, sqlite3 *db, const char *sql, const char *bind, int reps) {
    double *t = malloc(sizeof(double) * reps); long rows = 0;
    run_sql(db, sql, bind); /* warm-up */
    for (int i = 0; i < reps; i++) { double a = now_ms(); rows = run_sql(db, sql, bind); t[i] = now_ms() - a; }
    qsort(t, reps, sizeof(double), cmpd);
    printf("%s\t%s\t%d\t%.3f\t%.3f\t%ld\n", phase, label, reps, t[reps / 2], t[(int)(reps * 0.95) < reps ? (int)(reps * 0.95) : reps - 1], rows);
    fflush(stdout);
    free(t);
}

static sqlite3 *open_native(const char *path) {
    char uri[4096]; sqlite3 *db;
    const char *imm = getenv("FTSBENCH_IMMUTABLE");
    snprintf(uri, sizeof uri, "file:%s?%s", path, (imm && *imm == '1') ? "immutable=1" : "mode=ro");
    if (sqlite3_open_v2(uri, &db, SQLITE_OPEN_READONLY | SQLITE_OPEN_URI, 0) != SQLITE_OK) die(db, "open");
    sqlite3_busy_timeout(db, 2000);
    exec(db, "PRAGMA query_only=1");
    return db;
}

static const char *QUERIES[][2] = {
    {"term_rare",      "troponin"},
    {"term_common",    "plan"},
    {"prefix_long",    "tropo*"},
    {"prefix_short",   "re*"},
    {"phrase",         "\"chest pain\""},
    {"and",            "metformin AND foot"},
    {"near10",         "NEAR(sertraline CBT, 10)"},
    {"or3",            "COPD OR emphysema OR exacerbation"},
    {"col_title",      "title : stoicism"},
    {"col_hw_prefix",  "handwrittenText : (metf* AND gli*)"},
};
#define NQ (sizeof(QUERIES) / sizeof(QUERIES[0]))

static void native_suite(sqlite3 *db, const char *tbl, int reps) {
    char sql[2048], label[128];
    for (size_t i = 0; i < NQ; i++) {
        snprintf(sql, sizeof sql, "SELECT rowid FROM %s WHERE %s MATCH ?1", tbl, tbl);
        snprintf(label, sizeof label, "%s/all_rowids", QUERIES[i][0]);
        timeit("native", label, db, sql, QUERIES[i][1], reps);
        /* bm25 with column weights: entryId,pageId,handwrittenText,wordStrokes,digitalText,title,tags,type */
        snprintf(sql, sizeof sql, "SELECT pageId, bm25(%s,0,0,1,0,1,2,1,0) AS s FROM %s WHERE %s MATCH ?1 ORDER BY s LIMIT 20", tbl, tbl, tbl);
        snprintf(label, sizeof label, "%s/bm25_top20", QUERIES[i][0]);
        timeit("native", label, db, sql, QUERIES[i][1], reps);
        snprintf(sql, sizeof sql, "SELECT pageId, snippet(%s,2,'[',']','...',12), highlight(%s,5,'[',']') FROM %s WHERE %s MATCH ?1 ORDER BY rank LIMIT 20", tbl, tbl, tbl, tbl);
        snprintf(label, sizeof label, "%s/rank_snippet_hl_top20", QUERIES[i][0]);
        timeit("native", label, db, sql, QUERIES[i][1], reps);
    }
}

/* ---------- derived index ---------- */
static void build_derived(const char *native, const char *derived, const char *tbl) {
    remove(derived);
    char jr[4200]; snprintf(jr, sizeof jr, "%s-journal", derived); remove(jr);
    sqlite3 *db;
    char sql[8192];
    double t0 = now_ms(), t;
    snprintf(sql, sizeof sql, "ATTACH 'file:%s?mode=ro' AS nat", native);
    if (sqlite3_open_v2(derived, &db, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_URI, 0) != SQLITE_OK) die(db, "open derived");
    exec(db, sql);
    exec(db, "PRAGMA main.journal_mode=WAL; PRAGMA main.synchronous=NORMAL; PRAGMA main.cache_size=-8000;");
    exec(db, "CREATE TABLE doc(id INTEGER PRIMARY KEY, pageId TEXT UNIQUE, entryId TEXT, title TEXT, body TEXT)");
    exec(db, "BEGIN");
    snprintf(sql, sizeof sql, "INSERT INTO doc(pageId,entryId,title,body) SELECT pageId, entryId, title, "
             "handwrittenText || CASE WHEN digitalText<>'' THEN ' ' || digitalText ELSE '' END FROM nat.%s", tbl);
    exec(db, sql);
    exec(db, "COMMIT");
    t = now_ms(); printf("build\tcopy_text\t1\t%.1f\t%.1f\t0\n", t - t0, t - t0); t0 = t;
    /* clean word index: default-ish unicode61 (punctuation separates tokens, diacritics folded) */
    exec(db, "CREATE VIRTUAL TABLE w USING fts5(title, body, content='doc', content_rowid='id', "
             "tokenize=\"unicode61 remove_diacritics 2\", prefix='2 3')");
    exec(db, "INSERT INTO w(rowid,title,body) SELECT id,title,body FROM doc");
    t = now_ms(); printf("build\tfts_words_unicode61\t1\t%.1f\t%.1f\t0\n", t - t0, t - t0); t0 = t;
    exec(db, "CREATE VIRTUAL TABLE tri USING fts5(body, content='doc', content_rowid='id', tokenize='trigram')");
    exec(db, "INSERT INTO tri(rowid,body) SELECT id,body FROM doc");
    t = now_ms(); printf("build\tfts_trigram\t1\t%.1f\t%.1f\t0\n", t - t0, t - t0); t0 = t;
    /* vocabulary of the clean word index + a trigram index over the terms (spellfix-like fuzzy lookup) */
    exec(db, "CREATE VIRTUAL TABLE temp.wv USING fts5vocab(main, w, 'row')");
    exec(db, "CREATE TABLE term(id INTEGER PRIMARY KEY, t TEXT UNIQUE, ndoc INT)");
    exec(db, "INSERT INTO term(t,ndoc) SELECT term, doc FROM temp.wv WHERE length(term) BETWEEN 3 AND 40");
    exec(db, "CREATE VIRTUAL TABLE term_tri USING fts5(t, content='term', content_rowid='id', tokenize='trigram', detail='none')");
    exec(db, "INSERT INTO term_tri(rowid,t) SELECT id,t FROM term");
    t = now_ms(); printf("build\tvocab_trigram\t1\t%.1f\t%.1f\t0\n", t - t0, t - t0); t0 = t;
    exec(db, "INSERT INTO w(w) VALUES('optimize'); INSERT INTO tri(tri) VALUES('optimize'); INSERT INTO term_tri(term_tri) VALUES('optimize');");
    exec(db, "PRAGMA wal_checkpoint(TRUNCATE)");
    t = now_ms(); printf("build\toptimize\t1\t%.1f\t%.1f\t0\n", t - t0, t - t0);
    exec(db, "DETACH nat");
    sqlite3_close(db);
}

static int levenshtein(const char *a, const char *b) {
    int la = strlen(a), lb = strlen(b);
    if (la > 63 || lb > 63) return 99;
    int d[64][64];
    for (int i = 0; i <= la; i++) d[i][0] = i;
    for (int j = 0; j <= lb; j++) d[0][j] = j;
    for (int i = 1; i <= la; i++)
        for (int j = 1; j <= lb; j++) {
            int c = d[i - 1][j - 1] + (a[i - 1] != b[j - 1]);
            if (d[i - 1][j] + 1 < c) c = d[i - 1][j] + 1;
            if (d[i][j - 1] + 1 < c) c = d[i][j - 1] + 1;
            d[i][j] = c;
        }
    return d[la][lb];
}

/* fuzzy expansion: terms sharing >= 1 trigram with q, filtered by edit distance <= k; returns FTS5 OR expression */
static int fuzzy_expand(sqlite3 *db, const char *q, char *out, size_t outsz, int k) {
    char m[1024] = ""; size_t L = strlen(q);
    for (size_t i = 0; i + 3 <= L; i++) {
        char g[8]; snprintf(g, sizeof g, "\"%.3s\"", q + i);
        if (i) strncat(m, " OR ", sizeof m - strlen(m) - 1);
        strncat(m, g, sizeof m - strlen(m) - 1);
    }
    sqlite3_stmt *st;
    /* cheap length pre-filter in SQL, exact distance in C */
    if (sqlite3_prepare_v2(db, "SELECT term.t FROM term_tri JOIN term ON term.id=term_tri.rowid "
                           "WHERE term_tri MATCH ?1 AND abs(length(term.t)-?2) <= ?3", -1, &st, 0) != SQLITE_OK) die(db, "fuzzy");
    sqlite3_bind_text(st, 1, m, -1, SQLITE_STATIC);
    sqlite3_bind_int(st, 2, (int)L);
    sqlite3_bind_int(st, 3, k);
    out[0] = 0; int n = 0;
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char *t = (const char*)sqlite3_column_text(st, 0);
        if (levenshtein(q, t) <= k && strlen(out) + strlen(t) + 8 < outsz) {
            if (n++) strcat(out, " OR ");
            strcat(out, "\""); strcat(out, t); strcat(out, "\"");
        }
    }
    sqlite3_finalize(st);
    return n;
}

static void derived_suite(sqlite3 *db, int reps) {
    const char *subs[] = {"ropon", "metfor", "stoic", "ese"};
    char label[128];
    for (int i = 0; i < 4; i++) {
        snprintf(label, sizeof label, "trigram_match/%s", subs[i]);
        timeit("derived", label, db, "SELECT rowid FROM tri WHERE tri MATCH ?1", subs[i], reps);
        char like[64]; snprintf(like, sizeof like, "%%%s%%", subs[i]);
        snprintf(label, sizeof label, "trigram_like/%s", subs[i]);
        timeit("derived", label, db, "SELECT rowid FROM tri WHERE body LIKE ?1", like, reps);
    }
    timeit("derived", "words/bm25_top20/troponin", db,
           "SELECT rowid, bm25(w,2,1) s FROM w WHERE w MATCH ?1 ORDER BY s LIMIT 20", "troponin", reps);
    timeit("derived", "words/snippet_top20/troponin", db,
           "SELECT rowid, snippet(w,1,'[',']','...',12) FROM w WHERE w MATCH ?1 ORDER BY rank LIMIT 20", "troponin", reps);
    /* fuzzy: expansion + search, timed end to end */
    const char *fz[] = {"troponin", "metformin", "stoicism", "retinopathy", "hemiarthroplasty", "plan"};
    for (int i = 0; i < 6; i++) {
        double *t = malloc(sizeof(double) * reps); char expr[16384]; int nterms = 0; long rows = 0;
        int k = strlen(fz[i]) >= 8 ? 2 : 1;
        for (int r = 0; r < reps; r++) {
            double a = now_ms();
            nterms = fuzzy_expand(db, fz[i], expr, sizeof expr, k);
            rows = nterms ? run_sql(db, "SELECT rowid, bm25(w) s FROM w WHERE w MATCH ?1 ORDER BY s LIMIT 20", expr) : 0;
            t[r] = now_ms() - a;
        }
        qsort(t, reps, sizeof(double), cmpd);
        printf("derived\tfuzzy_k%d/%s(%d_terms)\t%d\t%.3f\t%.3f\t%ld\n", k, fz[i], nterms, reps, t[reps / 2], t[(int)(reps * 0.95)], rows);
        free(t);
    }
}

static void snapshot(const char *src, const char *dst) {
    sqlite3 *s = open_native(src), *d;
    remove(dst);
    if (sqlite3_open(dst, &d) != SQLITE_OK) die(d, "open dst");
    double a = now_ms();
    sqlite3_backup *b = sqlite3_backup_init(d, "main", s, "main");
    if (!b) die(d, "backup");
    /* copy in chunks so the writer (xochitl) is never blocked for long; restarts if source changes */
    int rc; do { rc = sqlite3_backup_step(b, 256); } while (rc == SQLITE_OK || rc == SQLITE_BUSY || rc == SQLITE_LOCKED);
    sqlite3_backup_finish(b);
    printf("snapshot\tbackup_api_256pg_steps\t1\t%.1f\t%.1f\t0\n", now_ms() - a, now_ms() - a);
    sqlite3_close(s); sqlite3_close(d);
}

static void report_mem(const char *phase) {
    struct rusage ru; getrusage(RUSAGE_SELF, &ru);
    sqlite3_int64 cur, hi; sqlite3_status64(SQLITE_STATUS_MEMORY_USED, &cur, &hi, 0);
    printf("mem\t%s\t1\t%ld\t%lld\t%lld\n", phase, ru.ru_maxrss, (long long)hi, (long long)cur);
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: see source header\n"); return 2; }
    printf("# sqlite %s  fts5=%d\n", sqlite3_libversion(), sqlite3_compileoption_used("ENABLE_FTS5"));
    printf("# phase\tlabel\treps\tmedian_ms\tp95_ms\trows   (mem lines: maxrss_kB sqlite_hiwater_B sqlite_cur_B)\n");
    const char *mode = argv[1];
    if (!strcmp(mode, "query")) {
        const char *tbl = argc > 3 ? argv[3] : "pages"; int reps = argc > 4 ? atoi(argv[4]) : 25;
        double a = now_ms(); sqlite3 *db = open_native(argv[2]);
        run_sql(db, "SELECT count(*) FROM sqlite_schema", 0);
        printf("native\topen+schema\t1\t%.3f\t%.3f\t0\n", now_ms() - a, now_ms() - a);
        native_suite(db, tbl, reps); report_mem("after_native_suite"); sqlite3_close(db);
    } else if (!strcmp(mode, "build")) {
        build_derived(argv[2], argv[3], argc > 4 ? argv[4] : "pages"); report_mem("after_build");
        struct stat sb; stat(argv[3], &sb); printf("size\tderived_db_bytes\t1\t%lld\t0\t0\n", (long long)sb.st_size);
    } else if (!strcmp(mode, "dquery")) {
        sqlite3 *db = open_native(argv[2]); derived_suite(db, argc > 3 ? atoi(argv[3]) : 25); report_mem("after_derived_suite"); sqlite3_close(db);
    } else if (!strcmp(mode, "snapshot")) {
        snapshot(argv[2], argv[3]); report_mem("after_snapshot");
    } else if (!strcmp(mode, "all")) {
        const char *tbl = argc > 4 ? argv[4] : "pages"; int reps = argc > 5 ? atoi(argv[5]) : 25;
        sqlite3 *db = open_native(argv[2]); native_suite(db, tbl, reps); sqlite3_close(db); report_mem("after_native_suite");
        build_derived(argv[2], argv[3], tbl); report_mem("after_build");
        db = open_native(argv[3]); derived_suite(db, reps); sqlite3_close(db); report_mem("after_derived_suite");
    } else { fprintf(stderr, "unknown mode\n"); return 2; }
    return 0;
}
