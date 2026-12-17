"""The hosted service's log keeps diagnostics (phases, rate-limit waits) and drops anything that could
hold a link, a message or a token."""
import logging
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import service_log
from run_service import main

SECRET = 'https://secret.example/path?tracking=SECRET'


def record(name, msg, args=(), level=logging.WARNING, exc=None):
    return logging.LogRecord(name, level, __file__, 1, msg, args, exc)


class ClockedHandler(service_log.CoarseHandler):
    def __init__(self, stream):
        ticks = iter(range(0, 1000, 5))
        super().__init__(stream, clock=lambda: next(ticks))


class CoarseHandlerTests(unittest.TestCase):
    def setUp(self):
        self.out = StringIO()
        self.handler = ClockedHandler(self.out)

    def test_rate_limit_wait_keeps_numbers_and_drops_the_request(self):
        line = self.handler.line(record(
            'discord.http', 'We are being rate limited. %s %s responded with 429. Retrying in %.2f seconds.',
            ('PUT', SECRET, 12.5)))
        self.assertIn('Retrying in 12.50 seconds', line)
        self.assertIn('429', line)
        self.assertNotIn('SECRET', line)
        self.assertNotIn('secret.example', line)
        self.assertTrue(line.startswith('log +5s WARNING discord.http:'))

    def test_text_argument_with_numeric_format_does_not_leak_or_crash(self):
        line = self.handler.line(record('discord.gateway', 'Shard %d session %s', (SECRET, SECRET)))
        self.assertNotIn('SECRET', line)
        self.assertIn('Shard', line)

    def test_discord_ids_are_hidden_but_small_numbers_kept(self):
        member, guild = 123456789012345678, 987654321098765432
        line = self.handler.line(record('discord.state', 'Member %s of guild %d left; shard %d, %d chunks, %.1fs',
                                        (member, guild, 3, 42, 1.5)))
        self.assertNotIn(str(member), line)
        self.assertNotIn(str(guild), line)
        self.assertIn('shard 3, 42 chunks, 1.5s', line)

    def test_mapping_arguments_are_hidden(self):
        line = self.handler.line(record('discord.client', 'Got %(what)s', ({'what': SECRET},)))
        self.assertNotIn('SECRET', line)

    def test_other_loggers_show_only_their_name_and_error_class(self):
        try:
            raise ValueError(SECRET)
        except ValueError:
            import sys
            info = sys.exc_info()
        line = self.handler.line(record('asyncio', 'Task failed: %s', (SECRET,), exc=info))
        self.assertIn('asyncio: message hidden (ValueError)', line)
        self.assertNotIn('SECRET', line)

    def test_library_exception_names_class_only(self):
        try:
            raise RuntimeError(SECRET)
        except RuntimeError:
            import sys
            info = sys.exc_info()
        line = self.handler.line(record('discord.client', 'Attempting a reconnect in %.2fs', (3.0,), exc=info))
        self.assertIn('Attempting a reconnect in 3.00s (RuntimeError)', line)
        self.assertNotIn('SECRET', line)

    def test_lines_are_capped_and_single_line(self):
        line = self.handler.line(record('discord.client', 'a\nb ' + 'x' * 1000))
        self.assertNotIn('\n', line)
        self.assertLess(len(line), 360)

    def test_emit_never_raises(self):
        class Broken:
            def write(self, _):
                raise OSError('closed')
        ClockedHandler(Broken()).emit(record('discord', 'hello'))


class CountingStreamTests(unittest.TestCase):
    def test_counts_lines_and_never_shows_them(self):
        out, now = StringIO(), [0.0]
        stream = service_log.CountingStream(out, every=60, clock=lambda: now[0])
        stream.write(SECRET + '\n')
        stream.write('more\nlines\n')
        now[0] = 61
        stream.write('later\n')
        stream.close()
        text = out.getvalue()
        self.assertNotIn('SECRET', text)
        self.assertNotIn('later', text)
        self.assertIn('printed 1 line(s)', text)
        self.assertIn('printed 3 line(s)', text)

    def test_close_with_nothing_pending_is_silent(self):
        out = StringIO()
        service_log.CountingStream(out).close()
        self.assertEqual(out.getvalue(), '')


class InstallTests(unittest.TestCase):
    def test_install_routes_library_records_and_remove_restores_quiet(self):
        out = StringIO()
        handler = service_log.install(out)
        try:
            logging.getLogger('discord.gateway').info('Shard ID %s has connected to Gateway (Session ID: %s).', None, SECRET)
            logging.getLogger('discord.http').debug('request %s', SECRET)  # below INFO: dropped
            logging.getLogger('asyncio').error('boom %s', SECRET)
        finally:
            service_log.remove(handler)
        text = out.getvalue()
        self.assertIn('has connected to Gateway', text)
        self.assertIn('asyncio: message hidden', text)
        self.assertNotIn('SECRET', text)
        self.assertNotIn(handler, logging.getLogger('discord').handlers)
        self.assertFalse(logging.getLogger('discord').propagate)
        self.assertNotIn(handler, logging.getLogger().handlers)

    def test_service_logs_library_warnings_without_secrets(self):
        with TemporaryDirectory() as target:
            directory = Path(target)
            (directory / 'discord-token').write_text('synthetic-only\n', encoding='utf-8')
            args = ['--guild', '123', '--channel', '456', '--settings', str(directory / 'settings.sqlite3'),
                    '--token-file', str(directory / 'discord-token'), '--source-url', 'https://example.org/source',
                    '--privacy-url', 'https://example.org/privacy']

            def run(token, log_handler=None):
                import sys
                logging.getLogger('discord.http').warning('Retrying in %.2f seconds for %s', 7.0, SECRET)
                print(SECRET, file=sys.stderr)  # library noise on stderr is counted, not shown

            with redirect_stderr(StringIO()) as log, patch('run_service.create_client') as create:
                create.return_value.run.side_effect = run
                self.assertEqual(main(args), 0)
        text = log.getvalue()
        self.assertIn('Retrying in 7.00 seconds', text)
        self.assertIn('printed 1 line(s)', text)
        self.assertNotIn('SECRET', text)
        self.assertNotIn('synthetic', text)
        self.assertFalse(any(isinstance(h, service_log.CoarseHandler) for h in logging.getLogger('discord').handlers))


if __name__ == '__main__':
    unittest.main()
