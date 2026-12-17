"""Rule tests for the parts of cleaner.py the first rule suite did not cover.

Embedded-destination suggestions, layer descriptions, credential fields after '#', every blocked
credential name, and the nested-link work budget. Standard library only; no Discord objects.
"""
from urllib.parse import quote
import unittest

from cleaner import (BLOCKED_KEYS, describe_layers, direct_alternative, has_access_fields,
                     has_blocked_credentials, inspect_nested, single_embedded_destination)

SHOP = 'https://shop.example/item?id=7&utm_source=news'
WRAP = 'https://r.example.com/out?url='


class EmbeddedDestinationTests(unittest.TestCase):
    def test_single_destination_is_suggested_cleaned(self):
        url = WRAP + quote(SHOP, safe='')
        self.assertEqual(single_embedded_destination(url), SHOP)
        self.assertEqual(direct_alternative(url), 'https://shop.example/item?id=7')

    def test_every_destination_key_is_accepted(self):
        for key in ('url', 'redirect', 'redirect_url', 'destination', 'target', 'next', 'continue', 'u'):
            with self.subTest(key=key):
                url = f'https://r.example.com/out?{key}=' + quote(SHOP, safe='')
                self.assertEqual(single_embedded_destination(url), SHOP)

    def test_destination_under_another_key_is_not_suggested(self):
        self.assertIsNone(single_embedded_destination('https://r.example.com/out?ref=' + quote(SHOP, safe='')))

    def test_two_destinations_are_not_suggested(self):
        other = quote('https://b.example/', safe='')
        url = WRAP + quote(SHOP, safe='') + '&next=' + other
        self.assertIsNone(single_embedded_destination(url))
        self.assertIsNone(direct_alternative(url))

    def test_signed_wrapper_or_signed_destination_is_not_suggested(self):
        self.assertIsNone(single_embedded_destination(WRAP + quote(SHOP, safe='') + '&sig=abc'))
        signed_child = quote('https://shop.example/item?id=7&utm_source=x&signature=abc', safe='')
        self.assertIsNone(single_embedded_destination(WRAP + signed_child))

    def test_safety_wrapper_is_not_unwrapped(self):
        url = 'https://nam12.safelinks.protection.outlook.com/?url=' + quote(SHOP, safe='') + '&data=x'
        self.assertIsNone(single_embedded_destination(url))

    def test_destination_with_its_own_nested_link_is_not_suggested(self):
        deeper = quote('https://shop.example/go?url=' + quote('https://c.example/', safe=''), safe='')
        self.assertIsNone(single_embedded_destination(WRAP + deeper))

    def test_no_alternative_when_destination_is_already_clean(self):
        url = WRAP + quote('https://shop.example/item?id=7', safe='')
        self.assertEqual(single_embedded_destination(url), 'https://shop.example/item?id=7')
        self.assertIsNone(direct_alternative(url))

    def test_no_alternative_when_cleaned_destination_is_too_long(self):
        long_child = 'https://shop.example/item?id=' + 'x' * 1300 + '&utm_source=news'
        self.assertIsNone(direct_alternative(WRAP + quote(long_child, safe='')))

    def test_more_than_96_fields_is_not_inspected(self):
        url = WRAP + quote(SHOP, safe='') + ''.join(f'&f{i}=1' for i in range(96))
        self.assertIsNone(single_embedded_destination(url))


class DescribeLayersTests(unittest.TestCase):
    def test_reports_hosts_trackers_and_keys_but_never_values(self):
        url = 'https://r.example.com/out?utm_campaign=SECRETVALUE&url=' + quote(SHOP, safe='')
        layers = describe_layers(url)
        self.assertEqual(layers, [(0, 'r.example.com', ['utm_campaign'], ['url']),
                                  (1, 'shop.example', ['utm_source'], [])])
        self.assertNotIn('SECRETVALUE', repr(layers))
        self.assertNotIn('news', repr(layers))

    def test_stops_at_four_layers(self):
        url = 'https://e.example/'
        for host in ('d', 'c', 'b', 'a'):
            url = f'https://{host}.example/go?u=' + quote(url, safe='')
        self.assertEqual(len(describe_layers(url)), 4)

    def test_non_web_input_has_no_layers(self):
        self.assertEqual(describe_layers('ftp://example.com/file'), [])
        self.assertEqual(describe_layers('not a link'), [])


class FragmentCredentialTests(unittest.TestCase):
    def test_credential_fields_after_hash_are_blocked(self):
        for url in ('https://app.example/#access_token=abc', 'https://app.example/#id_token=abc&state=1',
                    'https://app.example/page#/callback?token=abc', 'https://app.example/#a=1;password=x'):
            with self.subTest(url=url):
                self.assertTrue(has_blocked_credentials(url))
                self.assertTrue(has_access_fields(url))

    def test_ordinary_fragments_are_not_blocked(self):
        for url in ('https://docs.example/guide#install', 'https://docs.example/#/settings/display',
                    'https://docs.example/page#section=2'):
            with self.subTest(url=url):
                self.assertFalse(has_blocked_credentials(url))


class BlockedNameListTests(unittest.TestCase):
    def test_every_blocked_name_is_blocked_in_query_and_fragment(self):
        expected = set('token accesstoken idtoken refreshtoken password passwd credential credentials '
                       'session sessionid sessionkey sessiontoken reset resettoken passwordreset '
                       'passwordresettoken resetpasswordtoken resetcode logintoken logincode authtoken '
                       'authorizationtoken auth authorization authcode authenticationcode apikey jwt sso '
                       'ssotoken ticket'.split())
        self.assertEqual(BLOCKED_KEYS, expected, 'changing the blocked list must be deliberate')
        for key in sorted(BLOCKED_KEYS):
            with self.subTest(key=key):
                self.assertTrue(has_blocked_credentials(f'https://example.com/p?keep=1&{key}=x'))
                self.assertTrue(has_blocked_credentials(f'https://example.com/p#{key}=x'))

    def test_separator_and_case_variants_are_blocked(self):
        for name in ('Session_ID', 'reset-token', 'API_KEY', 'Refresh-Token', 'oauth_verifier', 'OAuthToken'):
            with self.subTest(name=name):
                self.assertTrue(has_blocked_credentials(f'https://example.com/p?{name}=x'))


class NestedBudgetTests(unittest.TestCase):
    def test_exhausted_budget_reports_limit_not_clean(self):
        url = 'https://example.com/p?' + '&'.join(f'f{i}=1' for i in range(120))
        self.assertEqual(inspect_nested(url), 'limit')

    def test_small_query_without_links_is_clean(self):
        self.assertIsNone(inspect_nested('https://example.com/p?a=1&b=2'))

    def test_tracker_hidden_after_the_budget_is_not_called_clean(self):
        tail = 'next=' + quote(SHOP, safe='')
        url = 'https://example.com/p?' + '&'.join(f'f{i}=1' for i in range(100)) + '&' + tail
        self.assertEqual(inspect_nested(url), 'limit')


if __name__ == '__main__':
    unittest.main()
