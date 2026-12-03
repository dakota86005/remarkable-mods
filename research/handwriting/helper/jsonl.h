/* jsonl.h: a small string builder with JSON helpers, and the sink results go to (stdout or the
   AppLoad socket). Shared by ocohelper.c and links.c. */
#ifndef OC_JSONL_H
#define OC_JSONL_H
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- small string builder with JSON helpers --------------------------------------------------- */
typedef struct { char *s; size_t n, cap; } sb;
static inline void sb_put(sb *b, const char *s, size_t n) {
    if (b->n + n + 1 > b->cap) { b->cap = (b->n + n + 1) * 2 + 64; b->s = realloc(b->s, b->cap); }
    memcpy(b->s + b->n, s, n); b->n += n; b->s[b->n] = 0;
}
static inline void sb_printf(sb *b, const char *fmt, ...) {
    char tmp[512]; va_list ap; va_start(ap, fmt); int k = vsnprintf(tmp, sizeof tmp, fmt, ap); va_end(ap);
    if (k < 0) return;
    if ((size_t)k < sizeof tmp) { sb_put(b, tmp, (size_t)k); return; }
    char *big = malloc((size_t)k + 1); va_start(ap, fmt); vsnprintf(big, (size_t)k + 1, fmt, ap); va_end(ap);
    sb_put(b, big, (size_t)k); free(big);
}
static inline void sb_json(sb *b, const char *s, size_t n) {
    sb_put(b, "\"", 1);
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '"' || c == '\\') { char e[2] = { '\\', (char)c }; sb_put(b, e, 2); }
        else if (c < 32) sb_printf(b, "\\u%04x", c);
        else sb_put(b, (const char *)&c, 1);
    }
    sb_put(b, "\"", 1);
}
static inline void sb_jsonz(sb *b, const char *s) { sb_json(b, s ? s : "", s ? strlen(s) : 0); }
static inline void sb_box(sb *b, const char *key, const double *x) { sb_printf(b, ",\"%s\":[%.1f,%.1f,%.1f,%.1f]", key, x[0], x[1], x[2], x[3]); }

/* Results go to stdout (CLI) or to the AppLoad socket (serve). */
typedef struct { void (*fn)(void *ctx, const char *line, size_t n); void *ctx; } sink;
static inline void out_stdout(void *ctx, const char *line, size_t n) { (void)ctx; fwrite(line, 1, n, stdout); fputc('\n', stdout); }
static inline void emit(sink *k, sb *b) { k->fn(k->ctx, b->s ? b->s : "", b->n); b->n = 0; if (b->s) b->s[0] = 0; }

#endif
