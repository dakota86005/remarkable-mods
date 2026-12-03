#!/usr/bin/env python3
"""Writes sheet.md: the two numbered lists of prompts Dakota answers by hand for E14."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import topics  # noqa: E402

L = topics.lists(); half = sum(1 for x in L if x[2] == "A")
out = ["# E14 probe sheet", "",
       "A notebook of short jottings in your own shorthand, so Ocotillo's ways of linking notes can be compared on your hand. "
       "About 30 minutes a list. **General knowledge only: nothing about any patient.**", "",
       "1. Make a new notebook called **E14 probe**.",
       "2. Answer **list A** in it, one line per prompt, starting each line with its number (`12.`). "
       "Write the way you would jot it on rounds or in your own notes: your usual abbreviations, no full sentences, a line or two at most. About 12 to a page.",
       "3. **Don't look at list B yet.** Answer it another day if you can (an hour later at least), on new pages, its numbers continuing from list A.",
       "4. Some prompts ask about the same idea from another angle, and some about different ideas that share an abbreviation. "
       "Write whatever comes naturally; don't try to match or avoid anything.",
       "5. Once it has synced, give the go-ahead to copy the index, and Claude scores it. The numbers say which jottings belong together, so there is nothing to grade by hand.",
       "", f"## List A (1–{half})", ""]
for n, k, s, p in L:
    if n == half + 1:
        out += ["", f"## List B ({half + 1}–{len(L)})", ""]
    out.append(f"{n}. {p}")
open(os.path.join(HERE, "sheet.md"), "w").write("\n".join(out) + "\n")
print(f"sheet.md: {len(L)} prompts")
