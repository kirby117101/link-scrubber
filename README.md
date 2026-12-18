# Link-scrubber

A Discord bot that reposts a shared link with its tracking tags removed, credited to the person who
shared it. A member runs `/cleanlink` with a link (and a message, if they like), and the channel gets
one post with their name and the clean link. In Automatic mode the bot does the same by itself: it
replaces a post that holds tracking links with the same text and clean links, and deletes the original.
Either way the sharer can press **Delete** on the bot's post at any time.

```
/cleanlink link:look at this https://example.org/story?utm_source=newsletter&fbclid=abc&id=7
→ Cleaned link from @you: look at this <https://example.org/story?id=7>      [Details] [Delete]
```

**Status: release candidate 0.1.0-rc.15.** Offline tests and the privacy fixture pack pass, and the
maintainer has used both modes live in a test server. See [Release status](#release-status).

## A note from the maintainer

> Hey everyone! I vibe-coded this to try to make sharing links on mobile not miserable. It was originally
> meant for a small group of friends, but I figured I could open it up so privacy-minded people and
> Discord servers could maybe use it too. If there's enough demand (or I get a Ko-fi set up or
> something), maybe I can invest in a real server to keep it running all the time, not just when my PC
> is on.
>
> I'm still very new to Discord and to making bots. That's also why I set this up so you don't have to
> take my word for any of it: you can read every line, and build and host your own copy as you see fit.
> If anyone knows anything about anything, I'd be down to learn and make this one even better!
>
> — kirby117101

## Three ways to use it

1. **Add the hosted bot to your server** (easiest). There is only one bot. The two links below both add
   that same bot; they differ only in which permissions Discord asks you to give it:
   - [**Invite for Manual**](https://discord.com/oauth2/authorize?client_id=1575463706525958154&scope=bot+applications.commands&permissions=3072):
     members clean a link themselves by typing `/cleanlink` and pasting it. Permissions: View Channel, Send Messages.
   - [**Invite for Automatic**](https://discord.com/oauth2/authorize?client_id=1575463706525958154&scope=bot+applications.commands&permissions=93184):
     the bot cleans tracking links by itself as they're posted. Adds Manage Messages (to replace the post),
     Embed Links and Read Message History. Manual works here too.

   The **Add App** button on the bot's Discord profile gives the same permissions as the Automatic link.

   After inviting, a member with Manage Server turns it on for one channel:
   `/linkpolicy mode:Manual channel:#links` (or `mode:Automatic`). Until then the bot does nothing.
   If you leave out `channel`, it uses the channel you type the command in.

   **Permissions, in practice:**
   - The invite gives the bot's own role (named Link-scrubber) those permissions in every channel it can see.
   - **Private channels:** add the bot to the channel (Edit Channel → Permissions → Add members or roles).
     For Automatic, also allow Manage Messages there.
   - **Opening an invite link again resets the bot's role** to that link's permissions. Approving the
     Manual link after the Automatic one quietly removes Manage Messages, and Automatic then replies
     under posts instead of replacing them. To switch from Manual to Automatic, open the Automatic link.
     Allowing Manage Messages on the channel itself (as above) is not affected by a re-invite.
   - After `/linkpolicy mode:Automatic`, the reply says if a permission is missing in that channel.

   **Good to know:** the hosted bot offers Automatic, so Discord sends it new messages from every channel
   it can see in your server, even if you only use Manual. It drops them without looking unless the
   channel is set to Automatic, and it never saves message text. To limit that, let it see only your
   links channel, or run your own Manual-only copy, which Discord sends no messages at all.
   [What the bot sees, and where it goes](WHAT-THE-BOT-SEES.md) explains all of it in plain words.
   The hosted bot runs on the maintainer's own PC, so it is offline when that PC is.
2. **Run your own copy** if you'd rather not trust anyone else's: [SELF-HOST.md](SELF-HOST.md). On Windows
   it is one double-click (`Setup-Link-scrubber.cmd`); every step is also written out by hand.
3. **Help build it:** [CONTRIBUTING.md](CONTRIBUTING.md). One shared project is better than many
   separate copies drifting apart, so fixes and new site rules are very welcome.

### Manual or Automatic?

| | Manual | Automatic |
|---|---|---|
| You do | `/cleanlink link:<your message and link>` | Post a link in the chosen channel |
| The bot looks at | Only the link you hand it | New messages in the Automatic channel |
| Result | Your message and the clean link posted with your name, or shown only to you with `private:true` | Your message reposted with clean links and your name; your post deleted |
| Undo | **Delete** on the bot's post (you, or anyone who can manage messages) | Same |
| Permissions | View Channel, Send Messages | Also Manage Messages, Embed Links, Read Message History |
| Effort | Type a command each time | Nothing: just post |

Which messages Discord *sends* the bot is a separate question from which ones it looks at; see
[WHAT-THE-BOT-SEES.md](WHAT-THE-BOT-SEES.md).

## What it removes and what it leaves alone

The bot does not keep its own tracker list. It reads two maintained public lists, pinned in
[`rules/`](rules/) and refreshed by hand (see [rules/SOURCES.md](rules/SOURCES.md)):

- the **[ClearURLs rules](https://github.com/ClearURLs/Rules)**: tracking fields for about 200 named
  sites, plus fields that are tracking everywhere (`utm_*`, `fbclid`, `gclid`, `mc_eid` and so on);
- the **[AdGuard URL Tracking filter](https://github.com/AdguardTeam/AdguardFilters)**: about 300 fields
  removed on every site and about 700 sites with their own fields.

How a link is cleaned:

- **Every site, by default:** everything after the `?` is removed. The exceptions are the fields a page
  needs to show the same thing: common page fields (`q`, `query`, `search`, `s`, `id`, `p`, `page`, `v`,
  `variant`, `sku`, `item`, `article`, `post`, `lang`, `hl`, `start`, `sort`, `tag`, `category`, `color`,
  `author`, `format`, `type` and a few like them), fields that hold another link, and a researched list
  per site in [`site_rules.py`](site_rules.py) (YouTube `v`, `list`, `t`; Google search `tbm` and the Maps
  URL fields `api`, `query`, `origin`, `destination`...; eBay search `_nkw`, `_sacat`, `LH_BIN`...; Amazon
  search `k`, `rh`, `node`; Wikipedia `oldid`; Reddit `context`; Indeed `jk`; Apple Podcasts `i`).
  Fields the ClearURLs and AdGuard lists name go even when a page field shares the name on that site.
  So `yahoo.com/news/...-124437908.html?guccounter=1&guce_referrer=...` becomes
  `yahoo.com/news/...-124437908.html`, and a blog link like `?tag=python` keeps its tag.
- **Links that must keep working:** sign-in, reset, invitation, payment, checkout, unsubscribe and
  download pages (by path, like `/login`, `/oauth`, `/invite`, `/checkout`, `/download`), payment apps
  (PayPal, Venmo, Cash App, Stripe checkout) and any link with a signature or one-time code keep every
  field no list names. On script pages (`viewtopic.php?t=12`, `.asp`, `.jsp`), where the fields usually
  pick the content, only named tracking fields and forum session IDs (`sid`, `PHPSESSID`) go.
- **Product pages** ([`site_rules.py`](site_rules.py)): on pages whose address alone identifies the item,
  everything after it goes except the few fields that pick a variant or date. An Amazon product link keeps
  its title and `/dp/` code (`.../Some-Game/dp/B0H6K928WL/ref=...?pd_rd_w=...&th=1` becomes
  `.../Some-Game/dp/B0H6K928WL/`); an eBay listing keeps `/itm/` and the item number
  (`ebay.com/itm/187623841750?_skw=...&itmmeta=...&hash=...&itmprp=enc...` becomes
  `ebay.com/itm/187623841750`, keeping `var` when a variation was chosen). The same goes for Walmart,
  Target, Best Buy, Home Depot, Newegg, Etsy, AliExpress, Temu, Shein, TikTok videos, X posts,
  Instagram posts, Pinterest pins, LinkedIn jobs, Airbnb rooms and Booking.com hotels (dates and guests
  kept), Steam, the App Store, Apple Music, Spotify, Zillow and Yelp.
- **Site and mail-tool names the lists miss:** from Brave's query filter list, Firefox's query stripping
  list and Neat URL (Salesforce `sfmc_id`, Klaviyo `_kx`, Braze `_bta_tid`, Omeda `oly_*`, Google
  `srsltid` and `gad_source`, and similar), plus share IDs on their own sites (YouTube `si`, `pp`,
  `feature`; Spotify `si`, `context`; Instagram `igsh`; X `s`, `t`, `ref_src`; TikTok share fields;
  Reddit `share_id`; Facebook `mibextid`; LinkedIn `trk`, `trackingId`; Threads `xmt`; Substack `r`).
- **Mail click-tracking redirects** (Mailchimp, SendGrid, HubSpot, `click.` and `links.` hosts): the
  destination is hidden in an opaque code, so only fields the lists name are removed. **Web apps**
  (Google Docs and Drive, GitHub, Notion, Figma, Dropbox, Zoom and similar) keep fields the lists don't
  name, because they pick a sheet tab, a file or a line.
- **Google AMP:** `google.com/amp/s/...` and `cdn.ampproject.org` links become the publisher's own address.
- **Pasted text:** `/cleanlink` accepts a link inside `<...>`, `||...||`, markdown `[label](link)` or a
  sentence, and drops a final period or bracket that ends the sentence. A short link (`a.co`, `amzn.to`,
  `bit.ly`, `ebay.us`...) is left as it is, with a note: the bot never opens links to see where they go.
  `&amp;` copied from a web page or email counts as `&`. Field names are matched in any case and after
  percent-decoding (`UTM_Source`, `utm%5Fsource`).
- **Affiliate and referral tags:** removed by default, because they tie whoever clicks to whoever shared:
  Amazon's `tag`, `linkCode`, `ascsubtag`, eBay Partner Network fields, network click IDs (`irclickid`,
  `cjevent`, `awc`, `sscid`, `ranMID` and similar) and the ClearURLs referral fields (`ref`, `referrer`).
  Some review and deal sites fund free content this way, so a server manager can keep them with
  `/linkpolicy keep_affiliate:True`.
- **Details** (on a post, for 15 minutes) and **View details** (on a private result) list, privately, every field that was removed (names only, never values), split into
  tracking fields and other fields, and which rules decided.
- **Gift links:** an official HTTPS New York Times gift link keeps its `unlocked_article_code` and can
  be posted publicly. WSJ (`st`), Washington Post (`pwapi_token`) and Atlantic (`gift`) gift links,
  Medium friend links (`sk`), Dropbox (`rlkey`) and Google Drive (`resourcekey`) shared links keep their
  key. Other access-bearing links are kept private.
- **Left untouched:** links that look signed or authenticated (`sig`, `token`, `key`, `expires`, `pwd`,
  `X-Amz-*`, `X-Goog-*`, `oauth_*` and similar) are never rewritten, because removing anything could
  break them. Microsoft Safe Links wrappers are left intact. The `#fragment` is kept, except tracking
  fields written there (`#utm_source=...`); a text highlight (`#:~:text=`) or an app route stays.
- **Never published:** recognised login, reset and session links. The bot tells the member why,
  privately.
- **Post original:** when the member wants the link as it was (nothing to clean, a signed link, a link
  inside a link, or a page that needed a removed field), they get a private **Post original** button and
  can post the link unchanged after one confirmation. Not offered for sign-in links or Microsoft Safe Links.
- **Redirects:** a link that wraps another link (`?url=https://...`) is flagged, never followed. If
  exactly one plain destination is embedded (also Google's `/url?q=` and YouTube's `/redirect?q=`), the member is offered it privately and must confirm
  before anything is posted. A link with more fields than the bot will inspect (96) is treated as
  unchecked, never as clean.

The bot never opens or fetches a link, so it cannot check that a cleaned link still loads the same page;
that is what **Post original** is for. Every rule above has its own tests in
[`test_cleaner_rules.py`](test_cleaner_rules.py), [`test_rulesets.py`](test_rulesets.py) (including about
35 real-world links from news, shopping, social, search and newsletter sites),
[`test_cleaner_nested_rules.py`](test_cleaner_nested_rules.py),
[`test_site_rules.py`](test_site_rules.py) (Amazon, eBay and share links),
[`test_link_corpus.py`](test_link_corpus.py) with [`LINK-CORPUS.tsv`](LINK-CORPUS.tsv) (240 real-world
share, marketing, search and must-not-change links, with a check that no long tracking code survives), [`test_affiliate.py`](test_affiliate.py), [`test_service_log.py`](test_service_log.py) (the hosted log hides links and message text)
(affiliate and referral fields) and [`TRACKING-TEST-CASES.tsv`](TRACKING-TEST-CASES.tsv), including every blocked credential name, credential
fields after `#`, the one-destination suggestion and the inspection limit.

## Commands

| Command | Who | What it does |
|---|---|---|
| `/cleanlink link:<link> [private:true]` | members | Cleans the link and posts it with your name and any message you wrote around it, or shows it only to you with `private:true` |
| `/linkinfo` | members | Explains what the bot sees and keeps |
| `/linksource` | members | Links this instance's source code and privacy notice (hosted instances) |
| `/linkstatus` | members | Shows the server's current mode and channel |
| `/linkpolicy` | Manage Server | Sets Off, Manual (members use `/cleanlink`) or Automatic (the bot replaces posts that hold tracking links with a clean copy) for one channel, server-wide private results, and whether affiliate tags are kept (`keep_affiliate`, off by default). Automatic works only if the operator started the bot with always-on allowed |

## Privacy in one paragraph

In Manual mode, the default, the bot reads no chat messages: it sees
only what a member submits with `/cleanlink`. The original link is a command option, so Discord
doesn't preview it, and the bot's own post has previews and mentions switched off. Server settings
are the only thing written to disk; submitted links live in memory for at most 15 minutes and are
never logged. Automatic mode is off unless the operator allows it (`--allow-automatic`, or
`-AllowAutomatic` on Windows) and a server manager picks it for a channel. It needs Discord's Message
Content intent, makes the bot receive every message in channels it can see, and can't stop Discord
from previewing a link a member pastes. With Manage Messages in that channel, Automatic replaces a post
that holds tracking links with the same text and clean links, credited to the poster (no ping), and
deletes the original, so only the clean link stays; a small Details button shows the poster their
original privately. Without that permission, for posts with files, or when any link in the post grants access (a sign-in, signed or shared-file link), it replies instead, so the original stays under the poster's control. Details: [PRIVACY.md](PRIVACY.md).

## Run it

- **Easiest, on Windows:** double-click `Setup-Link-scrubber.cmd` and answer the questions. The full
  guide, in plain words, is [SELF-HOST.md](SELF-HOST.md).
- **Kept running on your Windows PC, by hand:** [deploy/windows](deploy/windows/README.md). Installs, stores the
  token at a hidden prompt, restarts the bot if it stops and starts it when you sign in.
- **Quick try in one test channel:** [START-HERE.md](START-HERE.md), Windows or macOS/Linux.
- **On a server, later:** [deploy/DIGITALOCEAN.md](deploy/DIGITALOCEAN.md) or [deploy/README.md](deploy/README.md)
  for any systemd host.

Requires Python 3.14 and the packages in `requirements.txt`, which are pinned and hash-locked (pip refuses
any download whose SHA-256 doesn't match; `requirements.in` lists the direct pins it is built from). The token is entered at a hidden
prompt and kept in a file only the bot's account can read; it is never a command argument or committed.

**Discord access it needs:** the `bot` and `applications.commands` scopes with permissions `3072`
(View Channel, Send Messages) in one channel. No privileged intents, no Administrator, no Manage
Messages. Invite link: `https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot+applications.commands&permissions=3072`.
For Automatic, invite with permissions `93184` instead (View Channel, Send Messages, Manage Messages, Embed
Links, Read Message History): Manage Messages lets it delete the original post it replaced, Embed Links
lets the clean link show its preview like the original did, and Read Message History lets a fallback
reply be a reply. Opening the link again for a bot already in the server just adds the missing
permissions to its role.

## Check it yourself

```sh
python -B collect_evidence.py
```

One command runs the environment and dependency checks, the full offline test suite, the frozen
privacy fixture pack, launcher smoke tests, a check that no other copy of the bot is running, and
SHA-256 fingerprints of the bot's files. It writes `evidence/EVIDENCE-<time>.md` (and `.json`) and
exits non-zero if anything fails. It never contacts Discord or reads a token.

`python -B check_secrets.py` fails if any tracked file looks like it holds a token, key or personal
email address. CI runs it on every push.

## Release status

| Gate | State |
|---|---|
| Offline test suite and 20-case tracker table | Passing |
| Privacy fixture pack v2026-12-18.1 (12 cases, runner self-check 7/7) | Passing; v2026-11-30.2 and v2026-12-02.1 independently reviewed; v2026-12-18.1 (credited Manual posts, no receipt) reviewed with this change |
| Live use in the maintainer's test server | Automatic reposting checked on rc.12 (2026-12-17); credited `/cleanlink` posts with Delete checked on rc.15 (2026-12-18); the full two-account checklist in [ACCEPTANCE.md](ACCEPTANCE.md) is still open |
| Always-on local host (Windows PC) | Running the hosted bot with automatic approved updates since rc.11 |
| Cloud hosting | Optional, later; scripts in [deploy/](deploy/) |

## How this was built (AI-assisted, in the open)

This project is "vibe-coded": its maintainer directed AI tools rather than writing most
of the code by hand. We say so up front so you can weigh it, and because the safeguards are what make
it trustworthy, not who typed it:

- **[Claude](https://claude.ai)** via **[Claude Code](https://claude.com/claude-code)** (Anthropic) wrote
  most of the code, tests, scripts and documentation, and investigated bugs found in live testing.
- **[Muse](https://muse.ai)** (Meta), as the reviewer "Nico", reviewed every release candidate before
  it could reach `stable`. Many of its findings became fixes and tests; some reviews are kept in
  [`evidence/`](evidence/).
- **[ChatGPT](https://chatgpt.com)** (OpenAI) was also used and consulted along the way.
- The maintainer tested each release in a real Discord server and decided what shipped.

What keeps it honest: hundreds of offline tests on Linux and Windows for every change; a 240-link corpus of
real-world links; a frozen privacy fixture pack; a secret scanner; hash-locked dependencies; and the
rule that nothing reaches `stable` (the branch installs update from) without review. AI tools make
mistakes. The live-test bugs fixed in the [changelog](CHANGELOG.md) are proof of that. Please read the
code, run `collect_evidence.py`, and [report](SECURITY.md) anything that looks wrong.

## Credit and licence

Started from **[StroepWafel / Discord-Link-Cleaner](https://github.com/StroepWafel/Discord-Link-Cleaner)**
(snapshot [9ed8b89](https://github.com/StroepWafel/Discord-Link-Cleaner/tree/9ed8b89acadc25853aeda23e2b28cc8c07785291)),
with thanks. The code has since been rewritten (see [NOTICE](NOTICE.md) for the comparison), and this is
not an official upstream release. GNU AGPL v3, the same licence as upstream; see [LICENSE](LICENSE).

Tracking rules: the **[ClearURLs rules](https://github.com/ClearURLs/Rules)** (LGPL-3.0) and the
**[AdGuard URL Tracking filter](https://github.com/AdguardTeam/AdguardFilters)** (GPL-3.0), with thanks to
both projects and their contributors. The ClearURLs file is an unmodified copy; the AdGuard file keeps only
the plain field-name rules the bot reads. Both, with their licences, are in [`rules/`](rules/);
[rules/SOURCES.md](rules/SOURCES.md) records where and when they were retrieved. Contributions: [CONTRIBUTING](CONTRIBUTING.md).
Security and privacy reports: [SECURITY](SECURITY.md).
