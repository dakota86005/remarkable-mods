/* smap.h: a string -> int map (open addressing, power-of-two capacity), shared by links.c and register.c. */
#ifndef OC_SMAP_H
#define OC_SMAP_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef struct { char **k; int *v; size_t cap, n; } smap;
static inline uint64_t h64(const char *s) { uint64_t h = 1469598103934665603ULL; while (*s) { h ^= (unsigned char)*s++; h *= 1099511628211ULL; } return h; }
static inline int smap_get(const smap *m, const char *k) {
    if (!m->cap) return -1;
    for (size_t i = h64(k) & (m->cap - 1);; i = (i + 1) & (m->cap - 1)) {
        if (!m->k[i]) return -1;
        if (!strcmp(m->k[i], k)) return m->v[i];
    }
}
static inline void smap_put(smap *m, const char *k, int v);
static inline void smap_grow(smap *m) {
    smap o = *m; m->cap = o.cap ? o.cap * 2 : 64; m->n = 0;
    m->k = calloc(m->cap, sizeof *m->k); m->v = calloc(m->cap, sizeof *m->v);
    for (size_t i = 0; i < o.cap; i++) if (o.k[i]) { smap_put(m, o.k[i], o.v[i]); free(o.k[i]); }
    free(o.k); free(o.v);
}
static inline void smap_put(smap *m, const char *k, int v) {
    if ((m->n + 1) * 2 > m->cap) smap_grow(m);
    for (size_t i = h64(k) & (m->cap - 1);; i = (i + 1) & (m->cap - 1)) {
        if (!m->k[i]) { m->k[i] = strdup(k); m->v[i] = v; m->n++; return; }
        if (!strcmp(m->k[i], k)) { m->v[i] = v; return; }
    }
}
static inline void smap_free(smap *m) { for (size_t i = 0; i < m->cap; i++) free(m->k[i]); free(m->k); free(m->v); memset(m, 0, sizeof *m); }
#endif
