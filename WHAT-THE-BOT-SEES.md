# What the bot sees, and where it goes

This page answers the question privacy-minded people ask first: **"Does this bot read our messages?"**
The short answer depends on how you use it, and it's written out honestly below.

## The short version

- **Manual** (`/cleanlink`): you hand the bot one link. The bot looks at that link and nothing else.
- **Automatic**: Discord sends the bot new messages, and the bot looks for links in the channel you
  set to Automatic. If a link has tracking, the bot reposts your message with clean links and deletes
  yours.
- **The hosted bot** (the one the maintainer runs) offers both. Because of how Discord works (below),
  that means Discord sends it new messages from **every channel it can see in your server**, even if
  your server only uses Manual. The bot drops each of those on the spot without looking at the text.
  Nothing is written down.
- If you'd rather not rely on "the bot drops it", you have two easy options: let the bot see only your
  links channel, or run your own Manual-only copy, where Discord itself sends it no messages at all.
  Both are explained below.

## Why can't the bot be "Manual only" in my server and "Automatic" in another?

Because Discord decides this **per bot, not per server**.

To read the text of messages, a bot needs a switch called **Message Content** turned on in its settings
on Discord's developer website, and the running bot has to ask for messages when it connects. That's
one switch and one request for the whole bot, covering every server it's in. Discord has no setting for
"send this bot messages from server A but not server B".

So when the hosted bot offers Automatic to anyone, it has to ask for messages everywhere. The choice
you make with `/linkpolicy` (Off, Manual or Automatic) is then enforced by the bot's own code: messages
from a channel that isn't set to Automatic are thrown away before the bot looks at them.

The only way to have **Discord itself** guarantee a bot gets no messages is a bot that never asks for
them. That's what a Manual-only copy is. The maintainer runs one hosted bot rather than two because
keeping two bots running on a home PC is a lot of extra work; if you want the Discord-guaranteed kind,
[run your own](SELF-HOST.md). It's free.

## Where does a message actually go?

When someone posts in a channel the hosted bot can see:

1. **Your message goes to Discord**, like every message always does. That's just Discord.
2. **Discord sends a copy to the computer running the bot**, over an encrypted connection. For the
   hosted bot, that's the maintainer's own Windows PC.
3. **The bot checks only where it came from:** which server and which channel. If that channel isn't set
   to Automatic, the copy is dropped right there. The text is never looked at.
4. **In an Automatic channel,** the bot looks for links. A message with no tracking links is dropped.
   If a link has tracking, the bot posts your message again with clean links and your name, and deletes
   your original.
5. **What stays behind:** the original link sits in the bot's memory for up to 15 minutes, so the
   **Details** button can show it to you. A restart wipes it.

**What's written to disk:** only each server's settings (its mode, its channel and two on/off switches).
**What's written to the log:** startup lines, connection lines and problems like "missing permission in
this channel". These lines never include links, message text or Discord IDs, and the logging code
strips them from anything the Discord library prints (see [`service_log.py`](service_log.py) and its
tests). Message text and links are never saved anywhere.

## Who could see my messages?

- **Discord:** already has every message, bot or no bot. Adding this bot doesn't give Discord anything new.
- **Whoever runs the bot** (for the hosted bot, the maintainer): messages pass through their computer's
  memory for a moment. The code doesn't save or show them to anyone. But whoever controls a computer
  could change the code running on it. **That's the real trust you place in any bot**, this one
  included. It's the reason this project is open source and easy to run yourself.
- **People who contribute code on GitHub:** nothing. Writing code for the project gives no access to
  any running bot or the computer it runs on.
- **Other servers:** nothing. Each server's settings and messages are kept apart.

## So is Automatic any different from just using Discord?

Only in one way: **one more party gets a copy**, the person running the bot. Everything else is the same
as using Discord normally. For a group of friends that's usually fine. For a server that cares a lot
about privacy, Manual with limited channels, or your own copy, keeps that extra party out.

This isn't special to Link-scrubber: every bot that reacts to ordinary messages (moderation bots,
levelling bots, many music bots) works the same way. The difference here is that you can read exactly
what this one does.

## Pick what fits you

| How you use it | Does Discord send the bot your messages? | Who you trust |
|---|---|---|
| Hosted bot, Manual, bot can see every channel | Yes, from every channel; dropped unread | The maintainer and the code |
| Hosted bot, Manual, bot can see only `#links` | Only from `#links`; dropped unread | The maintainer and the code, for one channel |
| Hosted bot, Automatic in `#links` | Yes, from channels it can see; only `#links` is checked | The maintainer and the code |
| Your own copy, Manual only | **No.** Discord withholds them | Only yourself |
| Your own copy, Automatic | Yes, to your own computer | Only yourself |

## Letting the hosted bot see only one channel (View Channel)

A bot only receives messages from channels where it has the **View Channel** permission. To keep it to
your links channel:

1. **Server Settings → Roles →** the role named after the bot → turn **off** "View Channels". Save.
2. Open your links channel → **Edit Channel → Permissions → Add members or roles** → pick the bot.
3. Allow **View Channel** and **Send Messages** there. For Automatic, also allow **Manage Messages**,
   **Read Message History** and **Embed Links**.

`/cleanlink` only works in the one channel your server picked with `/linkpolicy` anyway, so that's the
only channel the bot needs to see.

## For the curious: the technical detail

- **Gateway intents:** a Manual-only copy connects with only the `guilds` intent. With Automatic allowed it
  also requests `guild_messages` and the privileged `message_content` intent. See `create_client` in
  [`pilot.py`](pilot.py).
- **The drop:** `on_message` in [`pilot.py`](pilot.py) returns before reading the message unless the
  channel (or a thread's parent) is set to Automatic in that server's policy.
- **Direct messages:** never processed, in any mode.
- **Discord's rules:** once a bot is in 100 or more servers, Discord must approve its use of Message
  Content. If the hosted bot grows that far and isn't approved, Automatic on the hosted bot would end
  and Manual would keep working.
- **What `/linkinfo` says:** it tells members which kind of copy their server is using: "offers Manual only,
  so Discord sends it no messages at all", or "offers Automatic, so Discord sends it new messages from
  every channel it can see".

More: [PRIVACY.md](PRIVACY.md) (the formal notice), [SECURITY.md](SECURITY.md) (how to report a problem)
and [SELF-HOST.md](SELF-HOST.md) (run your own).
