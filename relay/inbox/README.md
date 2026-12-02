# Paper Inbox relay

Email a PDF or EPUB to **you+paper@gmail.com** and it appears in an **Inbox**
folder on the reMarkable. This is the mail half: a Google Apps Script project
that runs in your own Google account, for free, and checks Gmail every five
minutes. The tablet half (the Inbox tray) is a separate mod.

```
you ──mail──▶ you+paper@gmail.com ──▶ Gmail
                                        │  every 5 min, Apps Script (your account):
                                        │  checks sender, keeps real PDFs/EPUBs
                                        ▼
            tablet syncs ◀── reMarkable cloud: /Inbox  (or "Folder: title")
```

## What it does

- Reads only mail sent **to your +paper address**. Gmail delivers
  `you+anything@gmail.com` to you, so no filter or new account is needed.
- **Who may send:** you, plus any addresses in `ALLOWED_SENDERS`. Your own
  mail is trusted because Gmail marks it as sent by you. Anyone else's must
  carry Google's own DMARC, DKIM or SPF pass for their From domain, so a
  forged From line is refused.
- Keeps attachments that really are PDFs or EPUBs (checked by their bytes, not
  their names), up to 25 MB each and 10 per email.
- One attachment is named after the subject; several keep their file names.
- A subject like `Recipes: Grandma's tamales` files straight into your
  **Recipes** folder when one exists. Otherwise everything goes to **Inbox**
  at the top of My files, which is made if it's missing.
- Filed mail gets the Gmail label **Paper/Filed** and is archived. Refused mail
  gets **Paper/Refused** and stays in your inbox.
- If reMarkable's cloud is down, the mail is retried on each run for up to 3
  days. Files that already went through aren't sent twice.
- A web app URL serves the tablet a short list of what arrived, who sent it
  and when (with a read key), so the tray can show it.

Cost: **$0**. It runs on Apps Script's free quota in your Google account.

## Setup (once, about 15 minutes)

**1. Allow uploads from your Mac.** Open
<https://script.google.com/home/usersettings> and turn **Google Apps Script
API** on.

**2. Push the project** from your Mac (needs Node 22 or newer, `node -v`):

```sh
git clone https://github.com/dakota86005/remarkable-mods
cd remarkable-mods/relay/inbox
npm install
npm run deploy
```

A browser window asks you to sign in to Google for `clasp`, Google's own
upload tool. The script then creates a project called **Paper Inbox** in your
account and prints its link.

**3. First run, in the Apps Script editor** (the link from step 2):

1. Choose **setup** in the function menu at the top and press **Run**.
   Google will warn that it "hasn't verified this app". That's because it's
   your own script, not a published one. Choose *Advanced* → *Go to Paper
   Inbox*, then *Allow*. It asks for Gmail (to read and label that mail),
   external requests (to reach reMarkable's cloud) and triggers (to run every
   5 minutes). The log shows your address, for example `you+paper@gmail.com`.
2. Open <https://my.remarkable.com/device/browser/connect> and copy the
   8-letter code.
3. In the editor go to **Project Settings** (gear) → **Script properties** →
   **Add script property**: name `RM_CODE`, value the code. Save.
4. Back in the editor, run **connectRemarkable**. The log should say
   *Connected to reMarkable*. The code is deleted once it's used.
5. Optional: add a script property `ALLOWED_SENDERS` with other addresses
   that may send, separated by commas (for example a work address).

**4. For the tablet's tray (later):** **Deploy** → **New deployment** →
type **Web app**, *Execute as* **Me**, *Who has access* **Anyone** →
**Deploy**. Copy the web app URL. The tray setup will ask for it, along with
the `READ_KEY` script property.

Test it by emailing a PDF to your +paper address. It should be on the tablet
within about five minutes.

## If reMarkable refuses Google's servers

reMarkable's sign-in server answers requests from Google's script servers with
a bare `403 Forbidden`. Two workarounds, both still free:

- **Pair from your Mac.** Run `npm run probe -- <code>` with a fresh code.
  It prints a token. Add it as the script property `RM_DEVICE_TOKEN`, then
  run **checkConnection** in the editor.
- **If checkConnection is refused too**, send reMarkable's calls through a tiny
  pass-through proxy on Cloudflare's free plan (no domain, nothing stored):
  `npm run proxy` signs you in to Cloudflare, deploys `proxy/worker.js`, and
  prints `RM_PROXY_URL` and `RM_PROXY_KEY` to add as script properties. The
  proxy only forwards to reMarkable's three hosts and only with the key.

## Settings (script properties)

| Property | Meaning |
|---|---|
| `ALLOWED_SENDERS` | Extra addresses allowed to send. Your own is always allowed. |
| `ALIAS` | The part after `+` (default `paper`). |
| `INBOX_FOLDER` | Folder name for new arrivals (default `Inbox`). |
| `ARCHIVE` | `no` keeps filed mail in your Gmail inbox. |
| `RM_PROXY_URL`, `RM_PROXY_KEY` | Send reMarkable's calls through the proxy (see above). |

The script keeps `RM_DEVICE_TOKEN`, `READ_KEY`, `arrivals`, `refused`,
`progress` and `seen` there too.

## Security notes

- Everything runs inside your Google account. The reMarkable token lives only
  in this project's script properties. To cut it off, remove the *browser*
  device from your reMarkable account, or delete `RM_DEVICE_TOKEN`.
- Authentication results are only trusted when stamped by `mx.google.com`,
  because a sender can write any header they like.
- The script can read your Gmail (Apps Script's Gmail access isn't narrower
  than that), but it only searches for mail to the +paper address.
- The web app's read key only reads the arrivals list. It can't touch mail or
  documents.

## Development

```sh
npm test        # builds dist/Code.js, then runs it in an Apps Script emulator
                # (bare V8, fake Gmail) against rmapi-js's in-memory cloud
npm run build   # just the bundle
```

`src/app.js` is the Apps Script side, `src/core.js` the rules,
`src/cloud.js` the only file that talks to reMarkable's (unofficial) cloud API
through rmapi-js 14, and `src/shims.js` gives rmapi-js the `fetch`,
`TextEncoder`, `crypto` and timers Apps Script lacks.
