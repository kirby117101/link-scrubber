"""The real-world link corpus (LINK-CORPUS.tsv): every row must give exactly the expected result.

The links are shaped like the share and marketing links people paste (eBay, Amazon, shops, social apps,
news, mail tools), with made-up values. Nothing is opened, fetched or resolved.
"""
from pathlib import Path
import re
import unittest

from cleaner import (clean_url, direct_alternative, extract_links, has_blocked_credentials, inspect_nested,
                     known_tracker, only_links, parse_web_url, query_name)

CORPUS = Path(__file__).with_name('LINK-CORPUS.tsv')

# Names from Brave's query filter list and Firefox's query stripping list (checked 2026-12-09) that are
# tracking on every site. Site-scoped ones (si, igsh, ref_src, ref_url) are tested on their own sites.
BRAVE_AND_FIREFOX = ('__hsfp __hssc __hstc __s _bhlid _branch_match_id _branch_referrer _gl _hsenc _openstat '
                     'at_recipient_id at_recipient_list bbeml bsft_clkid bsft_uid dclid et_rid fb_action_ids '
                     'fbclid gclid guce_referrer guce_referrer_sig hsCtaTracking igshid irclickid mc_eid '
                     'ml_subscriber ml_subscriber_hash msclkid mtm_cid oft_c oft_ck oft_d oft_id oft_ids oft_k '
                     'oft_lk oft_sk oly_anon_id oly_enc_id pk_cid rb_clickid s_cid sc_customer sc_eh sc_uid '
                     'sfmc_activityid sfmc_id sms_click sms_source sms_uph srsltid ss_email_id syclid ttclid twclid '
                     'unicorn_click_id vero_conv vero_id vgo_ee wbraid wickedid yclid ymclid ysclid mkt_tok').split()

# Long values that are allowed to stay: they open the page someone shared (gift, shared file, friend link)
# or pick the content (a playlist, a post).
LONG_VALUE_ALLOWED = frozenset('unlocked_article_code resourcekey rlkey pwapi_token sk gift story_fbid list '
                               'goods_id sku_id searchquerystate query_place_id'.split())
OPAQUE = re.compile(r'[A-Za-z0-9%._~:=!-]{24,}')


def offered(url):
    """What /cleanlink offers for one link: the cleaned link, or the clean destination read from a wrapper."""
    cleaned = clean_url(url)
    nested = 'limit' if inspect_nested(url) == 'limit' else inspect_nested(cleaned)
    if nested:
        return direct_alternative(cleaned) or cleaned
    return cleaned


def rows():
    for number, line in enumerate(CORPUS.read_text(encoding='utf-8').splitlines(), 1):
        if line.startswith('#') or not line.strip():
            continue
        site, text, expected = line.split('\t')
        yield number, site, text.replace('\\n', '\n'), expected


def long_opaque_fields(link):
    """Names of fields whose values still look like a long tracking code (letters and digits, no words)."""
    parts = parse_web_url(link)
    flagged = []
    for field in parts.query.split('&') + parts.fragment.split('&'):
        name, _, value = field.partition('=')
        if OPAQUE.fullmatch(value) and re.search('[0-9]', value) and re.search('[A-Za-z]', value) \
                and query_name(name) not in LONG_VALUE_ALLOWED:
            flagged.append(query_name(name))
    return flagged


class LinkCorpusTests(unittest.TestCase):
    def test_corpus_is_large_and_covers_the_common_sites(self):
        sites = {site for _, site, _, _ in rows()}
        self.assertGreaterEqual(sum(1 for _ in rows()), 150)
        for site in ('eBay', 'Amazon', 'Walmart', 'Target', 'Etsy', 'AliExpress', 'Temu', 'Best Buy', 'Google Search',
                     'YouTube', 'Spotify', 'Instagram', 'Facebook', 'TikTok', 'X', 'Reddit', 'LinkedIn',
                     'Mail and ads', 'Mail redirect', 'Wrapper', 'AMP', 'Fragment', 'Encoding', 'Keep', 'Message'):
            self.assertIn(site, sites)

    def test_every_link_gives_the_expected_result(self):
        for number, site, text, expected in rows():
            if site == 'Message':
                continue
            with self.subTest(line=number, site=site):
                self.assertEqual(offered(text), text if expected == 'same' else expected)

    def test_every_link_in_message_text_is_found_and_cleaned(self):
        for number, site, text, expected in rows():
            if site != 'Message':
                continue
            with self.subTest(line=number):
                self.assertEqual(' '.join(offered(link) for link in extract_links(text)), expected)

    def test_no_known_tracker_survives(self):
        for number, site, text, expected in rows():
            for link in (extract_links(text) if site == 'Message' else [text]):
                result = offered(link)
                if expected == 'same' or has_blocked_credentials(link):
                    continue
                parts = parse_web_url(result)
                with self.subTest(line=number, site=site):
                    left = [query_name(f) for f in parts.query.split('&') if f and known_tracker(parts.hostname, f, url=result)]
                    self.assertEqual(left, [])

    def test_no_long_tracking_code_survives(self):
        """The too-long check: a cleaned link may not keep a long opaque value unless it opens the shared page."""
        for number, site, text, expected in rows():
            if expected == 'same':
                continue  # Left whole on purpose: click-tracking redirects, signed and access links.
            for link in (extract_links(text) if site == 'Message' else [text]):
                with self.subTest(line=number, site=site):
                    self.assertEqual(long_opaque_fields(offered(link)), [])

    def test_the_long_code_check_catches_the_reported_ebay_failure(self):
        reported = ('https://www.ebay.com/itm/187623841750?_skw=starter+bushings&itmmeta=01M9CFPZHZXPB80PPH0YNK4HZY'
                    '&itmprp=enc%3AAQALAAAA0CHNgUiiE%2FjQhlDTaMiAde8V0%2BGD6C0nyEHCNtsdIGAP5vncjV%7Ctkp%3ABlBMULL524_LaA')
        self.assertEqual(long_opaque_fields(reported), ['itmmeta', 'itmprp'])
        self.assertEqual(clean_url(reported), 'https://www.ebay.com/itm/187623841750')

    def test_brave_and_firefox_list_names_are_removed_everywhere(self):
        for host in ('www.nytimes.com', 'www.example-news.com', 'shop.example.org'):
            for name in BRAVE_AND_FIREFOX:
                with self.subTest(host=host, name=name):
                    url = f'https://{host}/story?{name}=abc123&id=4'
                    self.assertEqual(clean_url(url), f'https://{host}/story?id=4')

    def test_site_scoped_names_only_on_their_sites(self):
        self.assertEqual(clean_url('https://youtu.be/dQw4w9WgXcQ?si=abc'), 'https://youtu.be/dQw4w9WgXcQ')
        self.assertEqual(clean_url('https://www.instagram.com/someone?igsh=abc'), 'https://www.instagram.com/someone')
        self.assertEqual(clean_url('https://twitter.com/a/status/1?ref_src=x&ref_url=y'), 'https://twitter.com/a/status/1')
        # Elsewhere si picks content (a page section, a search index), so a covered site keeps it.
        self.assertIn('si=2', clean_url('https://github.com/owner/repo/search?q=x&si=2'))

    def test_automatic_mode_only_answers_messages_that_are_just_links(self):
        self.assertTrue(only_links('<https://example.com/a?utm_source=x>'))
        self.assertTrue(only_links('https://a.example/1?utm_source=x\nhttps://b.example/2?fbclid=y'))
        self.assertTrue(only_links('||https://example.com/a?utm_source=x||'))
        self.assertFalse(only_links('Hi https://example.com/?gclid=1'))
        self.assertFalse(only_links('[label](https://example.com/?gclid=1)'))
        self.assertFalse(only_links('no link here'))

    def test_cleaning_twice_changes_nothing(self):
        for number, site, text, expected in rows():
            for link in (extract_links(text) if site == 'Message' else [text]):
                with self.subTest(line=number, site=site):
                    once = offered(link)
                    self.assertEqual(offered(once), once)

    def test_odd_input_never_raises(self):
        import random
        import string
        from cleaner import analyze, site_rule
        chars = string.ascii_letters + string.digits + "%&=?#/:;.-_~+!$'()*,[]@ <>|"
        pick = random.Random(20261209)
        for _ in range(3000):
            host = pick.choice(['www.ebay.com', 'www.amazon.de', 'x.com', 'docs.google.com', 'example.com',
                                'www.google.com', 'www.temu.com'])
            url = f'https://{host}/' + ''.join(pick.choice(chars) for _ in range(pick.randint(0, 80)))
            analyze(url)
            extract_links(url)
            site_rule(url)
            inspect_nested(url)

    def test_at_most_five_links_per_message(self):
        text = ' '.join(f'https://example.com/{n}?utm_source=x' for n in range(8))
        self.assertEqual(len(extract_links(text)), 5)


if __name__ == '__main__':
    unittest.main()
