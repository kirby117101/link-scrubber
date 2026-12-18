"""Bounded Discord lab candidate. One approved channel and slash-only by default."""
import argparse
import asyncio
from collections import OrderedDict
from getpass import getpass
from pathlib import Path
import sys
import time

import discord
from discord import app_commands
from cleaner import (affiliate_names, analyze, clean_url, describe_layers, direct_alternative, extract_links, replace_links,
                     fragment_fields, has_access_fields, is_access_field, is_shortener,
                     has_blocked_credentials, inspect_nested, is_safety_wrapper,
                     parse_web_url, single_embedded_destination, site_rule)
from delivery import DeliveryFailure, private_notice, quiet_library_logs, respond
from policy import PolicyStore

DETAIL_SECONDS = 900
CONFIRM_SECONDS = 120
MAX_VIEWS = 128
MAX_INPUT = 4000
MAX_PUBLIC = 1200
MAX_ORIGINAL = 1800   # an unchanged link posted on request; Discord's own limit is 2000 characters
EXPIRED = 'This action expired or server settings changed. Run /cleanlink again to review the current policy.'
# What a member sees under "More information" and /linkinfo. Plain words for anyone in the server; the
# technical detail (what Discord sends, limits, rule lists) lives in PRIVACY.md, linked from /linksource.
MORE_INFORMATION = (
    '**What this bot does**\n'
    'Links often carry hidden tracking bits. This bot cuts them off, so the link still works but '
    'tells sites less about who shared it and who clicked. It never opens your link.\n\n'
    '**Who sees the result**\n'
    '/cleanlink posts the clean link in the channel, so everyone there can see it. Your original link '
    'and the bot\'s notes are only shown to you. Pick private:True to keep the result to yourself. '
    'Some servers keep every result private.\n'
    'The bot will not post a link that signs you in. Some other private links ask you first.\n\n'
    '**Automatic channels**\n'
    'A server manager can turn on Automatic for one channel. The bot then reads new messages there '
    'to find links. If you post a link with tracking, the bot posts your message again with the clean '
    'link and your name. Then it deletes '
    'your post. If it can\'t do that, it replies with the clean link instead. It never pings anyone.\n\n'
    '**What it keeps**\n'
    'On disk: only this server\'s settings. In memory: your link for up to 15 minutes so the buttons '
    'work, and which posts it already cleaned. A restart wipes the memory. The bot never logs links '
    'or messages. Discord keeps its own copy of what you post.\n\n'
    '**Good to know**\n'
    'A clean link can still be tracked in other ways, like cookies or your account. This is not a '
    'virus or safety check.\n\n'
    'Want the details? Use /linksource for the full privacy page and the source code.'
)


def allowed(guild_id, channel_id, guild, channel):
    return guild_id == guild and channel_id == channel


AFFILIATE_NOTE = ('Affiliate tags tell the shop who referred the buyer, which links whoever clicks to the person '
                  'or site that shared it. Some review and deal sites fund free content this way, so a server '
                  'manager can keep them with /linkpolicy keep_affiliate:True.')


def rule_source(result):
    """One plain line on which rules decided, for the private breakdown."""
    if result.coverage == 'whole':
        return 'none applied; signed and access links are never edited.'
    if result.coverage == 'product' and result.product_site == 'Amazon':
        return ('the Amazon product rule: the product address (title and /dp/ code) is all the page needs, '
                'so the fields after it are removed unless this server keeps affiliate fields. ClearURLs rules '
                'for amazon say which of them track.')
    if result.coverage == 'product':
        return (f'the {result.product_site} product rule: {result.product_what} is all the page needs, so the '
                'fields after it are removed, except any that pick a variant or date and, if this server keeps '
                'them, affiliate fields.')
    if result.coverage == 'app':
        return ('ClearURLs and AdGuard rules for all sites. This is a web app, a sign-in, payment, invitation or '
                'download page, where the fields make the link work, so fields the lists do not name are kept.')
    if result.coverage == 'redirect':
        return ('this looks like a mail click-tracking redirect. Its own code hides where it goes, so only fields '
                'the lists name were removed; nothing was opened to find the destination.')
    if result.providers:
        return (f'ClearURLs rules for {", ".join(result.providers[:3])}, plus the ClearURLs and AdGuard rules '
                'for all sites. Other fields go too, except ones the page needs (a search, a video, a page '
                'number, a variant). Use Post original if the page needed another field.')
    if result.coverage == 'script':
        return ('ClearURLs and AdGuard rules for all sites. This is a script page, where the fields usually '
                'pick the content, so fields the lists do not name are kept.')
    return ('every field goes except the ones a page needs (q, id, page, v, lang and similar, plus a few '
            'per site) and embedded links. Use Post original if the page needed another field.')


def details_text(url, cleaned, include_original, keep_affiliate=False):
    disclaimer = ('No URL was opened and no redirect or destination was verified. This is not a safety scan. '
                  'Sites can still track visits using cookies, accounts or server logs.')
    if not include_original:
        return ('**Link breakdown**\nOnly the submitter can see input details, stripped fields or hidden hosts. '
                'The public message contains the chosen result only.\n\n' + disclaimer)
    lines = ['**Link breakdown — private to the submitter**']
    if len(url) <= 350:
        lines.append(f'Original link: `{url}`')
    else:
        lines.append('Original omitted for length; see your command input.')
    if is_safety_wrapper(url):
        lines.append('Microsoft Safe Links protection was left intact; no bypass is offered.')
    layers = describe_layers(url, keep_affiliate)
    result = analyze(url, keep_affiliate=keep_affiliate)
    removed = list(dict.fromkeys(result.removed))
    unlisted = [n for n in removed if n in result.unlisted or n in result.not_needed]
    listed = [n for n in removed if n not in unlisted]
    if listed:
        lines.append(f'Removed tracking fields: {", ".join(listed[:12])}' + (f' and {len(listed) - 12} more.' if len(listed) > 12 else '.'))
    if unlisted:
        lines.append(f'Removed other fields: {", ".join(unlisted[:12])}' + (f' and {len(unlisted) - 12} more.' if len(unlisted) > 12 else '.'))
    if not removed and result.coverage == 'whole':
        lines.append('Removed fields: none. The link looks signed or access-bearing, so it was left whole.')
    elif not removed:
        lines.append('Removed fields: none.')
    lines.append(f'Rules used: {rule_source(result)}')
    for depth, host, trackers, _ in layers[1:]:
        lines.append(f'Link inside it, layer {depth}: {host} | Tracking fields found: {", ".join(trackers[:8]) or "none"}')
    rule = site_rule(url, keep_affiliate)
    if rule:
        lines.append(f'Site rule: {rule}.')
    affiliate = affiliate_names(url)
    if affiliate and keep_affiliate:
        lines.append(f'Affiliate fields kept by this server\'s setting: {", ".join(affiliate[:8])}.')
    elif affiliate:
        lines.append(f'Affiliate fields removed: {", ".join(affiliate[:8])}. {AFFILIATE_NOTE}')
    embedded = single_embedded_destination(url)
    if embedded and len(embedded) < 300:
        lines.append(f'Decoded destination before cleaning: `{embedded}`')
    if len(layers) > 1:
        lines.append('The link inside was not opened or verified, and the outer link was not rewritten.')
    return '\n'.join(lines)[:1500] + '\n\n' + disclaimer


READS_MESSAGES_NOTE = ('This copy of the bot offers Automatic, so Discord sends it new messages from every channel '
                       'it can see. It drops each one right away unless that channel is set to Automatic.')
# What people see for each stored mode. 'slash' stays the saved value so existing settings keep working.
MODE_LABELS = {'off': 'Off', 'slash': 'Manual', 'automatic': 'Automatic'}
NO_MESSAGES_NOTE = 'This copy of the bot offers Manual only, so Discord sends it no messages at all.'


def deployment_information(has_links, reads_messages=False):
    """The plain-English help text. has_links is kept for callers; /linksource always answers, and says
    so when a local pilot has no hosted pages. reads_messages says whether this running copy asked
    Discord for messages, so members learn what their own server's copy receives."""
    note = READS_MESSAGES_NOTE if reads_messages else NO_MESSAGES_NOTE
    return MORE_INFORMATION.replace('\n\n**What it keeps**', f'\n{note}\n\n**What it keeps**', 1)


def automatic_permission_note(mode, channel):
    """After choosing Automatic, say which channel permissions the bot is missing for it, so a silent channel
    has an explanation up front. Slash answers don't need channel permissions, so only Automatic checks."""
    if mode != 'automatic' or channel is None:
        return ''
    try:
        perms = channel.permissions_for(channel.guild.me)
        can_view, can_send, can_reply = perms.view_channel, perms.send_messages, perms.read_message_history
    except Exception:
        return ''  # Permissions unknown (member not cached): say nothing rather than guess.
    if not (can_view and can_send):
        missing = ' and '.join(n for n, ok in (('View Channel', can_view), ('Send Messages', can_send)) if not ok)
        return (f' Warning: the bot lacks {missing} in <#{channel.id}>, so Automatic will post nothing there. '
                'Allow it in the channel permissions for the bot.')
    if not getattr(perms, 'manage_messages', False):
        return (f' Note: the bot lacks Manage Messages in <#{channel.id}>, so Automatic replies with cleaned links '
                'instead of replacing the post. Allow it there to have tracking posts replaced.')
    if not can_reply:
        return (f' Note: the bot lacks Read Message History in <#{channel.id}>, so a post with files gets its '
                'cleaned links as a plain message instead of a reply.')
    return ''


class Runtime:
    def __init__(self, store, listener_channels=(), has_deployment_links=False, listener_guilds=(),
                 listen_anywhere=False):
        self.store = store
        self.listener_channels = frozenset(listener_channels)
        self.listener_guilds = frozenset(listener_guilds)  # operator allowed Automatic in any channel here
        self.reads_messages = False  # create_client sets it once the gateway intents are chosen
        self.listen_anywhere = listen_anywhere  # open servers with Automatic allowed: any server may opt in
        self.has_deployment_links = has_deployment_links
        self.views = OrderedDict()
        self.automatic_seen = OrderedDict()
        self.automatic_warned = set()  # (guild, channel, kind) already logged, so a busy channel can't flood the log

    def warn_once(self, guild, channel, kind, text):
        # Coarse operator status on stdout (the Windows runner copies it into runner.log). Never a link,
        # message text or ID: only what happened and what to change.
        if (guild, channel, kind) in self.automatic_warned or len(self.automatic_warned) > 256:
            return
        self.automatic_warned.add((guild, channel, kind))
        print(f'Automatic: {text}', flush=True)

    def retain(self, view):
        while len(self.views) >= MAX_VIEWS:
            next(iter(self.views.values())).expire()
        self.views[id(view)] = view

    def invalidate(self, guild):
        for view in list(self.views.values()):
            if view.guild == guild:
                view.expire()

    def clear(self):
        for view in list(self.views.values()):
            view.expire()
        self.automatic_seen.clear()

    def can_listen(self, guild, channel):
        if guild is None:
            return False  # Never direct messages.
        return (self.listen_anywhere or (guild, channel) in self.listener_channels
                or guild in self.listener_guilds)


class ScopedView(discord.ui.View):
    def __init__(self, owner_id, guild, channel, runtime, revision, seconds):
        super().__init__(timeout=seconds)
        self.owner_id, self.guild, self.channel = owner_id, guild, channel
        self.runtime, self.revision = runtime, revision
        self.deadline = time.monotonic() + seconds
        self.expired = False
        self._timer = asyncio.get_running_loop().call_later(seconds, self.expire)
        runtime.retain(self)

    def expire(self):
        self.expired = True
        self._timer.cancel()
        self.runtime.views.pop(id(self), None)
        self.stop()

    async def on_timeout(self):
        self.expire()

    def current(self, interaction, owner=False):
        if self.expired or time.monotonic() >= self.deadline:
            self.expire()
            return False
        return (allowed(interaction.guild_id, interaction.channel_id, self.guild, self.channel)
                and (not owner or (self.owner_id is not None and getattr(interaction.user, 'id', None) == self.owner_id)))

    async def on_error(self, interaction, error, item):
        self.expire()
        await private_notice(interaction, 'The action could not complete. No automatic retry will be made. Check the channel before starting again.')


class LinkDetails(ScopedView):
    def __init__(self, url, cleaned, owner_id, guild, channel, runtime, revision):
        self.url, self.cleaned = url, cleaned
        self.confirmation = None
        super().__init__(owner_id, guild, channel, runtime, revision, DETAIL_SECONDS)

    def expire(self):
        self.url = self.cleaned = ''
        if self.confirmation is not None:
            self.confirmation.expire()
        super().expire()

    @discord.ui.button(label='View details', style=discord.ButtonStyle.secondary)
    async def show_details(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not self.current(interaction):
            await private_notice(interaction, EXPIRED)
            return
        async with self.runtime.store.guard(self.guild, self.channel, self.revision) as policy:
            if policy is None or self.expired:
                self.expire()
                await private_notice(interaction, EXPIRED)
                return
            include_original = self.owner_id is not None and getattr(interaction.user, 'id', None) == self.owner_id
            await respond(interaction, details_text(self.url, self.cleaned, include_original,
                                                    getattr(policy, 'keep_affiliate', False)))

    @discord.ui.button(label='More information', style=discord.ButtonStyle.secondary)
    async def information(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await respond(interaction, deployment_information(getattr(self.runtime, 'has_deployment_links', False),
                                                          getattr(self.runtime, 'reads_messages', False)))


class ShareConfirmation(ScopedView):
    def __init__(self, cleaned, owner_id, guild, channel, runtime, revision, *, original=False):
        self.cleaned, self.status = cleaned, 'ready'
        self.original = original  # True: the submitter chose to post the unchanged link
        super().__init__(owner_id, guild, channel, runtime, revision, CONFIRM_SECONDS)

    def expire(self):
        self.cleaned = ''
        if self.status == 'ready':
            self.status = 'expired'
        super().expire()

    @discord.ui.button(label='Confirm public post', style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not self.current(interaction, owner=True):
            await private_notice(interaction, 'Only the submitter can use a current confirmation in its original channel. ' + EXPIRED)
            return
        async with self.runtime.store.guard(self.guild, self.channel, self.revision) as policy:
            if policy is None or self.expired or time.monotonic() >= self.deadline:
                self.expire()
                await private_notice(interaction, EXPIRED)
                return
            if self.status != 'ready':
                await private_notice(interaction, 'This share was already attempted. Check the channel; it will not be retried.')
                return
            limit = MAX_ORIGINAL if self.original else MAX_PUBLIC
            if has_blocked_credentials(self.cleaned) or is_safety_wrapper(self.cleaned) or len(self.cleaned) > limit:
                self.status = 'blocked'
                self.expire()
                await private_notice(interaction, 'This URL cannot be published by the bot.')
                return
            self.status = 'sending'  # Consume before I/O under the settings lock.
            try:
                mention = getattr(interaction.user, 'mention', None) or 'someone'
                view = delete_only_view(self.owner_id)
                if self.original:
                    await respond(interaction, f'Link from {mention} (left unchanged): <{self.cleaned}>',
                                  ephemeral=False, view=view)
                else:
                    await respond(interaction, f'Cleaned link from {mention}: <{self.cleaned}>',
                                  ephemeral=False, view=view)
                self.status = 'sent'
            except DeliveryFailure as error:
                self.status = 'failed' if error.definite else 'uncertain'
            except Exception:
                self.status = 'uncertain'
            except BaseException:
                self.status = 'uncertain'
                raise
            finally:
                self.expire()
            # No second callback after failure: Discord may already have accepted it.

    @discord.ui.button(label='Cancel', style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not self.current(interaction, owner=True):
            await private_notice(interaction, EXPIRED)
            return
        async with self.runtime.store.lock(self.guild):
            if self.status == 'ready':
                self.status = 'cancelled'
                self.expire()
                await private_notice(interaction, 'Cancelled. Nothing was submitted by this confirmation.')
            else:
                await private_notice(interaction, 'This share was already attempted. Check the channel; it will not be retried.')


class ShareReadyDetails(LinkDetails):
    @discord.ui.button(label='Share to channel', style=discord.ButtonStyle.primary)
    async def request_share(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not self.current(interaction, owner=True):
            await private_notice(interaction, EXPIRED)
            return
        async with self.runtime.store.guard(self.guild, self.channel, self.revision) as policy:
            if policy is None or self.expired:
                self.expire()
                await private_notice(interaction, EXPIRED)
                return
            if self.confirmation is not None:
                await private_notice(interaction, 'A confirmation was already opened. Check the channel before rerunning /cleanlink. Never retry an uncertain share blindly.')
                return
            if has_blocked_credentials(self.cleaned):
                await private_notice(interaction, 'This URL cannot be published by the bot.')
                return
            payload = self.cleaned
            self.confirmation = ShareConfirmation(payload, self.owner_id, self.guild, self.channel, self.runtime, self.revision)
            # Retaining the new view can evict this parent at the capacity limit.
            # Never offer a live confirmation after its private preview expired.
            if self.expired:
                self.confirmation.expire()
                await private_notice(interaction, EXPIRED)
                return
            await respond(interaction,
                f'**Public post to <#{self.channel}> (channel ID {self.channel})**\n'
                f'Exact URL: <{payload}>\n'
                'Everyone with channel access can see this URL, including its remaining fields. '
                'An extracted destination is unverified. Confirm once, or Cancel. Expires in 2 minutes '
                '(earlier if details expire or settings change). If sending fails or times out, check the '
                'channel before starting again; this confirmation will never retry.', view=self.confirmation)


def can_post_original(url):
    """The submitter may post a link unchanged unless it holds recognised sign-in credentials, is a
    Safe Links wrapper (its data field can name the recipient), or is too long for one message."""
    return not (has_blocked_credentials(url) or is_safety_wrapper(url) or len(url) > MAX_ORIGINAL)


class OriginalShareDetails(LinkDetails):
    """Shown when nothing could be cleaned: the submitter can still post the link as it is."""

    @discord.ui.button(label='Post original', style=discord.ButtonStyle.primary)
    async def post_original(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not self.current(interaction, owner=True):
            await private_notice(interaction, EXPIRED)
            return
        async with self.runtime.store.guard(self.guild, self.channel, self.revision) as policy:
            if policy is None or self.expired:
                self.expire()
                await private_notice(interaction, EXPIRED)
                return
            if self.confirmation is not None:
                await private_notice(interaction, 'A confirmation was already opened. Check the channel before rerunning /cleanlink.')
                return
            if not can_post_original(self.url):
                await private_notice(interaction, 'This URL cannot be published by the bot.')
                return
            original = self.url
            self.confirmation = ShareConfirmation(original, self.owner_id, self.guild, self.channel,
                                                  self.runtime, self.revision, original=True)
            if self.expired:
                self.confirmation.expire()
                await private_notice(interaction, EXPIRED)
                return
            warning = (' It looks signed or access-bearing, so whoever opens it may get your access.'
                       if has_access_fields(original) else '')
            await respond(interaction,
                f'**Post the link unchanged to <#{self.channel}>**\n'
                f'Exact URL: <{original}>\n'
                f'Nothing was removed: everyone with channel access sees the whole link, including any '
                f'tracking fields.{warning} Confirm once, or Cancel. Expires in 2 minutes.',
                view=self.confirmation)


# Every public post the bot makes for someone carries a Delete button. Its ID names the person the post is
# credited to, so it keeps working after the 15-minute Details button is gone and after a restart, with
# nothing stored. The sharer can delete it, and so can anyone allowed to manage messages in that channel.
DELETE_ID = 'linkscrubber:delete:{}'
DELETE_REFUSED = ('Only the person this link is credited to can delete it, or someone who can manage '
                  'messages here.')


def delete_button(owner_id):
    # The live view's copy does nothing itself; DeleteLink (registered on the client) answers every press.
    return discord.ui.Button(label='Delete', style=discord.ButtonStyle.secondary,
                             custom_id=DELETE_ID.format(int(owner_id or 0)))


def delete_only_view(owner_id):
    view = discord.ui.View(timeout=1)  # Not kept: DeleteLink handles presses from the message itself.
    view.add_item(delete_button(owner_id))
    return view


class DeleteLink(discord.ui.DynamicItem[discord.ui.Button], template=r'linkscrubber:delete:(?P<owner>[0-9]{1,20})'):
    def __init__(self, owner_id):
        super().__init__(delete_button(owner_id))
        self.owner_id = owner_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match['owner']))

    async def callback(self, interaction):
        user = getattr(getattr(interaction, 'user', None), 'id', None)
        permissions = getattr(interaction, 'permissions', None)
        message = getattr(interaction, 'message', None)
        me = getattr(getattr(interaction, 'client', None), 'user', None)
        ours = message is not None and me is not None and getattr(message.author, 'id', None) == me.id
        allowed_to = (self.owner_id != 0 and user == self.owner_id) or getattr(permissions, 'manage_messages', False) is True
        if not ours or not allowed_to:
            await private_notice(interaction, DELETE_REFUSED)
            return
        try:
            await interaction.response.defer()
            await message.delete()
        except Exception:
            pass  # Already gone, or Discord refused: the post stays and nothing is retried.


def credited(author_mention, text, pairs):
    """The public post: 'Cleaned link from @name:' and the sharer's text with each tracking link swapped for its
    clean form in <...> (no preview card). None when it would not fit in one Discord message."""
    swapped = replace_links(text, dict(pairs), wrap=True)
    noun = 'link' if len({cleaned for _, cleaned in pairs}) == 1 else 'links'
    body = f'Cleaned {noun} from {author_mention}:' + ('\n' if '\n' in swapped else ' ') + swapped
    return body if len(body) <= MAX_MESSAGE else None


# Automatic mode replaces a post that holds tracking links: the bot posts the same text with the links cleaned,
# credited to the poster, then deletes the original, so only the clean link stays in the chat. When it can't
# (no Manage Messages, attachments it would have to re-upload, a sticker or poll, or text too long), it falls
# back to a reply with the cleaned links.
MAX_MESSAGE = 2000


def replace_blocker(message):
    """Why the bot may not replace this post, or None when it may: 'content' when a repost would drop
    something (attachments, stickers, a poll), 'permissions' when it lacks Manage Messages, Send Messages or
    View Channel here, 'unknown' when Discord's permission data isn't available (counts as no)."""
    if message.attachments or getattr(message, 'stickers', None) or getattr(message, 'poll', None):
        return 'content'
    try:
        perms = message.channel.permissions_for(message.guild.me)
        ok = bool(perms.manage_messages and perms.send_messages and perms.view_channel)
    except Exception:
        return 'unknown'
    return None if ok else 'permissions'


def can_replace(message):
    """True when the bot may replace this post (see replace_blocker)."""
    return replace_blocker(message) is None


def replacement_text(message, pairs):
    """The repost: a credit line and the poster's own text with every occurrence of each tracking link swapped
    for its clean form, or None when it would not fit in one Discord message or a pair is not in the text."""
    links = extract_links(message.content, limit=None)
    if any(url not in links for url, _ in pairs):
        return None
    # Each cleaned link goes in <...> so Discord shows no preview card under the repost (the poster's own
    # <...> is kept as it is); links the bot did not change are left exactly as posted.
    return credited(message.author.mention, message.content, pairs)


def holds_access(url):
    """True for a link that grants something to whoever holds it: recognised credentials, a signed or
    access-bearing field, a shared-file key or gift code, or a safety wrapper."""
    if has_blocked_credentials(url) or has_access_fields(url) or is_safety_wrapper(url):
        return True
    parts = parse_web_url(url)
    fields = [f for f in parts.query.replace(';', '&').split('&') if f] + list(fragment_fields(parts.fragment))
    return any(is_access_field(parts.hostname, f) for f in fields)


def unsafe_to_repost(message):
    """True when the bot must not repost this text: some link in it holds credentials or access. Deleting the
    original would leave that link published by the bot and out of the poster's control, so the post stays
    and the bot replies with the cleaned links instead."""
    return any(holds_access(url) for url in extract_links(message.content, limit=None))


def repost_reference(message):
    """Keep a reply a reply: point the repost at the same message, without failing if it was deleted."""
    ref = getattr(message, 'reference', None)
    if ref is None or getattr(ref, 'message_id', None) is None:
        return None
    return discord.MessageReference(message_id=ref.message_id, channel_id=ref.channel_id,
                                    guild_id=getattr(ref, 'guild_id', None), fail_if_not_exists=False)


async def replace_post(message, content, pairs, runtime, guild_id, channel_id, revision, keep_affiliate):
    view = AutomaticDetails(pairs, message.author.id, guild_id, channel_id, runtime, revision, keep_affiliate)
    options = dict(allowed_mentions=discord.AllowedMentions.none(), nonce=str(message.id), view=view)
    reference = repost_reference(message)
    if reference is not None:
        options['reference'] = reference
    try:
        posted = await message.channel.send(content, **options)
    except discord.Forbidden:
        view.expire()
        runtime.warn_once(guild_id, channel_id, 'refused',
                          'Discord refused to let the bot post in an approved channel; check its View Channel and '
                          'Send Messages permissions there. Nothing was posted or deleted.')
        return
    except Exception as error:
        # Delivery is uncertain: never retry and never delete, so the poster's link can't vanish unposted.
        view.expire()
        runtime.warn_once(guild_id, channel_id, 'uncertain',
                          f'a cleaned post may not have been delivered ({type(error).__name__}); the original '
                          'was left in place and nothing was retried.')
        return
    view.message = posted
    try:
        await message.delete()
    except discord.NotFound:
        pass  # The poster deleted it first.
    except Exception as error:
        runtime.warn_once(guild_id, channel_id, 'not-deleted',
                          f'the original post could not be deleted ({type(error).__name__}), so both stay; '
                          'check the bot\'s Manage Messages permission there.')


async def reply_with_links(message, cleaned_links, runtime, guild_id, channel_id):
    if len(cleaned_links) == 1:
        content = f'Cleaned link: <{cleaned_links[0]}>'
    else:
        content = 'Cleaned links:\n' + '\n'.join(f'<{c}>' for c in cleaned_links)
    options = dict(suppress_embeds=True, allowed_mentions=discord.AllowedMentions.none(), nonce=str(message.id),
                   view=delete_only_view(getattr(message.author, 'id', None)))
    try:
        await message.reply(content, mention_author=False, **options)
        return
    except discord.Forbidden:
        # Definite refusal, nothing was posted. Usually the bot lacks Read Message History, which Discord
        # requires for replies only; a plain message needs just Send Messages. Same nonce, so no duplicate.
        pass
    except Exception as error:
        # Delivery is uncertain (timeout, server error); never retry, as with every other send.
        runtime.warn_once(guild_id, channel_id, 'uncertain',
                          f'a reply may not have been delivered ({type(error).__name__}); not retried.')
        return
    try:
        await message.channel.send(content, **options)
        runtime.warn_once(guild_id, channel_id, 'plain',
                          'Discord refused a reply in an approved channel (the bot needs Read Message '
                          'History there to reply), so cleaned links are posted as plain messages.')
    except discord.Forbidden:
        runtime.warn_once(guild_id, channel_id, 'refused',
                          'Discord refused to let the bot post in an approved channel; check its View '
                          'Channel and Send Messages permissions there. Nothing was posted.')
    except Exception as error:
        runtime.warn_once(guild_id, channel_id, 'uncertain',
                          f'a cleaned link may not have been delivered ({type(error).__name__}); not retried.')


MANUAL_NOTE = ('Link-scrubber removed tracking from this link before posting it, so tracking fields and long '
               'addresses don\'t fill the chat. Nothing was opened.')
AUTOMATIC_NOTE = ('Link-scrubber replaced the post with the same text and cleaned links, so tracking fields '
                  'and long addresses don\'t fill the chat. Nothing was opened. Server managers set this with '
                  '/linkpolicy.')


class AutomaticDetails(ScopedView):
    """One small button under a replacement post. Anyone can press it and gets a private answer; only the poster
    sees their original link. The original stays in memory for at most 15 minutes, then the button is removed."""

    def __init__(self, pairs, owner_id, guild, channel, runtime, revision, keep_affiliate, note=None):
        self.pairs, self.keep_affiliate, self.message = list(pairs), keep_affiliate, None
        self.note = note or AUTOMATIC_NOTE
        super().__init__(owner_id, guild, channel, runtime, revision, DETAIL_SECONDS)
        self.add_item(delete_button(owner_id))

    def expire(self):
        if self.expired:
            return
        self.pairs = []
        message, self.message = self.message, None
        super().expire()
        if message is not None:
            try:
                asyncio.get_running_loop().create_task(_drop_buttons(message, self.owner_id))
            except RuntimeError:
                pass  # Shutting down with no event loop: the button then answers that it expired.

    @discord.ui.button(label='Details', style=discord.ButtonStyle.secondary)
    async def details(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if self.expired or time.monotonic() >= self.deadline:
            self.expire()
            await private_notice(interaction, EXPIRED)
            return
        owner = self.owner_id is not None and getattr(interaction.user, 'id', None) == self.owner_id
        if owner:
            parts = [details_text(url, cleaned, True, self.keep_affiliate) for url, cleaned in self.pairs[:2]]
            text = '\n\n'.join(parts) + '\n\nIf a cleaned link doesn\'t work, copy your original from here.'
        else:
            text = self.note + ' Only the person who shared it can see the original link.'
        await respond(interaction, text[:1900] if len(text) > 1900 else text)


async def _drop_buttons(message, owner_id=None):
    # Details is gone after 15 minutes; Delete stays.
    try:
        await message.edit(view=delete_only_view(owner_id) if owner_id else None)
    except Exception:
        pass  # Already deleted, or no longer allowed: the expired button then answers that it expired.


class PilotClient(discord.Client):
    async def close(self):
        self.runtime.clear()
        try:
            await super().close()
        finally:
            if self.owns_store:
                self.runtime.store.close()

    async def on_error(self, event, *args, **kwargs):
        pass  # Never print event arguments or exception text.


def create_client(guild, channel, automatic=False, *, settings_path=':memory:',
                  store=None, listener_channels=(), enabled_guilds=(), source_url=None, privacy_url=None,
                  allow_automatic=False, open_servers=False):
    """allow_automatic: the operator lets server managers switch any text channel in the configured
    servers to Automatic with /linkpolicy (needs the Message Content intent in the Developer Portal).

    open_servers: any server that invites the bot may use it, not only the configured ones. Every new
    server starts Off until one of its managers picks a mode and channel with /linkpolicy. Commands are
    registered globally. With allow_automatic as well, the bot receives messages from every channel it
    can see in every server it is in (Discord's message intents are per bot, not per server), and drops
    those outside Automatic channels unread; /linkinfo tells members which kind of copy they are using."""
    quiet_library_logs()
    configured_guilds = frozenset((guild, *enabled_guilds))

    def enabled(guild_id):
        return guild_id is not None and (open_servers or guild_id in configured_guilds)
    listeners = set(listener_channels)
    if automatic:
        listeners.add((guild, channel))  # Legacy flag enables capability, not consent.
    if any(g not in configured_guilds for g, _ in listeners):
        raise ValueError('Listener guild must be explicitly enabled')
    owns_store = store is None
    store = store if store is not None else PolicyStore(settings_path)
    store.seed(guild, channel)  # Explicit pilot only; never initialize on install.
    listener_guilds = configured_guilds if allow_automatic else ()
    runtime = Runtime(store, listeners, bool(source_url or privacy_url), listener_guilds,
                      listen_anywhere=bool(allow_automatic and open_servers))
    intents = discord.Intents.none()
    intents.guilds = True
    reads_messages = bool(listeners or listener_guilds or runtime.listen_anywhere)
    intents.guild_messages = reads_messages
    intents.message_content = reads_messages
    runtime.reads_messages = reads_messages
    client = PilotClient(intents=intents, max_messages=None, allowed_mentions=discord.AllowedMentions.none())
    client.runtime, client.owns_store = runtime, owns_store
    tree = app_commands.CommandTree(client)
    client.add_dynamic_items(DeleteLink)

    @tree.command(name='cleanlink', description='Remove tracking from a link. The clean link is posted for everyone unless you pick private.')
    @app_commands.rename(url='link')
    @app_commands.describe(url='The link to clean. You can write a message around it too.',
                           private='True: only you see the result.')
    async def cleanlink(interaction: discord.Interaction, url: str, private: bool = False):
        if not enabled(interaction.guild_id):
            await private_notice(interaction, 'This server is not enabled.')
            return
        async with store.guard(interaction.guild_id, interaction.channel_id) as policy:
            if policy is None:
                await private_notice(interaction, 'Link cleaning is off or this channel is not approved. Ask a server manager about /linkpolicy.')
                return
            # Accept a link the way Discord users paste it: inside <...>, markdown or a sentence.
            found = extract_links(url, limit=2) if len(url) <= MAX_INPUT else []
            if len(found) > 1:
                await private_notice(interaction, 'Paste one link at a time; this text has more than one.')
                return
            text = url.strip()  # What the sharer wrote around the link; posted with it, credited to them.
            url = found[0] if found else url.strip()
            if len(url) > MAX_INPUT or parse_web_url(url) is None:
                await private_notice(interaction, 'Paste one full HTTP(S) URL (maximum 4000 characters).')
                return
            cleaned = clean_url(url, keep_affiliate=policy.keep_affiliate)
            # Judge embedded links on what is left: a tracking field that carried one is already gone.
            # An inspection limit on the original still stops everything.
            nested = 'limit' if inspect_nested(url) == 'limit' else inspect_nested(cleaned)
            payload = None
            ephemeral = True
            if is_safety_wrapper(url):
                result = 'This is a Microsoft Safe Links URL. I left it unchanged so its click-time security check stays in place.'
            elif has_blocked_credentials(url):
                result = 'Recognized login, reset or session credentials: this bot cannot publish this URL, even with confirmation.'
            elif nested == 'limit':
                result = 'The link inspection limit was reached, so I did not rewrite it.'
            elif nested:
                direct = direct_alternative(cleaned)
                if direct:
                    payload = direct
                    result = f'<{direct}>\n**Private preview:** unverified extracted destination. Use Share to channel to review the exact public post.'
                elif nested == 'tracked':
                    result = 'Tracking detected inside an embedded URL. No direct link could be offered safely.'
                else:
                    result = 'This link contains an embedded URL. I did not open or rewrite it.'
            elif cleaned == url and has_access_fields(url):
                result = ('No tracking parameters recognized for safe removal: this link looks signed or '
                          'access-bearing, so I left it whole. Removing anything could break it.')
            elif cleaned == url and is_shortener(parse_web_url(url).hostname):
                result = ('This is a short link: it hides where it goes, and I never open links, so I cannot see or '
                          'clean what it leads to. Open it yourself and paste the full address to clean that.')
            elif cleaned == url and '?' not in url.partition('#')[0]:
                result = 'This link is already clean: it has nothing after the address to remove.'
            elif cleaned == url:
                result = 'Nothing to remove: the fields left in this link are ones the page needs (View details lists them).'
            elif len(cleaned) > MAX_PUBLIC:
                result = 'The cleaned URL is too long to return here.'
            else:
                payload = cleaned
                sensitive = has_access_fields(cleaned, allow_nyt_gift=True)
                ephemeral = private or policy.private_preview or sensitive
                result = f'Cleaned link: <{payload}>'
                if not ephemeral:
                    mention = getattr(getattr(interaction, 'user', None), 'mention', None) or 'someone'
                    result = credited(mention, text if found else url, [(url, cleaned)])
                    if result is None:
                        await private_notice(interaction, 'That message is too long to post with the cleaned link. '
                                             'Shorten it and try again.')
                        return
                if sensitive:
                    result += '\nThis link may grant access. Review the exact URL before choosing Share to channel.'
                elif policy.private_preview:
                    result += '\nThis server requires private previews. Sharing needs your confirmation.'
            owner_id = getattr(getattr(interaction, 'user', None), 'id', None)
            offer_original = payload is None and owner_id is not None and can_post_original(url) \
                and not is_safety_wrapper(url) and not has_blocked_credentials(url)
            if offer_original:
                result += '\nUse **Post original** to share it unchanged anyway.'
            view_type = (ShareReadyDetails if payload and ephemeral and owner_id is not None
                         else OriginalShareDetails if offer_original else LinkDetails)
            if payload and not ephemeral:
                # Public post: Details (the sharer sees their original for 15 minutes) and Delete.
                view = AutomaticDetails([(url, payload)], owner_id, interaction.guild_id, interaction.channel_id,
                                        runtime, policy.revision, policy.keep_affiliate, note=MANUAL_NOTE)
            else:
                view = view_type(url, payload or '', owner_id, interaction.guild_id, interaction.channel_id,
                                 runtime, policy.revision)
            try:
                posted = await respond(interaction, result, ephemeral=ephemeral, view=view)
                if payload and not ephemeral:
                    view.message = posted
            except Exception:
                view.expire()

    @tree.command(name='linkinfo', description='What this bot does, who sees the result and what it keeps')
    async def linkinfo(interaction: discord.Interaction):
        await respond(interaction, deployment_information(runtime.has_deployment_links, runtime.reads_messages))

    @tree.command(name='linksource', description='Find this deployment’s source code and privacy policy')
    async def linksource(interaction: discord.Interaction):
        parts = []
        if source_url:
            parts.append(f'Corresponding source for this deployment: <{source_url}>')
        if privacy_url:
            parts.append(f'Privacy policy: <{privacy_url}>')
        await respond(interaction, '\n'.join(parts) or 'This local pilot has no hosted source or privacy links configured.')

    @tree.command(name='linkpolicy', description='Manage Server: turn the bot Off, Manual (/cleanlink) or Automatic for one channel')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.choices(mode=[app_commands.Choice(name=MODE_LABELS[n], value=n) for n in ('off', 'slash', 'automatic')])
    @app_commands.describe(channel='The channel to use. Leave it out to use the channel you are typing in.',
                           private_preview='Show cleaned links only to the person who asked. Omit to keep the current setting.',
                           keep_affiliate='Keep affiliate and referral tags (off removes them). Omit to keep the current setting.')
    async def linkpolicy(interaction: discord.Interaction, mode: str,
                         channel: discord.TextChannel = None, private_preview: bool = None,
                         keep_affiliate: bool = None):
        try:
            authorized = enabled(interaction.guild_id) and interaction.permissions.manage_guild is True
        except Exception:
            authorized = False
        if not authorized:
            await private_notice(interaction, 'Manage Guild permission in this enabled server is required. No settings changed.')
            return
        try:
            existing = store.get(interaction.guild_id)
            if private_preview is None:
                private_preview = existing.private_preview if existing else False
            if keep_affiliate is None:
                keep_affiliate = existing.keep_affiliate if existing else False
            if mode != 'off' and channel is None:
                # No channel picked: use the one the command was typed in, if it's a normal text channel here.
                here = getattr(interaction, 'channel', None)
                if (getattr(here, 'type', None) == discord.ChannelType.text
                        and getattr(getattr(here, 'guild', None), 'id', None) == interaction.guild_id):
                    channel = here
                else:
                    await private_notice(interaction, 'Pick a channel for the bot: run /linkpolicy again and fill in '
                                         '"channel" (for example channel:#links). No settings changed.')
                    return
            channels = () if mode == 'off' else (channel.id,)
            if mode != 'off' and (channel.guild.id != interaction.guild_id or channel.type != discord.ChannelType.text):
                await private_notice(interaction, 'That channel can\'t be used. Pick a normal text channel in this server. '
                                     'No settings changed.')
                return
            if mode == 'automatic' and any(not runtime.can_listen(interaction.guild_id, c) for c in channels):
                await private_notice(interaction, 'Automatic is unavailable here. The bot\'s operator must first start it with always-on allowed (--allow-automatic) and turn on the Message Content intent; then choose Automatic again.')
                return
            policy = await store.change(interaction.guild_id, mode, channels, private_preview, keep_affiliate)
            runtime.invalidate(interaction.guild_id)
        except Exception:
            await private_notice(interaction, 'Settings could not be changed safely. Check /linkstatus; no diagnostic details are displayed.')
            return
        await private_notice(interaction, f'Server policy saved: {MODE_LABELS.get(policy.mode, policy.mode)}. '
                             f'Channel: {", ".join(f"<#{c}>" for c in policy.channels) or "none"}. '
                             f'Results only visible to the person who asked: {"yes" if policy.private_preview else "no"}. '
                             f'Affiliate tags: {"kept" if policy.keep_affiliate else "removed"}. '
                             'Buttons on older results stop working.'
                             + (' The bot now ignores this server; Discord still sends it messages it can see.'
                                if policy.mode == 'off' and runtime.reads_messages else '')
                             + automatic_permission_note(policy.mode, channel))

    @tree.command(name='linkstatus', description='Show this server\'s current visibility and approved channel policy')
    async def linkstatus(interaction: discord.Interaction):
        policy = store.get(interaction.guild_id) if enabled(interaction.guild_id) else None
        if policy is None:
            await private_notice(interaction, 'No readable policy: processing is disabled.')
            return
        await private_notice(interaction, f'Mode: {MODE_LABELS.get(policy.mode, policy.mode)}. '
                             f'Channel: {", ".join(f"<#{c}>" for c in policy.channels) or "none"}. '
                             f'Results only visible to the person who asked: {"yes" if policy.private_preview else "no"}. '
                             f'Affiliate tags: {"kept" if policy.keep_affiliate else "removed"}. '
                             'Cleaned links are posted for everyone unless that setting is on or someone uses private:True. '
                             + ('To turn it on: /linkpolicy mode:Manual (uses the channel you type it in). '
                                if policy.mode == 'off' else '')
                             + 'More: /linkinfo.')

    @tree.error
    async def command_error(interaction, error):
        await private_notice(interaction, 'The command could not complete. Check the channel before resubmitting. No automatic retry will be made.')

    if not open_servers:
        for guild_id in configured_guilds:
            tree.copy_global_to(guild=discord.Object(id=guild_id))
        tree.clear_commands(guild=None)

    @client.event
    async def setup_hook():
        # Signed in. Registering commands can wait on Discord's rate limits; these lines (and, in hosted
        # mode, the coarse library log) show where a slow start spends its time.
        if open_servers:
            print('Signed in to Discord; registering slash commands for every server (open to any server).',
                  flush=True)
            # Commands an earlier closed setup registered per server would show twice beside the global ones.
            for guild_id in configured_guilds:
                await tree.sync(guild=discord.Object(id=guild_id))
            await tree.sync()
        else:
            print(f'Signed in to Discord; registering slash commands in {len(configured_guilds)} server(s).', flush=True)
            for guild_id in configured_guilds:
                await tree.sync(guild=discord.Object(id=guild_id))
        print('Slash commands registered; connecting to the Discord gateway.', flush=True)

    @client.event
    async def on_ready():
        print('Lab candidate online. Use /linkstatus for server policy. Ctrl+C stops it.', flush=True)

    @client.event
    async def on_message(message):
        guild_id, channel_id = getattr(message.guild, 'id', None), message.channel.id
        if message.author.bot or message.webhook_id is not None:
            return
        # A thread follows its parent channel's setting.
        policy_channel = channel_id
        if not runtime.can_listen(guild_id, channel_id):
            policy_channel = getattr(message.channel, 'parent_id', None)
            if policy_channel is None or not runtime.can_listen(guild_id, policy_channel):
                return
        async with store.guard(guild_id, policy_channel) as policy:
            if policy is None or policy.mode != 'automatic' or policy.private_preview:
                return
            if len(message.content) > MAX_INPUT:
                return
            # Every link in the message (up to five), also inside <...>, ||...|| or a sentence.
            pairs = []
            for url in extract_links(message.content):
                cleaned = clean_url(url, keep_affiliate=policy.keep_affiliate)
                if (cleaned == url or len(cleaned) > MAX_PUBLIC or has_access_fields(cleaned, allow_nyt_gift=True)
                        or has_blocked_credentials(url) or inspect_nested(cleaned)):
                    continue
                pairs.append((url, cleaned))
            if not pairs or sum(len(c) + 3 for _, c in pairs) > MAX_PUBLIC:
                return
            # IDs only; stable nonce makes discord.py retries idempotent at Discord.
            key = (guild_id, channel_id, message.id)
            if key in runtime.automatic_seen:
                return
            runtime.automatic_seen[key] = None
            if len(runtime.automatic_seen) > 2048:
                runtime.automatic_seen.popitem(last=False)
            # Each fallback to a reply logs its real reason once per channel, so the log never blames a
            # permission that is in place.
            blocker = replace_blocker(message)
            if blocker is None and unsafe_to_repost(message):
                runtime.warn_once(guild_id, channel_id, 'access',
                                  'a post held a link that may grant access (a sign-in, signed or shared-file '
                                  'link), so the bot replied with the cleaned links and left the post in place.')
            elif blocker is None:
                replacement = replacement_text(message, pairs)
                if replacement is not None:
                    await replace_post(message, replacement, pairs, runtime, guild_id, policy_channel,
                                       policy.revision,
                                       policy.keep_affiliate)
                    return
                runtime.warn_once(guild_id, channel_id, 'too-long',
                                  'a post was too long to repost with clean links, so the bot replied instead.')
            elif blocker == 'permissions':
                runtime.warn_once(guild_id, channel_id, 'no-manage',
                                  'the bot lacks Manage Messages in an approved channel, so it replies with cleaned '
                                  'links instead of replacing the post. Allow Manage Messages there to replace posts.')
            elif blocker == 'unknown':
                runtime.warn_once(guild_id, channel_id, 'perms-unknown',
                                  'Discord did not say what the bot may do in an approved channel, so it replied '
                                  'instead of replacing the post.')
            await reply_with_links(message, [c for _, c in pairs], runtime, guild_id, channel_id)

    return client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--guild', type=int, required=True, help='Explicitly approved pilot server ID')
    parser.add_argument('--channel', type=int, required=True, help='Initial one-channel slash-only lab')
    parser.add_argument('--automatic', action='store_true', help='Legacy listener capability for the pilot channel; still requires /linkpolicy automatic')
    parser.add_argument('--enable-guild', type=int, action='append', default=[], help='Additional explicitly approved server; starts disabled until its manager configures it')
    parser.add_argument('--listener-channel', action='append', default=[], metavar='GUILD:CHANNEL', help='Dedicated listener capability; separately requires administrator opt-in')
    parser.add_argument('--settings', default=str(Path(__file__).with_name('guild-settings.sqlite3')), help='Minimal settings database in this candidate directory')
    args = parser.parse_args()
    if min(args.guild, args.channel, *args.enable_guild) <= 0:
        parser.error('IDs must be positive.')
    try:
        listeners = [tuple(map(int, pair.split(':'))) for pair in args.listener_channel]
        if any(len(pair) != 2 or min(pair) <= 0 for pair in listeners):
            raise ValueError()
        settings = Path(args.settings).resolve()
        if settings.parent != Path(__file__).resolve().parent:
            raise ValueError()
    except ValueError:
        parser.error('Use positive GUILD:CHANNEL listener pairs and a settings file inside this directory.')
    if not sys.stdin.isatty():
        parser.error('Launch interactively so you can enter your Discord bot token yourself.')
    token = getpass('Discord bot token (hidden, not saved): ').strip()
    if not token:
        parser.error('A Discord bot token is required.')
    try:
        client = create_client(args.guild, args.channel, args.automatic, settings_path=settings,
                               listener_channels=listeners, enabled_guilds=args.enable_guild)
        client.run(token, log_handler=None)
    except Exception:
        print('Lab candidate stopped. Check settings and operator setup; diagnostic payloads are suppressed.', file=sys.stderr)


if __name__ == '__main__':
    main()
