"""P0 regressions: synthetic values, no network and no credentials."""
import asyncio
import contextlib
import io
import logging
from pathlib import Path
import tempfile
from types import SimpleNamespace as O
from unittest.mock import AsyncMock, Mock, patch
import unittest

import discord
from cleaner import direct_alternative, has_blocked_credentials, parse_web_url
from delivery import DeliveryFailure, OneAttemptAdapter
from pilot import LinkDetails, ShareConfirmation, MORE_INFORMATION, MAX_VIEWS
from policy import PolicyStore
from testing_support import OfflineClientTestCase, interaction, command, button


class PublicationTests(OfflineClientTestCase):
    async def preview(self, client, url, private=False):
        event = interaction()
        await command(client).callback(event, url, private)
        return event.response.send_message.await_args

    async def test_recognized_credentials_have_no_share_control(self):
        client = self.make_client(1, 2, True)
        client.runtime.store.configure(1, 'automatic', [2])
        for suffix in ('#reset_token=DEMO', '#/page?session_id=DEMO', '#access-token=DEMO',
                       '&password=DEMO', '&api_key=DEMO', '#id_token=DEMO', '#oauth_code=DEMO'):
            with self.subTest(suffix=suffix):
                url = 'https://example.org/p?utm_source=marker' + suffix
                args, kwargs = await self.preview(client, url)
                self.assertTrue(kwargs['ephemeral'])
                self.assertNotIn('DEMO', args[0])
                self.assertNotIn('https://', args[0])
                self.assertNotIn('Share to channel', [x.label for x in kwargs['view'].children])
                forged = ShareConfirmation(url, 5, 1, 2, client.runtime, 2)
                click = interaction()
                await button(forged, 'Confirm public post').callback(click)
                self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
                self.assertEqual(forged.status, 'blocked')
        for path in ('/login/DEMO', '/account/reset/DEMO', '/session/DEMO'):
            self.assertTrue(has_blocked_credentials('https://example.org' + path + '?utm_source=demo'))

    async def test_unknown_destination_private_exact_payload_and_cancel(self):
        client = self.make_client(1, 2)
        original = 'https://hidden.example/go?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3Dmarker&fbclid=outer'
        args, kwargs = await self.preview(client, original)
        self.assertTrue(kwargs['ephemeral'])
        self.assertNotIn('hidden.example', args[0])
        view = kwargs['view']
        click = interaction()
        await button(view, 'Share to channel').callback(click)
        args, kwargs = click.response.send_message.await_args
        self.assertIn('Exact URL: <https://example.org/p>', args[0])
        self.assertIn('<#2>', args[0])
        self.assertNotIn('hidden.example', args[0])
        self.assertNotIn('marker', args[0])
        confirmation = kwargs['view']
        await button(confirmation, 'Cancel').callback(interaction())
        click = interaction()
        await button(confirmation, 'Confirm public post').callback(click)
        self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
        self.assertEqual(confirmation.status, 'cancelled')

    async def test_private_policy_and_command_visibility_cue(self):
        client = self.make_client(1, 2)
        cmd = command(client)
        # The public-by-default cue stays, in plain words.
        self.assertIn('posted for everyone unless you pick private', cmd.description)
        self.assertIn('only you see the result', [p for p in cmd.parameters if p.name == 'private'][0].description)
        await client.runtime.store.change(1, 'slash', [2], True)
        for url in ('https://example.org/?utm_source=DEMO',
                    'https://www.nytimes.com/article?unlocked_article_code=DEMO&smid=nytcore-ios-share'):
            args, kwargs = await self.preview(client, url)
            self.assertTrue(kwargs['ephemeral'])
            self.assertIn('Share to channel', [x.label for x in kwargs['view'].children])
        self.assertLessEqual(len(MORE_INFORMATION), 2000)

    async def test_arbitrary_field_never_becomes_public_suggestion(self):
        client = self.make_client(1, 2)
        for key in ('product', 'avatar', 'q', 'unrelated'):
            url = f'https://example.org/?{key}=https%3A%2F%2Fexample.net%2Fp%3Futm_source%3DDEMO&utm_source=outer'
            self.assertIsNone(direct_alternative(url))
            args, kwargs = await self.preview(client, url)
            self.assertTrue(kwargs['ephemeral'])
            self.assertNotIn('https://', args[0])


class TransactionTests(OfflineClientTestCase):
    async def test_missing_owner_identity_does_not_disclose_details(self):
        client = self.make_client(1, 2)
        view = LinkDetails('https://hidden.example/private', '', None, 1, 2, client.runtime, 1)
        click = interaction(user=None)
        await button(view, 'View details').callback(click)
        self.assertNotIn('hidden.example', click.response.send_message.await_args.args[0])

    def confirmation(self, client):
        return ShareConfirmation('https://example.org/p#code=DEMO', 5, 1, 2,
                                 client.runtime, client.runtime.store.get(1).revision)

    async def test_same_submitter_same_tenant_same_channel_only(self):
        client = self.make_client(1, 2, enabled_guilds=[3])
        client.runtime.store.configure(3, 'slash', [2])
        view = self.confirmation(client)
        for click in (interaction(user=6), interaction(guild=3), interaction(channel=9), interaction(guild=None)):
            await button(view, 'Confirm public post').callback(click)
            self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
        self.assertEqual(view.status, 'ready')

    async def test_concurrent_duplicate_only_posts_once(self):
        client = self.make_client(1, 2)
        view = self.confirmation(client)
        first, second = interaction(), interaction()
        entered, release = asyncio.Event(), asyncio.Event()
        async def send(*args, **kwargs):
            entered.set()
            await release.wait()
            return O(id=900, jump_url='https://discord.com/channels/1/2/900')
        first.channel.send.side_effect = send
        task = asyncio.create_task(button(view, 'Confirm public post').callback(first))
        await entered.wait()
        duplicate = asyncio.create_task(button(view, 'Confirm public post').callback(second))
        release.set()
        await asyncio.gather(task, duplicate)
        self.assertTrue(first.response.send_message.await_args.kwargs['ephemeral'])
        self.assertNotIn('DEMO', first.response.send_message.await_args.args[0])
        first.channel.send.assert_awaited_once()
        self.assertEqual(first.channel.send.await_args.args[0], 'Cleaned link from <@5>: <https://example.org/p#code=DEMO>')
        self.assertNotIn('reference', first.channel.send.await_args.kwargs)
        self.assertTrue(second.response.send_message.await_args.kwargs['ephemeral'])
        second.channel.send.assert_not_awaited()
        self.assertEqual(view.status, 'sent')
        self.assertEqual(view.cleaned, '')

    async def test_failed_and_uncertain_shares_never_retry_or_echo_errors(self):
        client = self.make_client(1, 2)
        for error, status in ((DeliveryFailure(True), 'uncertain'), (DeliveryFailure(), 'uncertain'),
                              (TimeoutError('PRIVATE_SYNTHETIC_MARKER'), 'uncertain')):
            with self.subTest(status=status, error=type(error).__name__):
                view = self.confirmation(client)
                first, duplicate = interaction(), interaction()
                first.channel.send.side_effect = error
                output = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    await button(view, 'Confirm public post').callback(first)
                    await button(view, 'Confirm public post').callback(duplicate)
                first.response.send_message.assert_awaited_once()
                self.assertTrue(first.response.send_message.await_args.kwargs['ephemeral'])
                self.assertNotIn('DEMO', first.response.send_message.await_args.args[0])
                first.channel.send.assert_awaited_once()
                duplicate.channel.send.assert_not_awaited()
                self.assertEqual(view.status, status)
                self.assertTrue(duplicate.response.send_message.await_args.kwargs['ephemeral'])
                self.assertNotIn('PRIVATE_SYNTHETIC_MARKER', output.getvalue())
                self.assertNotIn('DEMO', duplicate.response.send_message.await_args.args[0])

    async def test_missing_publication_permissions_or_channel_fail_closed(self):
        client = self.make_client(1, 2)
        for defect in ('missing permissions', 'no view', 'no send', 'wrong channel',
                       'wrong guild', 'missing channel'):
            with self.subTest(defect=defect):
                view = self.confirmation(client)
                click = interaction()
                destination = click.channel
                if defect == 'missing permissions':
                    del click.app_permissions
                elif defect == 'no view':
                    click.app_permissions.view_channel = False
                elif defect == 'no send':
                    click.app_permissions.send_messages = False
                elif defect == 'wrong channel':
                    click.channel.id = 8
                elif defect == 'wrong guild':
                    click.channel.guild.id = 8
                else:
                    del click.channel
                await button(view, 'Confirm public post').callback(click)
                destination.send.assert_not_awaited()
                for call in click.response.send_message.await_args_list:
                    self.assertTrue(call.kwargs['ephemeral'])
                    self.assertNotIn('DEMO', call.args[0])
                    self.assertNotIn('https://example.org', call.args[0])
                self.assertEqual(view.status, 'failed')

    async def test_settings_change_and_disable_revoke_pending_share(self):
        client = self.make_client(1, 2)
        for mode, channels, preview in (('off', [], False), ('slash', [8], False), ('slash', [2], True)):
            await client.runtime.store.change(1, 'slash', [2])
            view = self.confirmation(client)
            await client.runtime.store.change(1, mode, channels, preview)
            click = interaction()
            await button(view, 'Confirm public post').callback(click)
            self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
            self.assertEqual(view.cleaned, '')

    async def test_disable_orders_after_in_flight_request_and_blocks_next(self):
        client = self.make_client(1, 2)
        first, next_view = self.confirmation(client), self.confirmation(client)
        entered, release = asyncio.Event(), asyncio.Event()
        click = interaction()
        async def send(*args, **kwargs):
            entered.set()
            await release.wait()
            return O(id=900, jump_url='https://discord.com/channels/1/2/900')
        click.channel.send.side_effect = send
        send_task = asyncio.create_task(button(first, 'Confirm public post').callback(click))
        await entered.wait()
        disable = asyncio.create_task(client.runtime.store.change(1, 'off', []))
        await asyncio.sleep(0)
        self.assertFalse(disable.done())
        release.set()
        await asyncio.gather(send_task, disable)
        after = interaction()
        await button(next_view, 'Confirm public post').callback(after)
        self.assertTrue(after.response.send_message.await_args.kwargs['ephemeral'])

    async def test_expiry_clears_retained_details_and_confirmation(self):
        client = self.make_client(1, 2)
        view = LinkDetails('https://hidden.example/?utm_source=PRIVATE_SYNTHETIC_MARKER',
                           'https://example.org/', 5, 1, 2, client.runtime, 1)
        confirmation = self.confirmation(client)
        view.confirmation = confirmation
        view.deadline = 0
        click = interaction()
        await button(view, 'View details').callback(click)
        self.assertEqual(view.url, '')
        self.assertEqual(confirmation.cleaned, '')
        self.assertNotIn('hidden.example', click.response.send_message.await_args.args[0])
        self.assertEqual(len(client.runtime.views), 0)

    async def test_absolute_timer_capacity_and_settings_wipe(self):
        client = self.make_client(1, 2)
        with patch('pilot.DETAIL_SECONDS', 0.01):
            timed = LinkDetails('https://example.org/private', '', 5, 1, 2, client.runtime, 1)
            await asyncio.sleep(0.03)
            self.assertEqual(timed.url, '')
        first = LinkDetails('https://hidden.example/private', '', 5, 1, 2, client.runtime, 1)
        for _ in range(MAX_VIEWS):
            LinkDetails('https://example.org/private', '', 5, 1, 2, client.runtime, 1)
        self.assertEqual(len(client.runtime.views), MAX_VIEWS)
        self.assertEqual(first.url, '')
        await command(client, 'linkpolicy').callback(interaction(manager=True), 'off')
        self.assertEqual(len(client.runtime.views), 0)


class PolicyHandlerTests(OfflineClientTestCase):
    async def test_visibility_preference_survives_mode_change_when_omitted(self):
        client = self.make_client(1, 2)
        cmd = command(client, 'linkpolicy')
        selected = O(id=2, guild=O(id=1), type=discord.ChannelType.text)
        await cmd.callback(interaction(manager=True), 'slash', selected, True)
        await cmd.callback(interaction(manager=True), 'off')
        await cmd.callback(interaction(manager=True), 'slash', selected)
        self.assertTrue(client.runtime.store.get(1).private_preview)
        await cmd.callback(interaction(manager=True), 'slash', selected, False)
        self.assertFalse(client.runtime.store.get(1).private_preview)

    async def test_restarted_client_keeps_tenants_and_old_views_disabled(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder) / 'settings.sqlite3'
            old = self.make_client(1, 2, settings_path=path, enabled_guilds=[3])
            await old.runtime.store.change(3, 'slash', [4], True)
            view = ShareConfirmation('https://example.org/', 5, 1, 2, old.runtime, 1)
            await old.runtime.store.change(1, 'off', [])
            await old.close()
            fresh = self.make_client(1, 2, settings_path=path, enabled_guilds=[3])
            try:
                for guild, channel, expected_url in ((1, 2, False), (1, 4, False), (3, 2, False), (3, 4, True)):
                    click = interaction(guild=guild, channel=channel)
                    await command(fresh, guild=guild).callback(click, 'https://example.org/?utm_source=DEMO')
                    sent = click.response.send_message.await_args
                    self.assertTrue(sent.kwargs['ephemeral'])
                    self.assertEqual('https://example.org/' in sent.args[0], expected_url)
                click = interaction()
                await button(view, 'Confirm public post').callback(click)
                self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
                self.assertEqual(view.cleaned, '')
            finally:
                await fresh.close()

    async def test_permissions_checked_in_handler_and_errors_deny(self):
        client = self.make_client(1, 2)
        cmd = command(client, 'linkpolicy')
        missing = interaction()
        del missing.permissions
        for click in (interaction(), missing, interaction(guild=None, manager=True), interaction(guild=8, manager=True)):
            await cmd.callback(click, 'off')
            self.assertEqual(client.runtime.store.get(1).mode, 'slash')
            self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
        await cmd.callback(interaction(manager=True), 'off')
        self.assertEqual(client.runtime.store.get(1).mode, 'off')

    async def test_explicit_named_channel_and_listener_opt_in(self):
        client = self.make_client(1, 2, True, enabled_guilds=[3])
        self.assertEqual(client.runtime.store.get(1).mode, 'slash')
        self.assertIsNone(client.runtime.store.get(3))
        cmd = command(client, 'linkpolicy')
        for selected in (None, O(id=2, guild=O(id=3), type=discord.ChannelType.text),
                         O(id=2, guild=O(id=1), type=discord.ChannelType.public_thread),
                         O(id=8, guild=O(id=1), type=discord.ChannelType.text)):
            await cmd.callback(interaction(manager=True), 'automatic', selected)
            self.assertEqual(client.runtime.store.get(1).mode, 'slash')
        selected = O(id=2, guild=O(id=1), type=discord.ChannelType.text)
        await cmd.callback(interaction(manager=True), 'automatic', selected)
        self.assertEqual(client.runtime.store.get(1).mode, 'automatic')
        command_only = self.make_client(10, 20)
        await command(command_only, 'linkpolicy', 10).callback(interaction(guild=10, channel=20, manager=True),
                        'automatic', O(id=20, guild=O(id=10), type=discord.ChannelType.text))
        self.assertEqual(command_only.runtime.store.get(10).mode, 'slash')
        self.assertFalse(command_only.intents.messages)
        self.assertIsNone(command_only._connection._messages)

    async def test_database_failure_denies_command_and_pending_share(self):
        client = self.make_client(1, 2)
        view = ShareConfirmation('https://example.org/', 5, 1, 2, client.runtime, 1)
        client.runtime.store.close()
        for name in ('cleanlink', 'linkpolicy'):
            click = interaction(manager=True)
            await command(client, name).callback(click, 'https://example.org/?utm_source=demo' if name == 'cleanlink' else 'off')
            self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])
            self.assertNotIn('https://', click.response.send_message.await_args.args[0])
        click = interaction()
        await button(view, 'Confirm public post').callback(click)
        self.assertTrue(click.response.send_message.await_args.kwargs['ephemeral'])

    async def test_restart_preserves_tenants_and_off_no_seed_reset(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder) / 'settings.sqlite3'
            store = PolicyStore(path)
            store.seed(1, 2)
            a = await store.change(1, 'off', [])
            b = await store.change(3, 'slash', [4], True)
            store.close()
            store = PolicyStore(path)
            try:
                store.seed(1, 2)
                self.assertEqual(store.get(1), a)
                self.assertEqual(store.get(3), b)
                self.assertIsNone(store.get(9))
                for guild, channel in ((1, 2), (1, 4), (3, 2), (9, 4)):
                    async with store.guard(guild, channel) as policy:
                        self.assertIsNone(policy)
                self.assertEqual([x[1] for x in store.db.execute('PRAGMA table_info(guild_policy)')],
                                 ['guild_id', 'mode', 'channels', 'private_preview', 'revision', 'keep_affiliate'])
                self.assertNotIn(b'https://', path.read_bytes())
            finally:
                store.close()


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_attempt_on_definite_uncertain_and_disconnect(self):
        for status, definite in ((403, True), (429, True), (500, False), (408, False), (302, False)):
            response = O(status=status, json=AsyncMock(return_value={}))
            context = O(__aenter__=AsyncMock(return_value=response), __aexit__=AsyncMock(return_value=False))
            # Special methods must be on a type, so use an async context-manager mock.
            from unittest.mock import MagicMock
            context = MagicMock()
            context.__aenter__.return_value = response
            session = O(request=Mock(return_value=context))
            with self.assertRaises(DeliveryFailure) as caught:
                await OneAttemptAdapter().request(O(method='POST', url='https://discord.invalid/synthetic'), session, payload={})
            self.assertEqual(caught.exception.definite, definite)
            session.request.assert_called_once()
            self.assertFalse(session.request.call_args.kwargs['allow_redirects'])
            response.json.assert_not_awaited()
        session = O(request=Mock(side_effect=TimeoutError('PRIVATE_SYNTHETIC_MARKER')))
        with self.assertRaises(DeliveryFailure) as caught:
            await OneAttemptAdapter().request(O(method='POST', url='https://discord.invalid/synthetic'), session)
        session.request.assert_called_once()
        self.assertNotIn('PRIVATE_SYNTHETIC_MARKER', str(caught.exception))

    async def test_library_payload_logs_suppressed(self):
        from delivery import quiet_library_logs
        quiet_library_logs()
        output = io.StringIO()
        root = logging.getLogger()
        handler = logging.StreamHandler(output)
        root.addHandler(handler)
        try:
            logging.getLogger('discord.http').error('PRIVATE_SYNTHETIC_MARKER')
            logging.getLogger('discord.ui.view').error('PRIVATE_SYNTHETIC_MARKER')
        finally:
            root.removeHandler(handler)
        self.assertEqual(output.getvalue(), '')


class DefensiveParsingTests(unittest.TestCase):
    def test_parser_does_not_retain_url_inputs_in_stdlib_cache(self):
        from urllib.parse import urlsplit as cached
        from cleaner import clean_url, describe_layers, inspect_nested
        cached.cache_clear()
        url = 'https://example.org/?url=https%3A%2F%2Fexample.net%2F%3Futm_source%3DPRIVATE_SYNTHETIC_MARKER'
        for operation in (parse_web_url, clean_url, describe_layers, inspect_nested, direct_alternative):
            operation(url)
        self.assertEqual(cached.cache_info().currsize, 0)

    def test_invalid_ports_and_format_characters_are_rejected(self):
        for url in ('https://example.org:invalid/', 'https://example.org:99999/', 'https://example.org/\u200bpage'):
            self.assertIsNone(parse_web_url(url))
