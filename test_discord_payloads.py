"""Replay synthetic command events and capture normal channel HTTP posts offline."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
from discord.interactions import async_context

from testing_support import OfflineClientTestCase

GUILD = 100000000000100001
CHANNEL = 100000000000100002
BOT = 100000000000100003


def message_data(message_id, content='', *, private=False):
    return {
        'id': str(message_id), 'channel_id': str(CHANNEL), 'content': content,
        'author': {'id': str(BOT), 'username': 'synthetic-bot', 'discriminator': '0',
                   'avatar': None, 'bot': True},
        'type': 0, 'timestamp': '2026-01-01T00:00:00+00:00',
        'edited_timestamp': None, 'tts': False, 'mention_everyone': False,
        'mentions': [], 'mention_roles': [], 'attachments': [], 'embeds': [],
        'pinned': False, 'flags': 64 if private else 0,
    }


class DiscordPayloadTests(OfflineClientTestCase):
    async def test_all_twenty_dispatched_as_discord_interactions(self):
        client = self.make_client(GUILD, CHANNEL)
        await client._async_setup_hook()
        state = client._connection
        state.user = discord.ClientUser(state=state, data=message_data(1)['author'])
        guild = state._get_or_create_unavailable_guild(GUILD)
        guild._add_channel(discord.TextChannel(state=state, guild=guild, data={
            'id': str(CHANNEL), 'name': 'original-content', 'type': 0, 'position': 0,
        }))
        tree = state._command_tree
        rows = (Path(__file__).with_name('TRACKING-TEST-CASES.tsv')
                .read_text(encoding='utf-8-sig').splitlines())
        self.assertEqual(len(rows), 20)
        for i, (name, url, expected) in enumerate((line.split('\t') for line in rows), 1):
            with self.subTest(case=i, name=name):
                interaction_id = str(100000000000000000 + i)
                interaction = discord.Interaction(state=state, data={
                    'id': interaction_id, 'type': 2, 'token': 'synthetic-not-a-credential',
                    'version': 1, 'guild_id': str(GUILD), 'application_id': str(BOT),
                    'app_permissions': str(3072), 'attachment_size_limit': 10485760,
                    'channel': {'id': str(CHANNEL), 'type': 0,
                                'name': 'original-content', 'position': 0},
                    'member': {
                        'user': {'id': '50001', 'username': 'synthetic-member',
                                 'discriminator': '0', 'avatar': None},
                        'roles': [], 'joined_at': '2026-01-01T00:00:00+00:00',
                        'deaf': False, 'mute': False, 'permissions': '0', 'flags': 0,
                    },
                    'data': {'id': '100000000000000099', 'name': 'cleanlink', 'type': 1,
                             'guild_id': str(GUILD), 'options': [
                                 {'name': 'link', 'type': 3, 'value': url}]},
                })
                send = AsyncMock(return_value={'interaction': {'id': interaction_id}})
                edit = AsyncMock(return_value=message_data(8000 + i, private=True))
                public_requests = []

                async def capture_public(route, **kwargs):
                    self.assertEqual(route.method, 'POST')
                    self.assertEqual(route.path, '/channels/{channel_id}/messages')
                    self.assertEqual(route.channel_id, CHANNEL)
                    public_requests.append(kwargs['json'])
                    return message_data(9000 + i, kwargs['json']['content'])

                client.http.request = AsyncMock(side_effect=capture_public)
                marker = async_context.set(SimpleNamespace(
                    create_interaction_response=send,
                    edit_original_interaction_response=edit,
                ))
                try:
                    await tree._call(interaction)
                finally:
                    async_context.reset(marker)
                self.assertFalse(interaction.command_failed)
                send.assert_awaited_once()
                payload = send.await_args.kwargs['params'].payload
                self.assertEqual(payload['type'], 4)
                private_data = payload['data']
                self.assertEqual(private_data['flags'], 4 | 64)
                self.assertEqual(private_data['allowed_mentions']['parse'], [])
                if url == expected:
                    client.http.request.assert_not_awaited()
                    edit.assert_not_awaited()
                    self.assertEqual(private_data['components'][0]['components'][0]['label'], 'View details')
                    prefix = ('<https://example.org/p>' if name == 'Embedded destination not followed'
                              else 'Recognized login' if name == 'Potential authentication link'
                              else 'No tracking parameters recognized')
                    self.assertTrue(private_data['content'].startswith(prefix))
                else:
                    client.http.request.assert_awaited_once()
                    edit.assert_not_awaited()  # No "Posted the cleaned link" note: the private ack is deleted.
                    self.assertEqual(len(public_requests), 1)
                    public = public_requests[0]
                    self.assertRegex(public['content'].splitlines()[0], rf'^Cleaned link from <@\d+>: <{__import__("re").escape(expected)}>$')
                    self.assertEqual(public['flags'], 4)
                    self.assertEqual(public['allowed_mentions']['parse'], [])
                    self.assertNotIn('message_reference', public)
                    self.assertNotIn('interaction_metadata', public)
                    self.assertNotIn('interaction', public)
                    self.assertNotIn(url, public['content'])
                    self.assertNotIn(url, private_data['content'])
                    self.assertNotIn('components', private_data)
                    self.assertEqual([c['label'] for c in public['components'][0]['components']], ['Details', 'Delete'])
