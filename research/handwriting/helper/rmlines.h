/* Minimal reader for reMarkable v6 ".lines" page files (.rm), enough for Ocotillo:
 * every visible pen stroke (Line item) with its CRDT id and points, and whether it sits in a group
 * anchored to typed text (whose coordinates need the text layout, so callers usually skip it).
 * Format notes follow rmscene 0.8.0 (tagged blocks, varuint tags, CrdtId = u8 part1 + varuint part2).
 * Read-only by construction: the file is read into memory and never written. */
#ifndef RMLINES_H
#define RMLINES_H
#include <stdint.h>
#include <stddef.h>

typedef struct { float x, y; uint16_t speed, width; uint8_t direction, pressure; } rm_point;

typedef struct {
    uint32_t a, c;            /* CRDT id: author index (part1), counter (part2) */
    uint32_t pa, pc;          /* parent group id */
    uint32_t tool, color;
    int anchored;             /* 1 if inside a group anchored to typed text */
    size_t npts;
    rm_point *pts;
} rm_line;

typedef struct {
    rm_line *lines; size_t nlines;
    int ngroups_anchored;
    char err[96];
} rm_page;

/* Returns 0 on success. On failure, page->err says why. */
int rm_read_file(const char *path, rm_page *page);
void rm_free(rm_page *page);
/* Linear search is fine: a page has hundreds to a few thousand strokes. Returns NULL if absent. */
const rm_line *rm_find(const rm_page *page, uint32_t a, uint32_t c);

#endif
