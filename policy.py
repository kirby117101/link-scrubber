"""Minimal guild settings. Never store submissions or Discord message content."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import sqlite3


@dataclass(frozen=True)
class Policy:
    guild_id: int
    mode: str
    channels: tuple[int, ...]
    private_preview: bool
    revision: int
    keep_affiliate: bool = False  # Keep affiliate/referral fields instead of removing them.


def validate(guild_id, mode, channels, private_preview, keep_affiliate=False):
    if type(guild_id) is not int or guild_id <= 0 or mode not in ('off', 'slash', 'automatic'):
        raise ValueError('Invalid policy')
    if type(private_preview) is not bool or type(keep_affiliate) is not bool or len(channels) > 10:
        raise ValueError('Invalid policy')
    if any(type(c) is not int or c <= 0 for c in channels) or len(set(channels)) != len(channels):
        raise ValueError('Invalid channels')
    if mode != 'off' and not channels:
        raise ValueError('An approved channel is required')


class PolicyStore:
    """One process only. The guild lock orders settings changes and outbound sends.

    Other processes / external database writers are unsupported. A completed disable
    prevents later sends; it cannot recall a request already handed to Discord.
    """
    def __init__(self, path=':memory:'):
        self._locks = {}
        self.db = sqlite3.connect(path, timeout=1)
        with self.db:
            self.db.execute('''CREATE TABLE IF NOT EXISTS guild_policy (
                guild_id INTEGER PRIMARY KEY, mode TEXT NOT NULL, channels TEXT NOT NULL,
                private_preview INTEGER NOT NULL, revision INTEGER NOT NULL)''')
            columns = {row[1] for row in self.db.execute('PRAGMA table_info(guild_policy)')}
            if 'keep_affiliate' not in columns:  # Databases from rc.4 and earlier.
                self.db.execute('ALTER TABLE guild_policy ADD COLUMN keep_affiliate INTEGER NOT NULL DEFAULT 0')

    def get(self, guild_id):
        try:
            row = self.db.execute('SELECT mode, channels, private_preview, revision, keep_affiliate FROM guild_policy WHERE guild_id=?', (guild_id,)).fetchone()
            if row is None:
                return None
            mode, raw, preview, revision, affiliate = row
            channels = json.loads(raw)
            if not isinstance(channels, list) or preview not in (0, 1) or affiliate not in (0, 1) \
                    or type(revision) is not int or revision < 1:
                return None
            validate(guild_id, mode, channels, bool(preview), bool(affiliate))
            return Policy(guild_id, mode, tuple(channels), bool(preview), revision, bool(affiliate))
        except (sqlite3.Error, ValueError, TypeError, OverflowError):
            return None

    def seed(self, guild_id, channel):
        validate(guild_id, 'slash', (channel,), False)
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO guild_policy (guild_id, mode, channels, private_preview, revision, keep_affiliate) '
                            'VALUES (?, ?, ?, ?, ?, ?)', (guild_id, 'slash', json.dumps([channel]), 0, 1, 0))

    def configure(self, guild_id, mode, channels, private_preview=False, keep_affiliate=False):
        """Synchronous startup/test primitive; handlers must use change()."""
        channels = tuple(channels)
        validate(guild_id, mode, channels, private_preview, keep_affiliate)
        with self.db:
            row = self.db.execute('SELECT revision FROM guild_policy WHERE guild_id=?', (guild_id,)).fetchone()
            if row is not None and self.get(guild_id) is None:
                raise ValueError('Unreadable existing policy')
            revision = row[0] + 1 if row else 1
            self.db.execute('INSERT OR REPLACE INTO guild_policy (guild_id, mode, channels, private_preview, revision, keep_affiliate) '
                            'VALUES (?, ?, ?, ?, ?, ?)',
                            (guild_id, mode, json.dumps(channels), int(private_preview), revision, int(keep_affiliate)))
        return Policy(guild_id, mode, channels, private_preview, revision, keep_affiliate)

    def lock(self, guild_id):
        return self._locks.setdefault(guild_id, asyncio.Lock())

    @asynccontextmanager
    async def guard(self, guild_id, channel_id, revision=None):
        async with self.lock(guild_id):
            policy = self.get(guild_id)
            if policy is None or policy.mode == 'off' or channel_id not in policy.channels or (revision is not None and policy.revision != revision):
                policy = None
            yield policy

    async def change(self, guild_id, mode, channels, private_preview=False, keep_affiliate=False):
        async with self.lock(guild_id):
            return self.configure(guild_id, mode, channels, private_preview, keep_affiliate)

    def close(self):
        self.db.close()
