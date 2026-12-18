import unittest
from types import SimpleNamespace as O
from unittest.mock import ANY, AsyncMock
from cleaner import clean_url
from testing_support import OfflineClientTestCase, interaction as fake_interaction

class CleanTests(unittest.TestCase):
    def test_strips_tracking(self):
        self.assertEqual(clean_url("https://example.com/?UTM_source=x&fbclid=1&q=a%20b&q=c#x"), "https://example.com/?q=a%20b&q=c#x")

    def test_removes_query_only(self):
        self.assertEqual(clean_url("https://example.com/?gclid=1#top"), "https://example.com/#top")

    def test_leaves_legitimate_queries_and_signatures(self):
        for url in (
            "https://youtu.be/demo?t=42",
            "https://example.com/?sig=abc&utm_source=example",
            "https://example.com/?X-Amz-Signature=abc&utm_source=example",
            "https://example.com/?token=abc&utm_source=example",
            "https://example.com/?q=foo;utm_source=example",
        ):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)

    def test_referral_field_goes_and_the_timestamp_stays(self):
        self.assertEqual(clean_url("https://youtu.be/demo?t=42&ref=abc"), "https://youtu.be/demo?t=42")

    def test_ignores_malformed_and_multiple_inputs(self):
        for url in ("//example.com/?gclid=1", "https://[bad/?gclid=1", "https://user@example.com/?gclid=1", "https://example.com/?gclid=1 https://example.net", "https://example.com/?gclid=1>"):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url)

def message(channel=2, bot=False, webhook=None, attachments=(), reference=None, url="https://example.com/?gclid=1", guild=1):
    return O(id=123456789, guild=O(id=guild), channel=O(id=channel), author=O(bot=bot), webhook_id=webhook,
             attachments=attachments, reference=reference, content=url, reply=AsyncMock(), delete=AsyncMock())

class PilotTests(OfflineClientTestCase):
    async def test_default_is_opt_in_only(self):
        client = self.make_client(1, 2)
        self.assertFalse(client.intents.message_content)
        self.assertFalse(client.intents.guild_messages)
        msg = message()
        await client.on_message(msg)
        msg.reply.assert_not_called()

    async def test_automatic_replies_without_pings_edits_or_deletions(self):
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        msg = message()
        await client.on_message(msg)
        msg.reply.assert_awaited_once_with("Cleaned link: <https://example.com/>", mention_author=False, suppress_embeds=True,
                                       allowed_mentions=ANY, nonce=str(msg.id), view=ANY)
        self.assertEqual(msg.reply.await_args.kwargs['allowed_mentions'].to_dict(),
                         __import__('discord').AllowedMentions.none().to_dict())
        msg.delete.assert_not_called()
        self.assertFalse(client.allowed_mentions.everyone)

    async def test_automatic_ignores_other_contexts(self):
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        for msg in (message(channel=3), message(guild=3), message(bot=True), message(webhook=3), message(url="https://example.com/?id=1"), message(url="no link here")):
            await client.on_message(msg)
            msg.reply.assert_not_called()
            msg.delete.assert_not_called()

    def forbidden(self):
        import discord
        return discord.Forbidden(O(status=403, reason='Synthetic'), 'SECRET-DETAIL')

    async def run_automatic(self, reply_error=None, send_error=None):
        import contextlib, io
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        msg = message()
        msg.channel.send = AsyncMock(side_effect=send_error)
        msg.reply.side_effect = reply_error
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await client.on_message(msg)
        return msg, out.getvalue()

    async def test_refused_reply_falls_back_to_a_plain_message(self):
        msg, log = await self.run_automatic(reply_error=self.forbidden())
        msg.channel.send.assert_awaited_once_with("Cleaned link: <https://example.com/>", suppress_embeds=True,
                                                  allowed_mentions=ANY, nonce=str(msg.id), view=ANY)
        self.assertEqual(msg.channel.send.await_args.kwargs['allowed_mentions'].to_dict(),
                         __import__('discord').AllowedMentions.none().to_dict())
        self.assertIn('Read Message History', log)
        for private in ('example.com', str(msg.id), 'SECRET-DETAIL'):
            self.assertNotIn(private, log)

    async def test_refused_plain_message_is_logged_without_details(self):
        msg, log = await self.run_automatic(reply_error=self.forbidden(), send_error=self.forbidden())
        msg.channel.send.assert_awaited_once()
        self.assertIn('Send Messages', log)
        self.assertNotIn('example.com', log)

    async def test_uncertain_reply_is_never_retried(self):
        msg, log = await self.run_automatic(reply_error=TimeoutError('SECRET-DETAIL'))
        msg.channel.send.assert_not_awaited()
        self.assertIn('TimeoutError', log)
        self.assertNotIn('SECRET-DETAIL', log)

    async def test_successful_reply_logs_only_the_missing_permission(self):
        msg, log = await self.run_automatic()
        msg.channel.send.assert_not_awaited()
        self.assertEqual(log.count('\n'), 1)
        # This mock channel reports no permissions: the log says so instead of blaming Manage Messages.
        self.assertIn('did not say what the bot may do', log)
        self.assertNotIn('Manage Messages', log)
        self.assertNotIn('example.com', log)

    def test_each_warning_is_logged_once_per_channel(self):
        import contextlib, io
        from pilot import Runtime
        runtime = Runtime(store=None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for _ in range(3):
                runtime.warn_once(1, 2, 'plain', 'x')
            runtime.warn_once(1, 3, 'plain', 'x')
        self.assertEqual(out.getvalue().count('Automatic: x'), 2)

    def test_linkpolicy_names_missing_channel_permissions_for_automatic(self):
        from pilot import automatic_permission_note
        def channel(view=True, send=True, history=True, manage=True):
            perms = O(view_channel=view, send_messages=send, read_message_history=history, manage_messages=manage)
            return O(id=2, guild=O(me=object()), permissions_for=lambda member: perms)
        self.assertEqual(automatic_permission_note('automatic', channel()), '')
        self.assertIn('plain message', automatic_permission_note('automatic', channel(history=False)))
        self.assertIn('Manage Messages', automatic_permission_note('automatic', channel(manage=False)))
        self.assertIn('Send Messages', automatic_permission_note('automatic', channel(send=False)))
        self.assertIn('View Channel and Send Messages', automatic_permission_note('automatic', channel(view=False, send=False)))
        self.assertEqual(automatic_permission_note('slash', channel(send=False)), '')
        self.assertEqual(automatic_permission_note('automatic', None), '')
        self.assertEqual(automatic_permission_note('automatic', O(id=2, guild=O(me=None), permissions_for=None)), '')

    async def test_slash_reply_is_private_and_channel_locked(self):
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=__import__("discord").Object(id=1))
        for channel_id in (2, 3):
            interaction = fake_interaction(channel=channel_id)
            await cmd.callback(interaction, "https://example.com/?utm_source=hello&id=1")
            interaction.response.send_message.assert_awaited_once()
            args, kwargs = interaction.response.send_message.await_args
            self.assertTrue(kwargs["ephemeral"])
            self.assertNotIn('utm_source=hello', args[0])
            if channel_id == 2:
                interaction.channel.send.assert_awaited_once()
                public_args, public_flags = interaction.channel.send.await_args
                self.assertEqual(public_args[0], 'Cleaned link from <@5>: <https://example.com/?id=1>')
                self.assertTrue(public_flags['suppress_embeds'])
                self.assertNotIn('reference', public_flags)
            else:
                interaction.channel.send.assert_not_awaited()


    async def test_slash_accepts_a_link_as_discord_users_paste_it(self):
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=__import__("discord").Object(id=1))
        long_ebay = ('https://www.ebay.com/itm/187623841750?_skw=starter+bushings&itmmeta=01M9CFPZHZXPB80PPH0YNK4HZY'
                     '&hash=item2baf409fd6:g:dSoAAeSwt~pq~d0n&itmprp=enc%3AAQALAAAA0CHN%3ABlBMULL524_LaA')
        clean = '<https://www.ebay.com/itm/187623841750>'
        # The sharer's own words go out with the clean link, credited to them; their <...> is kept as it is.
        for pasted, posted in ((f'<{long_ebay}>', clean), (f'look: {long_ebay}.', f'look: {clean}.'),
                               (f'[listing]({long_ebay})', f'[listing]({clean})'), (f'||{long_ebay}||', f'||{clean}||')):
            with self.subTest(pasted=pasted[:20]):
                interaction = fake_interaction(channel=2)
                await cmd.callback(interaction, pasted)
                public_args, _ = interaction.channel.send.await_args
                self.assertEqual(public_args[0], f'Cleaned link from <@5>: {posted}')
                self.assertNotIn('itmmeta', public_args[0])

    async def test_slash_asks_for_one_link_at_a_time_and_explains_short_links(self):
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=__import__("discord").Object(id=1))
        interaction = fake_interaction(channel=2)
        await cmd.callback(interaction, 'https://a.example/1?utm_source=x https://b.example/2?utm_source=y')
        self.assertIn('one link at a time', interaction.response.send_message.await_args.args[0])
        interaction.channel.send.assert_not_awaited()
        interaction = fake_interaction(channel=2)
        await cmd.callback(interaction, 'https://a.co/d/AbC1234')
        self.assertIn('short link', interaction.response.send_message.await_args.args[0])
        interaction.channel.send.assert_not_awaited()

    async def test_automatic_cleans_every_link_in_a_links_only_message(self):
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        msg = message(url='<https://a.example/1?utm_source=x>\nhttps://b.example/2?fbclid=y\nhttps://c.example/clean')
        await client.on_message(msg)
        self.assertEqual(msg.reply.await_args.args[0],
                         'Cleaned links:\n<https://a.example/1>\n<https://b.example/2>')

def replaceable(url="https://example.com/?gclid=1", manage=True, attachments=(), reference=None, send_error=None,
                delete_error=None, channel=2, parent=None):
    """A message in a channel where the bot has Manage Messages, so Automatic replaces it."""
    perms = O(manage_messages=manage, send_messages=True, view_channel=True, read_message_history=True)
    posted = O(id=99, edit=AsyncMock())
    chan = O(id=channel, parent_id=parent, permissions_for=lambda member: perms,
             send=AsyncMock(return_value=posted, side_effect=send_error))
    return O(id=123456789, guild=O(id=1, me=object()), channel=chan, author=O(bot=False, id=555, mention='<@555>'),
             webhook_id=None, attachments=list(attachments), stickers=[], poll=None, reference=reference, content=url,
             reply=AsyncMock(), delete=AsyncMock(side_effect=delete_error), edit=AsyncMock())


class AutomaticReplaceTests(OfflineClientTestCase):
    async def deliver(self, msg):
        import contextlib, io
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await client.on_message(msg)
        return client, out.getvalue()

    async def test_replaces_the_post_with_a_credited_clean_copy(self):
        msg = replaceable()
        client, log = await self.deliver(msg)
        content = msg.channel.send.await_args.args[0]
        self.assertEqual(content, 'Cleaned link from <@555>: <https://example.com/>')
        kwargs = msg.channel.send.await_args.kwargs
        self.assertEqual(kwargs['allowed_mentions'].to_dict(), __import__('discord').AllowedMentions.none().to_dict())
        self.assertEqual(kwargs['nonce'], str(msg.id))
        self.assertEqual([b.label for b in kwargs['view'].children], ['Details', 'Delete'])
        self.assertNotIn('reference', kwargs)
        msg.delete.assert_awaited_once()
        msg.reply.assert_not_called()
        self.assertEqual(log, '')

    async def test_keeps_the_posters_words_and_every_link(self):
        msg = replaceable('look at this <https://shop.example/p/1?utm_source=x&id=4> and ||https://b.example/2?fbclid=y||!\nok')
        await self.deliver(msg)
        self.assertEqual(msg.channel.send.await_args.args[0],
                         'Cleaned links from <@555>:\nlook at this <https://shop.example/p/1?id=4> and ||<https://b.example/2>||!\nok')
        msg.delete.assert_awaited_once()

    async def test_every_copy_of_a_repeated_link_is_cleaned(self):
        msg = replaceable('https://example.com/?utm_source=x then again https://example.com/?utm_source=x.')
        await self.deliver(msg)
        self.assertEqual(msg.channel.send.await_args.args[0],
                         'Cleaned link from <@555>: <https://example.com/> then again <https://example.com/>.')
        msg.delete.assert_awaited_once()

    async def test_a_link_that_only_starts_another_is_left_alone(self):
        msg = replaceable('https://example.com/?utm_source=x and https://example.com/?utm_source=x&page=2')
        await self.deliver(msg)
        self.assertEqual(msg.channel.send.await_args.args[0],
                         'Cleaned links from <@555>: <https://example.com/> and <https://example.com/?page=2>')

    async def test_credential_link_beside_a_tracked_one_keeps_the_original(self):
        for other in ('https://example.com/reset?token=abc123secret',
                      'https://www.dropbox.com/scl/fi/abc/file.pdf?rlkey=xyz&dl=0',
                      'https://bucket.s3.amazonaws.com/f?X-Amz-Signature=abc&X-Amz-Credential=k',
                      'https://www.nytimes.com/2026/01/01/a.html?unlocked_article_code=abc'):
            with self.subTest(other=other):
                msg = replaceable(f'https://example.com/?utm_source=x and {other}')
                await self.deliver(msg)
                msg.channel.send.assert_not_called()
                msg.delete.assert_not_called()
                self.assertEqual(msg.reply.await_args.args[0], 'Cleaned link: <https://example.com/>')
                self.assertNotIn(other.split('?')[1], msg.reply.await_args.args[0])

    async def test_a_tracked_shared_file_link_is_not_reposted(self):
        msg = replaceable('https://www.dropbox.com/scl/fi/abc/file.pdf?rlkey=xyz&utm_source=x')
        await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.channel.send.assert_not_called()

    async def test_credential_link_past_the_fifth_link_still_keeps_the_original(self):
        text = ' '.join(f'https://e{i}.example/?utm_source=x' for i in range(5))
        msg = replaceable(text + ' https://example.com/reset?token=abc123secret')
        await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.channel.send.assert_not_called()

    async def test_reply_stays_a_reply_without_a_ping(self):
        ref = O(message_id=42, channel_id=2, guild_id=1)
        msg = replaceable(reference=ref)
        await self.deliver(msg)
        reference = msg.channel.send.await_args.kwargs['reference']
        self.assertEqual((reference.message_id, reference.channel_id, reference.fail_if_not_exists), (42, 2, False))
        self.assertFalse(msg.channel.send.await_args.kwargs['allowed_mentions'].replied_user)

    async def test_thread_follows_its_parent_channel(self):
        msg = replaceable(channel=77, parent=2)
        await self.deliver(msg)
        msg.delete.assert_awaited_once()
        other = replaceable(channel=77, parent=3)
        await self.deliver(other)
        other.channel.send.assert_not_called()

    async def test_without_manage_messages_it_replies_and_says_why(self):
        msg = replaceable(manage=False)
        _, log = await self.deliver(msg)
        msg.channel.send.assert_not_called()
        msg.delete.assert_not_called()
        self.assertEqual(msg.reply.await_args.args[0], 'Cleaned link: <https://example.com/>')
        self.assertIn('Manage Messages', log)

    async def test_files_are_never_dropped(self):
        msg = replaceable(attachments=[O(id=1)])
        await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.channel.send.assert_not_called()
        self.assertEqual(msg.reply.await_args.args[0], 'Cleaned link: <https://example.com/>')

    async def test_too_long_falls_back_to_a_reply(self):
        msg = replaceable('x' * 1990 + ' https://example.com/?gclid=1')
        await self.deliver(msg)
        msg.delete.assert_not_called()
        msg.reply.assert_awaited_once()

    async def test_original_stays_if_the_repost_fails(self):
        import discord
        for error in (discord.Forbidden(O(status=403, reason='x'), 'SECRET'), TimeoutError('SECRET')):
            msg = replaceable(send_error=error)
            _, log = await self.deliver(msg)
            msg.delete.assert_not_called()
            msg.reply.assert_not_called()
            self.assertNotIn('SECRET', log)
            self.assertNotIn('example.com', log)

    async def test_failed_delete_is_logged_once_without_details(self):
        import discord
        msg = replaceable(delete_error=discord.Forbidden(O(status=403, reason='x'), 'SECRET'))
        _, log = await self.deliver(msg)
        self.assertIn('could not be deleted', log)
        self.assertNotIn('SECRET', log)
        gone = replaceable(delete_error=discord.NotFound(O(status=404, reason='x'), 'gone'))
        _, log = await self.deliver(gone)
        self.assertEqual(log, '')

    async def test_details_show_the_original_only_to_the_poster(self):
        msg = replaceable()
        await self.deliver(msg)
        view = msg.channel.send.await_args.kwargs['view']
        button = view.children[0]
        poster = fake_interaction(channel=2, user=555)
        await button.callback(poster)
        self.assertIn('https://example.com/?gclid=1', poster.response.send_message.await_args.args[0])
        self.assertTrue(poster.response.send_message.await_args.kwargs.get('ephemeral'))
        other = fake_interaction(channel=2, user=777)
        await button.callback(other)
        text = other.response.send_message.await_args.args[0]
        self.assertNotIn('gclid', text)
        self.assertIn('Only the person who shared it', text)

    async def test_button_goes_when_the_details_expire(self):
        msg = replaceable()
        await self.deliver(msg)
        view = msg.channel.send.await_args.kwargs['view']
        posted = view.message
        view.expire()
        await __import__('asyncio').sleep(0)
        posted.edit.assert_awaited_once()
        self.assertEqual([b.label for b in posted.edit.await_args.kwargs['view'].children], ['Delete'])
        self.assertEqual(view.pairs, [])


class NYTShareTests(unittest.TestCase):
    def test_preserves_gift_access_code_and_remaining_url(self):
        kept = "unlocked_article_code=fake.1%2B2&page=a%20b"
        path = "https://www.nytimes.com/2026/11/24/us/politics/example.html"
        self.assertEqual(clean_url(f"{path}?{kept}&smid=nytcore-ios-share#abc"), f"{path}?{kept}#abc")
        # Fields no rule keeps go by default, even on a site the lists cover.
        self.assertEqual(clean_url(f"{path}?{kept}&extra=1"), f"{path}?{kept}")

    def test_nyt_specific_tracking_removal(self):
        # ClearURLs removes any smid on NYT; elsewhere smid is an unknown field on an unlisted site.
        for url in (
            "https://example.com/story?smid=nytcore-ios-share",
            "https://nytimes.com.example.com/story?smid=nytcore-ios-share",
            "https://www.nytimes.com/story?smid=other_value",
        ):
            with self.subTest(url=url):
                self.assertEqual(clean_url(url), url.partition("?")[0])
        signed = "https://www.nytimes.com/story?sig=fake&smid=nytcore-ios-share"
        self.assertEqual(clean_url(signed), signed)

class TrackingCorpusTests(OfflineClientTestCase):
    async def test_twenty_cases_through_slash_handler(self):
        from pathlib import Path
        import discord
        fixture = Path(__file__).with_name("TRACKING-TEST-CASES.tsv")
        rows = fixture.read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(rows), 20)
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=discord.Object(id=1))
        for row in rows:
            name, url, expected = row.split("\t")
            with self.subTest(case=name):
                self.assertEqual(clean_url(url), expected)
                interaction = fake_interaction()
                await cmd.callback(interaction, url)
                interaction.response.send_message.assert_awaited_once()
                ack_args, ack_flags = interaction.response.send_message.await_args
                self.assertTrue(ack_flags["ephemeral"])
                self.assertTrue(ack_flags["suppress_embeds"])
                if url == expected:
                    interaction.channel.send.assert_not_awaited()
                    args = ack_args
                    prefix = ("<https://example.org/p>" if name == "Embedded destination not followed"
                              else "Recognized login" if name == "Potential authentication link" else "No tracking parameters recognized")
                    self.assertTrue(args[0].startswith(prefix))
                    self.assertNotIn(url, args[0])
                else:
                    interaction.channel.send.assert_awaited_once()
                    args, flags = interaction.channel.send.await_args
                    self.assertTrue(flags['suppress_embeds'])
                    self.assertNotIn('reference', flags)
                    self.assertNotIn(url, ack_args[0])
                    self.assertEqual(args[0].splitlines()[0], f"Cleaned link from <@5>: <{expected}>")

class NestedURLTests(unittest.TestCase):
    def test_wrapped_tracking_is_detected_without_mutation(self):
        from cleaner import inspect_nested
        from urllib.parse import quote

        inner = "https://example.org/p?utm_source=demo"
        wrapper = "https://example.com/go?url=" + quote(quote(inner, safe=""), safe="")
        deep = "https://example.net/r?target=" + quote(wrapper, safe="")
        for url in (wrapper, deep):
            with self.subTest(url=url):
                self.assertEqual(inspect_nested(url), "tracked")
                self.assertEqual(clean_url(url), url)

    def test_clean_nested_and_unrelated_text(self):
        from cleaner import inspect_nested
        self.assertEqual(inspect_nested("https://example.com/?url=https%3A%2F%2Fexample.org%2Fp"), "nested")
        self.assertIsNone(inspect_nested("https://example.com/?url=not-a-link%3Futm_source%3Ddemo"))

    def test_outer_cleaning_does_not_change_nested_or_signatures(self):
        from cleaner import inspect_nested
        base = "https://example.com/?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3Ddemo"
        self.assertEqual(clean_url(base + "&fbclid=demo"), base)
        signed = base + "&sig=fake&fbclid=demo"
        self.assertEqual(clean_url(signed), signed)
        self.assertEqual(inspect_nested(signed), "tracked")

class SharingPolicyTests(OfflineClientTestCase):
    async def test_optional_private_and_nested_replies(self):
        import discord
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=discord.Object(id=1))
        for url, private, ephemeral, expected in (
            ("https://example.org/?utm_source=demo", True, True, "<https://example.org/>"),
            ("https://example.org/?utm_source=demo", False, False, "<https://example.org/>"),
            ("https://example.org/#access_token=fake?x=y", False, True, "cannot publish"),
            ("https://example.org/?utm_source=demo#access_token=fake", False, True, "cannot publish"),
            ("https://example.com/19?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3Ddemo", False, True, "<https://example.org/p>"),
            ("https://example.com/?url=https%3A%2F%2Fexample.org%2Fp%3Fsig%3Dfake%26utm_source%3Ddemo", False, True, "No direct link could be offered safely"),
        ):
            with self.subTest(url=url, private=private):
                interaction = fake_interaction()
                await cmd.callback(interaction, url, private)
                ack_args, ack_kwargs = interaction.response.send_message.await_args
                self.assertTrue(ack_kwargs['ephemeral'])
                if ephemeral:
                    interaction.channel.send.assert_not_awaited()
                    args = ack_args
                else:
                    interaction.channel.send.assert_awaited_once()
                    args, public_flags = interaction.channel.send.await_args
                    self.assertNotIn('reference', public_flags)
                    self.assertNotIn(url, ack_args[0])
                self.assertIn(expected, args[0])
                if "sig%3Dfake" in url:
                    self.assertNotIn("sig=", args[0])

class SafetyWrapperTests(OfflineClientTestCase):
    async def test_safelinks_preserves_protection_and_does_not_offer_bypass(self):
        import discord
        from cleaner import direct_alternative, is_safety_wrapper
        from urllib.parse import quote

        inner = "https://example.org/p?utm_source=demo"
        query = "?url=" + quote(inner, safe="") + "&utm_source=outer"
        wrapper = "https://nam01.safelinks.protection.outlook.com/" + query
        self.assertTrue(is_safety_wrapper(wrapper))
        self.assertFalse(is_safety_wrapper("https://nam01.safelinks.protection.outlook.com.example.org/" + query))
        self.assertEqual(clean_url(wrapper), wrapper)
        self.assertIsNone(direct_alternative(wrapper))

        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=discord.Object(id=1))
        out = AsyncMock()
        await cmd.callback(O(guild_id=1, channel_id=2, response=out), wrapper)
        args, kwargs = out.send_message.await_args
        self.assertIn("click-time security check", args[0])
        self.assertNotIn("https://", args[0])
        self.assertTrue(kwargs["ephemeral"])

class DetailsButtonTests(OfflineClientTestCase):
    async def test_click_is_private_and_raw_input_is_submitter_only(self):
        from pilot import LinkDetails
        url = "https://example.com/19?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3Ddummy-value"
        client = self.make_client(1, 2)
        view = LinkDetails(url, url, 5, 1, 2, client.runtime, 1)
        for clicker, channel in ((5, 2), (6, 2), (6, 99)):
            response = AsyncMock()
            await view.children[0].callback(O(guild_id=1, channel_id=channel, user=O(id=clicker), response=response))
            args, kwargs = response.send_message.await_args
            self.assertTrue(kwargs["ephemeral"])
            if channel != 2:
                self.assertIn("expired", args[0])
                continue
            report = args[0]
            for expected in ("example.com", "example.org", "utm_source"):
                self.assertEqual(expected in report, clicker == 5)
            self.assertIn("No URL was opened", report)
            self.assertIn("server logs", report)
            self.assertEqual(url in report, clicker == 5)
            self.assertEqual("dummy-value" in report, clicker == 5)

class ShareConfirmationTests(OfflineClientTestCase):
    async def test_gift_is_public_unless_private_selected(self):
        import discord
        from cleaner import has_access_fields
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=discord.Object(id=1))
        query = "?unlocked_article_code=DEMO.1%2B2&smid=nytcore-ios-share"
        url = "https://www.nytimes.com/12" + query
        for private in (False, True):
            interaction = fake_interaction()
            await cmd.callback(interaction, url, private)
            ack_args, ack_flags = interaction.response.send_message.await_args
            self.assertTrue(ack_flags["ephemeral"])
            if private:
                interaction.channel.send.assert_not_awaited()
                args = ack_args
            else:
                interaction.channel.send.assert_awaited_once()
                args, public_flags = interaction.channel.send.await_args
                self.assertNotIn('reference', public_flags)
                self.assertNotIn('DEMO.1%2B2', ack_args[0])
            self.assertIn("DEMO.1%2B2>", args[0])
            self.assertNotIn("smid=", args[0])
        for bad in (
            "https://nytimes.com.example.org/12" + query,
            "http://www.nytimes.com/12" + query,
            url + "&unlocked_article_code=second",
            url + "#access_token=fake",
        ):
            with self.subTest(bad=bad):
                self.assertTrue(has_access_fields(bad, allow_nyt_gift=True))

    async def test_share_confirmation_is_owner_only_channel_locked_and_one_shot(self):
        import discord
        client = self.make_client(1, 2)
        cmd = client._connection._command_tree.get_command("cleanlink", guild=discord.Object(id=1))
        original = "https://example.org/?utm_source=demo#code=fake"
        interaction = fake_interaction()
        await cmd.callback(interaction, original)
        _, private = interaction.response.send_message.await_args
        interaction.channel.send.assert_not_awaited()
        self.assertTrue(private["ephemeral"])
        share = next(x for x in private["view"].children if x.label == "Share to channel")
        prompt = AsyncMock()
        await share.callback(O(guild_id=1, channel_id=2, user=O(id=5), response=prompt))
        args, kwargs = prompt.send_message.await_args
        self.assertTrue(kwargs["ephemeral"])
        self.assertIn("https://example.org/#code=fake", args[0])
        self.assertIn("channel ID 2", args[0])
        self.assertIn("Cancel", [button.label for button in kwargs['view'].children])
        confirm = kwargs["view"].children[0]
        for user, channel, blocked in ((6, 2, True), (5, 3, True), (5, 2, False), (5, 2, True)):
            interaction = fake_interaction(user=user, channel=channel)
            await confirm.callback(interaction)
            args, kwargs = interaction.response.send_message.await_args
            self.assertTrue(kwargs["ephemeral"])
            if blocked:
                self.assertNotIn("fake", args[0])
                interaction.channel.send.assert_not_awaited()
            else:
                interaction.channel.send.assert_awaited_once()
                args, kwargs = interaction.channel.send.await_args
                self.assertEqual(args[0], "Cleaned link from <@5>: <https://example.org/#code=fake>")
                self.assertTrue(kwargs["suppress_embeds"])
                self.assertNotIn('reference', kwargs)


class DeleteButtonTests(unittest.IsolatedAsyncioTestCase):
    """The sharer, or someone who can manage messages, can delete the bot's post credited to them, at any time."""

    def press(self, user, owner=5, manage=False, author=1000):
        import discord
        from pilot import DeleteLink
        message = O(author=O(id=author), delete=AsyncMock())
        it = O(user=O(id=user), permissions=discord.Permissions(manage_messages=manage), message=message,
               client=O(user=O(id=1000)), response=O(defer=AsyncMock(), send_message=AsyncMock()),
               guild_id=1, channel_id=2)
        return DeleteLink(owner), it, message

    async def test_the_sharer_can_delete_their_post(self):
        item, it, message = self.press(user=5)
        await item.callback(it)
        message.delete.assert_awaited_once()
        it.response.send_message.assert_not_awaited()

    async def test_someone_else_cannot(self):
        item, it, message = self.press(user=6)
        await item.callback(it)
        message.delete.assert_not_awaited()
        self.assertIn('Only the person this link is credited to', it.response.send_message.await_args.args[0])

    async def test_a_moderator_can(self):
        item, it, message = self.press(user=6, manage=True)
        await item.callback(it)
        message.delete.assert_awaited_once()

    async def test_only_the_bots_own_posts(self):
        item, it, message = self.press(user=5, author=42)
        await item.callback(it)
        message.delete.assert_not_awaited()

    async def test_the_button_id_names_the_sharer_and_survives_a_restart(self):
        import re
        from pilot import DeleteLink, delete_button
        button = delete_button(5)
        self.assertEqual(button.custom_id, 'linkscrubber:delete:5')
        self.assertTrue(re.fullmatch(DeleteLink.__discord_ui_compiled_template__, button.custom_id))
        restored = await DeleteLink.from_custom_id(None, None, re.fullmatch(
            DeleteLink.__discord_ui_compiled_template__, button.custom_id))
        self.assertEqual(restored.owner_id, 5)

    async def test_registered_on_the_client(self):
        from pilot import DeleteLink, create_client
        client = create_client(1, 2)
        self.assertIn(DeleteLink, client._connection._view_store._dynamic_items.values())
        client.runtime.store.close()
