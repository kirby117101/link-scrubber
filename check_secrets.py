"""Fail if a tracked file looks like it holds a credential or a personal email address.

Run before committing and in CI:  python -B check_secrets.py
Optional: LINK_SCRUBBER_DENYLIST=<path> adds words (one per line, case-insensitive) that must not appear,
such as private server or account names. Keep that list outside the repository.
"""
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PATTERNS = {
    'Discord bot token': re.compile(r'\b[A-Za-z0-9_-]{23,28}\.[A-Za-z0-9_-]{6,7}\.[A-Za-z0-9_-]{27,40}\b'),
    'private key': re.compile(r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----'),
    'AWS access key': re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    'OpenAI API key': re.compile(r'\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}'),
    'Anthropic API key': re.compile(r'\bsk-ant-[A-Za-z0-9_-]{32,}'),
    'Stripe key': re.compile(r'\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}'),
    'Slack token': re.compile(r'\bxox[abposr]-[A-Za-z0-9-]{10,}'),
    'Slack webhook': re.compile(r'hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]+'),
    'Google API key': re.compile(r'\bAIza[0-9A-Za-z_-]{35}\b'),
    'GitHub token': re.compile(r'\bgh[pousr]_[A-Za-z0-9]{36,}\b'),
    'Discord webhook': re.compile(r'discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}'),
}
EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b')  # name, @, then a host ending in letters (so not an IP)
ALLOWED_EMAIL_DOMAINS = re.compile(r'(?:^|\.)(?:example\.(?:com|org|net)|invalid|users\.noreply\.github\.com|anthropic\.com)$', re.I)
SKIP_SUFFIXES = {'.png', '.jpg', '.jpeg', '.gif', '.ico', '.sqlite3', '.db', '.zip'}


def tracked_files(root=ROOT):
    try:
        out = subprocess.run(['git', 'ls-files', '-z'], cwd=root, capture_output=True, check=True).stdout
        return [root / name for name in out.decode('utf-8').split('\0') if name]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in root.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts]


def load_denylist(path):
    if not path:
        return []
    words = Path(path).read_text(encoding='utf-8').splitlines()
    return [w.strip().lower() for w in words if w.strip() and not w.lstrip().startswith('#')]


def read_text(path):
    """Text of a file as UTF-8, or UTF-16 when it starts with a byte-order mark; None for binary."""
    data = path.read_bytes()
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        try:
            return data.decode('utf-16')
        except UnicodeDecodeError:
            return None
    if b'\0' in data:
        return None
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return None


def scan(files, denylist=(), root=ROOT):
    """Return (relative path, line number, finding) for each hit. Never return the matched text itself.

    A file that cannot be read as text is reported (line 0) rather than silently skipped, except
    known image and database types, whose names are still checked against the denylist.
    """
    hits = []
    for path in files:
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
        if any(word in rel.lower() for word in denylist):
            hits.append((rel, 0, 'denylisted word in file name'))
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        text = read_text(path)
        if text is None:
            hits.append((rel, 0, 'binary or undecodable file that was not scanned'))
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    hits.append((rel, number, name))
            for match in EMAIL.finditer(line):
                if not ALLOWED_EMAIL_DOMAINS.search(match.group(1)):
                    hits.append((rel, number, 'email address'))
            lowered = line.lower()
            for word in denylist:
                if word in lowered:
                    hits.append((rel, number, 'denylisted word'))
    return hits


def main(argv=None):
    denylist = load_denylist(os.environ.get('LINK_SCRUBBER_DENYLIST'))
    hits = scan(tracked_files(), denylist)
    for rel, number, name in hits:
        print(f'{rel}:{number}: possible {name}')
    print(f'{len(hits)} finding(s).' if hits else 'No credentials or personal email addresses found.')
    return 1 if hits else 0


if __name__ == '__main__':
    sys.exit(main())
