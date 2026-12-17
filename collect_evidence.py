"""Gather reproducible, machine-dependent release evidence in one command.

    python -B collect_evidence.py            (Windows: .\\.venv\\Scripts\\python.exe -B collect_evidence.py)

Runs, in this order, and records each result:
  1. environment: OS, Python, git commit, and whether the bot's files match that commit in content
  2. dependencies: every pin in requirements.txt against what is installed, then `pip check`
  3. the full offline test suite (`unittest discover`)
  4. the frozen privacy fixture pack (privacy-fixtures/run_fixtures.py)
  5. command-line smoke checks: both launchers print help; the service refuses to start
     without a credential and with a non-HTTPS source URL
  6. whether a Link-scrubber launcher is already running on this machine (a second copy can
     double-post during a live test)
  7. fingerprints of the files that make up the bot, computed on content with LF line endings
     (so a Windows CRLF copy gives the same value) plus the git blob id git would store

The suite, fixture pack and pin list must also reach minimum sizes, so an emptied or partly
copied checkout cannot pass. Run it from a git checkout of a release: outside one, the
commit-match check fails.

Writes evidence/EVIDENCE-<UTC time>.md and a matching .json, prints a one-line summary and exits
0 only when every check passes. Nothing here contacts Discord, reads a token or credential file,
records environment variables, user names, host names or absolute paths, or changes the bot's
settings database.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
LAUNCHERS = ('pilot.py', 'launch_desktop.py', 'run_service.py')
FINGERPRINTED = ('cleaner.py', 'rulesets.py', 'policy.py', 'delivery.py', 'pilot.py', 'launch_desktop.py',
                 'run_service.py', 'service_log.py', 'site_rules.py', 'requirements.txt', 'TRACKING-TEST-CASES.tsv',
                 'LINK-CORPUS.tsv',
                 'rules/clearurls-data.min.json', 'rules/adguard-removeparam.txt',
                 'privacy-fixtures/fixtures.json', 'privacy-fixtures/run_fixtures.py',
                 'deploy/link-scrubber.service')
TIMEOUT = 600
MIN_TESTS = 101            # tests in 0.1.0-rc.1; the suite only grows
MIN_FIXTURE_CASES = 12     # privacy fixture pack v2026-12-02.1
MIN_SELF_CHECKS = 7
MIN_PINS = 11              # entries in requirements.txt that apply on Python 3.14


def run(args, timeout=TIMEOUT):
    """Run a child process from the repository root with a scrubbed, quiet environment."""
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'PATH', 'SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'TEMP', 'TMP', 'HOME', 'USERPROFILE',
        'LOCALAPPDATA', 'APPDATA', 'LANG', 'LC_ALL', 'VIRTUAL_ENV', 'COMSPEC', 'PATHEXT'}}
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    try:
        done = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
        return done.returncode, done.stdout, done.stderr
    except FileNotFoundError:
        return None, '', 'not found'
    except subprocess.TimeoutExpired:
        return None, '', f'timed out after {timeout} s'


def scrub(text):
    """Keep output shareable: drop absolute paths that may contain a user name."""
    text = text.replace(str(ROOT), '<repo>')
    text = re.sub(r'(?i)\b[A-Z]:\\[^\s"\']+', '<path>', text)
    return re.sub(r'(?<![\w<])/(?:home|Users|root|opt|tmp|var)/[^\s"\']+', '<path>', text)


def check(name, ok, detail):
    return {'check': name, 'pass': bool(ok), 'detail': scrub(str(detail)).strip()}


def environment():
    code, commit, _ = run(['git', 'rev-parse', '--short=12', 'HEAD'], timeout=30)
    _, dirty, _ = run(['git', 'status', '--porcelain', '--untracked-files=no'], timeout=30)
    commit = commit.strip() if code == 0 else 'unknown (not a git checkout)'
    info = {
        'os': f'{platform.system()} {platform.release()} ({platform.machine()})',
        'python': platform.python_version(),
        'implementation': platform.python_implementation(),
        'commit': commit,
        'tracked_files_modified': bool(dirty.strip()),
    }
    ok = sys.version_info[:2] == (3, 14)
    return info, check('Python 3.14 (the tested version)', ok, f'Python {info["python"]}')


def dependencies():
    from importlib import metadata
    results = []
    text = (ROOT / 'requirements.txt').read_text(encoding='utf-8')
    text = re.sub(r'\\\s*\n', ' ', text.replace('\r\n', '\n'))  # join continued lines (LF or CRLF)
    for line in text.splitlines():
        spec = ' '.join(w for w in line.split('#', 1)[0].split() if not w.startswith('--hash='))
        if not spec:
            continue
        requirement, _, marker = spec.partition(';')
        name, _, pinned = requirement.strip().partition('==')
        if marker.strip():
            # Only marker used today is a Python-version guard; evaluate it without extra packages.
            match = re.fullmatch(r'python_version\s*>=\s*"(\d+)\.(\d+)"', marker.strip())
            if match and sys.version_info[:2] < (int(match[1]), int(match[2])):
                continue
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed = None
        results.append((name, pinned, installed))
    wrong = [f'{n} pinned {p}, installed {i or "missing"}' for n, p, i in results if i != p]
    if len(results) < MIN_PINS:
        wrong.append(f'only {len(results)} pins apply, expected at least {MIN_PINS}')
    pins = check(f'{len(results)} pinned dependencies installed at their pinned versions', not wrong,
                 '; '.join(wrong) or ', '.join(f'{n} {i}' for n, _, i in results))
    code, out, err = run([sys.executable, '-m', 'pip', 'check'], timeout=120)
    pip = check('pip check', code == 0, (out or err).strip().splitlines()[-1] if (out or err).strip() else f'exit {code}')
    return [pins, pip]


def test_suite():
    code, out, err = run([sys.executable, '-B', '-m', 'unittest', 'discover', '-q'])
    text = out + err
    ran = re.search(r'Ran (\d+) tests? in ([\d.]+)s', text)
    tail = [l for l in text.strip().splitlines() if l.startswith(('OK', 'FAILED'))]
    summary = (f'{ran[1]} tests in {float(ran[2]):.1f} s, ' if ran else '') + (tail[-1] if tail else f'exit {code}')
    count = int(ran[1]) if ran else 0
    detail = summary
    if count < MIN_TESTS:
        detail += f'; expected at least {MIN_TESTS} tests'
    if code != 0:
        problems = [l for l in text.splitlines() if l.startswith(('FAIL:', 'ERROR:'))][:20]
        detail += ('\n' + '\n'.join(problems)) if problems else ('\n' + '\n'.join(text.strip().splitlines()[-15:]))
    return check('Full offline test suite', code == 0 and count >= MIN_TESTS, detail), count


def fixture_pack(record_dir):
    record = Path(record_dir) / 'fixture-record.md'
    code, out, err = run([sys.executable, '-B', str(Path('privacy-fixtures') / 'run_fixtures.py'), str(record)])
    line = (out.strip().splitlines() or err.strip().splitlines() or [f'exit {code}'])[-1]
    line = line.split('; record written', 1)[0]
    body = record.read_text(encoding='utf-8') if record.exists() else ''
    counts = re.search(r'(\d+)/(\d+) passed; self-check (\d+)/(\d+)', line)
    enough = bool(counts) and int(counts[1]) == int(counts[2]) >= MIN_FIXTURE_CASES \
        and int(counts[3]) == int(counts[4]) >= MIN_SELF_CHECKS
    if not enough:
        line += (f'; expected all of at least {MIN_FIXTURE_CASES} cases and '
                 f'{MIN_SELF_CHECKS} self-checks to pass')
    return check('Frozen privacy fixture pack', code == 0 and enough, line), body


def smoke_checks(scratch):
    results = []
    for script in ('pilot.py', 'run_service.py'):
        code, out, _ = run([sys.executable, '-B', script, '--help'], timeout=60)
        results.append(check(f'{script} --help', code == 0 and 'usage' in out.lower(), f'exit {code}'))
    settings = str(Path(scratch) / 'smoke.sqlite3')
    base = [sys.executable, '-B', 'run_service.py', '--guild', '1', '--channel', '2', '--settings', settings,
            '--privacy-url', 'https://example.org/privacy']
    code, _, err = run(base + ['--source-url', 'http://example.org/source'], timeout=60)
    results.append(check('Service rejects a non-HTTPS source URL', code == 2, f'exit {code}'))
    missing = str(Path(scratch) / 'no-such-credential')
    code, _, err = run(base + ['--source-url', 'https://example.org/source', '--token-file', missing], timeout=60)
    results.append(check('Service refuses to start without a readable credential', code == 1
                         and 'credential' in err.lower(), f'exit {code}'))
    return results


def running_launchers():
    """Count other processes whose command line runs a Link-scrubber launcher. Arguments are not kept."""
    me = os.getpid()
    if platform.system() == 'Windows':
        query = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                 "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
        code, out, err = run(['powershell', '-NoProfile', '-NonInteractive', '-Command', query], timeout=60)
    else:
        code, out, err = run(['ps', '-eo', 'pid=,args='], timeout=30)
    if code != 0:
        return check('No Link-scrubber launcher already running', False, f'could not list processes: {err.strip()[:120]}')
    found = []
    for line in out.splitlines():
        pid, _, args = line.strip().replace('\t', ' ').partition(' ')
        if not pid.isdigit() or int(pid) == me:
            continue
        for name in LAUNCHERS:
            if re.search(r'(^|[\\/\s"])' + re.escape(name) + r'(\s|"|$)', args):
                found.append(f'{name} (process {pid})')
    return check('No Link-scrubber launcher already running', not found, ', '.join(found) or 'none found')


def normalized(data):
    """File content as git stores these text files: every CRLF (and lone CR) becomes LF."""
    return data.replace(b'\r\n', b'\n').replace(b'\r', b'\n')


def git_blob_id(data):
    """The id `git rev-parse HEAD:<file>` prints for this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()  # git's own id format


def fingerprints():
    """Per file: SHA-256 and git blob id of the content with LF line endings.

    Raw-byte hashes differ between a Windows CRLF copy (or a file with mixed line endings) and the
    repository, which made identical code look changed. These values match across platforms and
    the blob id can be compared with `git rev-parse <commit>:<file>` without this checkout.
    """
    out = {}
    for name in FINGERPRINTED:
        path = ROOT / name
        if not path.exists():
            out[name] = {'sha256_lf': 'missing', 'git_blob': 'missing'}
            continue
        data = normalized(path.read_bytes())
        out[name] = {'sha256_lf': hashlib.sha256(data).hexdigest(), 'git_blob': git_blob_id(data)}
    return out


def matches_commit():
    """Compare each bot file with the checked-out commit by content, without trusting git's stat cache.

    `git hash-object --path` hashes the working file the way git would store it, so Windows CRLF
    checkouts of text files compare equal while any real edit, however small, does not.
    """
    code, _, _ = run(['git', 'rev-parse', '--verify', 'HEAD'], timeout=30)
    if code != 0:
        return check('Bot files match the git commit', False,
                     'not a git checkout, so nothing ties these files to a release; run from a clone '
                     '(the fingerprints below can still be compared by hand)')
    differ = []
    for name in FINGERPRINTED:
        if not (ROOT / name).exists():
            differ.append(f'{name} (missing)')
            continue
        code_a, committed, _ = run(['git', 'rev-parse', f'HEAD:{name}'], timeout=30)
        code_b, working, _ = run(['git', 'hash-object', f'--path={name}', '--', name], timeout=30)
        if code_a != 0 or code_b != 0 or committed.strip() != working.strip():
            differ.append(name)
    return check('Bot files match the git commit', not differ,
                 ('differ: ' + ', '.join(differ)) if differ
                 else f'all {len(FINGERPRINTED)} files identical in content (line endings compared as git stores them)')


def main():
    started = datetime.datetime.now(datetime.timezone.utc)
    stamp = started.strftime('%Y%m%dT%H%M%SZ')
    info, version = environment()
    checks = [version, matches_commit()]
    checks += dependencies()
    suite, test_count = test_suite()
    checks.append(suite)
    with tempfile.TemporaryDirectory(prefix='link-scrubber-evidence-') as scratch:
        pack, fixture_body = fixture_pack(scratch)
        checks.append(pack)
        checks += smoke_checks(scratch)
    checks.append(running_launchers())
    prints = fingerprints()
    passed = sum(c['pass'] for c in checks)
    verdict = 'PASS' if passed == len(checks) else 'FAIL'

    out_dir = ROOT / 'evidence'
    out_dir.mkdir(exist_ok=True)
    record = {'tool': 'collect_evidence.py', 'utc': started.isoformat(timespec='seconds'),
              'verdict': verdict, 'passed': passed, 'total': len(checks), 'tests_run': test_count,
              'environment': info, 'checks': checks, 'sha256': prints}
    (out_dir / f'EVIDENCE-{stamp}.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')

    lines = [f'# Link-scrubber evidence — {started:%Y-%m-%d %H:%M} UTC', '',
             f'**{verdict}: {passed}/{len(checks)} checks passed.** Commit `{info["commit"]}`'
             + (' with modified tracked files' if info['tracked_files_modified'] else ', no modified tracked files') + '.',
             f'{info["os"]}, {info["implementation"]} {info["python"]}. Offline: nothing here contacts Discord.', '',
             '| Check | Result | Detail |', '|---|---|---|']
    for c in checks:
        detail = c['detail'].replace('|', '\\|').replace('\n', '<br>')
        lines.append(f'| {c["check"]} | {"PASS" if c["pass"] else "FAIL"} | {detail} |')
    lines += ['', '## Fingerprints (content with LF line endings)', '',
              '| File | SHA-256 | git blob |', '|---|---|---|']
    lines += [f'| `{n}` | {h["sha256_lf"]} | {h["git_blob"]} |' for n, h in prints.items()]
    if fixture_body:
        lines += ['', '## Privacy fixture record (from this run)', '',
                  fixture_body.replace('# Privacy fixture record', '### Privacy fixture record', 1)]
    lines += ['', 'Not covered by this record: what a second Discord member sees, live Discord permissions,',
              'unattended hosting, and Discord-side retention. Those need the live checks in',
              'ACCEPTANCE.md.']
    report = out_dir / f'EVIDENCE-{stamp}.md'
    report.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

    for c in checks:
        print(f'{"PASS" if c["pass"] else "FAIL"}  {c["check"]}: {c["detail"].splitlines()[0] if c["detail"] else ""}')
    print(f'\n{verdict}: {passed}/{len(checks)} checks. Evidence written to {report.relative_to(ROOT)}')
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
