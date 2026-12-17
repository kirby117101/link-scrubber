# Reporting a security or privacy issue

Please report privately: on GitHub, open the repository's **Security** tab and choose **Report a
vulnerability**. Only the maintainers see it. Don't open a public issue containing a private URL,
credential, Discord message, account identifier or server identifier. Include the release (commit or
version), what you expected, what happened, and a reproduction with made-up links and IDs.

This is a volunteer project, so a reply may take a few days. Fixes are reviewed like any other
change and then released to `stable`, and the reporter is credited in the changelog unless they'd rather
not be.

## What is in scope

- The bot posting, logging or keeping something [PRIVACY.md](PRIVACY.md) says it doesn't.
- A link that grants access (sign-in, signed, shared-file, gift) being cleaned into something broken
  or posted where it shouldn't be.
- Token handling, the install and update scripts, and the hosted bot's configuration.
- Dependencies and CI (pinned, hash-locked packages; actions pinned to commits; Dependabot watches both).

## Security audit, 2026-12-17

Before the code was published, it was checked as follows:
- Every commit was scanned for tokens and keys, personal details and real server IDs. Nothing secret
  was found.
- The dependencies were scanned with `pip-audit` (no known vulnerabilities) and the code with
  `bandit` (two false positives, now marked).
- Token, install, update and logging paths were reviewed by hand.
- Hardening added in the same release: hash-locked requirements, actions pinned to commit IDs,
  Dependabot, and `https`-only rule downloads.
- Known limits, by design: whoever controls `stable` controls installs that update automatically
  (so self-hosters choose whether to turn that on), and Automatic mode receives the messages of
  channels the bot can see.

Do not test against a server without its permission. If a live token was exposed, the bot's owner should rotate it in the Discord Developer Portal rather than posting it in a report.
