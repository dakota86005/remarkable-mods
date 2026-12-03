# Daybook

Your calendar as a planner on the reMarkable Paper Pro: one book per month in
a **Daybook** folder, with a month page, a week page before each Monday, and a
page for every day (schedule, all-day strip, to-do circles, notes). Pages link
to each other. Colours follow the Sonoran palette (sky, sage, ochre, bloom,
clay) and are picked by calendar and by words in the event title.

It runs on the Paper Inbox server once an hour from 4:30 AM to 10:30 PM:

1. reads each calendar's `.ics` link (with Up Next's own reader, `packages/up-next/.../ical.js`);
2. prints this month's book (and next month's from the 20th) with Typst;
3. puts a new book in the folder, or **swaps the PDF inside the existing book**,
   keeping its page list so your handwriting stays on its page
   (`scripts/daybook-inktest.mjs`, verified on the tablet 2026-12-02).

## What never changes under your pen

- A day page stops changing once its day is over, or as soon as it has ink. It
  stays exactly as it was last printed: an event added after you wrote on the
  page doesn't move things around under your writing.
- A week page stops once its Sunday is over, or once it has ink.
- The month page keeps up with the calendar all month (it is for planning ahead).
- A book changed on the tablet in the last 10 minutes is left alone until later.
- A book you move to the trash stays there; it is not printed again.

## Install (on the server, as root)

```
cd /opt/paper-inbox && git pull
bash relay/inbox/daybook/deploy/install.sh        # Typst, fonts, timer
bash relay/inbox/daybook/deploy/add-calendar.sh   # once per calendar, or: add-calendar.sh Work "<link>" [--personal]
```

`add-calendar.sh --list` shows them, `--remove "Name"` drops one. Settings live
in `/etc/paper-inbox/daybook.json` (root:paper, 640): `timeZone`, `place`
(name, lat, lon, optional `"units": "C"`), `folder`, `calendars`
(`name`, `url`, optional `personal: true`, optional `color`), optional `rules`
(`[{ "words": ["clinic"], "color": "sky" }]`, replacing the defaults in
`calendars.js`), optional `nextMonthFrom` (day of month, default 20).

Logs: `journalctl -u daybook --since today`. Print now: `systemctl start daybook`.
Event titles are never written to the log.

## Year archive

On January 4 the Daybook binds last year's monthly books into one document,
**Daybook YYYY**, in the Daybook folder: a title page with links to each month,
then every month's pages as they were printed, with your handwriting flattened
on top (pens in their colours, highlighter translucent). It is made once and
never replaces anything; the monthly books stay as they are. In the first three
days of each month the printer also makes one last pass over the month before,
so its final day and week pages are frozen as written.

The pages are typeset again from the data saved when each page froze, and the
ink is read from the book's `.rm` page files by `rm2json.py`, which uses
[rmscene](https://github.com/ricklupton/rmscene) 0.8.0 (MIT) straight from its
wheel (`install.sh` fetches it with a checksum; no pip needed).

By hand, as root:

```
systemctl start daybook-archive@2026-12   # one month, as "Daybook archive test · December 2026"
systemctl start daybook-archive@2026      # the whole year
journalctl -u daybook-archive@2026-12 -o cat | tail
```

## Preview without the cloud

```
TZ=America/Phoenix node daybook/preview.mjs out.pdf --typst /path/to/typst --fonts /path/to/fonts
```

## Today pill (Nave 4.2.0)

Nave shows a **Today** pill right of the search / + pill whenever a top-level
folder named "Daybook" exists, and it opens this month's book ("December 2026")
at today's page. It finds the page by counting (month page, then each week page
and its days), so pages you insert into a book by hand before today shift it.
A different `folder` name in `daybook.json` hides the pill.
