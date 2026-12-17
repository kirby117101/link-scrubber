# Attribution and release notice

Original Discord Link Cleaner Bot: StroepWafel, [upstream repository](https://github.com/StroepWafel/Discord-Link-Cleaner), reference commit [9ed8b89acadc25853aeda23e2b28cc8c07785291](https://github.com/StroepWafel/Discord-Link-Cleaner/tree/9ed8b89acadc25853aeda23e2b28cc8c07785291). The upstream repository's AGPL v3 license text is reproduced unmodified in [LICENSE](LICENSE). This source distribution does not include the upstream clone, its executable, or its bot identity. This downstream implementation adds command-only defaults, staged publishing, conservative URL handling, per-server policies, scoped storage, a local launcher, a service launcher, and offline tests. Changes prepared November 26, 2026.

**How much upstream code remains (checked December 1, 2026).** Upstream at the reference commit is one file, `main.py` (305 distinct non-comment lines). Comparing it line by line, after normalising whitespace, with every Python file here finds 6 lines in common, all generic: `import discord`, `from discord import app_commands`, `async def on_ready():`, `async def on_message(message):`, `def clean_url(url):` and `found = False`. Upstream's config files, JSON tracker store, admin commands and message-listening default are not used. The 16 tracking parameter names removed here (`utm_*`, `gclid`, `fbclid` and so on) also appear in upstream's list of 104; they are public, widely documented names. In practice this is a rewrite. Upstream is credited because the project started from it, and the AGPL v3 is kept for this distribution.

**Third-party tracking rules (added December 2, 2026).** The `rules/` folder holds an unmodified copy of
the [ClearURLs rules](https://github.com/ClearURLs/Rules) (`clearurls-data.min.json`, GNU LGPL v3.0, licence in
`rules/LICENSE-ClearURLs-Rules.txt`) and a modified copy of two sections of the
[AdGuard URL Tracking filter](https://github.com/AdguardTeam/AdguardFilters) (`adguard-removeparam.txt`, from
`general_url.txt` and `specific.txt`, GNU GPL v3.0, licence in `rules/LICENSE-AdGuardFilters.txt`; only the
plain field-name rules the bot reads are kept, as the file's header states). They are data the bot
reads at start-up; `rules/SOURCES.md` records their source addresses, retrieval date and SHA-256 checksums.
Both licences are compatible with distributing them alongside this AGPL v3 project. Neither project endorses
this one.

The proposed public release retains GNU AGPL v3 for this distribution. Publish only after the owner confirms authority to release the complete downstream source under that license. Separate dependencies have their own terms and are installed, not redistributed, by this bundle. Preserve upstream notices, license text and modification notices. This notice does not claim that every file has independently established authorship or that upstream endorses this project.

For a covered modified version used over a network, [AGPL v3 §13](https://www.gnu.org/licenses/agpl-3.0.en.html#section13) calls for a prominent no-charge opportunity for remote users to get the Corresponding Source of the deployed version. Link-scrubber's hosted launcher requires a source URL and surfaces it via `/linksource`; the operator must keep the exact deployable revision and build/install files available and reachable, and advertise the command on the operator's setup page. Do not label a hosted instance compliant merely because it prints a link.
