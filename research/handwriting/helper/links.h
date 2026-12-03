/* links.h: the concept lexicon and related pages (see links.c). */
#ifndef OC_LINKS_H
#define OC_LINKS_H
#include "sqlite3.h"
#include "jsonl.h"

/* Tables this module owns inside the derived index (created with the rest of the schema). */
extern const char *OC_LINKS_SCHEMA;
extern const char *OC_LINKS_DROP;

/* After a build: re-tag the pages listed in temp.redone (every page when the lexicon file changed),
   then recompute document frequencies and vector norms. Writes a JSON object to `summary`.
   `lexicon_path` may be NULL or missing: related pages then rest on rare shared words alone. */
int oc_links_update(sqlite3 *db, const char *lexicon_path, int any_change, sb *summary);

/* related <pageId> [k]: up to k pages like this one, each with its explanation. 0 ok, 3 not found. */
int oc_q_related(sqlite3 *db, const char *page, int k, sink *out);
/* links: counts only (no text) of every page's best explained link and how many show a slip; for tuning the cut. */
int oc_q_links(sqlite3 *db, sink *out);

/* concept <written form...>: a header line, then every row where that concept was written. */
int oc_q_concept(sqlite3 *db, char **words, int nwords, sink *out);

/* A stop word, an everyday word that never explains a link, a number or recogniser junk. */
int oc_not_a_term(const char *t);

/* errata: every place a word that looks misread was written, with its suggested reading. */
int oc_q_errata(sqlite3 *db, sink *out);

#endif
