"""The maintained rule sets (ClearURLs, AdGuard) and the strip-unknown default, on real-world link shapes.

Standard library only. Every value below is made up; nothing is opened, fetched or resolved.
"""
import hashlib
import json
from pathlib import Path
import re
import unittest

from cleaner import analyze, clean_url, direct_alternative
from rulesets import ADGUARD_FILES, CLEARURLS_FILE, RULES_DIR, RULESETS

YAHOO = ('https://www.yahoo.com/news/politics/articles/trump-arch-construction-could-begin-124437908.html'
         '?guccounter=1&guce_referrer=aHR0cHM6Ly93d3cuZ29vZ2xlLmNvbS8&guce_referrer_sig=AQAAAKx')
YAHOO_CLEAN = 'https://www.yahoo.com/news/politics/articles/trump-arch-construction-could-begin-124437908.html'

REAL_WORLD = {
    # News
    YAHOO: YAHOO_CLEAN,
    'https://www.nytimes.com/2026/12/01/us/politics/budget.html?smid=nytcore-ios-share&referringSource=articleShare&sgrp=c-cb':
        'https://www.nytimes.com/2026/12/01/us/politics/budget.html',
    'https://www.cnn.com/2026/12/01/politics/budget-vote/index.html?cid=ios_app&iid=cnn_buildContentRecirc_end_recirc':
        'https://www.cnn.com/2026/12/01/politics/budget-vote/index.html',
    'https://www.bbc.co.uk/news/articles/c0abc123?at_medium=RSS&at_campaign=rss&xtor=AL-72':
        'https://www.bbc.co.uk/news/articles/c0abc123',
    'https://www.theguardian.com/world/2026/dec/01/story?CMP=Share_iOSApp_Other':
        'https://www.theguardian.com/world/2026/dec/01/story',
    'https://www.washingtonpost.com/politics/2026/12/01/story/?utm_campaign=wp_post_most&utm_medium=email&wpisrc=nl_most':
        'https://www.washingtonpost.com/politics/2026/12/01/story/',
    'https://apnews.com/article/abc123?utm_source=copy&utm_medium=share': 'https://apnews.com/article/abc123',
    'https://www.reuters.com/world/us/story-2026-12-01/?taid=6748abc&utm_campaign=trueAnthem':
        'https://www.reuters.com/world/us/story-2026-12-01/',
    # Shopping
    'https://www.amazon.com/dp/B0ABCDEFGH/ref=cm_sw_r_cp_api?_encoding=UTF8&psc=1&tag=deals-20':
        'https://www.amazon.com/dp/B0ABCDEFGH/',
    'https://www.amazon.com/s?k=usb+c+cable&crid=2X&sprefix=usb&ref=nb_sb_noss_1': 'https://www.amazon.com/s?k=usb+c+cable',
    'https://www.ebay.com/itm/123456789?_trkparms=amclksrc%3DITM&_trksid=p2047675&hash=item1:g:x':
        'https://www.ebay.com/itm/123456789',
    'https://www.walmart.com/ip/Some-Item/12345?athbdg=L1600&athcpid=abc&from=/search':
        'https://www.walmart.com/ip/Some-Item/12345',
    'https://www.aliexpress.com/item/1005001.html?spm=a2g0o.home&algo_pvid=abc&aff_fcid=x&gps-id=y':
        'https://www.aliexpress.com/item/1005001.html',
    'https://www.target.com/p/item/-/A-12345?preselect=678&clkid=abc&lnk=snav': 'https://www.target.com/p/item/-/A-12345',
    'https://www.etsy.com/listing/123/handmade-mug?ref=shop_home_active_1&ga_order=most_relevant&click_key=abc':
        'https://www.etsy.com/listing/123/handmade-mug',
    'https://www.bestbuy.com/site/tv/6500000.p?skuId=6500000&intl=nosplash&ref=212&loc=1':
        'https://www.bestbuy.com/site/tv/6500000.p?skuId=6500000',
    # Social and media
    'https://www.youtube.com/watch?v=dQw4w9WgXcQ&feature=youtu.be&si=AbC&pp=ygU': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
    'https://youtu.be/dQw4w9WgXcQ?si=AbC123&t=42': 'https://youtu.be/dQw4w9WgXcQ?t=42',
    'https://x.com/user/status/1863000000000000000?s=46&t=AbCdEf': 'https://x.com/user/status/1863000000000000000',
    'https://twitter.com/user/status/1?ref_src=twsrc%5Etfw&ref_url=x': 'https://twitter.com/user/status/1',
    'https://www.facebook.com/share/p/abc123/?mibextid=WC7FNe&rdid=xyz': 'https://www.facebook.com/share/p/abc123/',
    'https://www.instagram.com/reel/C1abc/?igsh=MWdz&utm_source=ig_web_copy_link': 'https://www.instagram.com/reel/C1abc/',
    'https://www.reddit.com/r/python/comments/abc/title/?share_id=xyz&utm_content=1&utm_medium=ios_app&utm_name=iossmf'
    '&utm_source=share&utm_term=1': 'https://www.reddit.com/r/python/comments/abc/title/',
    'https://www.tiktok.com/@user/video/7300000000000000000?is_from_webapp=1&sender_device=pc&_r=1&_t=8xyz':
        'https://www.tiktok.com/@user/video/7300000000000000000',
    'https://www.linkedin.com/posts/someone_activity-123-abc?utm_source=share&utm_medium=member_ios&rcm=ACoAA':
        'https://www.linkedin.com/posts/someone_activity-123-abc',
    'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=abc123': 'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC',
    # Search and maps: the search words stay
    'https://www.google.com/search?q=link+cleaner&sca_esv=abc&ei=xyz&ved=0ahU&uact=5&oq=link&gs_lp=Egx':
        'https://www.google.com/search?q=link+cleaner',
    'https://www.google.com/maps/place/Austin,+TX/@30.26,-97.74,11z/data=!3m1!4b1?entry=ttu&g_ep=EgoyMDI0':
        'https://www.google.com/maps/place/Austin,+TX/@30.26,-97.74,11z/data=!3m1!4b1',
    'https://www.bing.com/search?q=link+cleaner&form=QBLH&sp=-1&sc=8-4&qs=n&sk=&cvid=ABC': 'https://www.bing.com/search?q=link+cleaner',
    'https://duckduckgo.com/?q=link+cleaner': 'https://duckduckgo.com/?q=link+cleaner',
    # Newsletters and mail tools
    'https://example-shop.com/sale?utm_source=newsletter&utm_medium=email&utm_campaign=bf&mc_cid=abc&mc_eid=def':
        'https://example-shop.com/sale',
    'https://blog.example.com/post/how-to?_hsenc=p2AN&_hsmi=123&hsCtaTracking=abc': 'https://blog.example.com/post/how-to',
    'https://www.example.com/landing?mkt_tok=NzY0LV&utm_source=marketo': 'https://www.example.com/landing',
    'https://news.example.org/story?ck_subscriber_id=123&utm_source=convertkit': 'https://news.example.org/story',
    # Script pages keep their own fields; signed and access links stay whole
    'https://forum.example.com/viewtopic.php?t=12345&p=678&utm_source=x': 'https://forum.example.com/viewtopic.php?t=12345&p=678',
}
LEFT_WHOLE = (
    'https://bucket.s3.amazonaws.com/file.pdf?X-Amz-Signature=abc&X-Amz-Expires=300&utm_source=x',
    'https://us02web.zoom.us/j/123456789?pwd=abcDEF&utm_source=x',
    'https://example.com/download?token=abc&utm_source=x',
)


class ReportedLinkTests(unittest.TestCase):
    def test_reported_yahoo_link_loses_everything_after_the_question_mark(self):
        self.assertEqual(clean_url(YAHOO), YAHOO_CLEAN)
        result = analyze(YAHOO)
        self.assertEqual(result.removed, ['guccounter', 'guce_referrer', 'guce_referrer_sig'])
        self.assertEqual(result.unlisted, [])  # All three are named by the AdGuard list.


class RealWorldTableTests(unittest.TestCase):
    def test_real_world_links(self):
        for url, expected in REAL_WORLD.items():
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), expected)

    def test_signed_and_access_links_are_left_whole(self):
        for url in LEFT_WHOLE:
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)
                self.assertEqual(analyze(url).coverage, 'whole')

    def test_google_redirect_offers_the_clean_destination(self):
        wrapper = ('https://www.google.com/url?sa=t&rct=j&q=&esrc=s&source=web&cd=1'
                   '&url=https%3A%2F%2Fexample.org%2Fpage%3Futm_source%3Dgoogle&usg=AOv')
        cleaned = clean_url(wrapper)
        self.assertIn('url=https%3A%2F%2Fexample.org', cleaned)
        self.assertNotIn('usg=', cleaned)
        self.assertEqual(direct_alternative(cleaned), 'https://example.org/page')

    def test_unlisted_site_keeps_embedded_links_and_page_fields(self):
        url = 'https://out.example/go?url=https%3A%2F%2Fexample.org%2F&id=4&campaign=x'
        self.assertEqual(clean_url(url), 'https://out.example/go?url=https%3A%2F%2Fexample.org%2F&id=4')

    def test_affiliate_choice_still_applies_to_list_referral_fields(self):
        url = 'https://shop.example/item?ref=deals-site&color=red'
        self.assertEqual(clean_url(url), 'https://shop.example/item?color=red')
        self.assertEqual(clean_url(url, keep_affiliate=True), 'https://shop.example/item?ref=deals-site&color=red')

    def test_values_never_reach_the_result_names(self):
        result = analyze(YAHOO)
        self.assertNotIn('AQAAAKx', repr(result.removed + result.unlisted + result.providers))


class PinnedRuleFileTests(unittest.TestCase):
    def test_rule_files_match_the_recorded_checksums(self):
        sources = (RULES_DIR / 'SOURCES.md').read_text(encoding='utf-8')
        for path in (CLEARURLS_FILE, *ADGUARD_FILES):
            with self.subTest(file=path.name):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertIn(f'`{path.name}`', sources)
                self.assertIn(digest, sources)

    def test_licences_ship_with_the_rules(self):
        for name in ('LICENSE-ClearURLs-Rules.txt', 'LICENSE-AdGuardFilters.txt'):
            with self.subTest(file=name):
                self.assertGreater((RULES_DIR / name).stat().st_size, 1000)

    def test_lists_loaded_and_almost_everything_used(self):
        self.assertGreater(len(RULESETS.providers), 150)
        self.assertGreater(len(RULESETS.global_names), 200)
        self.assertGreater(len(RULESETS.domain_names), 400)
        self.assertIsNotNone(RULESETS.global_rules)
        self.assertIsNotNone(RULESETS.global_referral)

    def test_clearurls_file_is_the_published_format(self):
        data = json.loads(CLEARURLS_FILE.read_text(encoding='utf-8'))
        self.assertIn('globalRules', data['providers'])
        for spec in data['providers'].values():
            re.compile(spec['urlPattern'])  # Every provider pattern must stay usable.


class RefreshScriptTests(unittest.TestCase):
    """Offline checks of the maintainer's refresh script; nothing is downloaded here."""

    def test_current_files_pass_the_download_checks(self):
        import refresh_rules
        for name, *_ in refresh_rules.LISTS:
            with self.subTest(file=name):
                refresh_rules.check(name, (RULES_DIR / name).read_bytes())

    def test_adguard_reduction_keeps_only_plain_field_rules(self):
        import refresh_rules
        sample = ('! comment\n$removeparam=utm_x\n||shop.example^$removeparam=src\n'
                  '@@||shop.example^$removeparam=src\n$removeparam=/^re$/\n'
                  '$denyallow=a.example|b.example,removeparam=elq\n||x.example^$removeparam=a,domain=y\n')
        with self.assertRaises(ValueError):  # Far too few rules for the real list.
            refresh_rules.reduce_adguard([sample.encode()], 'now')
        text, kept, total = refresh_rules.reduce_adguard([sample.encode() * 1, ('\n'.join(
            f'$removeparam=p{i}' for i in range(600))).encode()], 'now')
        self.assertEqual(total, 606)
        self.assertEqual(kept, 603)
        self.assertNotIn('denyallow', text)
        self.assertNotIn('/^re$/', text)
        self.assertIn('Modified copy of the AdGuard URL Tracking filter', text)

    def test_wrong_or_truncated_downloads_are_rejected(self):
        import refresh_rules
        for name, body in (('clearurls-data.min.json', b'{"providers": {}}'),
                           ('adguard-specific.txt', b'! empty\n'),
                           ('LICENSE-AdGuardFilters.txt', b'<html>Not found</html>')):
            with self.subTest(file=name), self.assertRaises(ValueError):
                refresh_rules.check(name, body)
