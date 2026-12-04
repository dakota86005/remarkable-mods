/* Page geometry for Ocotillo: joins one page's recognised text (handwrittenText + wordStrokes from the
 * native index) to its ink (.rm), with the same rules as lab/ocotillo_index.py so C and Python agree:
 *   - norm(): lowercase, strip .,;:!?()[]"' at both ends, fold simple plurals on words over 4 letters;
 *   - H: median height of the words' ink (at least 8; 30 when the page has no resolvable ink);
 *   - rule absorption: long, flat, near-straight strokes the recogniser folded into a word are taken
 *     back out of its box (heading underlines, table rules);
 *   - assign_rows(): the recogniser's text lines split into written rows (wraps, deskewed overlap,
 *     slope from consecutive right-steps, tiny marks never start a row).
 * Strokes in groups anchored to typed text are ignored (they need xochitl's text layout to place). */
#ifndef PAGEGEOM_H
#define PAGEGEOM_H
#include <stddef.h>
#include <stdint.h>
#include "rmlines.h"

typedef struct { uint32_t a, c; } oc_sid;

typedef struct {
    const char *s; size_t n;      /* the word as recognised (points into the caller's text) */
    char norm[96];
    const char *ws; size_t wsn;   /* this word's wordStrokes entry, e.g. "1:20;6," (points into the caller's ws) */
    oc_sid *ids; size_t nids;
    int rline, row;               /* recogniser text line, written row */
    int found, missing;           /* ids resolved to visible ink / ids not on the page at all */
    int has_box; double box[4];   /* x0 y0 x1 y1 of the word's own ink, rules removed */
    int *core; int ncore;         /* its strokes (indices into the rm_page's lines), rules removed */
    uint32_t order;               /* smallest stroke counter: writing order */
} oc_word;

enum { OC_RULE, OC_VRULE, OC_STRIKE, OC_UNDERLINE, OC_OVERLINE, OC_CHECKBOX, OC_BOX };
extern const char *const OC_MARK_NAMES[];

/* The writer's own typography, found in ink that belongs to no recognised word (and in the
 * recogniser's checkbox glyphs): same rules as detect_marks() in the Python prototype. */
typedef struct {
    int type;
    double box[4];
    int *words; int nwords;       /* word indices it underlines, strikes or encloses */
    int line;                     /* checkbox: the written row it starts; else -1 */
    int ticked, glyph;
    int *strokes; int nstrokes;   /* indices into the rm_page's lines */
} oc_mark;

typedef struct {
    oc_word *w; size_t nw;
    oc_mark *marks; size_t nmarks;
    double H;
    int nrows;
    double (*rowbox)[4]; int *rowhas;
    size_t ids_total, ids_missing;
} oc_page;

void oc_norm(const char *s, size_t n, char *out, size_t outsz);
/* Build geometry for one page. pg may be NULL (no .rm file): words then carry text only. Returns 0. */
int oc_page_build(const char *text, const char *ws, const rm_page *pg, oc_page *out);
void oc_page_free(oc_page *p);

#endif
