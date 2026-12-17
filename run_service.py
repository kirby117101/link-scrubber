"""Run one approved Link-scrubber service without an interactive token prompt."""
import argparse
import contextlib
import os
from pathlib import Path
import re
import sys

import discord

from pilot import create_client
import service_log

EXIT_TOKEN_REJECTED = 3  # The runner stops restarting: only a new token fixes this.

HTTPS_URL = re.compile(r"https://[a-zA-Z0-9][a-zA-Z0-9.-]+(?::[0-9]{1,5})?(?:/[a-zA-Z0-9._~/@%+-]*)?", re.ASCII)


def positive_id(value):
    number = int(value)
    if not 0 < number < 2**64:
        raise argparse.ArgumentTypeError("Expected a positive Discord ID.")
    return number


def public_url(value):
    if len(value) > 250 or HTTPS_URL.fullmatch(value) is None:
        raise argparse.ArgumentTypeError("Expected an HTTPS link without credentials, query or fragment.")
    return value


def read_token(path):
    with path.open("r", encoding="utf-8") as handle:
        token = handle.read(4097).strip()
    if not token or len(token) > 512 or not re.fullmatch(r"[\x21-\x7e]+", token):
        raise ValueError("Invalid credential.")
    return token


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guild", required=True, type=positive_id)
    parser.add_argument("--channel", required=True, type=positive_id)
    parser.add_argument("--enable-guild", action="append", default=[], type=positive_id)
    parser.add_argument("--settings", required=True, type=Path)
    parser.add_argument("--token-file", type=Path, help="Credential file path (never the token)")
    parser.add_argument("--source-url", required=True, type=public_url, help="Source for the exact deployed release")
    parser.add_argument("--privacy-url", required=True, type=public_url, help="Current privacy policy")
    parser.add_argument("--open-servers", action="store_true",
                        help="Any server that invites the bot may use it (each starts Off until a manager "
                             "runs /linkpolicy); without it only --guild and --enable-guild servers")
    parser.add_argument("--allow-automatic", action="store_true",
                        help="Let server managers switch a channel to Automatic with /linkpolicy "
                             "(turn on the Message Content intent in the Developer Portal first)")
    args = parser.parse_args(argv)
    settings = args.settings.resolve()
    if not settings.parent.is_dir() or not settings.parent.is_absolute() or settings.name in {"", ".", ".."}:
        parser.error("A settings path inside an existing writable directory is required.")
    credential = args.token_file
    if credential is None:
        directory = os.environ.get("CREDENTIALS_DIRECTORY")
        if not directory:
            parser.error("Provide --token-file or a systemd discord-token credential.")
        credential = Path(directory) / "discord-token"
    if credential.resolve() == settings:
        parser.error("Credential and settings paths must be distinct.")

    def run(allow_automatic):
        client = create_client(args.guild, args.channel, settings_path=settings,
                               enabled_guilds=args.enable_guild, source_url=args.source_url,
                               privacy_url=args.privacy_url, allow_automatic=allow_automatic,
                               open_servers=args.open_servers)
        handler = service_log.install(status)  # create_client silences the library; hosted mode logs coarse lines.
        try:
            client.run(token, log_handler=None)
        finally:
            service_log.remove(handler)

    status = sys.stderr  # Coarse, fixed status lines only; never exception text, tokens or links.
    try:
        token = read_token(credential)
        # discord.py can print SDK failure details; hosted mode logs coarse lines (service_log) and only
        # counts anything else printed to stderr.
        hidden = service_log.CountingStream(status)
        with contextlib.redirect_stderr(hidden):
            try:
                run(args.allow_automatic)
            except discord.PrivilegedIntentsRequired:
                if not args.allow_automatic:
                    raise
                # Automatic needs the Message Content intent. Without it Discord refuses the whole
                # connection, which used to take /cleanlink and /linkstatus down too. Keep Slash running.
                print("Message Content intent is off in the Discord Developer Portal, so Automatic is "
                      "unavailable. Running in /cleanlink-only mode; turn the intent on (Bot page) and "
                      "restart to allow Automatic.", file=status, flush=True)
                run(False)
            finally:
                hidden.close()
    except (OSError, UnicodeError, ValueError):
        print("Service stopped: check credential file and settings configuration.", file=status)
        return 1
    except discord.LoginFailure:
        print("Service stopped: Discord rejected the bot token. Copy the current token from the "
              "Developer Portal (Bot page, Reset Token) and run set-token.ps1.", file=status)
        return EXIT_TOKEN_REJECTED
    except discord.PrivilegedIntentsRequired:
        print("Service stopped: Discord refused a privileged intent this bot does not need; "
              "check the Developer Portal Bot page.", file=status)
        return 1
    except discord.Forbidden:
        print("Service stopped: Discord refused access to the configured server. Check that the bot is "
              "still in it and was invited with the applications.commands scope.", file=status)
        return 1
    except Exception as error:
        # The class name helps diagnose without exposing any message text.
        print(f"Service stopped: check Discord access and service setup ({type(error).__name__}).",
              file=status)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
