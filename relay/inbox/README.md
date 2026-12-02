# Paper Inbox relay

Email a PDF or EPUB to a private address and it appears in an **Inbox** folder
on the reMarkable. This is the server half: a Cloudflare Email Worker. The
tablet half (the Inbox tray on Nave's home screen) is a separate mod.

```
you ──mail──▶ paper-xxxx@your.domain ──▶ Cloudflare Email Routing ──▶ this Worker
                                                                        │ checks sender, DKIM/SPF/DMARC,
                                                                        │ keeps PDF/EPUB (by content)
                                                                        ▼
                         tablet syncs ◀── reMarkable cloud: /Inbox (or "Folder: title")
```

## What it does

- Only mail **from an address on your list** that **Cloudflare verified**
  (DMARC pass, or DKIM/SPF pass aligned with the From domain) is read.
  Everything else is dropped quietly, with no bounce.
- Keeps attachments that really are PDFs or EPUBs (checked by their bytes, not
  their names), up to 25 MB each and 10 per email.
- One attachment is named after the subject; several keep their file names.
- A subject like `Recipes: Grandma's tamales` files straight into your
  **Recipes** folder when one exists. Otherwise everything goes to **Inbox**
  at the top of My files, which is made if it's missing.
- If reMarkable's cloud refuses a file, the mail waits in Cloudflare and is
  retried every 15 minutes for up to 3 days. Files that already went through
  aren't sent twice.
- `GET /arrivals` (with the tablet's read key) lists what arrived, who sent it
  and when, plus anything refused and why, so the tablet can show it.

## Cost

Cloudflare Workers Paid, **$5 a month**. The free plan's 10 ms of CPU per
email is too little to unpack large attachments. Email Routing and KV are
included. Plus the domain, about $10 to $11 a year at Cloudflare.

## Setup (once, on your Mac, about 10 minutes)

You need: the domain on Cloudflare with Email Routing turned on, Node 22 or
newer (`node -v`), and the reMarkable account signed in on the web.

```sh
git clone https://github.com/dakota86005/remarkable-mods
cd remarkable-mods/relay/inbox
npm install
npm run setup
```

The script:

1. signs you in to Cloudflare (a browser window opens),
2. makes the KV store and deploys the Worker,
3. asks which addresses may send (stored as a Cloudflare secret, never in git),
4. asks for a one-time code from
   <https://my.remarkable.com/device/browser/connect> and stores the
   resulting reMarkable token as a Cloudflare secret,
5. makes a read key for the tablet and writes `tablet-relay.json` (git
   ignores it) to copy onto the tablet at
   `/home/root/.local/share/inbox/relay.json`,
6. tells you the last click: in the dashboard, your domain → Email →
   Email Routing → Routing rules → **Create address**, a hard-to-guess name
   such as `paper-3f9a1c`, action **Send to a Worker**, destination
   **paper-inbox**.

Then turn on **Workers Paid** (Workers & Pages → Plans).

Run `npm run setup` again to change the sender list; it skips what's done.

## Security notes

- The reMarkable token lives only in Cloudflare's encrypted secrets. To cut
  the relay off, remove its device from your reMarkable account, or run
  `npx wrangler secret delete RM_DEVICE_TOKEN`.
- Authentication results are only trusted when stamped by
  `mx.cloudflare.net` (`AUTHSERV_ID` in `wrangler.toml`), because a sender
  can write any header they like.
- The read key only reads the arrivals list. It can't touch your documents.

## Development

```sh
npm test          # offline tests: real MIME parsing, fake cloud, fake KV
npm run check     # bundle with wrangler without deploying
npx wrangler tail # watch the live Worker's logs
```

The reMarkable cloud API is unofficial; `src/cloud.js` is the only file that
talks to it (through rmapi-js), so a change there is a one-file fix.
