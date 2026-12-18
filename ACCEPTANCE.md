# Release acceptance
- Evidence: run `python -B collect_evidence.py` on each machine that will run the bot and keep the `evidence/EVIDENCE-*.md` it writes. It must say PASS before any live step.
- Offline: install pinned dependencies; run tests, pip check, CLI help and negative startup configuration checks. When dependencies change, recheck Discord SDK serialization and interaction behavior.
- Live: use a disposable server with a manager plus two ordinary members. Verify the command input/receipt is not attached to an ordinary public post and cannot be recovered from its UI, normal and recognized gift results, private override, details visible only to the clicker, wrapper confirmation and Cancel, blocked credentials, and no embeds or pings. Test both members independently on their usual clients.
- Verify permissions: one allowed channel, denied channel, threads, no bot Administrator, command restrictions, Off with an outstanding confirmation, reenable and ensure stale controls cannot publish. Test expiry and network-error recovery. Check no duplicate publication or unsolicited reply in Manual mode, while originals remain intact.
- Hosting: confirm automatic startup after reboot, one worker per database, stop/restart and monitoring, no secret or URL in app/host logs, reverse-proxy and snapshot handling, and storage/backup controls. Post an accurate privacy policy and corresponding source for the exact deployed revision before accepting outside users.
- Optional preview canary (Manual): submit `/cleanlink` with a link to a page you control that logs requests, using a unique path. Any request to that path not made by you means something fetched the submitted link. Record the result; don't use a third-party logging service with real data.
- Automatic (optional, later): use a test app and explicit channel opt-in. Verify effective channel permissions and that actual Discord receipt can exceed what application policy processes. Never claim the Off toggle revokes Discord delivery. Get separate operator and moderator approval before use outside the lab.

## Live check script (Manual mode, one private test channel)

Before you start:
- **Host proven first.** Use the Windows host for this only after it has passed its own checks on the PC that will run it: `collect_evidence.py` says PASS, `.\manage.ps1 start` brings the bot online, `.\manage.ps1 stop` takes it offline and it stays offline after a reboot. Until then, run the live check with the foreground launcher instead (`python -B pilot.py`, see [START-HERE.md](START-HERE.md)); closing its window stops the bot.
- **Who tests.** The operator, plus a second, non-admin account. In the current lab the second account is the operator's own secondary account, so this is a second viewpoint on what members see, not an independent tester. Confirm at the start that it has no admin, manager or Manage Server role.
- **Markers.** Every test link carries a unique fake marker (for example `FAKE-LIVE-PUB-1201`) so step 4 can prove nothing was kept.

1. **Public link.** The operator runs `/cleanlink https://example.org/live-public?utm_source=FAKE-LIVE-PUB-1201&id=1`. Expected: no private message left behind, and one ordinary bot post reading exactly `Cleaned link from @operator: <https://example.org/live-public?id=1>` (the mention pings no one) with Details and Delete buttons and no embed, command header or reply context. Delete works for the operator, not for the second account. The second account sees that post and nothing on it reveals the marker.
2. **Private link.** `/cleanlink link:https://example.org/live-private?utm_source=FAKE-LIVE-PRIV-1201&id=2 private:true`. Expected: only the operator sees the cleaned link; the second account sees nothing new.
3. **Stays stopped.** (a) A manager runs `/linkpolicy off`, then step 1 is repeated with a new marker: expected a private "Link cleaning is off" notice and no channel post. (b) Stop the bot (`.\manage.ps1 stop`, or close the foreground window). All three must hold: no runner or service process remains; the second account sees the bot Offline; a further `/cleanlink` gets Discord's own "did not respond" error and no channel post appears for 2 minutes.
4. **Log check.** Search `runner.log` (or the foreground window's output) and any host log for `FAKE-LIVE-`. Expected: no hits.

Pass means all four as expected, confirmed from both accounts. On any surprise, stop and record it; don't retry in a way that creates extra public posts.

**Rollback, in this order** (each step can be undone except the token reset):
1. `/linkpolicy off` in the server. Stops app replies.
2. Stop the bot (`.\manage.ps1 stop` or close the foreground window). Stops processing.
3. Remove the bot's channel permission override, or remove the bot from the server. Stops Discord delivering to it.
4. Only if the token could have been exposed: reset it in the Developer Portal. The old token stops working.
5. Retiring the pilot: delete `guild-settings.sqlite3` (and on Windows, `.\manage.ps1 uninstall -RemoveData`).

## Before publishing or offering the bot to other servers

`check_secrets.py` passes; the public copy is a fresh repository with no troubleshooting history, internal review notes or personal email in its commits; `PRIVACY.md` has a real operator and contact; the Developer Portal lists the privacy policy link (and Terms of Service if you offer the bot beyond your own servers; Discord requires verification once a bot is in 75 or more servers); the invite link asks only for permissions 3072; tag the release (`v0.1.0`) to match the changelog.

Current evidence supports offline coverage and single-account Manual-mode pilot checks only. Actual second-member viewing of the changed publication path, unattended operation, and broader visibility and retention remain unverified.
