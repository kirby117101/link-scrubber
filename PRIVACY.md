# Link-scrubber privacy notice

This notice describes what a Link-scrubber instance run from this repository handles. An operator
who hosts an instance for other servers must fill in the two bracketed lines below, publish this
file at a public HTTPS address, and pass that address to the service as `--privacy-url`. Members can
then find it with `/linksource`.

- **Operator:** kirby117101 on GitHub (for the hosted "Link-scrubber" bot linked from the README)
- **Contact for questions and deletion requests:** an issue on the project's GitHub page, or a private
  report under its Security tab

If you run your own copy, you are its operator: replace those two lines with your own.

The same thing in plain words, with a step-by-step on limiting what the bot can see:
[WHAT-THE-BOT-SEES.md](WHAT-THE-BOT-SEES.md).

## What the bot receives

**Manual mode (the default).** When a member runs
`/cleanlink`, Discord sends the bot the submitted URL and command options, plus the information
Discord attaches to every command: the member's account and server IDs, roles and permissions, the
server and channel, and interaction metadata. A copy of the bot that offers only Manual asks Discord
for no message-reading intents, so it does not receive ordinary chat messages. **The hosted bot also
offers Automatic**, and Discord grants message access per bot, not per server, so in every server it
is in it receives new messages from the channels it can see, and drops those outside an Automatic
channel before reading them. `/linkinfo` tells members which kind of copy their server uses.

**Automatic mode (optional).** Only if the operator starts the bot with always-on allowed
(`--allow-automatic`) and a server manager then switches one channel to Automatic with `/linkpolicy`.
Discord then delivers ordinary messages posted in channels the bot can see, including messages without
links, before the bot filters them. When a message holds links it can clean (up to five), the bot
replaces it: it posts the same text with the links cleaned, headed "Cleaned link from @name:" with a
mention that pings no one and each cleaned link in `<...>` so Discord shows no preview card for it, then deletes the original message. That needs the Manage Messages permission; without it,
or when the message has files, a sticker or a poll, or any link in it holds a sign-in credential, a
signed or access field, a shared-file key or a gift code, the bot replies with the cleaned links instead and
deletes nothing. If its own post fails, the original is left in place. A small **Details** button on the
replacement shows anyone a private note on what the bot did; only the poster also sees their original
link, kept in memory for at most 15 minutes, after which the button is removed. A **Delete** button
stays on every post the bot makes for someone: the person it is credited to (or anyone who can manage
messages there) can remove it at any time. The button only carries that person's Discord ID, which the
post's mention shows anyway; nothing is stored for it. The bot keeps nothing from other messages.

**Post original.** When a link can't be cleaned, the submitter can choose **Post original** and confirm;
the bot then posts the link exactly as submitted. It never does this on its own, and never for
recognised sign-in links or Microsoft Safe Links.

## What the bot keeps

- **Server settings, on disk:** for each enabled server, the mode (Off, Manual or Automatic), up to
  ten approved channel IDs, whether private previews are required, whether affiliate tags are kept,
  and a revision number. Nothing
  about members or links is stored there.
- **Submitted links, in memory only:** to answer a member's "View details" or confirmation button,
  the bot holds the submitted link for up to 15 minutes (details) or 2 minutes (confirmations), for
  at most 128 pending items. These are cleared on expiry, on a settings change and when the bot
  restarts. They are never written to disk.
- **Automatic mode only, in memory:** the server, channel and message IDs of up to 2,048 recent
  replies, so the bot never answers the same message twice, and for each replacement post the original
  link for at most 15 minutes (for the poster's Details button). No other message text is kept.
- **Logs:** the bot does not log submitted links, message content or member IDs. The hosted service
  logs its own fixed status lines and coarse lines from the Discord library: the library's message
  template with every text value replaced by `...` and only small numbers kept (seconds, status codes,
  counts), so server, channel, member and message IDs are replaced too. Other libraries' log records
  show only their name, level and error type, and anything else printed to the error output is
  counted, never shown. The operator's host may keep its own system logs; see the operator's note
  below.

The bot never opens, fetches or "unfurls" a submitted link and never reads channel history. It deletes
a member's message only in Automatic mode, right after posting the cleaned copy of it, and never edits one. Its tracking rules (the ClearURLs and AdGuard lists) are pinned
files read from disk at start-up; cleaning a link sends nothing anywhere, and the bot never downloads
the lists itself. Only a maintainer running `refresh_rules.py` by hand contacts GitHub to update them.

## What appears in public

The bot posts a separate, ordinary channel message containing only the cleaned link. It is sent
with link previews suppressed and with all mentions disabled. The original link, the command and
the bot's explanation stay private to the member who ran the command. A member can choose
`private:true`, and a server manager can require private results for the whole server.

## Link previews and what the bot cannot prevent

- **Manual mode:** the original link travels as a command option, not as a chat message, so Discord
  does not show a preview for it, and the bot's own post has previews switched off. Whether Discord's
  servers ever request a submitted command option in the background is Discord's behaviour, not the
  bot's. `ACCEPTANCE.md` describes an optional canary test that checks it on a link you control.
- **Automatic mode:** the member posts the original link as an ordinary message. Discord can fetch
  that link to build a preview the moment it is posted, before any bot sees the message. Link-scrubber
  cannot stop that fetch, and suppressing the preview afterwards would not undo it. Members who don't
  want the original link requested by Discord should use `/cleanlink` instead.
- **In general:** removing tracking parameters does not stop cookies, account-level tracking,
  fingerprinting, or the destination site logging the visit. The bot does not certify that a link is
  safe, and it recognises only common forms of login, reset and session credentials.

## Technical detail

The in-app help ("More information" and `/linkinfo`) is written in plain words for members. This is
the detail behind it.

- **What Discord sends with a command:** the submitted URL and options, the member's account ID,
  roles and permissions, the server and channel, and interaction metadata. A Manual-only bot requests
  no message intents (`guild_messages`, `message_content`). When the operator allows Automatic, the
  bot holds those intents for every server it may listen in (with open servers, every server it is
  in), and Manual and Off then filter messages after Discord has delivered them. A server can narrow
  delivery by denying the bot View Channel outside its approved channel.
- **Pending items:** at most 128 buttons' worth of links are held at once; when that is full, the
  oldest pending item is dropped early (it reads as expired). Details last at most 15 minutes,
  confirmations at most 2. A restart or a settings change clears them all. Private replies Discord has
  already shown can stay in a member's view after their buttons expire. The library's message cache
  is turned off.
- **Publishing rules:** ordinary cleaned links and recognised official HTTPS NYT gift links are posted
  by default. Recognised login, reset and session credentials are never posted, even with
  confirmation. A link holding other access fields, and any destination extracted from inside another
  link, is shown privately first and needs the member's confirmation.
- **What is removed:** fields the ClearURLs and AdGuard lists name as tracking, plus, on every site,
  every field a page does not need (search terms, video IDs, page numbers and a per-site list are
  kept). Signed and access-bearing links are left whole, except that a field a site's own ClearURLs
  rules call tracking (eBay's `hash`) is not treated as a signature on that site. Nothing is opened.
  Paths, cookies and site logs can still track a visit.

## Discord

Everything members send passes through Discord, which has its own
[privacy policy](https://discord.com/privacy). Removing the bot or turning it Off stops the bot from
acting; it does not change what Discord itself retains.

## Deletion

A server manager can turn the bot Off with `/linkpolicy`, and removing the bot from the server
stops all delivery to it. To have a server's stored settings deleted, use the contact above.

## Operator's note

[Optional: hosting provider and region, how long host system logs and backups are kept, and any
change to the defaults above.]

## Source code

This instance's exact source is linked from `/linksource`, as the GNU AGPL v3 requires for a
modified version offered over a network. See [NOTICE](NOTICE.md).
