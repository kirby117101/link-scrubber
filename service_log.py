"""Coarse service logging that keeps links, message text and tokens out of the log.

The hosted service used to send everything the Discord library printed to os.devnull, which also
hid why a login was slow. These helpers log what helps diagnose a connection (signing in, connected,
rate-limit waits with their seconds) without any text that could hold a link or a message:

- Discord library records keep their fixed message template; text arguments are replaced by '...' and
  only small numbers are filled in, so 'Retrying in 12.00 seconds' survives but a request URL, or a
  server, channel, member or message ID (a number of 10^9 or more), does not.
- Records from any other logger (asyncio and so on) keep only the logger name, level and exception class.
- Anything else printed to stderr is counted, not shown.
"""
import logging
import numbers
import re
import time

REDACTED = '...'  # ASCII: Windows may write stderr in a code page, not UTF-8
FORMAT_SPEC = re.compile(r'%[-#0 +]*\d*(?:\.\d+)?[diouxXeEfFgGcrsa]')


SMALL = 10 ** 9  # Discord IDs (server, channel, member, message) are far larger; counts, codes and seconds aren't


def _keep(value):
    return (isinstance(value, numbers.Real) and not isinstance(value, bool)
            and abs(value) < SMALL)


def _numbers_only(args):
    """Small numbers stay (seconds, status codes, shard and retry counts); IDs and text become '...'."""
    if isinstance(args, tuple):
        return tuple(a if _keep(a) else REDACTED for a in args)
    return REDACTED


def _with_redacted_args(template, args):
    """Fill numeric arguments; any format spec on a redacted argument falls back to '%s'."""
    safe = _numbers_only(args)
    try:
        return template % safe
    except (TypeError, ValueError, KeyError):
        pass
    loose = safe if isinstance(safe, tuple) else (safe,)
    try:
        return FORMAT_SPEC.sub('%s', template) % loose
    except (TypeError, ValueError, KeyError):
        return template.split('%', 1)[0].strip() + ' ' + REDACTED


class CoarseHandler(logging.Handler):
    """Writes one plain line per record to a stream, with none of the record's text arguments."""

    def __init__(self, stream, *, clock=time.monotonic):
        super().__init__(logging.INFO)
        self.stream, self.clock, self.started = stream, clock, clock()

    def line(self, record):
        name = record.name if isinstance(record.name, str) else 'unknown'
        library = name == 'discord' or name.startswith('discord.')
        if library and isinstance(record.msg, str):
            text = _with_redacted_args(record.msg, record.args) if record.args else record.msg
        else:
            text = 'message hidden'
        if record.exc_info and record.exc_info[0] is not None:
            text += f' ({record.exc_info[0].__name__})'
        text = ' '.join(text.split())[:300]
        return f'log +{self.clock() - self.started:.0f}s {record.levelname} {name}: {text}'

    def emit(self, record):
        try:
            self.stream.write(self.line(record) + '\n')
            self.stream.flush()
        except Exception:  # Logging must never take the service down.
            pass


class CountingStream:
    """Stands in for stderr: counts lines written and reports the count, never the text."""

    def __init__(self, stream, *, every=60.0, clock=time.monotonic):
        self.stream, self.every, self.clock = stream, every, clock
        self.pending, self.last = 0, None

    def write(self, text):
        self.pending += max(1, str(text).count('\n')) if text else 0
        now = self.clock()
        if self.pending and (self.last is None or now - self.last >= self.every):
            self.report(now)
        return len(text or '')

    def report(self, now=None):
        if self.pending:
            self.stream.write(f'Library printed {self.pending} line(s) of diagnostic output; '
                              'hidden to keep links and message text out of the log.\n')
            self.stream.flush()
            self.pending = 0
            self.last = self.clock() if now is None else now

    def flush(self):
        pass

    def close(self):
        self.report()


def install(stream):
    """Route the Discord library's and other loggers' records through CoarseHandler."""
    handler = CoarseHandler(stream)
    library = logging.getLogger('discord')
    library.handlers[:] = [handler]
    library.setLevel(logging.INFO)
    library.propagate = False
    # Other loggers reach the root logger at its default WARNING level; anything they print elsewhere
    # goes to stderr, which the service counts instead of showing.
    logging.getLogger().addHandler(handler)
    return handler


def remove(handler):
    """Undo install(): the library goes quiet again and the root logger drops the handler."""
    for logger in (logging.getLogger('discord'), logging.getLogger()):
        if handler in logger.handlers:
            logger.removeHandler(handler)
    library = logging.getLogger('discord')
    if not library.handlers:
        library.addHandler(logging.NullHandler())
