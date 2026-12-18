"""Independent SDK component-dispatch acceptance evidence. No login or network."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import discord
from discord.interactions import async_context

from pilot import create_client, LinkDetails, MAX_VIEWS, ShareConfirmation


class SDKComponentReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_capacity_eviction_cannot_leave_confirmation_without_its_preview(self):
        client = create_client(1, 2)
        response = AsyncMock()
        cleaned = 'https://example.org/?keep=CHOSEN'
        try:
            command = client._connection._command_tree.get_command(
                'cleanlink', guild=discord.Object(id=1))
            await command.callback(SimpleNamespace(
                guild_id=1, channel_id=2, user=SimpleNamespace(id=5), response=response,
            ), 'https://example.org/?utm_source=PRIVATE-MARKER&keep=CHOSEN', True)
            parent = response.send_message.await_args.kwargs['view']
            runtime = client.runtime
            # Put this details view first in a full retention registry. Creating
            # its confirmation must evict the parent before assignment completes.
            for _ in range(MAX_VIEWS - 1):
                LinkDetails('https://example.org/?keep=FAKE', 'https://example.org/',
                            5, 1, 2, runtime, 1)
            self.assertEqual(len(runtime.views), MAX_VIEWS)
            share = next(button for button in parent.children
                         if button.label == 'Share to channel')
            prompt = AsyncMock()
            clicker = SimpleNamespace(guild_id=1, channel_id=2,
                                      user=SimpleNamespace(id=5), response=prompt)
            await share.callback(clicker)
            self.assertTrue(parent.expired)
            self.assertFalse(any(isinstance(view, ShareConfirmation)
                                 and not view.expired
                                 for view in runtime.views.values()))
            for call in prompt.send_message.await_args_list:
                self.assertTrue(call.kwargs['ephemeral'])
                self.assertNotIn('Exact URL: <>', call.args[0])
                offered = call.kwargs.get('view')
                self.assertTrue(offered is None or offered.expired)
            if parent.confirmation is not None:
                self.assertTrue(parent.confirmation.expired)
                confirm = next(button for button in parent.confirmation.children
                               if button.label == 'Confirm public post')
                blocked = AsyncMock()
                await confirm.callback(SimpleNamespace(
                    guild_id=1, channel_id=2, user=SimpleNamespace(id=5), response=blocked,
                ))
                for call in blocked.send_message.await_args_list:
                    self.assertTrue(call.kwargs['ephemeral'])
                    self.assertNotIn(cleaned, call.args[0])
        finally:
            await client.close()

    async def test_private_preview_share_and_confirm_through_real_component_dispatch(self):
        guild_id, channel_id, user_id, bot_id = 100, 200, 300, 400
        client = create_client(guild_id, channel_id)
        await client._async_setup_hook()
        state = client._connection
        state.user = discord.ClientUser(state=state, data={
            'id': str(bot_id), 'username': 'synthetic-bot',
            'discriminator': '0', 'avatar': None, 'bot': True,
        })
        guild = state._get_or_create_unavailable_guild(guild_id)
        guild._add_channel(discord.TextChannel(state=state, guild=guild, data={
            'id': str(channel_id), 'name': 'synthetic-lab', 'type': 0, 'position': 0,
        }))
        captured = []
        channel_requests = []
        ready = asyncio.Event()

        def message_data(message_id, content='synthetic response'):
            return {
                'id': str(message_id), 'channel_id': str(channel_id),
                'type': 0, 'content': content,
                'author': {'id': str(bot_id), 'username': 'synthetic-bot',
                           'discriminator': '0', 'avatar': None, 'bot': True},
                'timestamp': '2026-01-01T00:00:00+00:00', 'edited_timestamp': None,
                'tts': False, 'mention_everyone': False, 'mentions': [],
                'mention_roles': [], 'attachments': [], 'embeds': [],
                'pinned': False, 'flags': 0, 'components': [],
            }

        async def channel_capture(route, **kwargs):
            self.assertEqual(route.method, 'POST')
            self.assertEqual(route.path, '/channels/{channel_id}/messages')
            self.assertEqual(route.channel_id, channel_id)
            channel_requests.append(kwargs['json'])
            return message_data(900, kwargs['json']['content'])

        client.http.request = AsyncMock(side_effect=channel_capture)

        async def capture(interaction_id, token, **kwargs):
            captured.append(kwargs['params'].payload)
            ready.set()
            # send_message uses this ID when registering the returned view.
            return {'interaction': {
                'id': str(interaction_id),
                'response_message_id': str(500 + len(captured)),
            }}

        marker = async_context.set(SimpleNamespace(
            create_interaction_response=capture,
            edit_original_interaction_response=AsyncMock(return_value=message_data(901)),
        ))

        def interaction(interaction_id, interaction_type, data, message_id=None):
            payload = {
                'id': str(interaction_id), 'type': interaction_type,
                'token': 'synthetic-not-a-credential', 'version': 1,
                'guild_id': str(guild_id), 'application_id': str(bot_id),
                'attachment_size_limit': 10485760,
                'app_permissions': str(3072),
                'channel': {'id': str(channel_id), 'type': 0,
                            'name': 'synthetic-lab', 'position': 0},
                'member': {
                    'user': {'id': str(user_id), 'username': 'synthetic-member',
                             'discriminator': '0', 'avatar': None},
                    'roles': [], 'joined_at': '2026-01-01T00:00:00+00:00',
                    'deaf': False, 'mute': False, 'permissions': '0', 'flags': 0,
                },
                'data': data,
            }
            if message_id is not None:
                payload['message'] = {
                    'id': str(message_id), 'channel_id': str(channel_id),
                    'type': 0, 'content': 'synthetic response',
                    'author': {'id': str(bot_id), 'username': 'synthetic-bot',
                               'discriminator': '0', 'avatar': None, 'bot': True},
                    'timestamp': '2026-01-01T00:00:00+00:00', 'edited_timestamp': None,
                    'tts': False, 'mention_everyone': False, 'mentions': [],
                    'mention_roles': [], 'attachments': [], 'embeds': [],
                    'pinned': False, 'flags': 64, 'components': [],
                }
            return discord.Interaction(state=state, data=payload)

        async def click(message_id, label, interaction_id):
            button = next(
                item for row in captured[-1]['data']['components']
                for item in row['components'] if item['label'] == label
            )
            custom_id = button['custom_id']
            self.assertIn((2, custom_id), state._view_store._views[message_id])
            ready.clear()
            component = interaction(interaction_id, 3, {
                'component_type': 2, 'custom_id': custom_id,
            }, message_id)
            state._view_store.dispatch_view(2, custom_id, component)
            await asyncio.wait_for(ready.wait(), timeout=2)
            tasks = tuple(state._view_store._ViewStore__tasks)
            if tasks:
                await asyncio.gather(*tasks)
            return component

        original = 'https://example.org/?utm_source=PRIVATE-STRIPPED-MARKER&id=CHOSEN'
        cleaned = 'https://example.org/?id=CHOSEN'
        try:
            command = interaction(1000, 2, {
                'id': '1001', 'name': 'cleanlink', 'type': 1, 'guild_id': str(guild_id),
                'options': [{'name': 'link', 'type': 3, 'value': original},
                            {'name': 'private', 'type': 5, 'value': True}],
            })
            await state._command_tree._call(command)
            self.assertFalse(command.command_failed)
            self.assertEqual(captured[-1]['type'], 4)
            self.assertEqual(captured[-1]['data']['flags'], 4 | 64)

            await click(501, 'Share to channel', 1002)
            prompt = captured[-1]['data']
            self.assertEqual(prompt['flags'], 4 | 64)
            self.assertIn(f'Exact URL: <{cleaned}>', prompt['content'])
            self.assertIn('channel ID 200', prompt['content'])
            self.assertIn('Cancel', [item['label'] for row in prompt['components']
                                     for item in row['components']])

            await click(502, 'Confirm public post', 1003)
            acknowledgement = captured[-1]['data']
            self.assertEqual(len(captured), 3)
            self.assertTrue(all(event['data']['flags'] == 4 | 64 for event in captured))
            self.assertNotIn('https://', acknowledgement['content'])
            self.assertNotIn('PRIVATE-STRIPPED-MARKER', repr(captured))
            self.assertNotIn('components', acknowledgement)
            self.assertEqual(len(channel_requests), 1)
            public = channel_requests[0]
            self.assertEqual(public['flags'], 4)
            self.assertEqual(public['allowed_mentions']['parse'], [])
            self.assertFalse(public['allowed_mentions'].get('replied_user', False))
            self.assertRegex(public['content'], rf'^Cleaned link from <@\d+>: <{__import__("re").escape(cleaned)}>$')
            self.assertNotIn(original, public['content'])
            self.assertNotIn('PRIVATE-STRIPPED-MARKER', public['content'])
            # Only the Delete button, tied to the person the post is credited to.
            self.assertEqual([c['custom_id'] for row in public['components'] for c in row['components']],
                             [f'linkscrubber:delete:{public["content"].split("<@")[1].split(">")[0]}'])
            self.assertNotIn('message_reference', public)
            self.assertNotIn('interaction_metadata', public)
            self.assertNotIn('interaction', public)
            self.assertTrue(public['enforce_nonce'])
            self.assertEqual(len(public['nonce']), 24)
        finally:
            async_context.reset(marker)
            await client.close()
