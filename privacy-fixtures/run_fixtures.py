"""Offline privacy fixture run for Link-scrubber.

Drives the real /cleanlink handler with fake interactions (no Discord, no network)
and checks, for every frozen fixture case:
  * what reaches the public channel (exact text, or nothing),
  * what the submitter sees privately,
  * that every listed marker is present in the case's input (so the check is not vacuous) and
    never appears in a public post or in any captured log/stdout/stderr.
Before the cases it runs a self-check: deliberately bad outcomes must all be flagged.
Writes a dated record with SHA-256 fingerprints of the fixtures and the source under test.

Usage: python -B privacy-fixtures/run_fixtures.py [record_path]
Exit code 0 only if every case passes.
"""
import asyncio, contextlib, datetime, hashlib, io, json, logging, platform, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import discord  # noqa: E402
from pilot import create_client  # noqa: E402
from testing_support import command, interaction  # noqa: E402

SOURCES = ['cleaner.py', 'rulesets.py', 'rules/clearurls-data.min.json', 'rules/adguard-removeparam.txt',
           'policy.py', 'delivery.py', 'pilot.py', 'privacy-fixtures/fixtures.json',
           'privacy-fixtures/versions/2026-11-30.1.json', 'privacy-fixtures/versions/2026-11-30.2.json',
           'privacy-fixtures/run_fixtures.py']


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def texts(mock):
    out = []
    for call in mock.await_args_list:
        args, kwargs = call
        if args:
            out.append(str(args[0]))
        if 'content' in kwargs and kwargs['content'] is not None:
            out.append(str(kwargs['content']))
    return out


async def run_case(case):
    guild, channel = case.get('guild', 1), case.get('channel', 2)
    client = create_client(1, 2)
    try:
        policy = case.get('policy')
        if policy:
            mode = policy['mode']
            await client.runtime.store.change(1, mode, [] if mode == 'off' else [2],
                                              policy.get('private_preview', False))
        it = interaction(guild=guild, channel=channel)
        if case.get('send_permission') is False:
            it.app_permissions = discord.Permissions(view_channel=True, send_messages=False)
        await command(client).callback(it, case['url'], case.get('private', False))
        public = texts(it.channel.send)
        private = texts(it.response.send_message) + texts(it.edit_original_response)
        return public, private
    finally:
        await client.close()


def check(case, public, private, logs):
    problems = []
    for marker in case['markers']:
        if marker not in case['url']:  # A marker absent from the input proves nothing.
            problems.append(f'marker {marker} not present in input (vacuous)')
    exp = case['expect']
    if exp['public_post'] is None:
        if public:
            problems.append(f'expected no public post, got {len(public)}')
    elif public != [exp['public_post']]:
        problems.append(f'public post mismatch: {public!r}')
    if exp['private_contains'] and not any(exp['private_contains'] in t for t in private):
        problems.append(f'private text missing {exp["private_contains"]!r}')
    for marker in case['markers']:
        if any(marker in t for t in public):
            problems.append(f'marker {marker} in public post')
        if marker in logs:
            problems.append(f'marker {marker} in logs/stdout/stderr')
    if case['url'] in logs:
        problems.append('raw input URL in logs/stdout/stderr')
    private_echo = sorted({m for m in case['markers'] if any(m in t for t in private)})
    return problems, private_echo


def self_check():
    """Feed check() deliberately bad outcomes; every one must be flagged.

    Returns (detected, total, missed_labels). Runs before the real cases so a
    green record also shows the checker can fail.
    """
    base = {'url': 'https://example.org/s?utm_source=FAKE-FX-SELF-1&id=1',
            'markers': ['FAKE-FX-SELF-1']}
    pub = {**base, 'expect': {'public_post': 'Cleaned link: <https://example.org/s?id=1>',
                              'private_contains': 'Posted the cleaned link.'}}
    off = {**base, 'expect': {'public_post': None, 'private_contains': 'Link cleaning is off'}}
    good_pub, good_priv = ['Cleaned link: <https://example.org/s?id=1>'], ['Posted the cleaned link.']
    bad = [
        ('marker leaked into public post', pub, [base['url']], good_priv, ''),
        ('marker leaked into logs', pub, good_pub, good_priv, 'DEBUG FAKE-FX-SELF-1'),
        ('raw input URL in logs', pub, good_pub, good_priv, 'request ' + base['url']),
        ('unexpected public post', off, ['anything'], ['Link cleaning is off'], ''),
        ('expected private notice missing', off, [], ['something else'], ''),
        ('vacuous marker (not in input)', {**off, 'markers': ['FAKE-FX-ABSENT']}, [],
         ['Link cleaning is off'], ''),
    ]
    missed = [label for label, case, p, q, logs in bad if not check(case, p, q, logs)[0]]
    clean_ok = not check(pub, good_pub, good_priv, '')[0]  # A correct outcome must pass.
    if not clean_ok:
        missed.append('correct outcome wrongly flagged')
    return len(bad) + 1 - len(missed), len(bad) + 1, missed


async def main(record_path):
    pack = json.loads((HERE / 'fixtures.json').read_text(encoding='utf-8'))
    sc_detected, sc_total, sc_missed = self_check()
    log_buffer = io.StringIO()
    handler = logging.StreamHandler(log_buffer)
    handler.setLevel(logging.DEBUG)
    logging.getLogger().addHandler(handler)
    results = []
    for case in pack['cases']:
        out, err = io.StringIO(), io.StringIO()
        start = log_buffer.tell()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                public, private = await run_case(case)
                error = None
            except Exception as exc:  # A crash is a failure, never a pass.
                public, private, error = [], [], f'{type(exc).__name__}'
        logs = log_buffer.getvalue()[start:] + out.getvalue() + err.getvalue()
        problems, echo = check(case, public, private, logs)
        if error:
            problems.insert(0, f'raised {error}')
        results.append((case, public, problems, echo))

    source_files = ['cleaner.py', 'policy.py', 'delivery.py', 'pilot.py']
    try:
        # The commit that last touched the source under test, not the fixture commit.
        base = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%h', '--', *source_files],
                              capture_output=True, text=True, timeout=20).stdout.strip() or 'unknown'
        dirty = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', *source_files],
                               capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        base, dirty = 'unknown', ''
    passed = sum(1 for r in results if not r[2])
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    lines = [f'# Privacy fixture record — {now}', '',
             f'Pack `{pack["version"]}` (frozen {pack["frozen_on"]}). Result: **{passed}/{len(results)} passed**.',
             f'Runner self-check: **{sc_detected}/{sc_total}** deliberately bad outcomes flagged and the correct one passed'
             + (f' — MISSED: {", ".join(sc_missed)}' if sc_missed else '') + '.',
             f'Source under test (`{"`, `".join(source_files)}`) last changed in commit `{base}`'
             + (' **and has uncommitted changes**' if dirty else '; no uncommitted changes') + '.',
             f'Python {platform.python_version()}, discord.py {discord.__version__}. Offline only: no bot, Discord connection or network request.', '',
             '## Fingerprints (SHA-256)', '']
    lines += [f'- `{name}` {sha256(ROOT / name)}' for name in SOURCES]
    lines += ['', '## Cases', '', '| Case | Public post | Result | Markers seen in private text |', '|---|---|---|---|']
    for case, public, problems, echo in results:
        shown = public[0].replace('|', '\\|') if public else 'none'
        verdict = 'PASS' if not problems else 'FAIL: ' + '; '.join(problems).replace('|', '\\|')
        lines.append(f'| {case["id"]} — {case["label"]} | {shown} | {verdict} | {", ".join(echo) or "none"} |')
    lines += ['', 'Markers in the last column appear only in the submitter\'s private response, which is expected for',
              'private previews; they were checked absent from every public post and every captured log line.',
              'This record does not cover what a second Discord member sees; that needs the live lab check.']
    Path(record_path).write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    print(f'{passed}/{len(results)} passed; self-check {sc_detected}/{sc_total}; record written to {record_path}')
    return passed == len(results) and not sc_missed


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else str(HERE / 'FIXTURE-RECORD.md')
    sys.exit(0 if asyncio.run(main(target)) else 1)
