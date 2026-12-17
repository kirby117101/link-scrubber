"""Independent regression cases from the product/privacy review. Offline only."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import discord

from cleaner import direct_alternative, has_access_fields, has_blocked_credentials, inspect_nested
from policy import PolicyStore
from pilot import create_client


class IndependentCredentialRegressions(unittest.TestCase):
    def test_router_fragment_credentials_cannot_be_published(self):
        for field in ('token', 'access_token', 'reset_token', 'sessionid', 'password'):
            with self.subTest(field=field):
                url = 'https://example.org/?utm_source=demo#/page?' + field + '=FAKE'
                self.assertTrue(has_blocked_credentials(url))
                self.assertTrue(has_access_fields(url, allow_nyt_gift=True))

    def test_embedded_router_credential_is_not_a_direct_candidate(self):
        url = ('https://example.com/go?url=https%3A%2F%2Fexample.org%2F'
               '%3Futm_source%3Ddemo%23%2Fpage%3Ftoken%3DFAKE')
        self.assertIsNone(direct_alternative(url))

    def test_unrelated_url_valued_field_is_not_a_destination(self):
        url = 'https://example.com/compare?product=https%3A%2F%2Fexample.org%2F%3Futm_source%3Ddemo'
        self.assertIsNone(direct_alternative(url))

    def test_exhausted_nested_inspection_does_not_mean_no_nested_url(self):
        url = ('https://wrapper.example/?'
               + '&'.join('a%d=x' % i for i in range(96))
               + '&url=https%3A%2F%2Fexample.org%2F%3Ftoken%3DFAKE&utm_source=demo')
        self.assertEqual(inspect_nested(url), 'limit')
        self.assertIsNone(direct_alternative(url))

    def test_gift_exception_does_not_override_recognized_credential(self):
        gift = 'https://www.nytimes.com/12?unlocked_article_code=FAKE&smid=nytcore-ios-share'
        self.assertFalse(has_access_fields(gift, allow_nyt_gift=True))
        self.assertTrue(has_access_fields(gift, allow_nyt_gift=False))
        self.assertTrue(has_blocked_credentials(gift + '#/page?access_token=FAKE'))
        self.assertTrue(has_access_fields(gift + '#/page?access_token=FAKE', allow_nyt_gift=True))


class IndependentTenantRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_disable_survives_restart_and_invalidates_pending_revision(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = str(Path(folder) / 'test-settings.sqlite3')
            store = PolicyStore(path)
            first = await store.change(1, 'slash', [10])
            second = await store.change(2, 'slash', [20], True)
            await store.change(1, 'off', [])
            store.close()
            reopened = PolicyStore(path)
            try:
                async with reopened.guard(1, 10, first.revision) as policy:
                    self.assertIsNone(policy)
                async with reopened.guard(2, 20, second.revision) as policy:
                    self.assertIsNotNone(policy)
                    self.assertTrue(policy.private_preview)
                async with reopened.guard(2, 10) as policy:
                    self.assertIsNone(policy)
            finally:
                reopened.close()

    async def test_changed_channel_and_revision_revoke_old_action(self):
        store = PolicyStore()
        try:
            old = await store.change(1, 'slash', [10])
            await store.change(1, 'slash', [11])
            async with store.guard(1, 10, old.revision) as policy:
                self.assertIsNone(policy)
            async with store.guard(1, 11, old.revision) as policy:
                self.assertIsNone(policy)
            async with store.guard(1, 11) as policy:
                self.assertIsNotNone(policy)
        finally:
            store.close()


class IndependentPublicationRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_fragment_credentials_and_inspection_limits_stay_private_in_handler(self):
        client = create_client(1, 10)
        command = client._connection._command_tree.get_command('cleanlink', guild=discord.Object(id=1))
        cases = (
            ('https://example.org/?utm_source=demo#/page?access_token=FAKE', 'cannot publish'),
            ('https://wrapper.example/?' + '&'.join('a%d=x' % i for i in range(96))
             + '&url=https%3A%2F%2Fexample.org%2F%3Ftoken%3DFAKE&utm_source=demo', 'inspection limit'),
        )
        try:
            for url, explanation in cases:
                with self.subTest(explanation=explanation):
                    response = AsyncMock()
                    interaction = SimpleNamespace(guild_id=1, channel_id=10,
                                                  user=SimpleNamespace(id=5), response=response)
                    await command.callback(interaction, url)
                    args, kwargs = response.send_message.await_args
                    self.assertTrue(kwargs['ephemeral'])
                    self.assertIn(explanation, args[0])
                    self.assertNotIn('FAKE', args[0])
                    self.assertNotIn('Share to channel', [item.label for item in kwargs['view'].children])
        finally:
            await client.close()

    async def test_corrupt_settings_and_unknown_tenants_fail_closed(self):
        store = PolicyStore()
        try:
            store.seed(1, 10)
            with store.db:
                store.db.execute('UPDATE guild_policy SET channels=? WHERE guild_id=?', ('invalid-json', 1))
            for guild in (1, 999):
                async with store.guard(guild, 10) as policy:
                    self.assertIsNone(policy)
        finally:
            store.close()
