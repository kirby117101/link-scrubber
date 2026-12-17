"""Rule-by-rule checks of the URL cleaner. Standard library only: runs without discord.py.

Every tracker the bot claims to remove, and every access field it claims to protect, has its own
assertion here, so a change to the lists in cleaner.py cannot silently drop one.
"""
import csv
from pathlib import Path
import unittest

from cleaner import (KEEP_UNKNOWN, SENSITIVE, TRACKERS, analyze, clean_url, has_access_fields,
                     has_blocked_credentials, inspect_nested, is_safety_wrapper, known_tracker)

BASE = 'https://example.org/article'


class TrackerListTests(unittest.TestCase):
    def test_every_listed_tracker_is_removed_alone(self):
        for name in sorted(TRACKERS):
            with self.subTest(tracker=name):
                self.assertEqual(clean_url(f'{BASE}?{name}=demo'), BASE)

    def test_every_listed_tracker_is_removed_beside_a_kept_field(self):
        for name in sorted(TRACKERS):
            with self.subTest(tracker=name):
                self.assertEqual(clean_url(f'{BASE}?id=7&{name}=demo&lang=en'), f'{BASE}?id=7&lang=en')

    def test_tracker_names_match_case_insensitively_and_when_percent_encoded(self):
        self.assertEqual(clean_url(f'{BASE}?FBCLID=demo&id=7'), f'{BASE}?id=7')
        self.assertEqual(clean_url(f'{BASE}?%67clid=demo&id=7'), f'{BASE}?id=7')

    def test_fragment_is_kept(self):
        self.assertEqual(clean_url(f'{BASE}?gclid=demo#section-2'), f'{BASE}#section-2')

    def test_lookalike_names_are_not_listed_trackers(self):
        # Not named by any list: kept where unknown fields are kept (a script page), and reported as
        # unlisted, not as a list match, where they are removed.
        for name in ('xgclid', 'fbclid_', 'source', 'medium', 'campaign'):
            with self.subTest(field=name):
                self.assertFalse(known_tracker('example.org', f'{name}=demo'))
                url = f'https://example.org/view.php?{name}=demo'
                self.assertEqual(clean_url(url), url)
                self.assertEqual(analyze(f'{BASE}?{name}=demo').unlisted, [name])


class FunctionalAndGiftLinkTests(unittest.TestCase):
    def test_functional_parameters_are_preserved_in_order_on_listed_sites(self):
        url = 'https://www.youtube.com/watch?v=abc&t=42&list=PL1&index=3'
        self.assertEqual(clean_url(url), url)
        self.assertEqual(clean_url(url + '&utm_source=demo&si=x'), url)

    def test_unlisted_sites_keep_only_common_page_fields_in_order(self):
        url = 'https://video.example.org/watch?v=abc&t=42&list=PL1&index=3&ref=chapter&q=blue%20moon'
        self.assertEqual(clean_url(url), 'https://video.example.org/watch?v=abc&q=blue%20moon')
        self.assertTrue({'q', 'id', 'page', 'v', 'lang'} <= KEEP_UNKNOWN)
        # Added in rc.9 after Muse's review: filter and listing fields that pick what a page shows.
        self.assertTrue({'tag', 'category', 'cat', 'color', 'author', 'format', 'type'} <= KEEP_UNKNOWN)
        self.assertEqual(clean_url('https://blog.example/posts?tag=python&utm_source=x&mc_eid=1'),
                         'https://blog.example/posts?tag=python')
        self.assertEqual(clean_url('https://shop.example/list?cat=3&color=red&format=pdf&sid=99'),
                         'https://shop.example/list?cat=3&color=red&format=pdf')

    def test_duplicate_functional_keys_survive(self):
        self.assertEqual(clean_url(f'{BASE}?id=a&utm_id=1&id=b'), f'{BASE}?id=a&id=b')

    def test_nyt_gift_code_is_kept_and_nyt_share_marker_removed(self):
        url = 'https://www.nytimes.com/2026/01/01/x.html?unlocked_article_code=DEMO&smid=nytcore-ios-share'
        self.assertEqual(clean_url(url), 'https://www.nytimes.com/2026/01/01/x.html?unlocked_article_code=DEMO')

    def test_nyt_gift_is_shareable_only_when_https_official_and_single(self):
        ok = 'https://www.nytimes.com/x?unlocked_article_code=DEMO'
        self.assertFalse(has_access_fields(ok, allow_nyt_gift=True))
        self.assertTrue(has_access_fields(ok))  # Without the gift allowance it stays private.
        for url in ('http://www.nytimes.com/x?unlocked_article_code=DEMO',
                    'https://nytimes.example.org/x?unlocked_article_code=DEMO',
                    'https://www.nytimes.com/x?unlocked_article_code=A&unlocked_article_code=B',
                    'https://www.nytimes.com/x?unlocked_article_code='):
            with self.subTest(url=url):
                self.assertTrue(has_access_fields(url, allow_nyt_gift=True))

    def test_smid_is_a_listed_tracker_only_on_nyt(self):
        self.assertEqual(clean_url('https://www.nytimes.com/x?smid=other-value'), 'https://www.nytimes.com/x')
        self.assertFalse(known_tracker('example.com', 'smid=nytcore-ios-share'))
        url = 'https://example.com/x.php?smid=nytcore-ios-share'
        self.assertEqual(clean_url(url), url)


class ProtectedLinkTests(unittest.TestCase):
    def test_every_sensitive_field_stops_any_rewrite(self):
        for name in sorted(SENSITIVE):
            with self.subTest(field=name):
                url = f'{BASE}?{name}=fake&utm_source=demo'
                self.assertEqual(clean_url(url), url)
                self.assertTrue(has_access_fields(url))

    def test_cloud_signature_prefixes_stop_any_rewrite(self):
        for name in ('X-Amz-Signature', 'x-goog-signature', 'oauth_token'):
            with self.subTest(field=name):
                url = f'{BASE}?{name}=fake&fbclid=demo'
                self.assertEqual(clean_url(url), url)

    def test_login_reset_and_session_links_are_blocked(self):
        for url in ('https://example.org/reset-password?id=1',
                    'https://example.org/login?next=/home',
                    'https://example.org/app#/page?reset_token=fake',
                    'https://example.org/x?session_id=fake',
                    'https://example.org/x?Refresh-Token=fake'):
            with self.subTest(url=url):
                self.assertTrue(has_blocked_credentials(url))

    def test_ordinary_articles_are_not_blocked(self):
        for url in ('https://example.org/news/how-to-reset-your-router',
                    'https://example.org/blog/logins-explained?utm_source=demo'):
            with self.subTest(url=url):
                self.assertFalse(has_blocked_credentials(url))

    def test_safe_links_wrapper_is_never_rewritten(self):
        url = 'https://nam02.safelinks.protection.outlook.com/?url=https%3A%2F%2Fexample.org%2F%3Futm_source%3Dx&data=y'
        self.assertTrue(is_safety_wrapper(url))
        self.assertEqual(clean_url(url), url)


class NestedAndMalformedTests(unittest.TestCase):
    def test_nested_tracked_destination_is_flagged_not_rewritten(self):
        url = 'https://redirect.example.com/out?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3Ddemo'
        self.assertEqual(clean_url(url), url)
        self.assertEqual(inspect_nested(url), 'tracked')

    def test_nested_untracked_destination_is_noted(self):
        self.assertEqual(inspect_nested('https://r.example.com/?u=https%3A%2F%2Fexample.org%2F'), 'nested')

    def test_non_web_and_malformed_inputs_are_returned_unchanged(self):
        for url in ('ftp://example.org/?utm_source=x', 'javascript:alert(1)?utm_source=x',
                    'https://user@example.org/?utm_source=x', 'https://example.org:99999/?gclid=x',
                    'https://example.org/a b?gclid=x', 'not a url', ''):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)


class FixtureTableTests(unittest.TestCase):
    def test_twenty_published_cases_without_discord(self):
        table = Path(__file__).with_name('TRACKING-TEST-CASES.tsv')
        rows = list(csv.reader(table.read_text(encoding='utf-8').splitlines(), delimiter='\t'))
        self.assertEqual(len(rows), 20)
        for label, given, expected in rows:
            with self.subTest(case=label):
                self.assertEqual(clean_url(given), expected)


if __name__ == '__main__':
    unittest.main()


class ReplaceLinksTests(unittest.TestCase):
    def test_every_occurrence_and_only_whole_links(self):
        from cleaner import replace_links
        text = ('<https://a.example/?x=1> and [label](https://a.example/?x=1) then '
                'https://a.example/?x=1&y=2 and https://a.example/?x=1.')
        self.assertEqual(replace_links(text, {'https://a.example/?x=1': 'https://a.example/'}),
                         '<https://a.example/> and [label](https://a.example/) then '
                         'https://a.example/?x=1&y=2 and https://a.example/.')

    def test_extract_links_without_a_limit(self):
        from cleaner import extract_links
        text = ' '.join(f'https://e{i}.example/' for i in range(8))
        self.assertEqual(len(extract_links(text)), 5)
        self.assertEqual(len(extract_links(text, limit=None)), 8)
