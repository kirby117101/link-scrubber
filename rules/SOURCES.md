# Tracking-rule sources

The bot reads these pinned copies at start-up. It never downloads them itself. Refresh them with
`python -B refresh_rules.py`, review the diff, run the tests and commit.

Retrieved: 2026-12-02T01:08Z

| File | Source | Licence | What it is | SHA-256 |
|---|---|---|---|---|
| `clearurls-data.min.json` | https://raw.githubusercontent.com/ClearURLs/Rules/master/data.min.json | LGPL-3.0 | ClearURLs rules: per-site and global tracking fields (as published) | 6778b151d3cc9f9e08a05b333f7268df835d0419d40ce7e6c3ad166ac507165d |
| `LICENSE-ClearURLs-Rules.txt` | https://raw.githubusercontent.com/ClearURLs/Rules/master/LICENSE | LGPL-3.0 | Licence of the ClearURLs rules | da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768 |
| `LICENSE-AdGuardFilters.txt` | https://raw.githubusercontent.com/AdguardTeam/AdguardFilters/master/LICENSE | GPL-3.0 | Licence of the AdGuard filters | 3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986 |
| `adguard-removeparam.txt` | https://raw.githubusercontent.com/AdguardTeam/AdguardFilters/master/TrackParamFilter/sections/general_url.txt and https://raw.githubusercontent.com/AdguardTeam/AdguardFilters/master/TrackParamFilter/sections/specific.txt | GPL-3.0 | AdGuard URL Tracking filter: fields removed on every site and on named sites (modified: usable rules only) | 9ba57088bf1e1f4afd56809ab11c001a88080ffbdeeff890e7954c4f9efc86a2 |

## Credits

- **ClearURLs rules** by the ClearURLs project and its contributors, https://github.com/ClearURLs/Rules,
  licensed under the GNU Lesser General Public License v3.0 (LICENSE-ClearURLs-Rules.txt).
- **AdGuard URL Tracking filter** by AdGuard and the AdguardFilters contributors,
  https://github.com/AdguardTeam/AdguardFilters, licensed under the GNU General Public License v3.0
  (LICENSE-AdGuardFilters.txt).

Both licences allow redistribution in this AGPL-3.0 project. The ClearURLs file is an unmodified copy;
the bot uses the patterns that compile in Python and skips the rest. The AdGuard file is a modified copy
holding only the plain field-name rules the bot reads, as its header says.

Firefox's query-stripping list (Copy Clean Link, MPL-2.0) is not included yet: its published copy
could not be retrieved when these files were pinned.
