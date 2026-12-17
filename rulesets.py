"""Maintained tracking-parameter lists, loaded as data. No network access at run time.

The bot does not hand-maintain a tracker list. It reads pinned copies of two public rule sets from
rules/ (see rules/SOURCES.md for where they came from, their licences and how to refresh them):

- ClearURLs rules (data.min.json): per-site "providers" with tracking parameters, affiliate
  ("referral marketing") parameters, raw path rules and exceptions, plus global rules for every site.
- AdGuard URL Tracking filter, reduced by refresh_rules.py to the generic `$removeparam=name` rules and
  simple per-domain `||domain^$removeparam=name` rules, with their `@@` exceptions.

Only the parts that can be read safely are used: plain names and ClearURLs regular expressions that
compile in Python. Anything else (AdGuard regex rules, rules with extra options, ClearURLs redirections
and complete-provider blocks) is skipped and counted in RULESETS.skipped.
"""
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

RULES_DIR = Path(__file__).resolve().parent / 'rules'
CLEARURLS_FILE = RULES_DIR / 'clearurls-data.min.json'
ADGUARD_FILES = (RULES_DIR / 'adguard-removeparam.txt',)
NAME = re.compile(r'^[A-Za-z0-9_.\-\[\]$]{1,80}$')
DOMAIN = re.compile(r'^[a-z0-9.-]{1,253}$')


def _compile(patterns):
    good, bad = [], 0
    for pattern in patterns:
        try:
            re.compile(pattern)
            good.append(pattern)
        except re.error:
            bad += 1
    if not good:
        return None, bad
    return re.compile('(?:' + '|'.join(good) + ')', re.IGNORECASE), bad


@dataclass
class Provider:
    name: str
    url: re.Pattern
    rules: re.Pattern | None
    referral: re.Pattern | None
    raw: list
    exceptions: list

    def applies(self, url):
        return self.url.search(url) is not None and not any(e.search(url) for e in self.exceptions)


@dataclass
class RuleSets:
    providers: list = field(default_factory=list)       # site providers (ClearURLs)
    global_rules: re.Pattern | None = None              # ClearURLs globalRules
    global_exceptions: list = field(default_factory=list)
    global_referral: re.Pattern | None = None           # ClearURLs global referral marketing (ref, referrer)
    global_names: frozenset = frozenset()               # AdGuard generic names (lower case)
    domain_names: dict = field(default_factory=dict)    # AdGuard domain -> names
    domain_allowed: dict = field(default_factory=dict)  # AdGuard @@ exceptions: domain -> names
    skipped: int = 0

    def globally_excepted(self, url):
        """ClearURLs lists this address as one its global rules must not touch (logins, code hosts...)."""
        return any(e.search(url) for e in self.global_exceptions)

    def site_providers(self, url):
        return [p for p in self.providers if p.applies(url)]

    def _domain_lookup(self, table, host):
        names = set()
        parts = host.split('.')
        for i in range(len(parts) - 1):
            names |= table.get('.'.join(parts[i:]), set())
        return names

    def is_tracker(self, url, host, name, providers=None):
        """True when a maintained list names this parameter as tracking for this URL."""
        name = name.lstrip('?')
        if name in self._domain_lookup(self.domain_allowed, host):
            return False
        if name in self.global_names or name in self._domain_lookup(self.domain_names, host):
            return True
        if self.global_rules is not None and self.global_rules.fullmatch(name) and not self.globally_excepted(url):
            return True
        for provider in self.site_providers(url) if providers is None else providers:
            if provider.rules is not None and provider.rules.fullmatch(name):
                return True
        return False

    def is_referral(self, url, name, providers=None):
        name = name.lstrip('?')
        if self.global_referral is not None and self.global_referral.fullmatch(name) \
                and not self.globally_excepted(url):
            return True
        return any(p.referral is not None and p.referral.fullmatch(name)
                   for p in (self.site_providers(url) if providers is None else providers))


def load_clearurls(rules, path=CLEARURLS_FILE):
    data = json.loads(path.read_text(encoding='utf-8'))
    for name, spec in data['providers'].items():
        try:
            url = re.compile(spec['urlPattern'], re.IGNORECASE)
        except (KeyError, re.error):
            rules.skipped += 1
            continue
        exceptions = []
        for pattern in spec.get('exceptions') or []:
            try:
                exceptions.append(re.compile(pattern, re.IGNORECASE))
            except re.error:
                rules.skipped += 1
        compiled, bad = _compile(spec.get('rules') or [])
        rules.skipped += bad
        referral, bad = _compile(spec.get('referralMarketing') or [])
        rules.skipped += bad
        if name == 'globalRules':
            rules.global_rules, rules.global_exceptions, rules.global_referral = compiled, exceptions, referral
            continue
        if spec.get('completeProvider'):
            rules.skipped += 1  # Whole-domain blocks are not a cleaning rule.
            continue
        raw = []
        for pattern in spec.get('rawRules') or []:
            try:
                raw.append(re.compile(pattern, re.IGNORECASE))
            except re.error:
                rules.skipped += 1
        rules.skipped += bool(spec.get('redirections'))  # Redirections are handled as nested links instead.
        rules.providers.append(Provider(name, url, compiled, referral, raw, exceptions))


def load_adguard(rules, paths=ADGUARD_FILES):
    global_names = set()
    for path in paths:
        for line in path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('!'):
                continue
            allow = line.startswith('@@')
            body = line[2:] if allow else line
            target, sep, option = body.partition('$removeparam=')
            if not sep or not NAME.match(option):
                if 'removeparam' in line:
                    rules.skipped += 1  # Regex rules or extra options: not used.
                continue
            option = option.lower()
            if target == '' and not allow:
                global_names.add(option)
            elif target.startswith('||') and target.endswith('^') and DOMAIN.match(target[2:-1]):
                table = rules.domain_allowed if allow else rules.domain_names
                table.setdefault(target[2:-1], set()).add(option)
            else:
                rules.skipped += 1  # Path-scoped or other forms: not used.
    rules.global_names = frozenset(global_names)


def load():
    rules = RuleSets()
    load_clearurls(rules)
    load_adguard(rules)
    return rules


RULESETS = load()
