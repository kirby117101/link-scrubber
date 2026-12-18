"""Offline checks for separating public bot posts from private command context."""
import asyncio
import json
from types import SimpleNamespace as O
import unittest
from unittest.mock import AsyncMock, Mock, patch

import discord
from discord.http import HTTPClient
from discord.interactions import async_context
from discord.webhook.async_ import AsyncWebhookAdapter

from delivery import (DeliveryFailure, OneAttemptAdapter, PUBLIC_ACK, PUBLIC_FAILED,
                      PUBLIC_UNCERTAIN, respond)


PAYLOAD = 'Cleaned link: <https://example.org/pilot-live-basic?keep=1>'
PRIVATE_MARKER = 'FAKE-ORIGINAL-ONLY-1126'
GUILD, CHANNEL = 101, 202


def interaction(channel=None, **overrides):
    if channel is None:
        channel = O(id=CHANNEL, guild=O(id=GUILD), send=AsyncMock(
            return_value=O(id=303, jump_url=f'https://discord.com/channels/{GUILD}/{CHANNEL}/303')))
    values = dict(id=90001, guild_id=GUILD, channel_id=CHANNEL, channel=channel,
                  app_permissions=discord.Permissions(view_channel=True, send_messages=True),
                  response=O(send_message=AsyncMock()), edit_original_response=AsyncMock(),
                  delete_original_response=AsyncMock(),
                  data={'url': 'https://example.org/?utm_source=' + PRIVATE_MARKER})
    values.update(overrides)
    return O(**values)


class OfflineHTTP:
    """Run real SDK serialization and route selection without any HTTP session."""
    send_message = HTTPClient.send_message

    def __init__(self):
        self.calls = []

    async def request(self, route, **kwargs):
        self.calls.append((route, kwargs))
        return {'id': '303'}


class PlainPublicationTests(unittest.IsolatedAsyncioTestCase):
    async def test_sdk_posts_cleaned_message_without_original_interaction_or_reference(self):
        http = OfflineHTTP()
        sent = O(id=303, jump_url=f'https://discord.com/channels/{GUILD}/{CHANNEL}/303')
        state = O(http=http, allowed_mentions=discord.AllowedMentions.none(),
                  create_message=Mock(return_value=sent), store_view=Mock(), _get_guild=lambda _: None)
        channel = discord.PartialMessageable(state, id=CHANNEL, guild_id=GUILD, type=discord.ChannelType.text)
        view = discord.ui.View(timeout=900)
        self.addCleanup(view.stop)
        view.add_item(discord.ui.Button(label='View details', custom_id='synthetic-opaque-detail'))
        event = interaction(channel)

        result = await respond(event, PAYLOAD, ephemeral=False, view=view)

        self.assertIs(result, sent)
        self.assertEqual(len(http.calls), 1)
        route, kwargs = http.calls[0]
        self.assertEqual((route.method, route.path), ('POST', '/channels/{channel_id}/messages'))
        self.assertEqual(route.channel_id, CHANNEL)
        payload = kwargs['json']
        self.assertEqual(payload['content'], PAYLOAD)
        self.assertEqual(payload['flags'], 4)
        self.assertEqual(payload['allowed_mentions']['parse'], [])
        self.assertEqual(payload['components'][0]['components'][0]['label'], 'View details')
        self.assertTrue(payload['enforce_nonce'])
        self.assertRegex(payload['nonce'], r'^[0-9a-f]{24}$')
        self.assertNotEqual(payload['nonce'], str(event.id))
        self.assertFalse({'message_reference', 'interaction', 'interaction_metadata', 'application_id'} & payload.keys())
        self.assertNotIn(PRIVATE_MARKER, json.dumps(payload))
        state.store_view.assert_called_once_with(view, sent.id)
        args, options = event.response.send_message.await_args
        self.assertEqual(args, (PUBLIC_ACK,))
        self.assertTrue(options['ephemeral'])
        self.assertTrue(options['suppress_embeds'])
        self.assertNotIn('view', options)
        self.assertNotIn('https://', args[0])
        self.assertEqual(options['allowed_mentions'].to_dict()['parse'], [])
        # The public post speaks for itself: the private "preparing" note is removed, not turned into a receipt.
        event.edit_original_response.assert_not_awaited()
        event.delete_original_response.assert_awaited_once()

    async def test_private_result_never_calls_channel_send_or_edits_receipt(self):
        event = interaction()
        view = discord.ui.View()
        self.addCleanup(view.stop)
        await respond(event, 'Private result', view=view)
        event.channel.send.assert_not_awaited()
        event.edit_original_response.assert_not_awaited()
        args, options = event.response.send_message.await_args
        self.assertEqual(args, ('Private result',))
        self.assertTrue(options['ephemeral'])
        self.assertIs(options['view'], view)

    async def test_scope_mismatch_and_unverifiable_channel_fail_closed(self):
        channels = (None,
                    O(id=CHANNEL + 1, guild=O(id=GUILD), send=AsyncMock()),
                    O(id=CHANNEL, guild=O(id=GUILD + 1), send=AsyncMock()),
                    O(id=CHANNEL, send=AsyncMock()))
        for channel in channels:
            with self.subTest(channel=channel):
                event = interaction()
                event.channel = channel
                with self.assertRaises(DeliveryFailure) as caught:
                    await respond(event, PAYLOAD, ephemeral=False)
                self.assertTrue(caught.exception.definite)
                if channel is not None:
                    channel.send.assert_not_awaited()
                self.assertEqual(event.edit_original_response.await_args.kwargs['content'], PUBLIC_FAILED)

    async def test_missing_send_or_view_permission_is_private_failure(self):
        for permissions in (discord.Permissions.none(),
                            discord.Permissions(view_channel=True),
                            discord.Permissions(send_messages=True), None):
            with self.subTest(permissions=permissions):
                event = interaction(app_permissions=permissions)
                with self.assertRaises(DeliveryFailure) as caught:
                    await respond(event, PAYLOAD, ephemeral=False)
                self.assertTrue(caught.exception.definite)
                event.channel.send.assert_not_awaited()
                self.assertTrue(event.response.send_message.await_args.kwargs['ephemeral'])
                self.assertEqual(event.edit_original_response.await_args.kwargs['content'], PUBLIC_FAILED)

    async def test_no_read_history_permission_needed_for_standalone_publication(self):
        event = interaction()
        self.assertFalse(event.app_permissions.read_message_history)
        await respond(event, PAYLOAD, ephemeral=False)
        event.channel.send.assert_awaited_once()
        self.assertNotIn('reference', event.channel.send.await_args.kwargs)

    async def test_no_public_post_after_failed_private_acknowledgement(self):
        event = interaction()
        event.response.send_message.side_effect = TimeoutError(PRIVATE_MARKER)
        with self.assertRaises(DeliveryFailure) as caught:
            await respond(event, PAYLOAD, ephemeral=False)
        self.assertTrue(caught.exception.definite)
        self.assertNotIn(PRIVATE_MARKER, str(caught.exception))
        event.channel.send.assert_not_awaited()
        event.edit_original_response.assert_not_awaited()

    async def test_all_send_exceptions_are_uncertain_without_retry_or_error_echo(self):
        failures = [discord.HTTPException(O(status=status, reason='Synthetic'), PRIVATE_MARKER)
                    for status in (400, 404, 408, 429, 500)]
        failures += [discord.Forbidden(O(status=403, reason='Synthetic'), PRIVATE_MARKER),
                     TimeoutError(PRIVATE_MARKER), RuntimeError(PRIVATE_MARKER),
                     DeliveryFailure(True), DeliveryFailure()]
        for error in failures:
            with self.subTest(error=type(error).__name__):
                event = interaction()
                event.channel.send.side_effect = error
                with self.assertRaises(DeliveryFailure) as caught:
                    await respond(event, PAYLOAD, ephemeral=False)
                self.assertFalse(caught.exception.definite)
                self.assertNotIn(PRIVATE_MARKER, str(caught.exception))
                event.channel.send.assert_awaited_once()
                receipt = event.edit_original_response.await_args.kwargs['content']
                self.assertEqual(receipt, PUBLIC_UNCERTAIN)
                self.assertNotIn(PRIVATE_MARKER, receipt)
                self.assertNotIn('https://', receipt)
                self.assertEqual(event.response.send_message.await_count, 1)

    async def test_public_send_timeout_is_uncertain_and_not_retried(self):
        event = interaction()
        cancelled = []

        async def stalled_send(*args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(True)

        event.channel.send.side_effect = stalled_send
        with patch('delivery.PUBLIC_SEND_SECONDS', 0.01):
            with self.assertRaises(DeliveryFailure) as caught:
                await respond(event, PAYLOAD, ephemeral=False)
        self.assertFalse(caught.exception.definite)
        self.assertEqual(cancelled, [True])
        event.channel.send.assert_awaited_once()
        self.assertEqual(event.edit_original_response.await_args.kwargs['content'], PUBLIC_UNCERTAIN)

    async def test_failed_success_receipt_does_not_reclassify_or_repeat_publication(self):
        event = interaction()
        sent = event.channel.send.return_value
        event.delete_original_response.side_effect = TimeoutError(PRIVATE_MARKER)
        result = await respond(event, PAYLOAD, ephemeral=False)
        self.assertIs(result, sent)
        event.channel.send.assert_awaited_once()
        event.delete_original_response.assert_awaited_once()

    async def test_reference_injection_cannot_create_a_public_reply(self):
        event = interaction()
        with self.assertRaises(DeliveryFailure) as caught:
            await respond(event, PAYLOAD, ephemeral=False, reference=O(id=999))
        self.assertTrue(caught.exception.definite)
        event.channel.send.assert_not_awaited()

    async def test_each_publication_gets_a_distinct_opaque_nonce(self):
        first, second = interaction(), interaction()
        await respond(first, PAYLOAD, ephemeral=False)
        await respond(second, PAYLOAD, ephemeral=False)
        self.assertNotEqual(first.channel.send.await_args.kwargs['nonce'],
                            second.channel.send.await_args.kwargs['nonce'])

    async def test_private_calls_use_single_attempt_adapter_and_restore_context(self):
        original = AsyncWebhookAdapter()
        observed = []
        event = interaction()

        async def capture(*args, **kwargs):
            observed.append(async_context.get())

        event.response.send_message.side_effect = capture
        event.edit_original_response.side_effect = capture
        marker = async_context.set(original)
        try:
            await respond(event, PAYLOAD, ephemeral=False)
            self.assertEqual(len(observed), 1)  # The acknowledgement; on success it is deleted, not edited.
            self.assertTrue(all(isinstance(adapter, OneAttemptAdapter) for adapter in observed))
            self.assertIs(async_context.get(), original)
        finally:
            async_context.reset(marker)


if __name__ == '__main__':
    unittest.main()
