# Contributing

Thanks for helping! One shared project beats many separate copies, so please send fixes here rather than
keeping them in a private fork. Good first contributions: a site whose links aren't cleaned well (add a row
to `LINK-CORPUS.tsv` and a rule), clearer wording, or a test for an edge case.

1. Fork the repository and create a branch. Set up Python 3.14 using [the quickstart](START-HERE.md).
2. Reproduce with an invented URL, the expected visibility and one specific example of breakage. Add a focused test; don't include a real gift code, credential, original user URL, server/member IDs, or test-channel history.
3. Run `python -m pip check`, `python -B check_secrets.py` and `python -B -m unittest discover -q` in your virtual environment. To run the secret check before every commit, put `python -B check_secrets.py` in `.git/hooks/pre-commit`. Paste the result in your PR. CI repeats these checks on Linux and Windows. Use a PR against `main` and note changes to permissions, URL outputs and privacy wording.
4. Keep the current conservative behavior unless the change deliberately revises it. Do not add automatic fetching, unfurling, history scanning, telemetry or new data retention as incidental changes.
5. Leave attribution and licensing notices intact. Submit only work you have the right to contribute under the repository license.

6. Commit with your GitHub "noreply" address, not a personal email: GitHub → Settings → Emails →
   "Keep my email addresses private", then `git config user.email ID+NAME@users.noreply.github.com`
   with the address that page shows. Commits are public forever.
7. AI-assisted contributions are welcome (this project is built that way; see the README). You are still
   responsible for every line: read it, test it, and say in the PR which tools you used.

How changes ship: a maintainer and a second reviewer check each PR; once merged and checked, it is moved to
the `stable` branch, which is what installs with automatic updates receive.

Security or privacy problems: don't open a public issue; see [SECURITY.md](SECURITY.md).
