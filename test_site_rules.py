"""Site rules (Amazon and common share links), the Post original choice and operator-allowed Automatic.

Standard library and offline Discord fakes only; nothing contacts Discord or opens a link.
"""
import unittest
from types import SimpleNamespace as O
from unittest.mock import AsyncMock

import discord

from cleaner import clean_url, describe_layers, site_rule
from testing_support import OfflineClientTestCase, interaction as fake_interaction

AMAZON_SHARE = ('https://www.amazon.com/Grand-Theft-Auto-VI-PlayStation-Playable/dp/B0H6K928WL/'
                'ref=sw_ttl_d_hl_attach_organic_patc?_encoding=UTF8&pd_rd_i=B0H6K928WL&pd_rd_w=twX8H'
                '&content-id=amzn1.sym.d4f65da9-3695-48a9-b471-654dcb52fcf8&pf_rd_p=d4f65da9-3695-48a9-b471-654dcb52fcf8'
                '&pf_rd_r=YSDNAWY92AWTE7DXJ9ZD&pd_rd_wg=DE6vo&pd_rd_r=5419dcf9-dc0e-4635-b1ea-1a95aa29735b&th=1')
AMAZON_CLEAN = 'https://www.amazon.com/Grand-Theft-Auto-VI-PlayStation-Playable/dp/B0H6K928WL/'


class AmazonRuleTests(unittest.TestCase):
    def test_reported_share_link_reduces_to_the_product_page(self):
        self.assertEqual(clean_url(AMAZON_SHARE), AMAZON_CLEAN)
        self.assertEqual(clean_url(AMAZON_SHARE.replace('&', '&amp;')), AMAZON_CLEAN)

    def test_product_path_forms(self):
        cases = {
            'https://www.amazon.com/dp/B0ABCDEFGH/ref=cm_sw_r_cp?psc=1&qid=1&sr=8-1': 'https://www.amazon.com/dp/B0ABCDEFGH/',
            'https://www.amazon.com/dp/B0ABCDEFGH?tag=someone-20&linkCode=ll1': 'https://www.amazon.com/dp/B0ABCDEFGH',
            'https://www.amazon.com/gp/product/B0ABCDEFGH/ref=ppx_yo?ie=UTF8': 'https://www.amazon.com/gp/product/B0ABCDEFGH/',
            'https://amazon.co.uk/Some-Kettle/dp/B0ABCDEFGH?crid=X&keywords=kettle&sprefix=ket#reviews':
                'https://amazon.co.uk/Some-Kettle/dp/B0ABCDEFGH#reviews',
            'https://www.amazon.co.jp/dp/B0ABCDEFGH?th=1&psc=1': 'https://www.amazon.co.jp/dp/B0ABCDEFGH',
            'https://smile.amazon.de/gp/aw/d/B0ABCDEFGH/ref=x': 'https://smile.amazon.de/gp/aw/d/B0ABCDEFGH/',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), expected)

    def test_clean_product_links_are_unchanged(self):
        for url in ('https://www.amazon.com/dp/B0ABCDEFGH', 'https://www.amazon.com/dp/B0ABCDEFGH/', AMAZON_CLEAN):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)

    def test_other_amazon_pages_lose_only_tracking(self):
        self.assertEqual(clean_url('https://www.amazon.com/s?k=gta+6&crid=ABC&sprefix=gta%2Caps&ref=nb_sb_noss&page=2'),
                         'https://www.amazon.com/s?k=gta+6&page=2')
        self.assertEqual(clean_url('https://www.amazon.com/gp/bestsellers/ref=zg_bs_nav_0'),
                         'https://www.amazon.com/gp/bestsellers/')
        self.assertEqual(clean_url('https://www.amazon.com/gp/bestsellers/ref=zg_bs_nav_0?pf_rd_p=x&node=12'),
                         'https://www.amazon.com/gp/bestsellers/?node=12')

    def test_lookalike_hosts_and_other_sites_are_not_amazon(self):
        # The product-page rule (keep only the title and /dp/ code) never applies off Amazon; the query
        # still goes there under the usual rules.
        cases = {
            'https://notamazon.com/dp/B0ABCDEFGH/ref=x?th=1': 'https://notamazon.com/dp/B0ABCDEFGH/ref=x',
            'https://amazon.com.evil.example/Kettle/dp/B0ABCDEFGH/extra/path': 'https://amazon.com.evil.example/Kettle/dp/B0ABCDEFGH/extra/path',
            'https://example.com/dp/B0ABCDEFGH/more?ref=chapter&tag=red&th=1': 'https://example.com/dp/B0ABCDEFGH/more?tag=red',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), expected)
                self.assertIsNone(site_rule(url))

    def test_product_breakdown_does_not_call_search_words_tracking(self):
        # Muse's rc.8 note: the product rule removes keywords too, but they say what was searched,
        # not who shared or clicked, so View details lists them as other fields.
        from pilot import details_text
        url = 'https://www.amazon.com/Kettle/dp/B0ABCDEFGH/ref=sr_1_1?keywords=steel+kettle&qid=5&th=1&foo=1'
        text = details_text(url, clean_url(url), True)
        tracking = next(line for line in text.splitlines() if line.startswith('Removed tracking fields:'))
        other = next(line for line in text.splitlines() if line.startswith('Removed other fields:'))
        self.assertIn('qid', tracking)
        self.assertIn('th', tracking)
        self.assertNotIn('keywords', tracking)
        self.assertIn('keywords', other)
        self.assertIn('foo', other)
        self.assertIn('Amazon product rule', text)
        self.assertNotIn('are kept, because this site may need them', text)

    def test_signed_amazon_links_are_left_whole(self):
        url = 'https://www.amazon.com/dp/B0ABCDEFGH?X-Amz-Signature=abc&th=1'
        self.assertEqual(clean_url(url), url)

    def test_breakdown_names_fields_and_rule_but_no_values(self):
        layers = describe_layers(AMAZON_SHARE)
        self.assertEqual(layers[0][1], 'www.amazon.com')
        self.assertIn('pd_rd_w', layers[0][2])
        self.assertNotIn('twX8H', repr(layers))
        self.assertIn('product', site_rule(AMAZON_SHARE))
        self.assertIsNone(site_rule('https://example.com/dp/B0ABCDEFGH'))


class ShareLinkRuleTests(unittest.TestCase):
    def test_share_ids_removed_on_their_own_sites(self):
        cases = {
            'https://youtu.be/dQw4w9WgXcQ?si=AbC123&t=42': 'https://youtu.be/dQw4w9WgXcQ?t=42',
            'https://www.youtube.com/watch?v=dQw4w9WgXcQ&pp=ygUE&si=x': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            'https://open.spotify.com/track/abc?si=123': 'https://open.spotify.com/track/abc',
            'https://www.instagram.com/p/abc/?igsh=xyz': 'https://www.instagram.com/p/abc/',
            'https://x.com/user/status/1?s=20&t=abc': 'https://x.com/user/status/1',
            'https://twitter.com/user/status/1?ref_src=twsrc': 'https://twitter.com/user/status/1',
            'https://www.tiktok.com/@u/video/1?_r=1&_t=8x&is_from_webapp=1&sender_device=pc':
                'https://www.tiktok.com/@u/video/1',
            'https://www.reddit.com/r/a/comments/b/c/?share_id=xyz&utm_medium=android_app': 'https://www.reddit.com/r/a/comments/b/c/',
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), expected)

    def test_same_names_are_kept_elsewhere(self):
        for url in ('https://example.com/watch.php?si=1&t=42&s=2', 'https://example.org/index.php?igsh=1&share_id=2&_r=3'):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)

    def test_new_global_trackers(self):
        self.assertEqual(clean_url('https://example.com/a?igshid=1&mkt_tok=2&_hsenc=3&_hsmi=4&yclid=5&twclid=6&li_fat_id=7&id=9'),
                         'https://example.com/a?id=9')


class CommandTests(OfflineClientTestCase):
    def command(self, client):
        return client._connection._command_tree.get_command('cleanlink', guild=discord.Object(id=1))

    async def test_reported_amazon_link_is_posted_clean(self):
        client = self.make_client(1, 2)
        it = fake_interaction()
        await self.command(client).callback(it, AMAZON_SHARE)
        it.channel.send.assert_awaited_once()
        self.assertEqual(it.channel.send.await_args.args[0], f'Cleaned link: <{AMAZON_CLEAN}>')

    async def test_link_with_no_query_is_called_already_clean(self):
        client = self.make_client(1, 2)
        it = fake_interaction()
        await self.command(client).callback(it, 'https://example.com/article')
        args, _ = it.response.send_message.await_args
        self.assertTrue(args[0].startswith('This link is already clean'))
        it.channel.send.assert_not_awaited()

    async def test_reported_yahoo_link_is_posted_clean(self):
        client = self.make_client(1, 2)
        it = fake_interaction()
        await self.command(client).callback(it, 'https://www.yahoo.com/news/a-124437908.html?guccounter=1'
                                                '&guce_referrer=aHR0cHM6Ly93d3cuZ29vZ2xlLmNvbS8&guce_referrer_sig=AQAAAKx')
        it.channel.send.assert_awaited_once()
        self.assertEqual(it.channel.send.await_args.args[0], 'Cleaned link: <https://www.yahoo.com/news/a-124437908.html>')

    async def test_nothing_to_remove_offers_post_original(self):
        client = self.make_client(1, 2)
        url = 'https://example.com/article?id=7'
        it = fake_interaction()
        await self.command(client).callback(it, url)
        args, kwargs = it.response.send_message.await_args
        self.assertTrue(args[0].startswith('Nothing to remove: the fields left in this link are ones the page needs'))
        self.assertIn('Post original', args[0])
        self.assertNotIn(url, args[0])
        labels = [b.label for b in kwargs['view'].children]
        self.assertEqual(labels[0], 'View details')
        self.assertIn('Post original', labels)
        it.channel.send.assert_not_awaited()

        button = next(b for b in kwargs['view'].children if b.label == 'Post original')
        prompt = AsyncMock()
        await button.callback(O(guild_id=1, channel_id=2, user=O(id=5), response=prompt))
        args, kwargs = prompt.send_message.await_args
        self.assertTrue(kwargs['ephemeral'])
        self.assertIn(url, args[0])
        confirm = kwargs['view'].children[0]
        self.assertEqual(confirm.label, 'Confirm public post')
        for user, channel, posts in ((6, 2, False), (5, 2, True), (5, 2, False)):
            it = fake_interaction(user=user, channel=channel)
            await confirm.callback(it)
            if posts:
                it.channel.send.assert_awaited_once()
                self.assertEqual(it.channel.send.await_args.args[0], f'Link: <{url}>')
                receipt = it.edit_original_response.await_args.kwargs['content']
                self.assertTrue(receipt.startswith('Posted the link unchanged.'))
            else:
                it.channel.send.assert_not_awaited()

    async def test_signed_link_explains_why_and_still_offers_post_original(self):
        client = self.make_client(1, 2)
        it = fake_interaction()
        await self.command(client).callback(it, 'https://example.org/f?sig=abc&utm_source=x')
        args, kwargs = it.response.send_message.await_args
        self.assertIn('looks signed', args[0])
        self.assertIn('Post original', [b.label for b in kwargs['view'].children])

    async def test_post_original_never_offered_for_credentials_or_safe_links(self):
        client = self.make_client(1, 2)
        for url in ('https://example.com/login?token=abc',
                    'https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fexample.com&data=x'):
            with self.subTest(url=url):
                it = fake_interaction()
                await self.command(client).callback(it, url)
                args, kwargs = it.response.send_message.await_args
                self.assertNotIn('Post original', args[0])
                self.assertNotIn('Post original', [b.label for b in kwargs['view'].children])

    async def test_details_no_longer_mention_a_wrapper_for_plain_links(self):
        from pilot import details_text
        text = details_text('https://example.com/a?id=1', '', True)
        self.assertNotIn('wrapper', text)
        self.assertIn('Removed fields: none.', text)
        self.assertIn('every field goes except the ones a page needs', text)
        amazon = details_text(AMAZON_SHARE, AMAZON_CLEAN, True)
        self.assertIn('Site rule: Amazon product page', amazon)


def message(channel=2, url='https://example.com/?gclid=1', guild=1):
    return O(id=42, guild=O(id=guild), channel=O(id=channel), author=O(bot=False), webhook_id=None,
             attachments=(), reference=None, content=url, reply=AsyncMock(), delete=AsyncMock())


class AutomaticSettingTests(OfflineClientTestCase):
    async def test_off_by_default_no_message_intents(self):
        client = self.make_client(1, 2)
        self.assertFalse(client.intents.message_content)
        self.assertFalse(client.runtime.can_listen(1, 2))

    async def test_operator_allowance_lets_managers_choose_any_channel(self):
        client = self.make_client(1, 2, allow_automatic=True)
        self.assertTrue(client.intents.message_content)
        self.assertTrue(client.runtime.can_listen(1, 77))
        self.assertFalse(client.runtime.can_listen(9, 77))
        client.runtime.store.configure(1, 'automatic', [77])
        msg = message(channel=77, url=AMAZON_SHARE)
        await client.on_message(msg)
        msg.reply.assert_awaited_once()
        self.assertEqual(msg.reply.await_args.args[0], f'Cleaned link: <{AMAZON_CLEAN}>')
        other = message(channel=2)
        await client.on_message(other)
        other.reply.assert_not_called()  # Only the channel the manager chose.

    async def test_manual_mode_ignores_messages_even_when_allowed(self):
        client = self.make_client(1, 2, allow_automatic=True)
        client.runtime.store.configure(1, 'slash', [2])
        msg = message()
        await client.on_message(msg)
        msg.reply.assert_not_called()


if __name__ == '__main__':
    unittest.main()


class ProductRuleTests(unittest.TestCase):
    REPORTED = ('https://www.ebay.com/itm/187623841750?_skw=starter+bushings&itmmeta=01M9CFPZHZXPB80PPH0YNK4HZY'
                '&hash=item2baf409fd6:g:dSoAAeSwt~pq~d0n&itmprp=enc%3AAQALAAAA0CHN%3ABlBMULL524_LaA')

    def test_reported_ebay_link_cleans_to_the_bare_item(self):
        self.assertEqual(clean_url(self.REPORTED), 'https://www.ebay.com/itm/187623841750')
        self.assertEqual(clean_url(self.REPORTED.replace('&', '&amp;')), 'https://www.ebay.com/itm/187623841750')

    def test_ebay_keeps_the_chosen_variation_and_drops_an_empty_one(self):
        self.assertEqual(clean_url('https://www.ebay.de/itm/123456789012?var=55&hash=x'),
                         'https://www.ebay.de/itm/123456789012?var=55')
        self.assertEqual(clean_url('https://www.ebay.com/itm/123456789012?var=&hash=x'),
                         'https://www.ebay.com/itm/123456789012')

    def test_ebay_title_slug_is_dropped_and_other_pages_use_the_lists(self):
        self.assertEqual(clean_url('https://www.ebay.co.uk/itm/Brass-Lamp/123456789012?_trksid=p1'),
                         'https://www.ebay.co.uk/itm/123456789012')
        self.assertEqual(clean_url('https://www.ebay.com/sch/i.html?_nkw=lamp&_trksid=p1'),
                         'https://www.ebay.com/sch/i.html?_nkw=lamp')

    def test_breakdown_names_the_ebay_rule(self):
        from pilot import details_text
        self.assertIn('eBay product page: kept only /itm/ and the item number', site_rule(self.REPORTED))
        text = details_text(self.REPORTED, clean_url(self.REPORTED), True)
        self.assertIn('the eBay product rule', text)
        self.assertIn('Site rule: eBay product page', text)
        self.assertIn('(var)', site_rule('https://www.ebay.com/itm/123456789012?var=5'))

    def test_affiliate_choice_still_applies_on_product_pages(self):
        url = 'https://www.ebay.com/itm/123456789012?campid=5338&mkevt=1&_skw=x'
        self.assertEqual(clean_url(url), 'https://www.ebay.com/itm/123456789012')
        self.assertEqual(clean_url(url, keep_affiliate=True), 'https://www.ebay.com/itm/123456789012?campid=5338&mkevt=1')

    def test_amazon_language_path_is_a_product_page(self):
        self.assertEqual(clean_url('https://www.amazon.de/-/en/dp/B0ABCDEFGH?pd_rd_w=x&content-id=y'),
                         'https://www.amazon.de/-/en/dp/B0ABCDEFGH')
