"""Real discord.py command/component dispatch and reply serialization, offline."""
import asyncio
from types import SimpleNamespace as O
from unittest.mock import AsyncMock
import discord
from discord.interactions import async_context
from delivery import DeliveryFailure
from testing_support import OfflineClientTestCase

GUILD, CHANNEL, OWNER, BOT = 10001, 20001, 30001, 40001


def user(user_id=OWNER):
    return dict(id=str(user_id), username='synthetic-member', discriminator='0', avatar=None, bot=user_id == BOT)


def message_data(message_id, content='', author=OWNER):
    return dict(id=str(message_id), channel_id=str(CHANNEL), content=content, author=user(author),
                attachments=[], embeds=[], mentions=[], mention_roles=[], pinned=False,
                mention_everyone=False, tts=False, type=0, timestamp='2026-01-01T00:00:00+00:00', flags=0)


class ComponentDispatchTests(OfflineClientTestCase):
    async def asyncSetUp(self):
        self.client = self.make_client(GUILD, CHANNEL, True)
        await self.client._async_setup_hook()
        self.state = self.client._connection
        self.state.user = discord.ClientUser(state=self.state, data=user(BOT))
        self.guild = self.state._get_or_create_unavailable_guild(GUILD)
        self.channel = discord.TextChannel(state=self.state, guild=self.guild, data={
            'id': str(CHANNEL), 'name': 'disposable-lab', 'type': 0, 'position': 0})
        self.guild._add_channel(self.channel)
        self.events = []
        self.public_events = []
        self.public_ids = []
        self.counter = 70000
        self.send_error = None
        async def capture(interaction_id, *args, **kwargs):
            self.events.append(kwargs['params'].payload)
            return {'interaction': {'id': str(interaction_id), 'response_message_id': str(interaction_id + 100000)}}
        async def capture_channel(route, **kwargs):
            self.assertEqual(route.method, 'POST')
            self.assertEqual(route.path, '/channels/{channel_id}/messages')
            self.assertEqual(route.channel_id, CHANNEL)
            self.public_events.append(kwargs['json'])
            if self.send_error:
                raise self.send_error
            message_id = 500000 + len(self.public_events)
            self.public_ids.append(message_id)
            data = message_data(message_id, kwargs['json']['content'], BOT)
            data['components'] = kwargs['json'].get('components', [])
            return data
        self.client.http.request = AsyncMock(side_effect=capture_channel)
        self.adapter = O(create_interaction_response=AsyncMock(side_effect=capture),
                         edit_original_interaction_response=AsyncMock(return_value=message_data(900000, author=BOT)))
        marker = async_context.set(self.adapter)
        self.addCleanup(async_context.reset, marker)

    def event(self, kind, user_id=OWNER, guild=GUILD, channel=CHANNEL, permissions=0):
        self.counter += 1
        return {'id': str(self.counter), 'type': kind, 'token': 'synthetic-not-a-credential', 'version': 1,
                'guild_id': str(guild), 'application_id': str(BOT), 'attachment_size_limit': 10485760,
                'app_permissions': str(3072),
                'channel': {'id': str(channel), 'type': 0, 'name': 'disposable-lab', 'position': 0},
                'member': {'user': user(user_id), 'roles': [], 'joined_at': '2026-01-01T00:00:00+00:00',
                           'deaf': False, 'mute': False, 'permissions': str(permissions), 'flags': 0}}

    async def slash(self, url, private=False):
        event = self.event(2)
        event['data'] = {'id': '50001', 'name': 'cleanlink', 'type': 1, 'guild_id': str(GUILD),
                         'options': [{'name': 'url', 'type': 3, 'value': url}, {'name': 'private', 'type': 5, 'value': private}]}
        interaction = discord.Interaction(state=self.state, data=event)
        public_before = len(self.public_events)
        await self.state._command_tree._call(interaction)
        self.assertFalse(interaction.command_failed)
        self.assert_safe(self.events[-1]['data'], True)
        if len(self.public_events) > public_before:
            self.assertNotIn(url, self.events[-1]['data']['content'])
            return self.public_ids[-1], self.public_events[-1]
        return int(event['id']) + 100000, self.events[-1]['data']

    async def click(self, message_id, custom_id, **kwargs):
        event = self.event(3, **kwargs)
        event['message'] = message_data(message_id, author=BOT)
        event['data'] = {'component_type': 2, 'custom_id': custom_id}
        # Goes through Discord's component dispatch, item checks, and View callback.
        self.state.parse_interaction_create(event)
        tasks = tuple(self.state._view_store._ViewStore__tasks)
        if tasks:
            await asyncio.gather(*tasks)
        return int(event['id']) + 100000

    def control(self, data, label):
        return next(c['custom_id'] for row in data['components'] for c in row['components'] if c.get('label') == label)

    def assert_safe(self, data, private):
        self.assertEqual(data['flags'], 4 | (64 if private else 0))
        self.assertEqual(data['allowed_mentions']['parse'], [])
        self.assertFalse(data['allowed_mentions'].get('replied_user', False))
        self.assertNotIn('embeds', data)
        if not private:
            self.assertNotIn('message_reference', data)
            self.assertNotIn('interaction_metadata', data)
            self.assertNotIn('interaction', data)
            self.assertTrue(data['enforce_nonce'])

    async def test_wrapper_share_dispatch_exact_channel_cancel_and_single_post(self):
        original = 'https://hidden.example/go?url=https%3A%2F%2Fexample.org%2Fp%3Futm_source%3DPRIVATE_MARKER'
        message_id, preview = await self.slash(original)
        self.assert_safe(preview, True)
        self.assertNotIn('hidden.example', preview['content'])
        share_id = self.control(preview, 'Share to channel')
        for kwargs in ({'user_id': OWNER + 1}, {'guild': GUILD + 1}, {'channel': CHANNEL + 1}):
            await self.click(message_id, share_id, **kwargs)
            self.assert_safe(self.events[-1]['data'], True)
            self.assertNotIn('https://', self.events[-1]['data']['content'])
        confirmation_message = await self.click(message_id, share_id)
        prompt = self.events[-1]['data']
        self.assert_safe(prompt, True)
        self.assertIn(f'<#{CHANNEL}>', prompt['content'])
        self.assertIn('Exact URL: <https://example.org/p>', prompt['content'])
        self.control(prompt, 'Cancel')
        confirm_id = self.control(prompt, 'Confirm public post')
        await self.click(confirmation_message, confirm_id)
        self.assert_safe(self.events[-1]['data'], True)
        self.assertNotIn('https://', self.events[-1]['data']['content'])
        public = self.public_events[-1]
        self.assert_safe(public, False)
        self.assertEqual(public['content'], 'Cleaned link: <https://example.org/p>')
        count = len(self.events)
        public_count = len(self.public_events)
        await self.click(confirmation_message, confirm_id)
        self.assertEqual(len(self.events), count)  # Stopped view removed from dispatch.
        self.assertEqual(public_count, 1)
        self.assertEqual(len(self.public_events), public_count)
        self.assertTrue(all(e['data']['flags'] & 64 for e in self.events))
        self.assertNotIn('PRIVATE_MARKER', repr(self.public_events))
        self.assertNotIn('hidden.example', repr(self.public_events))

    async def test_details_other_viewer_never_receives_original_fields(self):
        message_id, public = await self.slash('https://example.org/p?utm_source=PRIVATE_MARKER')
        details_id = self.control(public, 'View details')
        await self.click(message_id, details_id, user_id=OWNER + 1)
        other = self.events[-1]['data']
        self.assert_safe(other, True)
        self.assertNotIn('PRIVATE_MARKER', other['content'])
        self.assertNotIn('utm_source', other['content'])
        await self.click(message_id, details_id)
        self.assertIn('PRIVATE_MARKER', self.events[-1]['data']['content'])
        await self.click(message_id, self.control(public, 'More information'), user_id=OWNER + 1)
        self.assertIn('Who sees the result', self.events[-1]['data']['content'])
        self.assert_safe(self.events[-1]['data'], True)

    async def test_stale_and_uncertain_components_cannot_post_again(self):
        for failure in (None, DeliveryFailure(), DeliveryFailure(True)):
            message_id, preview = await self.slash('https://example.org/?utm_source=DEMO#code=DEMO')
            confirm_message = await self.click(message_id, self.control(preview, 'Share to channel'))
            confirm_id = self.control(self.events[-1]['data'], 'Confirm public post')
            if failure is None:
                await self.client.runtime.store.change(GUILD, 'off', [])
            else:
                self.send_error = failure
            before = len(self.events)
            public_before = len(self.public_events)
            await self.click(confirm_message, confirm_id)
            self.send_error = None
            self.assertEqual(len(self.events), before + 1)
            self.assert_safe(self.events[-1]['data'], True)
            self.assertEqual(len(self.public_events), public_before + (failure is not None))
            await self.click(confirm_message, confirm_id)
            self.assertEqual(len(self.events), before + 1)
            self.assertEqual(len(self.public_events), public_before + (failure is not None))
            await self.client.runtime.store.change(GUILD, 'slash', [CHANNEL])

    async def test_manage_guild_contract_checks_actual_interaction_permissions(self):
        for permissions, mode in ((0, 'slash'), (32, 'off')):
            event = self.event(2, permissions=permissions)
            event['data'] = {'id': '50002', 'name': 'linkpolicy', 'type': 1, 'guild_id': str(GUILD),
                             'options': [{'name': 'mode', 'type': 3, 'value': 'off'}]}
            await self.state._command_tree._call(discord.Interaction(state=self.state, data=event))
            self.assertEqual(self.client.runtime.store.get(GUILD).mode, mode)
            self.assert_safe(self.events[-1]['data'], True)

    async def test_real_reply_request_contract_no_history_or_duplicates(self):
        await self.client.runtime.store.change(GUILD, 'automatic', [CHANNEL])
        msg = discord.Message(state=self.state, channel=self.channel,
                              data=message_data(60001, 'https://example.org/?utm_source=DEMO'))
        self.client.http.request = AsyncMock(return_value=message_data(60002, 'Cleaned link: <https://example.org/>', BOT))
        await self.client.on_message(msg)
        self.client.http.request.assert_awaited_once()
        call = self.client.http.request.await_args
        self.assertEqual(call.args[0].method, 'POST')
        self.assertEqual(call.args[0].path, '/channels/{channel_id}/messages')
        payload = call.kwargs['json']
        self.assertEqual(payload['content'], 'Cleaned link: <https://example.org/>')
        self.assertEqual(payload['flags'], 4)
        self.assertEqual(payload['allowed_mentions']['parse'], [])
        self.assertFalse(payload['allowed_mentions']['replied_user'])
        self.assertEqual(payload['message_reference']['message_id'], msg.id)
        self.assertTrue(payload['enforce_nonce'])
        self.assertEqual(payload['nonce'], str(msg.id))
        await self.client.on_message(msg)
        self.client.http.request.assert_awaited_once()
        self.assertIsNone(self.state._messages)

    async def test_refused_reply_posts_once_without_a_reference(self):
        import contextlib, io
        from types import SimpleNamespace
        await self.client.runtime.store.change(GUILD, 'automatic', [CHANNEL])
        msg = discord.Message(state=self.state, channel=self.channel,
                              data=message_data(60011, 'https://example.org/?utm_source=DEMO'))
        refused = discord.Forbidden(SimpleNamespace(status=403, reason='Forbidden'),
                                    {'code': 160002, 'message': 'Cannot reply without permission to read message history'})
        self.client.http.request = AsyncMock(side_effect=[refused, message_data(60012, 'Cleaned link: <https://example.org/>', BOT)])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            await self.client.on_message(msg)
        self.assertEqual(self.client.http.request.await_count, 2)
        first, second = (c.kwargs['json'] for c in self.client.http.request.await_args_list)
        self.assertEqual(first['message_reference']['message_id'], msg.id)
        self.assertNotIn('message_reference', second)
        self.assertEqual(second['content'], 'Cleaned link: <https://example.org/>')
        self.assertEqual((second['flags'], second['nonce'], second['allowed_mentions']['parse']), (4, str(msg.id), []))
        self.assertTrue(second['enforce_nonce'])
        self.assertIn('Read Message History', out.getvalue())
        self.assertNotIn('example.org', out.getvalue())
        await self.client.on_message(msg)  # the same message again: still no third request
        self.assertEqual(self.client.http.request.await_count, 2)
        self.assertIsNone(self.state._messages)

    async def test_automatic_disabled_or_private_preview_never_replies(self):
        msg = discord.Message(state=self.state, channel=self.channel,
                              data=message_data(60001, 'https://example.org/?utm_source=DEMO'))
        self.client.http.request = AsyncMock()
        for mode, preview in (('slash', False), ('off', False), ('automatic', True)):
            await self.client.runtime.store.change(GUILD, mode, [] if mode == 'off' else [CHANNEL], preview)
            await self.client.on_message(msg)
        self.client.http.request.assert_not_awaited()
