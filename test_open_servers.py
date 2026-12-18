"""Open servers: any server that invites the bot may use it, starting Off; plus the setup wiring."""
import contextlib
import io
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as O
from unittest.mock import AsyncMock, patch

import discord

from pilot import Runtime
from run_service import main
from test_pilot import replaceable
from testing_support import OfflineClientTestCase, interaction

ROOT = Path(__file__).resolve().parent
HOME, CHANNEL, STRANGER, STRANGER_CHANNEL = 1, 2, 777, 778


def global_command(client, name):
    return client._connection._command_tree.get_command(name)


class OpenServers(OfflineClientTestCase):
    def open_client(self, **kwargs):
        return self.make_client(HOME, CHANNEL, open_servers=True, **kwargs)

    def test_slash_only_open_bot_asks_for_no_message_access(self):
        client = self.open_client()
        self.assertFalse(client.intents.guild_messages)
        self.assertFalse(client.intents.message_content)
        self.assertFalse(client.runtime.can_listen(STRANGER, STRANGER_CHANNEL))

    def test_commands_are_global_when_open_and_per_server_when_closed(self):
        open_client = self.open_client()
        self.assertIsNotNone(global_command(open_client, 'cleanlink'))
        self.assertIsNotNone(global_command(open_client, 'linkpolicy'))
        closed = self.make_client(HOME, CHANNEL)
        self.assertIsNone(global_command(closed, 'cleanlink'))

    async def test_a_new_server_starts_off(self):
        client = self.open_client()
        event = interaction(guild=STRANGER, channel=STRANGER_CHANNEL)
        with patch('pilot.private_notice', new_callable=AsyncMock) as notice:
            await global_command(client, 'cleanlink').callback(event, 'https://example.org/?utm_source=x', False)
        self.assertIn('Link cleaning is off', notice.await_args.args[1])
        event.channel.send.assert_not_called()

    async def test_a_manager_turns_it_on_and_cleanlink_works(self):
        client = self.open_client()
        manager = interaction(guild=STRANGER, channel=STRANGER_CHANNEL, manager=True)
        channel = O(id=STRANGER_CHANNEL, guild=O(id=STRANGER), type=discord.ChannelType.text)
        with patch('pilot.private_notice', new_callable=AsyncMock) as notice:
            await global_command(client, 'linkpolicy').callback(manager, 'slash', channel, None, None)
        self.assertIn('Server policy saved: Manual', notice.await_args.args[1])
        member = interaction(guild=STRANGER, channel=STRANGER_CHANNEL)
        with patch('pilot.respond', new_callable=AsyncMock) as respond:
            await global_command(client, 'cleanlink').callback(member, 'https://example.org/?utm_source=x', False)
        self.assertIn('Cleaned link from <@5>: <https://example.org/>', respond.await_args.args[1])

    async def test_a_non_manager_cannot_turn_it_on(self):
        client = self.open_client()
        member = interaction(guild=STRANGER, channel=STRANGER_CHANNEL, manager=False)
        channel = O(id=STRANGER_CHANNEL, guild=O(id=STRANGER), type=discord.ChannelType.text)
        with patch('pilot.private_notice', new_callable=AsyncMock) as notice:
            await global_command(client, 'linkpolicy').callback(member, 'slash', channel, None, None)
        self.assertIn('Manage Guild permission', notice.await_args.args[1])
        self.assertIsNone(client.runtime.store.get(STRANGER))

    async def test_automatic_is_refused_on_a_slash_only_open_bot(self):
        client = self.open_client()
        manager = interaction(guild=STRANGER, channel=STRANGER_CHANNEL, manager=True)
        channel = O(id=STRANGER_CHANNEL, guild=O(id=STRANGER), type=discord.ChannelType.text)
        with patch('pilot.private_notice', new_callable=AsyncMock) as notice:
            await global_command(client, 'linkpolicy').callback(manager, 'automatic', channel, None, None)
        self.assertIn('Automatic is unavailable', notice.await_args.args[1])
        self.assertIsNone(client.runtime.store.get(STRANGER))

    async def test_open_bot_with_automatic_replaces_posts_in_an_opted_in_server(self):
        client = self.open_client(allow_automatic=True)
        self.assertTrue(client.intents.message_content)
        msg = replaceable('https://example.com/?utm_source=x', channel=STRANGER_CHANNEL)
        msg.guild = O(id=STRANGER, me=object())
        with contextlib.redirect_stdout(io.StringIO()):
            await client.on_message(msg)  # not opted in yet: ignored
        msg.channel.send.assert_not_called()
        client.runtime.store.configure(STRANGER, 'automatic', [STRANGER_CHANNEL])
        with contextlib.redirect_stdout(io.StringIO()):
            await client.on_message(msg)
        self.assertEqual(msg.channel.send.await_args.args[0], 'Cleaned link from <@555>: <https://example.com/>')
        msg.delete.assert_awaited_once()

    def test_never_listens_in_direct_messages(self):
        runtime = Runtime(store=None, listen_anywhere=True)
        self.assertFalse(runtime.can_listen(None, 5))
        self.assertTrue(runtime.can_listen(STRANGER, 5))

    def test_closed_bot_still_refuses_unknown_servers(self):
        client = self.make_client(HOME, CHANNEL, allow_automatic=True)
        self.assertFalse(client.runtime.can_listen(STRANGER, STRANGER_CHANNEL))
        self.assertTrue(client.runtime.can_listen(HOME, CHANNEL))


class ServiceFlag(unittest.TestCase):
    def test_open_servers_flag_reaches_the_client(self):
        import tempfile
        with tempfile.TemporaryDirectory() as target:
            directory = Path(target)
            (directory / 'discord-token').write_text('synthetic-only', encoding='utf-8')
            args = ['--guild', '123', '--channel', '456', '--settings', str(directory / 's.sqlite3'),
                    '--token-file', str(directory / 'discord-token'), '--source-url', 'https://example.org/s',
                    '--privacy-url', 'https://example.org/p', '--open-servers']
            with patch('run_service.create_client') as create:
                self.assertEqual(main(args), 0)
            self.assertTrue(create.call_args.kwargs['open_servers'])


class SetupWiring(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding='utf-8')

    def test_cmd_only_starts_the_wizard(self):
        lines = [l for l in self.read('Setup-Link-scrubber.cmd').splitlines()
                 if l.strip() and not l.lower().startswith(('rem', '@echo'))]
        self.assertEqual(lines[0], 'powershell -NoProfile -ExecutionPolicy Bypass -File '
                                   '"%~dp0deploy\\windows\\setup-wizard.ps1"')
        self.assertEqual([l.strip() for l in lines[1:]], ['echo.', 'pause'])

    def test_wizard_uses_the_reviewed_scripts_and_keeps_safe_defaults(self):
        wizard = self.read('deploy/windows/setup-wizard.ps1')
        for script in ('install.ps1', 'set-token.ps1', 'manage.ps1'):
            self.assertIn(script, wizard)
        self.assertIn("Ask-YesNo 'Turn on automatic updates?' $false", wizard)  # updates off unless chosen
        self.assertIn('$installArgs.NoAutoUpdate = $true', wizard)
        self.assertNotIn('Invoke-WebRequest', wizard)  # nothing downloaded except via git and winget
        self.assertNotIn('Invoke-Expression', wizard)
        self.assertNotRegex(wizard, r'(?i)read-host[^\n]*token')  # the token is only read by set-token.ps1
        # Slash-only invites ask for View Channel + Send Messages only; Automatic's extra rights only if chosen.
        self.assertIn('if ($automatic) { 93184 } else { 3072 }', wizard)

    def test_runner_passes_open_servers_and_enabled_guilds(self):
        runner = self.read('deploy/windows/run-bot.ps1')
        self.assertIn("'--open-servers'", runner)
        self.assertIn("'--enable-guild'", runner)
        install = self.read('deploy/windows/install.ps1')
        self.assertIn('open_servers = [bool]$OpenServers', install)
        self.assertIn('enable_guilds = @($EnableGuild)', install)
        linux = self.read('deploy/install.sh')
        self.assertIn('--open-servers) extra+=("--open-servers")', linux)

    def test_requirements_are_hash_locked(self):
        text = re.sub(r'\\\s*\n', ' ', self.read('requirements.txt').replace('\r\n', '\n'))
        pins = [l for l in text.splitlines() if l.strip() and not l.startswith('#')]
        self.assertGreaterEqual(len(pins), 11)
        for line in pins:
            with self.subTest(line=line.split()[0]):
                self.assertRegex(line, r'^\S+==\S+ ')
                self.assertRegex(line, r'--hash=sha256:[0-9a-f]{64}')

    def test_evidence_reads_hash_locked_pins_with_either_line_ending(self):
        import collect_evidence
        original = (ROOT / 'requirements.txt').read_text(encoding='utf-8').replace('\r\n', '\n')
        import tempfile
        for ending in ('\n', '\r\n'):
            with self.subTest(ending=repr(ending)), tempfile.TemporaryDirectory() as folder:
                (Path(folder) / 'requirements.txt').write_bytes(original.replace('\n', ending).encode('utf-8'))
                with patch.object(collect_evidence, 'ROOT', Path(folder)):
                    pins, _ = collect_evidence.dependencies()
            self.assertIn('11 pinned dependencies', pins['check'])
            self.assertNotIn('missing', pins['detail'])

    def test_ci_actions_are_pinned_to_commits(self):
        uses = re.findall(r'uses:\s*(\S+)', self.read('.github/workflows/test.yml'))
        self.assertTrue(uses)
        for action in uses:
            with self.subTest(action=action):
                self.assertRegex(action, r'@[0-9a-f]{40}$')


if __name__ == '__main__':
    unittest.main()
