"""Private interaction receipts and ordinary channel publication, without input logs."""
import asyncio
import logging
import secrets
import aiohttp
from discord.interactions import async_context
from discord.webhook.async_ import AsyncWebhookAdapter

PUBLIC_SEND_SECONDS = 10
PUBLIC_ACK = 'Preparing a separate public post containing only the cleaned result.'
PUBLIC_FAILED = 'The cleaned link was not published. Ask a server manager to check this channel and the bot permissions.'
PUBLIC_UNCERTAIN = 'Publication could not be confirmed. Check the channel before starting again. No automatic retry will be made.'


class DeliveryFailure(Exception):
    def __init__(self, definite=False):
        self.definite = definite
        super().__init__('Delivery failed' if definite else 'Delivery uncertain')


class OneAttemptAdapter(AsyncWebhookAdapter):
    async def request(self, route, session, *, payload=None, multipart=None,
                      proxy=None, proxy_auth=None, files=None, params=None, **kwargs):
        if multipart or files or kwargs or route.method not in ('POST', 'PATCH'):
            raise DeliveryFailure(definite=True)
        try:
            async with session.request(
                route.method, route.url, json=payload, params=params, proxy=proxy,
                proxy_auth=proxy_auth, allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                if 200 <= response.status < 300:
                    return await response.json()
                raise DeliveryFailure(definite=400 <= response.status < 500 and response.status != 408)
        except DeliveryFailure:
            raise
        except Exception:
            raise DeliveryFailure() from None


async def _private_response(interaction, content, **kwargs):
    """Keep every interaction response private, including public-post receipts."""
    import discord
    adapter = async_context.get()
    marker = async_context.set(OneAttemptAdapter()) if isinstance(adapter, AsyncWebhookAdapter) else None
    try:
        return await interaction.response.send_message(
            content, ephemeral=True, suppress_embeds=True,
            allowed_mentions=discord.AllowedMentions.none(), **kwargs)
    finally:
        if marker is not None:
            async_context.reset(marker)


def _public_channel(interaction):
    """Never redirect a publication to a different or unverified channel."""
    try:
        guild_id, channel_id = interaction.guild_id, interaction.channel_id
        channel = interaction.channel
        channel_guild = getattr(getattr(channel, 'guild', None), 'id', None)
        if channel_guild is None:
            channel_guild = getattr(channel, 'guild_id', None)
        permissions = interaction.app_permissions
        if (type(guild_id) is not int or guild_id <= 0
                or type(channel_id) is not int or channel_id <= 0
                or type(channel.id) is not int or type(channel_guild) is not int
                or channel.id != channel_id or channel_guild != guild_id
                or permissions.view_channel is not True
                or permissions.send_messages is not True
                or not callable(getattr(channel, 'send', None))):
            raise DeliveryFailure(definite=True)
        return channel
    except DeliveryFailure:
        raise
    except Exception:
        raise DeliveryFailure(definite=True) from None


async def _private_receipt(interaction, content):
    """Receipt failure never changes the outcome of the separate public send."""
    import discord
    adapter = async_context.get()
    marker = async_context.set(OneAttemptAdapter()) if isinstance(adapter, AsyncWebhookAdapter) else None
    try:
        await interaction.edit_original_response(
            content=content, allowed_mentions=discord.AllowedMentions.none(), view=None, embeds=[])
    except Exception:
        pass
    finally:
        if marker is not None:
            async_context.reset(marker)


async def _remove_private_note(interaction):
    """After a public post went out, the private acknowledgement has nothing left to say: delete it."""
    try:
        await interaction.delete_original_response()
    except Exception:
        pass  # Only the person who ran the command could see it; they can dismiss it.


async def respond(interaction, content, *, ephemeral=True, receipt=None, **kwargs):
    """Public results are normal bot messages, never public interaction responses.

    Callers retain responsibility for current policy and final payload validation.
    The SDK uses the same opaque nonce for its internal send retries; no application
    retry or interaction-response fallback is made after a failed/uncertain send.
    """
    if ephemeral:
        return await _private_response(interaction, content, **kwargs)

    # A failed acknowledgement cannot lead to an unacknowledged public post.
    try:
        await _private_response(interaction, PUBLIC_ACK)
    except Exception:
        raise DeliveryFailure(definite=True) from None

    import discord
    send_started = False
    try:
        channel = _public_channel(interaction)
        if set(kwargs) - {'view'}:
            raise DeliveryFailure(definite=True)
        nonce = secrets.token_hex(12)  # Opaque, stable during the one send operation.
        async with asyncio.timeout(PUBLIC_SEND_SECONDS):
            send_started = True
            message = await channel.send(
                content, view=kwargs.get('view'), suppress_embeds=True,
                allowed_mentions=discord.AllowedMentions.none(), nonce=nonce)
    except Exception:
        # The SDK may have retried an earlier accepted request before its final
        # exception. Even a final 4xx cannot prove that nothing was published.
        failure = DeliveryFailure(definite=not send_started)
        await _private_receipt(interaction, PUBLIC_FAILED if failure.definite else PUBLIC_UNCERTAIN)
        raise failure from None

    if receipt is None:
        await _remove_private_note(interaction)  # The public post speaks for itself.
        return message
    try:
        receipt += ' ' + message.jump_url
    except (AttributeError, TypeError):
        pass
    await _private_receipt(interaction, receipt)
    return message


async def private_notice(interaction, content):
    try:
        await respond(interaction, content)
    except Exception:
        pass  # No second attempt: the first response may already have arrived.


def quiet_library_logs():
    logger = logging.getLogger('discord')
    logger.handlers[:] = [logging.NullHandler()]
    logger.propagate = False
    for name, child in logging.Logger.manager.loggerDict.items():
        if name.startswith('discord.') and isinstance(child, logging.Logger):
            child.handlers.clear()
            child.propagate = True
