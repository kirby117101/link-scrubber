"""Exercise the unattended CLI with synthetic credentials; never contact Discord."""
import asyncio
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import discord

from pilot import create_client, deployment_information
from run_service import main


class ServiceTests(unittest.TestCase):
    def test_file_credential_keeps_ordinary_message_listener_off(self):
        with TemporaryDirectory() as target:
            directory = Path(target)
            credential = directory / "discord-token"
            credential.write_text("synthetic-only\n", encoding="utf-8")
            args = ["--guild", "123", "--channel", "456", "--enable-guild", "789",
                    "--settings", str(directory / "settings.sqlite3"),
                    "--source-url", "https://example.org/source",
                    "--privacy-url", "https://example.org/privacy"]
            with patch.dict("run_service.os.environ", {"CREDENTIALS_DIRECTORY": target}), \
                    patch("run_service.create_client") as create:
                self.assertEqual(main(args), 0)
            create.assert_called_once_with(123, 456, settings_path=directory.resolve() / "settings.sqlite3",
                                           enabled_guilds=[789], source_url="https://example.org/source",
                                           privacy_url="https://example.org/privacy", allow_automatic=False,
                                           open_servers=False)
            create.return_value.run.assert_called_once_with("synthetic-only", log_handler=None)

    def test_allow_automatic_is_an_explicit_operator_flag(self):
        with TemporaryDirectory() as target:
            directory = Path(target)
            (directory / "discord-token").write_text("synthetic-only\n", encoding="utf-8")
            args = ["--guild", "123", "--channel", "456", "--settings", str(directory / "settings.sqlite3"),
                    "--token-file", str(directory / "discord-token"), "--allow-automatic",
                    "--source-url", "https://example.org/source", "--privacy-url", "https://example.org/privacy"]
            with patch("run_service.create_client") as create:
                self.assertEqual(main(args), 0)
            self.assertIs(create.call_args.kwargs["allow_automatic"], True)

    def test_invalid_token_does_not_start_or_echo(self):
        with TemporaryDirectory() as target:
            directory = Path(target)
            credential = directory / "discord-token"
            credential.write_text("synthetic token with spaces", encoding="utf-8")
            args = ["--guild", "123", "--channel", "456", "--settings", str(directory / "settings.sqlite3"),
                    "--token-file", str(credential), "--source-url", "https://example.org/source",
                    "--privacy-url", "https://example.org/privacy"]
            with redirect_stderr(StringIO()) as log, patch("run_service.create_client") as create:
                self.assertEqual(main(args), 1)
            create.assert_not_called()
            self.assertNotIn("synthetic", log.getvalue())

    def _service_args(self, directory, *extra):
        (directory / "discord-token").write_text("synthetic-only\n", encoding="utf-8")
        return ["--guild", "123", "--channel", "456", "--settings", str(directory / "settings.sqlite3"),
                "--token-file", str(directory / "discord-token"), "--source-url", "https://example.org/source",
                "--privacy-url", "https://example.org/privacy", *extra]

    def test_missing_message_content_intent_falls_back_to_slash_only(self):
        with TemporaryDirectory() as target:
            args = self._service_args(Path(target), "--allow-automatic")
            refused = discord.PrivilegedIntentsRequired(None)
            with redirect_stderr(StringIO()) as log, patch("run_service.create_client") as create:
                create.return_value.run.side_effect = [refused, None]
                self.assertEqual(main(args), 0)
            self.assertEqual([c.kwargs["allow_automatic"] for c in create.call_args_list], [True, False])
            self.assertIn("/cleanlink-only mode", log.getvalue())
            self.assertNotIn("synthetic", log.getvalue())

    def test_intent_refusal_without_automatic_is_not_retried(self):
        with TemporaryDirectory() as target:
            args = self._service_args(Path(target))
            with redirect_stderr(StringIO()) as log, patch("run_service.create_client") as create:
                create.return_value.run.side_effect = discord.PrivilegedIntentsRequired(None)
                self.assertEqual(main(args), 1)
            create.assert_called_once()
            self.assertIn("privileged intent", log.getvalue())

    def test_rejected_token_has_its_own_exit_code_and_never_echoes(self):
        with TemporaryDirectory() as target:
            args = self._service_args(Path(target))
            with redirect_stderr(StringIO()) as log, patch("run_service.create_client") as create:
                create.return_value.run.side_effect = discord.LoginFailure("synthetic-only rejected")
                self.assertEqual(main(args), 3)
            self.assertIn("set-token.ps1", log.getvalue())
            self.assertNotIn("synthetic", log.getvalue())

    def test_other_failures_name_only_the_error_class(self):
        with TemporaryDirectory() as target:
            args = self._service_args(Path(target))
            with redirect_stderr(StringIO()) as log, patch("run_service.create_client") as create:
                create.return_value.run.side_effect = RuntimeError("synthetic-only detail")
                self.assertEqual(main(args), 1)
            self.assertIn("(RuntimeError)", log.getvalue())
            self.assertNotIn("synthetic", log.getvalue())

    def test_deployment_links_reject_query_strings(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            main(["--guild", "123", "--channel", "456", "--settings", "unused",
                  "--source-url", "https://example.org/source?token=synthetic", "--privacy-url", "https://example.org/privacy"])
        self.assertEqual(error.exception.code, 2)

    def test_link_information_exposes_source_and_privacy_within_length_limit(self):
        async def verify():
            client = create_client(123, 456, source_url="https://example.org/source", privacy_url="https://example.org/privacy")
            try:
                tree = client._connection._command_tree
                self.assertFalse(client.intents.guild_messages)
                self.assertFalse(client.intents.message_content)
                self.assertLessEqual(len(deployment_information(True)), 2000)
                guild = discord.Object(id=123)
                with patch("pilot.respond", new_callable=AsyncMock) as respond:
                    await tree.get_command("linksource", guild=guild).callback(object())
                self.assertIn("<https://example.org/source>", respond.call_args.args[1])
                self.assertIn("<https://example.org/privacy>", respond.call_args.args[1])
            finally:
                await client.close()
        asyncio.run(verify())
