# Changelog

Dates are in US Central time (America/Chicago).

## 0.1.0-rc.15 (2026-12-18)

Less clutter in Manual, and every post is credited.

- `/cleanlink` posts one message, "Cleaned link from @name: ...", with any words the sharer wrote
  around the link. The private "Posted the cleaned link" note is gone.
- Every post the bot makes for someone has a **Delete** button. The sharer, or anyone who can manage
  messages there, can remove it at any time, even after a restart. Automatic posts and replies too.
- The Manual mode is called Manual (it was Slash) everywhere people read it.
- `/linkpolicy` works again after Off without naming a channel: it uses the channel you type it in.
  `/linkpolicy` and `/linkstatus` replies are plainer.
- Privacy fixture pack v2026-12-18.1 (credited post, no receipt).
- Docs: what the invite permissions do in practice, including that opening an invite again resets the
  bot's role (the Manual link removes Manage Messages). The hosted app is add-to-server only.

## 0.1.0-rc.14 (2026-12-17)

One hosted bot for both modes, explained honestly.

- The hosted bot is one Discord application with two invites (Slash, or Automatic with the extra
  permissions). It runs open to any server, with Automatic allowed; every new server starts Off.
- New plain-words handout, [WHAT-THE-BOT-SEES.md](WHAT-THE-BOT-SEES.md): why Discord's message access
  is per bot rather than per server, where a message goes, who could see it, and how a server limits
  the bot to one channel. README, PRIVACY and SELF-HOST say the same.
- `/linkinfo` and **More information** now say which kind of copy a server uses: one that offers Slash
  only (Discord sends it no messages) or one that offers Automatic (Discord sends it new messages from
  every channel it can see, and it drops those outside Automatic channels).
- A note from the maintainer at the top of the README.
- No personal email address in the project: a test fails if one appears in a tracked file, and
  CONTRIBUTING asks contributors to commit with their GitHub noreply address.

## 0.1.0-rc.13 (2026-12-17)

Getting ready to be an open, shared project.

- Run your own copy: [SELF-HOST.md](SELF-HOST.md) explains it in plain words, with a full by-hand guide
  for Windows, Linux and macOS. On Windows, double-click `Setup-Link-scrubber.cmd`: a readable wizard
  (`deploy/windows/setup-wizard.ps1`) installs Python and Git if needed (asking first), walks through
  making the Discord bot and inviting it, installs, stores the token at a hidden prompt and starts it.
  Automatic updates are off unless the person says yes.
- Open servers: `--open-servers` (`-OpenServers` on Windows, `open_servers` in config.json) lets any
  server that invites the bot use it. Each new server starts Off until one of its managers runs
  `/linkpolicy`. Commands are registered globally. With `--allow-automatic` too, any server can opt a
  channel into Automatic, and the bot then receives messages from every server it's in, which the
  README and SELF-HOST.md say plainly. `-EnableGuild` / `enable_guilds` add approved servers on Windows
  (Linux already had `--enable-guild`; `install.sh` gains `--open-servers` and `--allow-automatic`).
- Security audit before publishing (summary in [SECURITY.md](SECURITY.md)): no secrets in any commit,
  no known-vulnerable dependencies. Hardening: requirements are hash-locked (`requirements.in` holds the
  direct pins), CI actions are pinned to commit IDs, Dependabot watches packages and actions, the rule
  download refuses non-https addresses, and git's SHA-1 blob id is marked as not for security.
- Open-source docs: the README offers three ways in (hosted bot, run your own, contribute) and explains
  Slash against Automatic; a new "How this was built" section says plainly that the project is
  AI-assisted (Claude / Claude Code, Muse, ChatGPT). CONTRIBUTING and SECURITY are rewritten for a
  public repository, and PRIVACY names the hosted bots' operator.
- Tests for open servers (any server may use Slash; unconfigured servers stay Off; Automatic only when
  allowed; never in direct messages; message intents only when Automatic is allowed; global command
  registration) and for the installer and wizard wiring.

## 0.1.0-rc.12 (2026-12-17)

From the Dec 17 live check of rc.11: `/cleanlink` worked, but an Automatic channel replied under an eBay listing post instead of replacing it, and the help text read like a spec.

- Automatic replaces eBay listing posts. The repost check treated eBay's `hash` field as a signature (it is on the generic list of signature-like names), so every eBay listing post counted as one holding an access link and got a reply instead. `has_access_fields` now makes the same exception `clean_url` already made: a query field that the site's own ClearURLs rules call tracking is not a signature on that site. Fragment fields, recognised credentials and fields no site rule names are unchanged.
- The log names the real reason for each reply fallback (an access link, a post too long to repost, missing Manage Messages, or permissions Discord didn't report). Before, an access-link fallback was logged as "lacks Manage Messages" even when the bot had it, which hid this bug.
- The repost reads `Cleaned link from @name: <link>` (`Cleaned links from` for several). Each cleaned link sits in `<...>`, so Discord shows no preview card under it; links the bot didn't change are left exactly as posted.
- Plain-English help: "More information" and `/linkinfo` now say in short sentences what the bot does, who sees the result, what it keeps and for how long, and point to `/linksource`. The `/cleanlink` and `/linkinfo` descriptions are plain too. The technical detail moved to [PRIVACY.md](PRIVACY.md#technical-detail).
- Tests: the live eBay post is replaced in full, with the exact repost text; a generic `hash` and an eBay `token` still count as access fields; each fallback logs its own reason; the help text uses none of the old jargon, keeps its required topics and fits one Discord message.

## 0.1.0-rc.11 (2026-12-08)

From the Dec 8 live check of rc.10: an eBay listing link full of tracking (`_skw`, `itmmeta`, `hash` and a long `itmprp=enc...` code) came back with only `hash` removed, and an Automatic reply added clutter under the original post. The fix is broader than eBay: a corpus of 240 real-world links now runs in CI, built from the sites people paste and from the edge cases in Brave's query filter list, Firefox's query stripping list, Neat URL and the ClearURLs issue tracker.

- Strip by default: every field after the `?` now goes on every site, including the ~200 sites the ClearURLs rules cover (which used to keep any field the lists didn't name). The exceptions are common page fields (`q`, `id`, `page`, `v`...), fields holding another link, and a researched per-site list in `site_rules.py` (YouTube `v`/`list`/`t`, Google search and the documented Google Maps URL fields, eBay and Amazon search fields, Wikipedia `oldid`, Reddit `context`, Indeed `jk`, Apple Podcasts `i`, Vimeo `h`...). Sign-in, reset, invitation, checkout, payment, unsubscribe and download pages (by path), payment apps, web apps, script pages and signed links keep fields no list names. Forum session IDs (`sid` as 32 hex characters, `PHPSESSID`, `jsessionid`) go. `oobCode`, `otp`, `nonce`, `client_id`, `redirect_uri` and SAML fields now count as signed, so those links stay whole.
- Automatic replaces the post: with Manage Messages in the channel, the bot posts the same text with every cleanable link cleaned, credited to the poster (`@name shared: ...`, a mention that pings no one), then deletes the original, so only the clean link stays. A reply stays a reply to the same message; a thread follows its parent channel's setting; text around the links is kept. One small **Details** button gives a private note to anyone and the original link to the poster only, for 15 minutes, then the button is removed. Without Manage Messages, or for posts with files, stickers or polls, or text too long to repost, it replies with the cleaned links as before and deletes nothing. If its own post fails, the original stays. A post where any link (not only the first five) holds a sign-in credential, a signed or access field, a shared-file key or a gift code is never reposted: the bot replies instead, so that link stays under the poster's control (from Muse's rc.11 review). A link pasted more than once is cleaned everywhere it appears (from the same review). `/linkpolicy` and the log say when Manage Messages is missing.

- Product pages: on pages whose address alone identifies the item, everything after it goes except fields that pick a variant or date. eBay listings now clean to `/itm/` and the item number (the reported link becomes `https://www.ebay.com/itm/187623841750`; a chosen `var` stays). Same for Walmart, Target, Best Buy, Home Depot, Newegg, Etsy, AliExpress, Temu, Shein, TikTok videos, X posts, Instagram posts, Pinterest pins, LinkedIn jobs, Airbnb, Booking.com, Steam, the App Store, Apple Music, Spotify, Zillow and Yelp. Amazon product links with a language path (`/-/en/dp/...`) now count as product pages. The rules live in the new `site_rules.py`.
- About 60 more tracking names: mail tools and ad networks from Brave's and Firefox's lists (Salesforce, Klaviyo, Braze, Omeda, Sailthru, Matomo, Adobe, Google `srsltid` and `gad_source`), and share fields on their own sites (YouTube `pp` and `feature`, Spotify `context`, TikTok share fields, Facebook `mibextid`, LinkedIn `trk` and `trackingId`, Threads `xmt`, Substack `r`, Netflix `trkid`, Google `client`, Docs and Drive `usp`).
- Links that broke before and no longer do: a Dropbox shared link lost its `rlkey`, a Google Sheets link lost its tab (`gid`), and mail click-tracking links (Mailchimp, SendGrid, HubSpot) lost the code that holds their destination. Web apps (Google Docs and Drive, GitHub, Notion, Figma, Dropbox, Zoom...) and mail click trackers now keep fields the lists don't name. WSJ, Washington Post and Atlantic gift links, Medium friend links and Google Drive `resourcekey` keep their key.
- Redirects: Google's `/url?q=` and YouTube's `/redirect?q=` now offer the clean destination, like `?url=` links. Google AMP links (`google.com/amp/s/...`, `cdn.ampproject.org`) become the publisher's own address.
- Pasted text: `/cleanlink` accepts a link inside `<...>`, `||...||`, markdown or a sentence and drops a final period or bracket; more than one link gets "Paste one link at a time". A short link (`a.co`, `amzn.to`, `bit.ly`, `ebay.us`...) gets a note that the bot never opens links to see where they go.
- `&amp;` copied from a web page or email counts as `&`; field names written `utm%255Fsource` (encoded twice) are recognised; tracking fields written in the `#fragment` are removed, while a text highlight (`#:~:text=`) or an app route stays.
- Tests: `test_link_corpus.py` runs every row of `LINK-CORPUS.tsv` and fails if any cleaned link keeps a known tracking field or a long opaque code (24+ letters and digits) other than a gift or shared-file key; it also checks every name on Brave's and Firefox's lists. New tests in `test_site_rules.py` and `test_pilot.py` cover the eBay rule, View details, pasted text, several links and short links.

## 0.1.0-rc.10 (2026-12-08)

From the Dec 8 live test, after rc.9: why the approved rc.8 was on disk without a restart, and why start-up took about 4.5 minutes with nothing in the log:

- Auto-update now restarts a bot that is behind. The runner now passes the commit the service started on (the one it writes to `running-version`) to `update.ps1`. Before, the update decided "up to date" from the files on disk alone, so once the approved version was on disk without a restart (for example after a move back that git could not finish), no later check restarted the service. Now, when the disk holds the approved version but the service runs something else, the offline tests run and the service restarts on it.
- A failed move back is no longer silent: if a version fails its tests and git cannot return to the previous one, the update pauses with a log line saying so, and later checks stay paused instead of calling that version current. The rollback line now names up to three failing tests.
- The service no longer throws away what the Discord library logs. It writes coarse lines to `runner.log` (for example `log +12s INFO discord.client: logging in using static token`, or a rate-limit wait with its seconds) with every text value and every ID replaced by `...`, so no link, message, ID or token can appear. Anything else printed to the error stream is counted, not shown. Start-up also logs when it has signed in, when slash commands are registered and when it connects, so a slow start shows which step took the time.
- Slow start, for the record: with `-AllowAutomatic` and the Message Content intent off, each start signs in and registers commands, is refused at the gateway, then signs in and registers again in `/cleanlink`-only mode. That doubles the start-up work and can meet Discord's rate limits on command registration; the new log lines will show the waits. Turning the intent on, or reinstalling without `-AllowAutomatic`, avoids the second round.
- PRIVACY.md's Logs bullet describes the coarse library logging (from Muse's rc.10 review). Numbers of 10^9 or more are replaced like text, so a server, channel, member or message ID in a library message never reaches the log.
- `manage.ps1 status`, for a service started by a runner that kept no record, now also warns when the service started before the checkout arrived on disk (its reflog time), not only before the commit was made, so an older commit fast-forwarded later is caught. `test-status.ps1` has that eighth case.
- CI covers a behind-version restart, a checkout stuck on a rejected version and a move back that git cannot finish. `test_service_log.py` checks that the log keeps phases and rate-limit seconds and drops links, message text and tokens.

## 0.1.0-rc.9 (2026-12-08)

From the Windows PC host on 2026-12-08: the checkout was at rc.8 (`84e3d9f`) and `manage.ps1 status` said so, but the service had been running since before rc.8 was committed, so it still cleaned with the old code (a Yahoo link came back "No tracking parameters recognized"). Python loads the code once at start; a hand pull or checkout doesn't change what runs until a restart.

- `run-bot.ps1` writes the commit it starts the service on to `running-version` in the data folder, and the log's "Starting service." line names it.
- `manage.ps1 status` gains a `Running:` line. It names the running commit and, when that differs from the checkout, says so in yellow with the restart command. For a service started by an older runner (no record), it still warns when the service started before the checkout's commit was made. `Version:` is now labelled as the checkout. Writing the record is best effort: a locked or unwritable file never keeps the service from starting (from Nico's review).
- Tests: `deploy/windows/test-status.ps1` (7 cases: nothing running, matching, different, unknown, a stale record ignored, and both no-record cases). The Windows CI step runs it and checks the runner's record matches HEAD.

Automatic, from the live trial on 2026-12-08: with the Message Content intent on and `/linkpolicy mode:automatic`, a bare link got no answer. The bot had View Channel and Send Messages in the private channel but Read Message History was denied, which Discord requires for replies; the refusal was swallowed, so nothing showed anywhere.

- When Discord refuses the reply (403), Automatic posts the same `Cleaned link:` text as a plain message, which needs only Send Messages. Same nonce, no pings, no embeds, no history read. A timeout or server error is still never retried.
- Each kind of failure is logged once per channel as one plain line (`Automatic: ...`, copied into `runner.log` on Windows): replies refused so plain messages are used, posting refused (check View Channel and Send Messages), or delivery uncertain (error class only). Never a link, message text or ID.
- `/linkpolicy mode:automatic` now says when the bot lacks View Channel or Send Messages in the chosen channel (Automatic will post nothing) or Read Message History (plain messages instead of replies).
- Docs: START-HERE and the Windows README say Automatic only answers a message that is one bare link, and what each permission does.
- Tests: six in `test_pilot.py` (fallback, refused fallback, uncertain not retried, quiet success, one warning per channel, the `/linkpolicy` note) and a request-level one in `test_component_dispatch.py` (second POST has no reply reference and the same nonce; the same message again sends nothing).

From Muse's review of rc.6 to rc.8 (Dec 2), which approved them with these non-blocking notes.

- On sites the ClearURLs rules don't cover, `tag`, `category`, `cat`, `color`, `author`, `format` and `type` are now kept with the other common page fields, so a blog link like `?tag=python` keeps its tag. Amazon's affiliate `tag` is still removed on Amazon (unless the server keeps affiliate fields).
- View details on an Amazon product link no longer calls every removed field tracking: the search words (`keywords`) and fields no list names are listed as other fields, and "Rules used" names the product rule instead of saying unnamed fields are kept.
- `manage.ps1 update` passes the `update_channel` from `config.json` when the bot isn't running, as the runner already did.
- The fixture runner's self-check uses `id=1`, matching fixture pack v2026-12-02.1.
- README: the test-file list names `test_site_rules.py` and `test_affiliate.py`, and the X rule lists `ref_src` and `ref_url`.
- The public export leaves out the rc.8 review addendum, like the earlier ones.
- The live-check steps in ACCEPTANCE.md, START-HERE.md and the Windows README use `id=1` instead of `keep=1`, which rc.8 removes on example.org.

## 0.1.0-rc.8 (2026-12-01)

- Cleaning now uses two maintained public lists as data instead of a hand-kept tracker list: the ClearURLs rules (LGPL-3.0) and the AdGuard URL Tracking filter (GPL-3.0). The ClearURLs file (unmodified), the AdGuard rules the bot reads (`adguard-removeparam.txt`, a modified copy that keeps only plain field-name rules), their licences and `rules/SOURCES.md` (source addresses, retrieval date, SHA-256) are in `rules/`. They are read from disk at start-up; the bot never downloads them. `refresh_rules.py` refreshes them by hand and rejects a download that is not the expected format.
- Sites the ClearURLs rules don't cover now lose everything after the `?` except common page fields (`q`, `id`, `page`, `v`, `lang` and similar) and fields holding another link. Before, only listed trackers were removed there, so a Yahoo article link kept `guccounter`, `guce_referrer` and `guce_referrer_sig`; it now comes out as the bare article address. Script pages (`.php`, `.asp`, `.jsp` and similar) keep fields the lists don't name, because those fields usually pick the content.
- Own site rules stay small: the Amazon product-page rule, a few share IDs the lists miss (including Google Maps `g_ep` and LinkedIn `rcm`), and AliExpress affiliate fields. ClearURLs' referral fields (`ref`, `referrer`) count as affiliate, so `/linkpolicy keep_affiliate:True` keeps them too.
- `pwd` and `passcode` join the fields that leave a link whole (Zoom meeting links). A field a site's own rules call tracking (eBay's `hash`) no longer stops cleaning on that site.
- View details now lists every removed field by name (tracking fields, then other fields removed because the site isn't covered) and says which rules decided. Post original stays. "Nothing to remove" replies now say whether the link was already clean or kept only fields the page needs. Embedded links are judged after cleaning, so a tracking field that carried a link no longer blocks the result.
- Tests: `test_rulesets.py` (the reported Yahoo link, about 35 real-world links from news, shopping, social, search, maps and newsletter sites, pinned-file checksums and licences, refresh checks). The 20-case table and older tests were updated where the new rule removes fields they expected to keep.
- Privacy fixture pack v2026-12-02.1: the synthetic kept field `keep=N` is now `id=N`, since `keep` would now be removed; nothing else changed. v2026-11-30.2 is kept unchanged under `privacy-fixtures/versions/`.

## 0.1.0-rc.7 (2026-12-01)

- Windows auto-update now uses approved versions only: the runner asks GitHub which commit the `stable` branch points at (one small request) and moves only when that is newer than what the PC runs. New commits on the working branch are never pulled. `stable` is moved by the maintainer only after CI passes and the review approves. It never moves the PC back to an older approved version.
- The check runs every 15 minutes instead of 5 (`update_minutes`); the channel is `update_channel` in `config.json`, default `stable`. The bot still starts at sign-in and stays up.
- `manage.ps1 status` shows which channel it follows. The Windows CI step now checks that unapproved commits are not pulled, approved ones are, failures roll back, and an older approved version doesn't move the PC back.

## 0.1.0-rc.6 (2026-12-01)

From the Windows PC host, where the service restarted every 20 to 95 seconds and `/linkstatus` never answered.

- The service no longer goes down when the Message Content intent is off: with Automatic allowed, Discord refuses the connection, and `run_service.py` now logs one line and reconnects in `/cleanlink`-only mode.
- Clearer stop reasons in the log: a rejected token (exit code 3; the Windows runner stops retrying), refused server access, a refused intent, and otherwise the error's class name. Still never message text, tokens or links.
- Windows auto-update: new `deploy/windows/update.ps1`. The runner checks the tracked GitHub branch every 5 minutes, fast-forwards only when safe (no local edits, no rewritten history), reinstalls packages if `requirements.txt` changed, runs the offline tests, and restarts on the new version; a failing version is rolled back and skipped. It hands over to a new runner when `run-bot.ps1` itself changes. Off with `-NoAutoUpdate` or `"auto_update": false`.
- The runner now logs service lines as they happen (it used to log them only after the service exited) and runs Python unbuffered.
- `manage.ps1` gains `restart` and `update`; `status` shows the running version and whether updates are automatic.
- Tests: four service tests for the stop reasons and the intent fallback; a Windows CI step that exercises `update.ps1` against a scratch repository (current, passing update, failing update rolled back and skipped, local edits, runner change).

## 0.1.0-rc.5 (2026-12-01)

- Affiliate and referral tags are removed by default: Amazon `tag`, `linkCode`, `ascsubtag` and similar; eBay Partner Network fields on eBay; network click IDs (`irclickid`, `irgwc`, `cjevent`, `cjdata`, `awc`, `sscid`, `ranMID`, `ranEAID`, `ranSiteID`) anywhere.
- New server setting `/linkpolicy keep_affiliate:True|False` (off by default; omitting it keeps the current choice). `/linkpolicy` and `/linkstatus` show it. When on, affiliate fields are kept, including on Amazon product pages; ordinary trackers are still removed.
- View details names the affiliate fields removed or kept and explains briefly why someone might keep them.
- The settings database gains a `keep_affiliate` column; databases from rc.4 and earlier are upgraded in place with the setting off.
- Tests: `test_affiliate.py` (11 tests). The frozen fixture pack v2026-11-30.2 still passes unchanged.

## 0.1.0-rc.4 (2026-12-01)

From the first live test in a private server, where an Amazon share link came back "No tracking parameters recognized".

- Cleaning: site rules. Amazon product links keep only the product address (title slug and `/dp/` code), so the reported link now becomes `https://www.amazon.com/Grand-Theft-Auto-VI-PlayStation-Playable/dp/B0H6K928WL/`; other Amazon pages lose the `/ref=` path segment and Amazon tracking fields. Share IDs are removed on YouTube, Spotify, Instagram, X/Twitter, TikTok and Reddit only. Seven more global trackers (`igshid`, `mkt_tok`, `_hsenc`, `_hsmi`, `yclid`, `twclid`, `li_fat_id`). Look-alike hosts and the same names on other sites are untouched.
- Post original: when nothing can be cleaned, the submitter can post the link unchanged after one confirmation (`Link: <...>`; receipt "Posted the link unchanged."). Never for recognised sign-in links or Safe Links.
- Always-on setting: the operator can allow Automatic with `--allow-automatic` (`run_service.py`, `launch_desktop.py`) or `-AllowAutomatic` (Windows installer); server managers then switch a channel between Slash and Automatic with `/linkpolicy`. Off by default, and no message intents are requested unless allowed.
- Wording: "No tracking parameters recognized, so there was nothing to remove." Signed links say why they were left whole. View details shows "Tracking fields found", names any site rule used, and mentions a wrapper only when the link really contains another link.
- Tests: `test_site_rules.py` (18 tests) and a service test for the new flag. The frozen fixture pack v2026-11-30.2 still passes unchanged.

## 0.1.0-rc.3 (2026-11-30)

Changes from the independent review of rc.2. Bot source (`cleaner.py` and the other bot files) and the frozen fixture pack are unchanged.

- `collect_evidence.py` is stricter: the commit check now fails outside a git checkout; the suite must run at least 101 tests, the fixture pack must pass all of at least 12 cases and 7 self-checks, and at least 11 pins must apply. Fingerprints are computed on content with LF line endings and include the git blob id, so a Windows copy with CRLF or mixed line endings matches the repository when the code is the same.
- Adds `test_cleaner_nested_rules.py` (20 tests): the one-destination suggestion and its refusals, layer descriptions that never include values, credential fields after `#`, every blocked credential name, and the 96-field inspection limit. README names each test file instead of claiming more than they cover.
- Windows: the installer refuses a `-DataDir` that would break the scheduled task (quotes, relative paths, `..`, punctuation); the runner checks `config.json` and the token file once before starting and stops with one log line instead of restart-looping; `uninstall -RemoveData` deletes only a folder that holds `config.json`; the guide says the single-copy lock covers one Windows sign-in session.
- `ACCEPTANCE.md` now holds the live check script and the rollback order, says the second tester is the operator's own secondary account, and requires the Windows host to pass its own checks before the live run, with the foreground launcher as the alternative.
- `check_secrets.py` also finds OpenAI, Anthropic, Stripe, Slack and Google API keys, reads UTF-16 files, reports binary files it cannot scan, and checks file names against the denylist. The export tool checks the commit author and message against the denylist before writing and the finished commit after.

## 0.1.0-rc.2 (2026-11-30)

- Adds `deploy/windows`: run the bot on your own Windows PC as the proof-of-concept host. `install.ps1` sets up the virtual environment, refuses to continue if `collect_evidence.py` fails, and registers a sign-in task; `set-token.ps1` stores the token at a hidden prompt in a file only your account can read; `run-bot.ps1` restarts the service with backoff and stays stopped once you stop it; `manage.ps1` starts, stops, reports and uninstalls.
- Adds `check_secrets.py` (and CI step) that fails on token-shaped strings, private keys or personal email addresses in tracked files, with an optional private denylist.
- Documents the exact Discord access needed (scopes `bot` and `applications.commands`, permissions 3072, no privileged intents) with an invite link template.
- Records the comparison with the upstream project in `NOTICE.md`: 6 of 305 lines in common, all generic.
- Cloud hosting (DigitalOcean) is now described as optional and later. Bot source is unchanged.

## 0.1.0-rc.1 (2026-11-30)

- Adds `collect_evidence.py`: one command that records the environment, pinned dependencies, the full offline suite, the privacy fixture pack, launcher smoke checks, any already-running bot process and file fingerprints, and exits non-zero on any failure.
- Adds `test_cleaner_rules.py`, which needs no Discord library: every listed tracker, every protected access field, NYT gift handling, functional parameters, nested redirects and malformed input each have their own assertion, plus the 20-case table.
- Adds `PRIVACY.md`, a privacy notice for hosted instances that also states what the bot cannot prevent, including Discord's own link previews in Automatic mode.
- Adds `deploy/install.sh`, `deploy/set-token.sh` and `deploy/DIGITALOCEAN.md` for an unattended Ubuntu 24.04 host; the token is entered only at a hidden prompt.
- Rewrites the README around what members see, the exact rules and the release gates. Bot source is unchanged.
- Includes the frozen privacy fixture pack v2026-11-30.2 (12 cases), independently reviewed.

## 0.1.0-beta.1 (2026-11-26)

- Packages the one-channel Link-scrubber pilot with local launch instructions and contributor tools.
- Defaults to Slash mode; public outputs are separate bot posts and receipts/details stay private.
- Provides a separate Slash-only unattended entry point, credential-file support, a systemd template, and in-app links for deployed source and privacy notices.
- Sanitizes test fixtures and excludes the private pilot's identity, database, internal review reports and live receipts.
- Initial Windows offline verification: 82 checks; Discord and Linux hosting acceptance remain separate gates.
