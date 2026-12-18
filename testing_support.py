"""Offline test helpers. Never starts a client or contacts Discord."""
import unittest
from types import SimpleNamespace as O
from unittest.mock import AsyncMock
import discord
from pilot import create_client


class OfflineClientTestCase(unittest.IsolatedAsyncioTestCase):
    def make_client(self, *args, **kwargs):
        client = create_client(*args, **kwargs)
        self.addAsyncCleanup(client.close)
        return client


def interaction(user=5, guild=1, channel=2, manager=False):
    destination = O(id=channel, guild=O(id=guild), send=AsyncMock(return_value=O(
        id=900, jump_url=f'https://discord.com/channels/{guild}/{channel}/900')))
    return O(user=O(id=user, mention=f'<@{user}>'), guild_id=guild, channel_id=channel, channel=destination,
             permissions=discord.Permissions(manage_guild=manager),
             app_permissions=discord.Permissions(view_channel=True, send_messages=True),
             response=O(send_message=AsyncMock()), edit_original_response=AsyncMock())


def command(client, name='cleanlink', guild=1):
    return client._connection._command_tree.get_command(name, guild=discord.Object(id=guild))


def button(view, label):
    return next(item for item in view.children if item.label == label)
