/* register.h: the Register, a back-of-book index to everything written (see register.c). */
#ifndef OC_REGISTER_H
#define OC_REGISTER_H
#include "sqlite3.h"
#include "jsonl.h"

extern const char *OC_REG_SCHEMA;
extern const char *OC_REG_DROP;

/* After a build: rebuild the Register when `changed` (words, rows, errata or concept hits moved) or when
   the everyday-English list changed. `common_path` may be NULL or missing: no word is then treated as
   everyday English. Writes a JSON object to `summary`. */
int oc_register_update(sqlite3 *db, const char *common_path, int changed, sb *summary);

/* register            the header: entries per letter, notebooks with their sigla, counts.
   register <letter>   that letter's entries, in order ('#' for entries that start with a digit or sign).
   register all        the header, then every entry. */
int oc_q_register(sqlite3 *db, const char *letter, sink *out);

/* catalog   a card for each notebook: title, siglum, pages, inked pages, first and last page dates, pages not
             read yet, subjects (each with what it opens), contents (underlined headings), see-also notebooks;
             then a card for each notebook not read at all. */
int oc_q_catalog(sqlite3 *db, sink *out);
int oc_q_heads(sqlite3 *db, int min_days, sink *out);
int oc_q_almanac(sqlite3 *db, int year, sink *out);

#endif
