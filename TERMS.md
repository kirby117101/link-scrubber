# Link-scrubber terms of service

These terms cover the hosted Link-scrubber bot (the one the maintainer runs) and this
project's code. By inviting the hosted bot to a server, or by using it there, you agree
to these terms. If you run your own copy, the code's licence (AGPL-3.0, see
[LICENSE](LICENSE)) governs your copy instead.

## What the bot does

Link-scrubber removes tracking tags from shared links. In Manual mode a member runs
`/cleanlink` and the bot posts the cleaned link. In Automatic mode, in a channel a
server manager picks, the bot reposts a message with its links cleaned and deletes the
original. [WHAT-THE-BOT-SEES.md](WHAT-THE-BOT-SEES.md) explains exactly what the bot
receives and keeps; [PRIVACY.md](PRIVACY.md) is the formal privacy notice.

## Availability

The hosted bot runs on the maintainer's own PC. It is offline when that PC is, and it
may stop, change, or be retired at any time without notice. There is no uptime promise
and no support obligation, though issues and questions are welcome on GitHub.

## Acceptable use

- Don't use the bot to break Discord's Terms of Service or Developer Policy, or any law.
- Don't use it to disguise harmful links. Cleaning a link doesn't make it safe, and the
  bot is not a safety or virus check.
- Server managers are responsible for how the bot is configured in their server,
  including which channel Automatic mode watches.

## No warranty

The bot and the code are provided "as is", without warranty of any kind. Cleaning a
link can occasionally change where it leads or break it; check important links before
relying on them. To the fullest extent allowed by law, the maintainer is not liable for
any damages arising from use of the bot or the code.

## Changes

These terms may change; the current version is always the one in this repository.
Continuing to use the hosted bot after a change means you accept the new terms.
