"""Regression tests for the two findings of the Dec 17 live check of rc.11.

1. Automatic replied under an eBay listing post instead of replacing it, and logged "lacks Manage Messages"
   although the bot had it: eBay's `hash` field was taken for a signature by the repost check.
2. The /cleanlink "More information" and /linkinfo text was too technical for members.
"""
import contextlib
import csv
import io
import re
import unittest
from pathlib import Path

from cleaner import clean_url, has_access_fields
from pilot import MORE_INFORMATION, deployment_information, unsafe_to_repost
from test_pilot import replaceable
from testing_support import OfflineClientTestCase, command

LIVE_EBAY = ('https://www.ebay.com/itm/187623841750?_skw=starter+bushings&itmmeta=01M9CFPZHZXPB80PPH0YNK4HZY'
             '&hash=item2baf409fd6:g:dSoAAeSwt~pq~d0n&itmprp=enc%3AsXXTx%2F7IVrOONXvRYbXp2VmUmo4pkq5lV1BTOcrQKzB0q'
             '%2Fr7pBZOjCW8KKLh5g5nytcdKlYaGgLTmIvGmxL9fsWIzS7365i5Tk7LFrO33YVgSmqykXOcXXjwKwG3DitUWNJLmrH9ODWQJu'
             'vdre7qhO2kponDgmSBeQyy4nfrovOy3bGSxq%2FY%3D%3D%7Ctkp%3ABk9SR6-Eg1oQn')
CLEAN_EBAY = 'https://www.ebay.com/itm/187623841750'


def corpus_ebay_listings():
    path = Path(__file__).with_name('LINK-CORPUS.tsv')
    with path.open(encoding='utf-8', newline='') as handle:
        rows = [r for r in csv.reader(handle, delimiter='\t') if len(r) >= 3]
    return [(url, expected) for _, url, expected, *rest in rows
            if re.match(r'https://(www|m)\.ebay\.[a-z.]+/itm/\S+$', url, re.I)
            and '&amp;' not in url and '\\n' not in url]


class AutomaticEbayRepost(OfflineClientTestCase):
    async def deliver(self, msg):
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await client.on_message(msg)
        return out.getvalue()

    async def test_live_ebay_post_is_replaced_with_the_expected_text(self):
        msg = replaceable(LIVE_EBAY)
        msg.author.mention = '<@555>'
        log = await self.deliver(msg)
        self.assertEqual(msg.channel.send.await_args.args[0], f'Cleaned link from <@555>: <{CLEAN_EBAY}>')
        msg.delete.assert_awaited_once()
        msg.reply.assert_not_called()
        self.assertEqual(log, '')

    async def test_every_corpus_ebay_listing_is_replaced_not_replied_to(self):
        self.assertGreaterEqual(len(corpus_ebay_listings()), 10)
        for url, expected in corpus_ebay_listings():
            with self.subTest(url=url[:60]):
                self.assertFalse(unsafe_to_repost(replaceable(url)))
                self.assertEqual(clean_url(url), expected)
                msg = replaceable(url)
                await self.deliver(msg)
                msg.delete.assert_awaited_once()
                self.assertIn(f'<{expected}>', msg.channel.send.await_args.args[0])

    async def test_missing_manage_messages_is_the_logged_reason(self):
        msg = replaceable(LIVE_EBAY, manage=False)
        log = await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.reply.assert_awaited_once()
        self.assertIn('lacks Manage Messages', log)
        self.assertNotIn('ebay', log.lower())

    async def test_access_link_fallback_never_blames_manage_messages(self):
        msg = replaceable(f'{LIVE_EBAY} and https://example.com/reset?token=abc123secret')
        log = await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.reply.assert_awaited_once()
        self.assertIn('may grant access', log)
        self.assertNotIn('Manage Messages', log)
        self.assertNotIn('abc123secret', log)

    async def test_too_long_fallback_names_its_reason(self):
        msg = replaceable('x' * 1990 + ' https://example.com/?utm_source=a')
        log = await self.deliver(msg)
        msg.delete.assert_not_called()
        self.assertIn('too long to repost', log)
        self.assertNotIn('Manage Messages', log)

    async def test_files_fallback_logs_nothing_misleading(self):
        msg = replaceable(LIVE_EBAY, attachments=[object()])
        log = await self.deliver(msg)
        msg.delete.assert_not_called()
        self.assertNotIn('Manage Messages', log)


class AccessFieldException(unittest.TestCase):
    def test_site_tracking_field_is_not_a_signature_on_that_site_only(self):
        self.assertFalse(has_access_fields(LIVE_EBAY))
        self.assertFalse(has_access_fields('https://www.ebay.co.uk/itm/1?hash=item1:g:x'))
        # A generic hash elsewhere still counts, and its link is left whole.
        self.assertTrue(has_access_fields('https://example.com/file?hash=abc'))
        self.assertEqual(clean_url('https://example.com/file?hash=abc&utm_source=x'),
                         'https://example.com/file?hash=abc&utm_source=x')
        # Other signature names on eBay, fragment fields and credentials still count.
        self.assertTrue(has_access_fields('https://www.ebay.com/itm/1?token=x'))
        self.assertTrue(has_access_fields('https://www.ebay.com/itm/1#hash=x'))
        self.assertTrue(has_access_fields('https://www.ebay.com/itm/1?hash=a&sig=b'))


JARGON = ('intent', 'metadata', 'eviction', 'capacity', 'clearurls', 'adguard', 'operator', 'listener',
          'interaction', 'ephemeral', 'payload', 'retention', 'credential', 'https', 'url', 'opt-in')


class PlainHelpText(OfflineClientTestCase):
    def test_no_jargon(self):
        lower = MORE_INFORMATION.lower()
        for word in JARGON:
            with self.subTest(word=word):
                self.assertNotIn(word, lower)

    def test_covers_what_a_member_needs(self):
        for topic in ('What this bot does', 'Who sees the result', 'What it keeps', '15 minutes',
                      'private:True', '/linksource', 'deletes your post', 'never opens'):
            with self.subTest(topic=topic):
                self.assertIn(topic, MORE_INFORMATION)

    def test_short_sentences_and_one_message(self):
        self.assertLessEqual(len(deployment_information(True)), 2000)
        self.assertEqual(deployment_information(False), deployment_information(True))
        text = re.sub(r'\*\*[^*]+\*\*', '', MORE_INFORMATION)
        for sentence in re.split(r'(?<=[.!?])\s+|\n+', text):
            with self.subTest(sentence=sentence[:40]):
                self.assertLessEqual(len(sentence.split()), 22)

    def test_command_descriptions_are_plain(self):
        client = self.make_client(1, 2)
        cmd = command(client)
        texts = [cmd.description] + [p.description for p in cmd.parameters]
        texts.append(client._connection._command_tree.get_command(
            'linkinfo', guild=__import__('discord').Object(id=1)).description)
        for text in texts:
            with self.subTest(text=text):
                self.assertLessEqual(len(text), 100)
                for word in JARGON + ('public by default', 'nyt'):
                    self.assertNotIn(word, text.lower())


if __name__ == '__main__':
    unittest.main()
