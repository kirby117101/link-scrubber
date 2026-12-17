# P1 Link-scrubber — privacy fixture review packet

Prepared by Claude (doer) on 2026-11-30 for a cold review by Nico (Muse). The maintainer approves anything live.
Source under test (`cleaner.py`, `policy.py`, `delivery.py`, `pilot.py`): unchanged since base commit `9fd1f35`; per-file SHA-256 fingerprints are in `FIXTURE-RECORD.md`. Current pack version `2026-11-30.2`; the superseded `2026-11-30.1` is kept byte-for-byte in `versions/`.

## Revision 2 (2026-11-30, after Nico's review)
- **FX05:** the v.1 input already contained `reset_token=FAKE-FX-TOKEN-1130` (see `versions/2026-11-30.1.json`, line 24). The `<redacted>` Nico saw was most likely redaction by the viewing tool. To make a vacuous marker impossible anyway, the runner now fails any case whose marker isn't in its own input.
- **FX04:** the gift code is now `DEMO-GIFT-1130`, not FAKE-FX-prefixed, and the pack note states the marker rule exactly. Shareable values are deliberately not markers.
- **Self-check:** it's now part of `run_fixtures.py`, runs before every pack run, and its result is written into the record (7/7). The run fails if any planted error goes undetected.
- **FX12:** now asserts the submitter's private notice ("The cleaned link was not published."), so a silent drop would fail.
- **Commit wording:** the record now reports the commit that last changed the source under test (`9fd1f35`), not the fixture commit.
- **Live stays-stopped check:** three named observations, in step (c) below.

## What was run (offline, 2026-11-30)
- **Full offline suite:** 82 tests passed in one `unittest discover` run, 19 s wall time, Python 3.14.7, discord.py 2.7.1, pinned requirements, `pip check` clean, isolated venv. The earlier note that the full async suite timed out on the Windows runner did not happen here.
- **Frozen privacy fixture pack (v.2):** 12/12 cases passed, runner self-check 7/7, through the real `/cleanlink` handler with fake Discord objects (no bot, no network). Fingerprints and per-case results: `FIXTURE-RECORD.md`.
- **Runner self-check:** built into `run_fixtures.py` and run before every pack run. It plants 6 bad outcomes (marker in public post, marker in logs, raw URL in logs, unexpected public post, missing private notice, vacuous marker) and one correct outcome; all 7 must be judged correctly or the run fails. Result: 7/7.

## Nico's six items

| Item | Status 2026-11-30 |
|---|---|
| 1. Frozen synthetic fixture pack | Done. `fixtures.json` v2026-11-30.2 (12 synthetic cases; v.1 kept in `versions/`) plus the existing 20-case `TRACKING-TEST-CASES.tsv`, which runs inside the suite. Frozen versions are never edited; changes get a new version. |
| 2. One private link + one public link, expected response each | Offline: FX01 (public) and FX02 (`private:true`) pass. **Live versions for the lab:** see below. |
| 3. Who the non-admin tester is | **Named 2026-11-30:** a second account the maintainer controls. The maintainer reports granting it view access to the test channel. Its lack of admin, Director or Manage Server role is still to be confirmed at the start of the live run. The maintainer controls both accounts, so this is a second-viewpoint check, not an independent person. |
| 4. Named "stays stopped" check | Offline: FX09 (policy Off → private notice, no post), plus existing suite tests: Off with a pending confirmation can't publish, and re-enabling doesn't revive old buttons. Live check: see below. |
| 5. Log/marker check | Offline: every case's captured logs, stdout and stderr were checked for markers and raw input. None found. Live check: see below. |
| 6. Rollback plan | See below. |

## Live lab script (needs the maintainer's approval before any of it runs)
Lab: the maintainer's private test server and channel, the hosted bot, Slash mode, Automatic off. On 2026-11-26 the bot's channel override was View Allow, Send Allow, History Deny. On 2026-11-30 at 16:02 CST the runner was verified NOT running (no python process on the lab PC); the live run starts it fresh. The maintainer enters the token themself; no agent sees it.

1. **Public link.** The maintainer runs `/cleanlink https://example.org/live-public?utm_source=FAKE-LIVE-PUB-1130&keep=1`.
   Expected: the maintainer gets a private "Posted the cleaned link." receipt. The channel gets one ordinary bot post reading exactly `Cleaned link: <https://example.org/live-public?keep=1>`, with no embed, no ping, no command-name header and no reply context.
   The non-admin tester, on their own account, confirms that post and that clicking anything on it never shows `FAKE-LIVE-PUB-1130`.
2. **Private link.** The maintainer runs `/cleanlink url:https://example.org/live-private?utm_source=FAKE-LIVE-PRIV-1130&keep=2 private:true`.
   Expected: only the maintainer sees "Cleaned link: <https://example.org/live-private?keep=2>". The tester sees nothing in the channel.
3. **Stays stopped.** Two stages:
   - **Policy off:** a manager runs `/linkpolicy off`, then the maintainer repeats step 1 with marker `FAKE-LIVE-OFF-1130`. Expected: a private "Link cleaning is off…" notice and no channel post.
   - **Process stopped:** The maintainer closes the desktop runner. All three of these must hold:
     1. **Process absent:** `Get-Process python, pythonw` returns no runner process on the lab PC.
     2. **Bot offline:** the tester account sees Link-scrubber as Offline in the member list.
     3. **No reply within 2 minutes:** The maintainer runs `/cleanlink https://example.org/live-stopped?utm_source=FAKE-LIVE-STOP-1130&keep=9`. Discord shows its own "did not respond" error, and for 2 minutes neither account sees any new channel post.
4. **Log/marker check.** After the run, search the runner's console/GUI output and any host log for `FAKE-LIVE-`. Expected: zero hits.

Pass = all four as expected, confirmed from both accounts. Any surprise means stop and record; no retries that create extra public posts.

## Rollback (in order; each step is reversible except token reset)
1. `/linkpolicy off` in the lab server. This stops app replies.
2. Stop the desktop runner. This stops processing entirely.
3. Remove the bot's test-channel override, or kick the bot. This stops Discord delivering to it.
4. Only if a token could have been exposed: reset it in the Developer Portal (not reversible; the old token dies).
5. Retiring the pilot: delete `guild-settings.sqlite3` after the maintainer approves.

## Not covered
Second-member visibility on mobile, unattended hosting, retention on Discord's side, and the optional Automatic mode. No privacy-readiness claim follows from this packet alone.
