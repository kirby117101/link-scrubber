"""One hosted app for both modes: members are told what their copy receives, and the docs say the same."""
import re
import subprocess
import unittest
from pathlib import Path

from pilot import NO_MESSAGES_NOTE, READS_MESSAGES_NOTE, deployment_information
from testing_support import OfflineClientTestCase

ROOT = Path(__file__).resolve().parent
APP_ID = '1575463706525958154'


def sentences(text):
    text = re.sub(r'\*\*[^*]+\*\*', '', text)
    return [s for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]


class LinkinfoSaysWhatThisCopyReceives(OfflineClientTestCase):
    def test_slash_only_copy_says_it_receives_no_messages(self):
        client = self.make_client(1, 2, open_servers=True)
        self.assertFalse(client.runtime.reads_messages)
        text = deployment_information(True, client.runtime.reads_messages)
        self.assertIn(NO_MESSAGES_NOTE, text)
        self.assertNotIn(READS_MESSAGES_NOTE, text)

    def test_automatic_copy_says_discord_sends_it_messages(self):
        client = self.make_client(1, 2, open_servers=True, allow_automatic=True)
        self.assertTrue(client.runtime.reads_messages)
        self.assertTrue(client.intents.message_content)
        text = deployment_information(True, client.runtime.reads_messages)
        self.assertIn(READS_MESSAGES_NOTE, text)
        self.assertLess(text.index(READS_MESSAGES_NOTE), text.index('**What it keeps**'))

    def test_notes_stay_plain_and_fit_one_message(self):
        for flag in (False, True):
            text = deployment_information(True, flag)
            self.assertLessEqual(len(text), 2000)
        for note in (READS_MESSAGES_NOTE, NO_MESSAGES_NOTE):
            for sentence in sentences(note):
                self.assertLessEqual(len(sentence.split()), 22, sentence)
            for jargon in ('intent', 'gateway', 'privileged'):
                self.assertNotIn(jargon, note.lower())


class PublicDocs(unittest.TestCase):
    def read(self, name):
        return (ROOT / name).read_text(encoding='utf-8')

    def test_readme_has_the_maintainer_note_and_one_app_with_two_invites(self):
        readme = self.read('README.md')
        self.assertIn('## A note from the maintainer', readme)
        self.assertNotIn('coming soon', readme.lower())
        invites = re.findall(r'https://discord\.com/oauth2/authorize\?client_id=(\d+)&scope=bot\+applications\.commands'
                             r'&permissions=(\d+)', readme)
        self.assertEqual({p for _, p in invites}, {'3072', '93184'})
        self.assertEqual({c for c, _ in invites}, {APP_ID})
        self.assertIn('WHAT-THE-BOT-SEES.md', readme)
        self.assertIn('There is only one bot. The two links below both add', readme)
        self.assertIn('Invite for Manual', readme)
        self.assertNotIn('Invite for Slash', readme)

    def test_handout_explains_where_messages_go(self):
        handout = self.read('WHAT-THE-BOT-SEES.md')
        for topic in ('Manual', 'Automatic', 'per bot', 'View Channel', 'SELF-HOST.md', 'Nothing is written down'):
            self.assertIn(topic, handout)
        self.assertIn('WHAT-THE-BOT-SEES.md', self.read('SELF-HOST.md'))
        self.assertIn('WHAT-THE-BOT-SEES.md', self.read('PRIVACY.md'))

    def test_no_personal_email_in_tracked_files(self):
        try:
            files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True,
                                   check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('not a git checkout')
        allowed = re.compile(r'(@example\.(org|com|invalid)|\.invalid|@users\.noreply\.github\.com|noreply@anthropic\.com)$')
        found = set()
        for name in files:
            path = ROOT / name
            try:
                text = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for address in re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', text):
                if not allowed.search(address):
                    found.add(f'{name}: {address}')
        self.assertEqual(found, set())


if __name__ == '__main__':
    unittest.main()
