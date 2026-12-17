"""Conservative URL cleaning. No HTTP, DNS, logging or Discord dependency."""
from collections import deque
from dataclasses import dataclass, field as dc_field
import re
import unicodedata
from urllib.parse import unquote, urlsplit as _cached_urlsplit

from rulesets import RULESETS
import site_rules
from site_rules import (ACCESS_FIELDS, APP_HOSTS, CLICK_TRACKER_HOST, CLICK_TRACKER_PATH, EXTRA_KEEP_UNKNOWN,
                        KEEP_ALL_PATH, KEEP_GLOBAL, PAYMENT_HOSTS, PRODUCT_RULES, SITE_KEEP, REDIRECT_ENDPOINTS, SHORTENERS, SITE_ACCESS_FIELDS, SITE_AFFILIATE, SITE_TRACKERS, TRACKER_PREFIXES, TRACKERS)

# urllib.parse caches whole inputs indefinitely until eviction. Parse without
# that cache so expired private URLs are not retained outside the view registry.
urlsplit = _cached_urlsplit.__wrapped__

# TRACKERS (tracking on every site) and SITE_TRACKERS (tracking only on one site) live in site_rules.py.

# Site rules: tracking fields that are only tracking on these sites (elsewhere the same names, like
# `ref`, `t` or `tag`, can be functional and are kept).
AMAZON_HOST = re.compile(r'(?:(?:www|smile|m)\.)?amazon\.(?:com|ca|com\.mx|com\.br|co\.uk|ie|de|fr|it|es|nl|se|pl|'
                         r'com\.be|com\.tr|ae|sa|eg|in|co\.jp|sg|com\.au|co\.za|cn)')
AMAZON_TRACKERS = frozenset('ref ref_ _encoding content-id psc th qid sr srs crid sprefix dib dib_tag '
                            'social_share sp_csd spla'.split())
# Affiliate and referral fields tell a shop who sent the buyer, which ties whoever clicks to whoever
# shared. Removed by default; a server can choose to keep them (keep_affiliate) because some review and
# deal sites fund free content this way.
AFFILIATE = frozenset('irclickid irgwc cjevent cjdata awc sscid ranmid raneaid ransiteid '
                      'aff_fcid aff_fsk aff_platform aff_trace_key'.split())
AMAZON_AFFILIATE = frozenset('tag linkcode linkid ascsubtag creativeasin creative camp'.split())
EBAY_HOST = PRODUCT_RULES[0].host
EBAY_AFFILIATE = frozenset('campid customid mkcid mkrid mkevt toolid mkgroupid'.split())
AMAZON_TRACKER_PREFIXES = ('pd_rd_', 'pf_rd_')
# A product page is fully identified by its ASIN; everything after it (a /ref=... segment, the query)
# records how the link was found or shared. The optional title slug before /dp/ is kept.
# A language path (/-/en/) may come first, as on amazon.de and amazon.ca.
AMAZON_PRODUCT = re.compile(r'(?P<keep>(?:/-/[a-z]{2}(?:_[a-z]{2})?)?(?:/[^/]+)?/(?:dp|gp/product|gp/aw/d)/[A-Z0-9]{10})'
                            r'(?P<rest>(?:/.*)?)', re.I)
AMAZON_RULE = site_rules.ProductRule('Amazon', None, None, what='the product address (title and /dp/ code)')
AMAZON_REF_SEGMENT = re.compile(r'/ref=[^/]*$', re.I)
SENSITIVE = frozenset("sig signature token access_token auth key api_key code hash policy key-pair-id expires expiry hmac jwt sso state ticket session pwd passcode "
                      "oobcode otp nonce client_id redirect_uri code_challenge samlrequest samlresponse relaystate".split())
# Every field is removed by default, except these page fields (which say which page, item, search or
# language was asked for) and the site exceptions in site_rules.SITE_KEEP.
KEEP_UNKNOWN = KEEP_GLOBAL | EXTRA_KEEP_UNKNOWN
# A query on a script page (viewtopic.php?t=12) usually picks the content, so unknown fields stay there.
SCRIPT_PAGE = re.compile(r'\.(?:php|aspx?|jsp|cgi|pl|cfm|do|action)$', re.I)
DESTINATION_KEYS = frozenset('url redirect redirect_url destination target next continue u'.split())
BLOCKED_KEYS = frozenset('token accesstoken idtoken refreshtoken password passwd credential credentials session sessionid sessionkey sessiontoken reset resettoken passwordreset passwordresettoken resetpasswordtoken resetcode logintoken logincode authtoken authorizationtoken auth authorization authcode authenticationcode apikey jwt sso ssotoken ticket'.split())

def parse_web_url(url):
    if not url or any(c.isspace() or unicodedata.category(c).startswith('C') for c in url):
        return None
    if any(c in url for c in '<>' + chr(96) + '\\'):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme.lower() in ("http", "https") and parts.hostname and parts.username is None:
            parts.port  # Reject malformed/out-of-range ports before any output.
            return parts
    except ValueError:
        pass
    return None

def is_safety_wrapper(url):
    parts = parse_web_url(url)
    if parts is None:
        return False
    host = parts.hostname.rstrip(".")
    domain = "safelinks.protection.outlook.com"
    return host == domain or host.endswith("." + domain)

def query_name(field):
    return unquote(unquote(field.partition("=")[0])).lower()

def site_host(hostname):
    return (hostname or '').rstrip('.').lower()


def is_amazon(hostname):
    return AMAZON_HOST.fullmatch(site_host(hostname)) is not None


def _probe_url(hostname):
    return 'https://' + site_host(hostname) + '/'


def own_affiliate(hostname, field):
    """Affiliate fields this project names itself (shop networks, Amazon and eBay partner fields)."""
    name = query_name(field)
    host = site_host(hostname)
    return name in AFFILIATE or (is_amazon(host) and name in AMAZON_AFFILIATE) \
        or (EBAY_HOST.fullmatch(host) is not None and name in EBAY_AFFILIATE) \
        or any(pattern.fullmatch(host) and name in names for pattern, names in SITE_AFFILIATE)


def is_affiliate(hostname, field, url=None):
    """An affiliate or referral field: ties the click to whoever shared the link.

    ClearURLs' referral-marketing names (ref, referrer...) count only where no site rule already calls
    the same field plain tracking, so a server that keeps affiliate fields does not keep Amazon's ref.
    """
    host = site_host(hostname)
    url = url or _probe_url(host)
    if own_affiliate(host, field):
        return True
    name = query_name(field)
    return RULESETS.is_referral(url, name) and not builtin_tracker(host, field) \
        and not RULESETS.is_tracker(url, host, name)


def affiliate_names(url):
    """Names (never values) of affiliate fields in the link's own query."""
    parts = parse_web_url(url)
    if parts is None or not parts.query:
        return []
    return sorted({query_name(f) for f in parts.query.split('&')[:96] if is_affiliate(parts.hostname, f, url)})


def builtin_tracker(host, field):
    """The few site rules this project keeps itself, on top of the maintained lists."""
    name = query_name(field)
    if name in TRACKERS or name.startswith(TRACKER_PREFIXES) or name in site_rules.SESSION_IDS:
        return True
    if name in site_rules.HEX_SESSION_NAMES and site_rules.HEX_SESSION.fullmatch(field.partition("=")[2]):
        return True
    # Scope this known NYT app marker to the publisher and leave other smid values alone.
    if host in ("nytimes.com", "www.nytimes.com") and name == "smid" \
            and unquote(field.partition("=")[2]) == "nytcore-ios-share":
        return True
    if is_amazon(host) and (name in AMAZON_TRACKERS or name.startswith(AMAZON_TRACKER_PREFIXES)):
        return True
    return any(pattern.fullmatch(host) and name in names for pattern, names in SITE_TRACKERS)


def is_access_field(hostname, field):
    """A field that opens a page someone shared on purpose (gift article, shared file): never removed."""
    name = query_name(field)
    host = site_host(hostname)
    return name in ACCESS_FIELDS or any(pattern.fullmatch(host) and name in names
                                        for pattern, names in SITE_ACCESS_FIELDS)


def is_click_tracker(hostname, path):
    """A mail tool's click-tracking redirect: the destination is an opaque code, so its fields stay."""
    host = site_host(hostname)
    return CLICK_TRACKER_HOST.fullmatch(host) is not None or CLICK_TRACKER_PATH.search(path) is not None


def keeps_field(hostname, field):
    """A field the page needs: a common page field (q, id, page...) or one SITE_KEEP lists for this site."""
    name = query_name(field)
    host = site_host(hostname)
    return name in KEEP_UNKNOWN or any(pattern.fullmatch(host) and name in names for pattern, names in SITE_KEEP)


def is_shortener(hostname):
    return SHORTENERS.fullmatch(site_host(hostname)) is not None


def known_tracker(hostname, field, keep_affiliate=False, url=None):
    """A field that a maintained list or a built-in site rule names as tracking or affiliate."""
    host = site_host(hostname)
    url = url or _probe_url(host)
    if is_access_field(host, field):
        return False
    if is_affiliate(host, field, url):
        return not keep_affiliate
    return builtin_tracker(host, field) or RULESETS.is_tracker(url, host, query_name(field))


@dataclass
class Cleaning:
    """What the cleaner did to one link: names only, never values."""
    cleaned: str
    removed: list = dc_field(default_factory=list)          # field names removed, in order
    unlisted: list = dc_field(default_factory=list)         # of those, names no list named (site not covered)
    kept_affiliate: list = dc_field(default_factory=list)
    not_needed: list = dc_field(default_factory=list)       # of those, Amazon product-page fields that track nothing
    providers: list = dc_field(default_factory=list)        # ClearURLs provider names that apply
    # 'listed', 'unlisted' (strip unknown), 'script' (unknown kept), 'redirect' (mail click tracker:
    # unknown kept), 'app' (web app such as Google Docs: unknown kept), 'whole' (left whole), 'product' (product page: only the product address kept)
    coverage: str = 'listed'
    product_site: str = ''                                  # site name when coverage is 'product'
    product_what: str = ''                                  # what identifies that page, for View details
    unwrapped: str = ''                                     # a viewer taken off the address (Google AMP)


# The search words that led to a product. ClearURLs lists them for Amazon, but they say what was
# searched, not who shared or clicked, so View details does not call them tracking.
SEARCH_WORDS = frozenset('keywords k field-keywords'.split())


def _product_tracker(host, field, url):
    """Whether a field removed by a product rule is tracking or affiliate, not just unneeded."""
    name = query_name(field)
    if is_affiliate(host, field, url) or builtin_tracker(host, field):
        return True
    return name not in SEARCH_WORDS and RULESETS.is_tracker(url, host, name)


def _is_embedded_url(field):
    _, sep, value = field.partition("=")
    return bool(sep) and nested_value(value) is not None


AMP_VIEWER = re.compile(r'(?:www\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?|[a-z0-9-]+\.cdn\.ampproject\.org')
AMP_PATH = re.compile(r'/(?:amp|c|v)/s/(?P<rest>[a-z0-9.-]+\.[a-z]{2,}(?:/.*)?)', re.I)


def amp_destination(url):
    """The publisher's own address inside a Google AMP viewer or AMP cache link, read from the text only."""
    parts = parse_web_url(url)
    if parts is None or not AMP_VIEWER.fullmatch(site_host(parts.hostname)):
        return None
    found = AMP_PATH.fullmatch(parts.path)
    if found is None:
        return None
    inner = 'https://' + found['rest'] + ('?' + parts.query if parts.query else '') + \
        ('#' + parts.fragment if parts.fragment else '')
    return inner if parse_web_url(inner) is not None else None


def _product_rule(host, path):
    """(rule, kept path) for a product page this project knows, or (None, None)."""
    if is_amazon(host):
        product = amazon_product_path(path)
        if product is not None:
            return AMAZON_RULE, product
        return None, None
    for rule in PRODUCT_RULES:
        product = rule.match(host, path)
        if product is not None:
            return rule, product
    return None, None


def _clean_fragment(host, fragment, url, keep_affiliate):
    """Remove known tracking fields from a fragment that holds fields (#utm_source=...). Names only."""
    if '=' not in fragment or '/' in fragment or fragment.startswith(':~:'):
        return fragment, []
    fields = fragment.split('&')
    removed = [f for f in fields if known_tracker(host, f, keep_affiliate, url)]
    return '&'.join(f for f in fields if f not in removed), [query_name(f) for f in removed]


def analyze(url, *, keep_affiliate=False):
    """Clean one link offline and say what was removed and why. Never opens the link."""
    if is_safety_wrapper(url):
        return Cleaning(url, coverage='whole')
    amp = amp_destination(url)
    if amp is not None:
        result = analyze(amp, keep_affiliate=keep_affiliate)
        if result.coverage == 'whole':
            return Cleaning(url, coverage='whole')
        result.unwrapped = 'Google AMP viewer'
        return result
    parts = parse_web_url(url)
    if parts is None:
        return Cleaning(url, coverage='whole')
    host = site_host(parts.hostname)
    base, sep, fragment = url.partition("#")
    prefix, qs, query = base.partition("?")
    if '&amp;' in query:
        # Copied from a web page's source or an email: "&amp;" there always meant "&".
        query = query.replace('&amp;', '&')
    fields = query.split("&") if qs and query else []
    providers = RULESETS.site_providers(url)
    result = Cleaning(url, providers=[p.name for p in providers])
    covered = bool(providers) or RULESETS.globally_excepted(url)
    names = [query_name(f) for f in fields]
    # A field that the site's own list calls tracking (eBay's hash) is not treated as a signature there.
    if any((n in SENSITIVE or n.startswith(("x-amz-", "x-goog-", "oauth_")))
           and not site_calls_tracking(providers, n) for n in names):
        result.coverage = 'whole'
        return result
    clean_fragment, fragment_removed = _clean_fragment(host, fragment, url, keep_affiliate)
    if sep and not clean_fragment:
        sep = ''
    original_prefix = prefix
    if prefix.endswith(parts.path):
        origin = prefix[:len(prefix) - len(parts.path)]
        rule, product = _product_rule(host, parts.path)
        if product is not None:
            # The address identifies the page; the query only records how it was found or shared.
            if ";" in query:
                fields = []
            affiliate = [f for f in fields if keep_affiliate and is_affiliate(host, f, url)]
            kept = [f for f in fields if f in affiliate or is_access_field(host, f)
                    or (query_name(f) in rule.keep and f.partition('=')[2])]
            result.removed = [query_name(f) for f in fields if f not in kept] + fragment_removed
            result.not_needed = [query_name(f) for f in fields if f not in kept and not _product_tracker(host, f, url)]
            result.kept_affiliate = [query_name(f) for f in affiliate]
            result.cleaned = origin + product + ("?" + "&".join(kept) if kept else "") + sep + clean_fragment
            result.coverage = 'product'
            result.product_site, result.product_what = rule.site, rule.what
            return result
        if is_amazon(host):
            prefix = origin + AMAZON_REF_SEGMENT.sub('/', parts.path)
    # Default: every field goes unless the page needs it. Pages that carry a sign-in, payment, invitation or
    # download, web apps and script pages keep fields no list names; a mail click tracker keeps its code.
    if (RULESETS.globally_excepted(url) or APP_HOSTS.fullmatch(host) or PAYMENT_HOSTS.fullmatch(host)
            or KEEP_ALL_PATH.search(parts.path)):
        result.coverage = 'app'
    elif SCRIPT_PAGE.search(parts.path):
        result.coverage = 'script'
    elif CLICK_TRACKER_HOST.fullmatch(host) or (not covered and CLICK_TRACKER_PATH.search(parts.path)):
        # A path like /c/ or /ls/ only suggests a click tracker on a site the lists don't know.
        result.coverage = 'redirect'
    else:
        result.coverage = 'listed' if covered else 'unlisted'
    if not fields or ";" in query:
        kept = None  # Leave an empty or ';'-separated query exactly as it was.
    else:
        kept = []
        for f in fields:
            name = query_name(f)
            if is_access_field(host, f):  # A gift or shared-file key: removing it breaks the link.
                kept.append(f)
            elif is_affiliate(host, f, url):  # Checked first: a server may choose to keep these.
                if keep_affiliate:
                    result.kept_affiliate.append(name)
                    kept.append(f)
                else:
                    result.removed.append(name)
            elif builtin_tracker(host, f) or RULESETS.is_tracker(url, host, name, providers):
                result.removed.append(name)
            elif result.coverage in ('listed', 'unlisted') and not keeps_field(host, f) and not _is_embedded_url(f):
                result.removed.append(name)
                result.unlisted.append(name)
            else:
                kept.append(f)
        if len(kept) == len(fields):
            kept = None
    result.removed += fragment_removed
    if kept is None and prefix == original_prefix and not fragment_removed and query == base.partition("?")[2]:
        return result
    query_part = qs + query if kept is None else ("?" + "&".join(kept) if kept else "")
    result.cleaned = prefix + query_part + sep + clean_fragment
    return result


def amazon_product_path(path):
    """The canonical part of an Amazon product path, or None when the path is not a product page."""
    match = AMAZON_PRODUCT.fullmatch(path)
    if match is None:
        return None
    return match['keep'] + ('/' if match['rest'] else '')


def is_ebay(hostname):
    return EBAY_HOST.fullmatch(site_host(hostname)) is not None


def site_rule(url, keep_affiliate=False):
    """Name of the site rule that changes this link, for the private breakdown; None if none applies."""
    if amp_destination(url) is not None:
        return 'Google AMP viewer: kept the publisher\'s own address from inside it'
    parts = parse_web_url(url)
    if parts is None:
        return None
    rule, product = _product_rule(site_host(parts.hostname), parts.path)
    if rule is AMAZON_RULE:
        if keep_affiliate and affiliate_names(url):
            return 'Amazon product page: kept only the product address (title and /dp/ code) and the affiliate fields'
        return 'Amazon product page: kept only the product address (title and /dp/ code)'
    if rule is not None:
        names = {query_name(f) for f in parts.query.split('&')[:96] if f.partition('=')[2]} \
            if parts.query and ';' not in parts.query else set()
        extras = [label for label, present in (
            ('the fields that pick the page (' + ', '.join(sorted(names & rule.keep)) + ')', bool(names & rule.keep)),
            ('the affiliate fields', keep_affiliate and bool(affiliate_names(url)))) if present]
        return (f'{rule.site} product page: kept only {rule.what}'
                + (' and ' + ' and '.join(extras) if extras else ''))
    if is_amazon(parts.hostname) and AMAZON_REF_SEGMENT.search(parts.path):
        return 'Amazon page: removed the /ref= tracking segment from the path'
    return None

def clean_url(url, *, keep_affiliate=False):
    return analyze(url, keep_affiliate=keep_affiliate).cleaned

def fragment_fields(fragment):
    """Check ordinary fragment fields and a client-side route's query fields."""
    fields = fragment.lstrip('?').replace(';', '&').split('&')
    if '?' in fragment:
        fields += fragment.partition('?')[2].replace(';', '&').split('&')
    return fields


def has_blocked_credentials(url):
    """Recognized credentials may never be published, even after confirmation.

    Conservative text recognition, not a guarantee that other URLs lack secrets.
    """
    parts = parse_web_url(url)
    if parts is None:
        return True
    for field in parts.query.replace(';', '&').split('&') + fragment_fields(parts.fragment):
        key = re.sub(r'[-_]', '', query_name(field))
        if key in BLOCKED_KEYS or key.startswith('oauth'):
            return True
    # Include common path/fragment routes; do not classify ordinary article titles.
    for route in (unquote(parts.path).lower(), unquote(parts.fragment).lower()):
        segments = re.split(r'[/;?=&]', route)
        if any(s in {'login', 'signin', 'sign-in', 'reset', 'reset-password', 'password-reset', 'reset_password', 'password_reset', 'session', 'sessions', 'magic-link', 'magic_link', 'magic-login', 'authenticate'} for s in segments):
            return True
    return False


def site_calls_tracking(providers, name):
    """True when a site's own rules (ClearURLs providers matching the link) name this query field as
    tracking, which outranks the generic list of signature-like names (hash, code, key...)."""
    return any(p.rules is not None and p.rules.fullmatch(name) for p in providers)


def has_access_fields(url, *, allow_nyt_gift=False):
    """Keep recognizable access-bearing links out of public replies."""
    parts = parse_web_url(url)
    if parts is None or has_blocked_credentials(url):
        return True
    protected = SENSITIVE | {"unlocked_article_code", "id_token", "refresh_token", "password", "credential", "sessionid", "reset_token"}
    query = parts.query.replace(";", "&").split("&")
    is_shareable_gift = (
        allow_nyt_gift and parts.scheme == "https"
        and parts.netloc.lower() in ("nytimes.com", "www.nytimes.com")
        and sum(query_name(f) == "unlocked_article_code" and bool(f.partition("=")[2]) for f in query) == 1
        and sum(query_name(f) == "unlocked_article_code" for f in query) == 1
    )
    names = [query_name(f) for f in query]
    if is_shareable_gift:
        names.remove("unlocked_article_code")
    # The same exception clean_url makes: a query field the site's own list calls tracking (eBay's hash) is
    # not a signature there, so a cleanable eBay listing is not mistaken for an access link. Fragment
    # fields get no such exception, and recognised credentials were already refused above.
    providers = RULESETS.site_providers(url)
    names = [n for n in names if not site_calls_tracking(providers, n)]
    names += [query_name(f) for f in fragment_fields(parts.fragment)]
    return any(n in protected or n.startswith(("x-amz-", "x-goog-", "oauth_")) for n in names)

def nested_value(value):
    for _ in range(3):
        if value.lower().startswith(("https://", "http://")):
            break
        decoded = unquote(value)
        if decoded == value:
            break
        value = decoded
    return value if parse_web_url(value) is not None else None

def single_embedded_destination(url):
    """Suggest only one explicitly embedded, unsigned destination; never resolve links."""
    parts = parse_web_url(url)
    if parts is None or has_access_fields(url) or is_safety_wrapper(url):
        return None
    fields = parts.query.split("&")
    if len(fields) > 96:
        return None
    host = site_host(parts.hostname)
    keys = DESTINATION_KEYS.union(*(names for h, p, names in REDIRECT_ENDPOINTS
                                    if h.fullmatch(host) and p.fullmatch(parts.path)))
    children = []
    for field in fields:
        _, sep, value = field.partition("=")
        child = nested_value(value) if sep else None
        if child is not None:
            if query_name(field) not in keys:
                return None
            children.append(child)
    if len(children) != 1:
        return None
    child = children[0]
    if has_access_fields(child) or is_safety_wrapper(child) or inspect_nested(child):
        return None
    return child

def direct_alternative(url):
    child = single_embedded_destination(url)
    if child is None:
        return None
    cleaned = clean_url(child)
    return cleaned if cleaned != child and len(cleaned) < 1200 else None

def inspect_nested(url):
    """Triage explicit nested HTTP(S) query values offline; never rewrite or visit them."""
    parts = parse_web_url(url)
    if parts is None:
        return None
    pending = deque([(parts, 0)])
    found = False
    budget = 96
    while pending and budget:
        parent, depth = pending.popleft()
        for field in parent.query.split("&", budget):
            if not budget:
                break
            budget -= 1
            _, sep, value = field.partition("=")
            if not sep:
                continue
            value = nested_value(value)
            child = urlsplit(value) if value is not None else None
            if child is None:
                continue
            found = True
            if any(known_tracker(child.hostname, f, url=value) for f in child.query.split("&")):
                return "tracked"
            if depth < 2:
                pending.append((child, depth + 1))
    # Exhaustion must not be interpreted as proof that no embedded URL exists.
    if not budget or pending:
        return "limit"
    return "nested" if found else None

def describe_layers(url, keep_affiliate=False):
    """Return hostnames and recognized tracker names, not query values."""
    if parse_web_url(url) is None:
        return []
    pending = deque([(url, 0)])
    seen = set()
    layers = []
    budget = 96
    while pending and budget and len(layers) < 4:
        current, depth = pending.popleft()
        if current in seen:
            continue
        seen.add(current)
        parts = parse_web_url(current)
        names = set(analyze(current, keep_affiliate=keep_affiliate).removed)
        destinations = set()
        for field in parts.query.split("&", budget):
            if not budget:
                break
            budget -= 1
            if depth < 3:
                _, sep, value = field.partition("=")
                child = nested_value(value) if sep else None
                if child:
                    key = query_name(field)
                    if key in ("url", "redirect", "redirect_url", "redirect_uri", "destination", "target", "next", "continue", "u", "q"):
                        destinations.add(key)
                    pending.append((child, depth + 1))
        layers.append((depth, parts.hostname[:80], sorted(names), sorted(destinations)))
    return layers


# A link inside message text: Discord's <...> (no preview), markdown [label](link), ||spoiler||, or bare.
_LINK_IN_TEXT = re.compile(r'https?://[^\s<>"`|]+', re.I)
_TRAILING = '.,;:!?\'"*_~'
MAX_LINKS_PER_MESSAGE = 5


def _trim_link(link):
    """Drop punctuation that ends the sentence rather than the link: a final period, or a ) or ] the link did not open."""
    while link:
        last = link[-1]
        if last in _TRAILING:
            link = link[:-1]
        elif last == ')' and link.count('(') < link.count(')'):
            link = link[:-1]
        elif last == ']' and link.count('[') < link.count(']'):
            link = link[:-1]
        else:
            break
    return link


def _link_spans(text):
    """Each web link in message text as (start, end, link), in order, repeats included."""
    for match in _LINK_IN_TEXT.finditer(text or ''):
        link = match.group(0)
        start = match.start()
        # Markdown [label](link): the link ends at the ) that closes the (.
        if start >= 2 and text[start - 2:start] == '](':
            depth, end = 1, 0
            for end, char in enumerate(link):
                if char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                    if depth == 0:
                        link = link[:end]
                        break
        link = _trim_link(link)
        if parse_web_url(link) is not None:
            yield start, start + len(link), link


def extract_links(text, limit=MAX_LINKS_PER_MESSAGE):
    """Web links in message text, in order and without duplicates, at most `limit` of them (None: all). Text only."""
    found = []
    for _, _, link in _link_spans(text):
        if link not in found:
            found.append(link)
        if limit is not None and len(found) >= limit:
            break
    return found


def replace_links(text, mapping, *, wrap=False):
    """The text with every occurrence of each link in `mapping` swapped for its value, found the same way
    extract_links finds links, so a link that only starts another link is never touched. With wrap, a
    swapped link not already inside <...> is put in <...>, which tells Discord to show no preview for it."""
    out, position = [], 0
    for start, end, link in _link_spans(text):
        if link in mapping:
            out.append(text[position:start])
            bracketed = start > 0 and text[start - 1] == '<' and text[end:end + 1] == '>'
            out.append(f'<{mapping[link]}>' if wrap and not bracketed else mapping[link])
            position = end
    out.append((text or '')[position:])
    return ''.join(out)


def only_links(text):
    """True when the text is nothing but links (each may sit in <...>, ||...|| or punctuation), no words."""
    rest = _LINK_IN_TEXT.sub(' ', text or '')
    return bool(_LINK_IN_TEXT.search(text or '')) and not re.sub(r'[\s<>()\[\]|*_~.,;:!?"\'`]', '', rest)
