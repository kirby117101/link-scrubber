"""Build the public copy of Link-scrubber as a fresh repository with one commit.

The private working repository keeps troubleshooting history (real server, channel and account names,
the owner's email in commit metadata). The public copy starts clean instead:

    python -B maintainer/export_public.py --out ../link-scrubber-public --denylist PATH \
        --author-name NAME --author-email ID+NAME@users.noreply.github.com

It exports the committed tree at HEAD (not uncommitted edits), drops maintainer-only files, scans every
file with check_secrets.py plus the denylist (one private word per line, kept outside any repository),
and creates one commit by a GitHub no-reply author. It refuses to finish if anything matches.
It never pushes or creates a GitHub repository; publishing is a separate step the owner approves.
"""
import argparse
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check_secrets  # noqa: E402

EXCLUDE = ('maintainer/', 'privacy-fixtures/REVIEW-PACKET.md', 'evidence/MUSE-REREVIEW-RC5.md', 'evidence/MUSE-REREVIEW-RC7-ADDENDUM.md', 'evidence/MUSE-REREVIEW-RC8-ADDENDUM.md')
NOREPLY = re.compile(r'^[0-9]+\+[A-Za-z0-9-]+@users\.noreply\.github\.com$')


def git(*args, cwd=ROOT, env=None):
    return subprocess.run(['git', *args], cwd=cwd, env=env, capture_output=True, check=True).stdout


def export_tree(out):
    archive = git('archive', '--format=tar', 'HEAD')
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(out, filter='data')
    for item in EXCLUDE:
        path = out / item
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--denylist', required=True, type=Path)
    parser.add_argument('--author-name', required=True)
    parser.add_argument('--author-email', required=True)
    parser.add_argument('--message', default='Link-scrubber 0.1.0')
    args = parser.parse_args(argv)
    if not NOREPLY.fullmatch(args.author_email):
        parser.error('Use the GitHub no-reply address: <id>+<name>@users.noreply.github.com')
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        parser.error(f'{out} must be empty or not exist yet.')
    if ROOT in out.parents or out == ROOT:
        parser.error('Choose an output folder outside this repository.')
    if git('status', '--porcelain', '--untracked-files=no').strip():
        print('Note: uncommitted edits are not exported; only HEAD is.', file=sys.stderr)

    denylist = check_secrets.load_denylist(args.denylist)
    if not denylist:
        parser.error('The denylist is empty; list the private names that must not appear.')
    # Search before anything is written: the commit metadata, then every exported path and file.
    metadata = f'{args.author_name}\n{args.author_email}\n{args.message}'.lower()
    leaked = [w for w in denylist if w in metadata]
    if leaked:
        parser.error(f'The author name, email or commit message contains {len(leaked)} denylisted word(s).')
    out.mkdir(parents=True, exist_ok=True)
    export_tree(out)

    files = [p for p in out.rglob('*') if p.is_file()]
    hits = check_secrets.scan(files, denylist, root=out)  # contents and file names
    for name in EXCLUDE:
        leaf = name.split('/', 1)[-1] or name  # 'maintainer/' or 'REVIEW-PACKET.md'
        hits += [(p.relative_to(out).as_posix(), 0, f'reference to excluded {name}')
                 for p in files if leaf in p.read_text(encoding='utf-8', errors='ignore')]
    if hits:
        for rel, number, what in hits:
            print(f'{rel}:{number}: {what}', file=sys.stderr)
        print(f'Refused: {len(hits)} finding(s). Fix them in the private repo, commit, and rerun.', file=sys.stderr)
        return 1

    env = dict(os.environ, GIT_AUTHOR_NAME=args.author_name, GIT_AUTHOR_EMAIL=args.author_email,
               GIT_COMMITTER_NAME=args.author_name, GIT_COMMITTER_EMAIL=args.author_email)
    git('init', '-q', '-b', 'main', cwd=out)
    git('add', '-A', cwd=out)
    git('-c', 'commit.gpgsign=false', 'commit', '-q', '-m', args.message, cwd=out, env=env)
    commit = git('rev-parse', 'HEAD', cwd=out).decode().strip()
    recorded = git('log', '--format=%an%n%ae%n%cn%n%ce%n%B', cwd=out).decode().lower()
    if any(w in recorded for w in denylist) or len(git('rev-list', '--all', cwd=out).split()) != 1:
        print('Refused: the new commit does not look clean; delete the output folder and check.', file=sys.stderr)
        return 1
    print(f'Public copy ready in {out}: {len(files)} files, one commit {commit[:12]} by {args.author_name}.')
    print('Nothing was pushed. Review it, then publish only with the owner\'s approval.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
