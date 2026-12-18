"""Affiliate and referral tags: removed by default, kept only when a server manager chooses to.

Standard library and offline Discord fakes only; nothing contacts Discord or opens a link.
"""
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace as O
import unittest

import discord

from cleaner import affiliate_names, clean_url, describe_layers, is_affiliate, site_rule
from pilot import AFFILIATE_NOTE, details_text
from policy import PolicyStore
from testing_support import OfflineClientTestCase, command, interaction

PRODUCT = 'https://www.amazon.com/Some-Kettle/dp/B0ABCDEFGH/ref=sr_1_1?tag=reviewsite-20&linkCode=ll1&ascsubtag=x9&th=1&qid=5'
PRODUCT_CLEAN = 'https://www.amazon.com/Some-Kettle/dp/B0ABCDEFGH/'
PRODUCT_KEPT = 'https://www.amazon.com/Some-Kettle/dp/B0ABCDEFGH/?tag=reviewsite-20&linkCode=ll1&ascsubtag=x9'


class CleaningTests(unittest.TestCase):
    def test_removed_by_default(self):
        self.assertEqual(clean_url(PRODUCT), PRODUCT_CLEAN)
        self.assertEqual(clean_url('https://www.amazon.com/s?k=kettle&tag=reviewsite-20&ref=nb_sb'),
                         'https://www.amazon.com/s?k=kettle')
        self.assertEqual(clean_url('https://www.ebay.com/itm/123?mkcid=1&mkrid=711-53200-19255-0&campid=533&toolid=10001&mkevt=1&var=2'),
                         'https://www.ebay.com/itm/123?var=2')
        self.assertEqual(clean_url('https://shop.example/p/1?irclickid=abc&cjevent=d&awc=e&sscid=f&variant=m'),
                         'https://shop.example/p/1?variant=m')

    def test_kept_when_the_server_chooses(self):
        self.assertEqual(clean_url(PRODUCT, keep_affiliate=True), PRODUCT_KEPT)
        self.assertEqual(clean_url('https://www.amazon.com/s?k=kettle&tag=reviewsite-20&ref=nb_sb', keep_affiliate=True),
                         'https://www.amazon.com/s?k=kettle&tag=reviewsite-20')
        self.assertEqual(clean_url('https://shop.example/p/1?irclickid=abc&utm_source=x', keep_affiliate=True),
                         'https://shop.example/p/1?irclickid=abc')
        # Ordinary trackers still go; a link that is only product plus tag is already clean.
        self.assertEqual(clean_url('https://www.amazon.com/dp/B0ABCDEFGH?tag=a-20', keep_affiliate=True),
                         'https://www.amazon.com/dp/B0ABCDEFGH?tag=a-20')

    def test_site_scoped_names_are_not_affiliate_elsewhere(self):
        # Elsewhere these are ordinary unknown fields: kept on a script page, never reported as affiliate.
        for url in ('https://blog.example/post.php?tag=python', 'https://example.org/list.php?campid=7&mkcid=1'):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)
                self.assertEqual(affiliate_names(url), [])
        self.assertFalse(is_affiliate('blog.example', 'tag=x'))
        self.assertFalse(is_affiliate('ebay.example', 'campid=1'))

    def test_signed_links_stay_whole(self):
        url = 'https://www.amazon.com/s?k=kettle&tag=a-20&X-Amz-Signature=abc'
        self.assertEqual(clean_url(url), url)

    def test_names_never_values(self):
        self.assertEqual(affiliate_names(PRODUCT), ['ascsubtag', 'linkcode', 'tag'])
        self.assertNotIn('reviewsite', ' '.join(affiliate_names(PRODUCT)))
        self.assertEqual(affiliate_names('https://example.com/?id=1'), [])

    def test_breakdown_explains_and_respects_the_setting(self):
        removed = details_text(PRODUCT, PRODUCT_CLEAN, True)
        self.assertIn('Affiliate fields removed: ascsubtag, linkcode, tag.', removed)
        self.assertIn(AFFILIATE_NOTE, removed)
        self.assertIn('keep_affiliate:True', removed)
        kept = details_text(PRODUCT, PRODUCT_KEPT, True, keep_affiliate=True)
        self.assertIn("Affiliate fields kept by this server's setting: ascsubtag, linkcode, tag.", kept)
        self.assertNotIn(AFFILIATE_NOTE, kept)
        self.assertIn('and the affiliate fields', site_rule(PRODUCT, keep_affiliate=True))
        tracked = describe_layers(PRODUCT, keep_affiliate=True)[0][2]
        self.assertNotIn('tag', tracked)
        self.assertIn('qid', tracked)
        self.assertNotIn('Affiliate', details_text('https://example.com/a?utm_source=x', '', True))


class PolicyTests(unittest.TestCase):
    def test_defaults_off_and_round_trips(self):
        store = PolicyStore()
        try:
            store.seed(1, 2)
            self.assertFalse(store.get(1).keep_affiliate)
            self.assertTrue(store.configure(1, 'slash', [2], False, True).keep_affiliate)
            self.assertTrue(store.get(1).keep_affiliate)
            with self.assertRaises(ValueError):
                store.configure(1, 'slash', [2], False, 1)
        finally:
            store.close()

    def test_rc4_database_is_upgraded_in_place(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'policy.sqlite3'
            old = sqlite3.connect(path)
            with old:
                old.execute('CREATE TABLE guild_policy (guild_id INTEGER PRIMARY KEY, mode TEXT NOT NULL, channels TEXT NOT NULL, '
                            'private_preview INTEGER NOT NULL, revision INTEGER NOT NULL)')
                old.execute("INSERT INTO guild_policy VALUES (1, 'slash', '[2]', 1, 4)")
            old.close()
            store = PolicyStore(str(path))
            try:
                policy = store.get(1)
                self.assertEqual((policy.mode, policy.channels, policy.private_preview, policy.revision, policy.keep_affiliate),
                                 ('slash', (2,), True, 4, False))
            finally:
                store.close()


class CommandTests(OfflineClientTestCase):
    async def test_linkpolicy_sets_and_preserves_the_choice(self):
        client = self.make_client(1, 2)
        cmd = command(client, 'linkpolicy')
        channel = O(id=2, guild=O(id=1), type=discord.ChannelType.text)
        it = interaction(manager=True)
        await cmd.callback(it, 'slash', channel, None, True)
        self.assertTrue(client.runtime.store.get(1).keep_affiliate)
        self.assertIn('Affiliate tags: kept', it.response.send_message.await_args.args[0])
        await cmd.callback(interaction(manager=True), 'slash', channel)  # Omitted: unchanged.
        self.assertTrue(client.runtime.store.get(1).keep_affiliate)
        await cmd.callback(interaction(manager=True), 'slash', channel, None, False)
        self.assertFalse(client.runtime.store.get(1).keep_affiliate)
        denied = interaction()
        await cmd.callback(denied, 'slash', channel, None, True)
        self.assertFalse(client.runtime.store.get(1).keep_affiliate)

    async def test_turning_back_on_after_off_without_naming_a_channel(self):
        # Live bug: Off, then /linkpolicy mode:Manual with no channel gave "could not be changed safely".
        client = self.make_client(1, 2)
        cmd = command(client, 'linkpolicy')
        await cmd.callback(interaction(manager=True), 'off')
        self.assertEqual(client.runtime.store.get(1).mode, 'off')
        it = interaction(manager=True, channel=7)
        it.channel.type = discord.ChannelType.text
        await cmd.callback(it, 'slash')
        policy = client.runtime.store.get(1)
        self.assertEqual((policy.mode, policy.channels), ('slash', (7,)))
        self.assertIn('Server policy saved: Manual', it.response.send_message.await_args.args[0])

    async def test_no_usable_channel_asks_for_one_and_changes_nothing(self):
        client = self.make_client(1, 2)
        cmd = command(client, 'linkpolicy')
        await cmd.callback(interaction(manager=True), 'off')
        it = interaction(manager=True)  # The test channel has no type: not a usable text channel.
        await cmd.callback(it, 'slash')
        self.assertEqual(client.runtime.store.get(1).mode, 'off')
        self.assertIn('Pick a channel', it.response.send_message.await_args.args[0])

    async def test_linkstatus_names_no_single_site_and_says_how_to_turn_on(self):
        client = self.make_client(1, 2)
        await command(client, 'linkpolicy').callback(interaction(manager=True), 'off')
        it = interaction()
        await command(client, 'linkstatus').callback(it)
        text = it.response.send_message.await_args.args[0]
        self.assertNotIn('NYT', text)
        self.assertIn('Mode: Off', text)
        self.assertIn('/linkpolicy mode:Manual', text)

    async def test_cleanlink_follows_the_server_setting(self):
        client = self.make_client(1, 2)
        cleanlink = command(client, 'cleanlink')
        it = interaction()
        await cleanlink.callback(it, PRODUCT)
        self.assertEqual(it.channel.send.await_args.args[0], f'Cleaned link from <@5>: <{PRODUCT_CLEAN}>')
        client.runtime.store.configure(1, 'slash', [2], False, True)
        it = interaction()
        await cleanlink.callback(it, PRODUCT)
        self.assertEqual(it.channel.send.await_args.args[0], f'Cleaned link from <@5>: <{PRODUCT_KEPT}>')

    async def test_linkstatus_shows_the_setting(self):
        client = self.make_client(1, 2)
        it = interaction()
        await command(client, 'linkstatus').callback(it)
        self.assertIn('Affiliate tags: removed.', it.response.send_message.await_args.args[0])


if __name__ == '__main__':
    unittest.main()
