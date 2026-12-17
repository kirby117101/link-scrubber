"""Refresh the pinned tracking-rule lists in rules/ and rewrite rules/SOURCES.md.

The bot itself never downloads anything: it reads the files in rules/. A maintainer runs this by hand
(for example once a month), reviews the diff, runs the tests and commits the result:

    python -B refresh_rules.py              # download, check, write rules/ and rules/SOURCES.md
    python -B refresh_rules.py --sources    # only rewrite SOURCES.md from the files already in rules/

A download is rejected unless it parses and still loads enough rules to be the list it claims to be.

The ClearURLs file is stored as published. The two AdGuard sections are reduced to the one file
adguard-removeparam.txt holding only the rule forms the bot reads (a plain `$removeparam=name`, or
`||domain^$removeparam=name`, and their `@@` exceptions); comments and every other rule form are dropped.
That file is a modified copy under the GPL-3.0 and says so in its header.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request

RULES = Path(__file__).resolve().parent / 'rules'
RAW = 'https://raw.githubusercontent.com'
ADGUARD_SECTIONS = (
    f'{RAW}/AdguardTeam/AdguardFilters/master/TrackParamFilter/sections/general_url.txt',
    f'{RAW}/AdguardTeam/AdguardFilters/master/TrackParamFilter/sections/specific.txt',
)
ADGUARD_FILE = 'adguard-removeparam.txt'
USABLE = re.compile(r'^(?:@@)?(?:\|\|[a-z0-9.-]{1,253}\^)?\$removeparam=[A-Za-z0-9_.\-\[\]$]{1,80}$')
LISTS = (
    # (file in rules/, download address, project page, licence, what it is)
    ('clearurls-data.min.json', f'{RAW}/ClearURLs/Rules/master/data.min.json',
     'https://github.com/ClearURLs/Rules', 'LGPL-3.0', 'ClearURLs rules: per-site and global tracking fields (as published)'),
    ('LICENSE-ClearURLs-Rules.txt', f'{RAW}/ClearURLs/Rules/master/LICENSE',
     'https://github.com/ClearURLs/Rules', 'LGPL-3.0', 'Licence of the ClearURLs rules'),
    ('LICENSE-AdGuardFilters.txt', f'{RAW}/AdguardTeam/AdguardFilters/master/LICENSE',
     'https://github.com/AdguardTeam/AdguardFilters', 'GPL-3.0', 'Licence of the AdGuard filters'),
)
MAX_BYTES = 2_000_000


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'link-scrubber-rule-refresh'})
    if not url.startswith("https://"):
        raise ValueError(f"{url} is not an https address")
    with urllib.request.urlopen(request, timeout=30) as response:  # nosec B310: https only, checked above
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f'{url} is larger than expected')
    return body


def check(name, body):
    text = body.decode('utf-8')
    if name.endswith('.json'):
        providers = json.loads(text)['providers']
        if 'globalRules' not in providers or len(providers) < 100:
            raise ValueError(f'{name}: not the ClearURLs rules format')
    elif name.startswith('adguard-'):
        if text.count('$removeparam=') < 100:
            raise ValueError(f'{name}: too few $removeparam rules')
    elif 'GNU' not in text:
        raise ValueError(f'{name}: not a GNU licence text')


def reduce_adguard(sections, retrieved):
    """Keep only the AdGuard rules the bot reads; return (file text, kept count, total removeparam rules)."""
    kept, total = [], 0
    for body in sections:
        for line in body.decode('utf-8').splitlines():
            line = line.strip()
            if 'removeparam' in line and not line.startswith('!'):
                total += 1
                if USABLE.match(line) and line not in kept:
                    kept.append(line)
    if len(kept) < 500:
        raise ValueError('AdGuard: too few usable $removeparam rules')
    header = [
        '! Modified copy of the AdGuard URL Tracking filter (TrackParamFilter), GNU GPL v3.0.',
        '! Source: https://github.com/AdguardTeam/AdguardFilters, sections general_url.txt and specific.txt,',
        f'! retrieved {retrieved}. Modified by refresh_rules.py on that date: only the {len(kept)} rules of the',
        f'! forms this bot reads were kept (of {total}); comments and all other rule forms were removed.',
        '! Licence: LICENSE-AdGuardFilters.txt in this folder.',
    ]
    return '\n'.join(header + kept) + '\n', len(kept), total


def write_sources(retrieved):
    lines = [
        '# Tracking-rule sources',
        '',
        'The bot reads these pinned copies at start-up. It never downloads them itself. Refresh them with',
        '`python -B refresh_rules.py`, review the diff, run the tests and commit.',
        '',
        f'Retrieved: {retrieved}',
        '',
        '| File | Source | Licence | What it is | SHA-256 |',
        '|---|---|---|---|---|',
    ]
    for name, url, _project, licence, what in LISTS:
        digest = hashlib.sha256((RULES / name).read_bytes()).hexdigest()
        lines.append(f'| `{name}` | {url} | {licence} | {what} | {digest} |')
    digest = hashlib.sha256((RULES / ADGUARD_FILE).read_bytes()).hexdigest()
    lines.append(f'| `{ADGUARD_FILE}` | {" and ".join(ADGUARD_SECTIONS)} | GPL-3.0 | AdGuard URL Tracking filter: '
                 f'fields removed on every site and on named sites (modified: usable rules only) | {digest} |')
    lines += [
        '',
        '## Credits',
        '',
        '- **ClearURLs rules** by the ClearURLs project and its contributors, https://github.com/ClearURLs/Rules,',
        '  licensed under the GNU Lesser General Public License v3.0 (LICENSE-ClearURLs-Rules.txt).',
        '- **AdGuard URL Tracking filter** by AdGuard and the AdguardFilters contributors,',
        '  https://github.com/AdguardTeam/AdguardFilters, licensed under the GNU General Public License v3.0',
        '  (LICENSE-AdGuardFilters.txt).',
        '',
        'Both licences allow redistribution in this AGPL-3.0 project. The ClearURLs file is an unmodified copy;',
        'the bot uses the patterns that compile in Python and skips the rest. The AdGuard file is a modified copy',
        'holding only the plain field-name rules the bot reads, as its header says.',
        '',
        "Firefox's query-stripping list (Copy Clean Link, MPL-2.0) is not included yet: its published copy",
        'could not be retrieved when these files were pinned.',
        '',
    ]
    (RULES / 'SOURCES.md').write_text('\n'.join(lines), encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--sources', action='store_true', help='only rewrite SOURCES.md from the files in rules/')
    parser.add_argument('--retrieved', help='retrieval time to record with --sources (UTC, ISO 8601)')
    parser.add_argument('--adguard-from', nargs=2, type=Path, metavar=('GENERAL', 'SPECIFIC'),
                        help='with --sources: rebuild the AdGuard file from already downloaded sections')
    args = parser.parse_args(argv)
    if args.sources:
        retrieved = args.retrieved or 'see git history for rules/'
        if args.adguard_from:
            text, _, _ = reduce_adguard([p.read_bytes() for p in args.adguard_from], retrieved)
            (RULES / ADGUARD_FILE).write_text(text, encoding='utf-8')
        write_sources(retrieved)
        return 0
    retrieved = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    downloads = {}
    for name, url, *_ in LISTS:
        body = fetch(url)
        check(name, body)
        downloads[name] = body
    sections = [fetch(url) for url in ADGUARD_SECTIONS]
    for body in sections:
        check('adguard-section', body)
    adguard, _, _ = reduce_adguard(sections, retrieved)
    for name, body in downloads.items():
        (RULES / name).write_bytes(body)
    (RULES / ADGUARD_FILE).write_text(adguard, encoding='utf-8')
    write_sources(retrieved)
    print('Rules refreshed. Review the diff, run the tests, then commit rules/.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
