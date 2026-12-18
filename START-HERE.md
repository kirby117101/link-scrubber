# Self-host a pilot in one Discord text channel

This is the quick, manual try. To keep the bot running on your Windows PC, restarting itself and starting at sign-in, use [deploy/windows](deploy/windows/README.md) instead.

1. Install Python **3.14**, then unzip into a writable directory. From that directory:

   **Windows PowerShell**
   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -B -m unittest discover -q
   .\.venv\Scripts\python.exe -B launch_desktop.py --guild 123 --channel 456
   ```

   **macOS/Linux**
   ```sh
   python3.14 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/python -B -m unittest discover -q
   .venv/bin/python -B pilot.py --guild 123 --channel 456
   ```

   Set up your bot before running the final command in either block. Substitute your test server and text channel IDs. The Windows desktop runner requires Tk, included with the standard Windows Python installer; the `pilot.py` terminal entry point also works on Windows.

2. In the [Discord Developer Portal](https://discord.com/developers/applications), create a separate test app with a bot user. Follow [Discord's official setup guide](https://docs.discord.com/developers/quick-start/getting-started). Use a **server install** with `bot` and `applications.commands`; the current public-post path requires a bot member. Leave Message Content intent off. Use no Administrator or Manage Messages permission. A manager can limit commands with Server Settings → Integrations.
3. Enable Discord Developer Mode and use Copy Server ID / Copy Channel ID on your own test server and approved channel. Restrict effective View Channel and Send Messages permissions to that channel; Read Message History is not needed for Manual posts. Use newly created test credentials and enter the token yourself in the hidden terminal prompt or desktop token field. It is not written to disk by these interactive launchers. Do not paste it in chat, commit it, or use it as a command argument.
4. Run only one launcher against a given settings database. On first startup the named server/channel seeds Manual mode; subsequent launches preserve saved policy, including Off. Start with `/linkstatus` and try `/cleanlink` with `https://example.org/page?utm_source=demo&id=1`. Another regular member should verify that the visible result is only `https://example.org/page?id=1` and request details separately.
5. See [Testing checklist](ACCEPTANCE.md) before inviting real users. Do not promise privacy or unattended availability based on an offline test. Noninteractive Linux hosting is described separately in [Hosting](deploy/README.md).

## Optional Automatic test (separate test configuration)

Only for a server and test channel whose moderators have explicitly agreed to the extra access. Enable Message Content intent for a dedicated test bot, restrict its effective View Channel access to the agreed test channel, and grant Send Messages, Manage Messages, Embed Links and Read Message History (invite permissions `93184`; Manage Messages lets Automatic replace a post with a credited clean copy and delete the original; without it the bot replies instead; `/linkpolicy` says which permissions are missing). Restart with always-on allowed: `--allow-automatic` on `launch_desktop.py` or `run_service.py` (any text channel in the configured server), or the narrower `pilot.py --listener-channel 123:456`; on Windows, rerun `install.ps1` with `-AllowAutomatic`. Then a member with Manage Server must explicitly pick Automatic for one channel with `/linkpolicy mode:Automatic channel:#test`, and can switch back with `/linkpolicy mode:Manual`. Automatic acts on any message with links it can clean (up to five): it reposts the same text with clean links, credited to the poster without a ping, and deletes the original. Posts with files, or with a sign-in, signed or shared-file link anywhere in them, get a reply instead, so nothing is lost and access links stay under the poster's control. This listener can receive ordinary posts from channels it can see before software filtering. To stop event delivery, stop the listener and/or remove its relevant Discord access, not just the in-app mode. Never grant Administrator. Without the always-on flag every launcher stays Manual-only.