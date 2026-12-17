import tempfile
import unittest
from pathlib import Path

import check_secrets


class SecretScanTests(unittest.TestCase):
    def scan_text(self, text, denylist=()):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'f.txt').write_text(text, encoding='utf-8')
            return check_secrets.scan([root / 'f.txt'], denylist, root=root)

    def test_repository_is_clean(self):
        self.assertEqual(check_secrets.scan(check_secrets.tracked_files()), [])

    def test_finds_token_shape_without_echoing_it(self):
        fake = 'M' + 'A' * 25 + '.' + 'b' * 6 + '.' + 'c' * 30
        hits = self.scan_text(f'token = "{fake}"\n')
        self.assertEqual(hits, [('f.txt', 1, 'Discord bot token')])
        self.assertNotIn(fake, repr(hits))

    def test_personal_email_flagged_but_placeholders_allowed(self):
        self.assertEqual(self.scan_text('someone' + '@' + 'gmail.com\n'), [('f.txt', 1, 'email address')])
        self.assertEqual(self.scan_text('a@example.org b@release.invalid 1+x@users.noreply.github.com\n'), [])

    def test_private_key_header(self):
        self.assertEqual(self.scan_text('-----BEGIN RSA ' + 'PRIVATE KEY-----\n')[0][2], 'private key')

    def test_common_api_keys_are_found(self):
        samples = {
            'OpenAI API key': 'sk-' + 'proj-' + 'A1b2C3d4' * 5,
            'Anthropic API key': 'sk-' + 'ant-' + 'api03-' + 'x9Y8z7W6' * 5,
            'Stripe key': 'sk_' + 'live_' + 'abcdEFGH1234ijkl5678',
            'Slack token': 'xox' + 'b-' + '1234567890-abcdefABCDEF',
            'Google API key': 'AI' + 'za' + 'S' * 35,
        }
        for name, value in samples.items():
            with self.subTest(name=name):
                hits = self.scan_text(f'key = "{value}"\n')
                self.assertIn(name, [h[2] for h in hits])
                self.assertNotIn(value, repr(hits))

    def test_utf16_files_are_scanned_and_binary_files_reported(self):
        with tempfile.TemporaryDirectory() as d:
            utf16 = Path(d) / 'notes.txt'
            utf16.write_text('contact someone' + '@' + 'gmail.com\n', encoding='utf-16')
            blob = Path(d) / 'data.bin'
            blob.write_bytes(b'\x00\x01binary')
            image = Path(d) / 'logo.png'
            image.write_bytes(b'\x89PNG\x00')
            hits = check_secrets.scan([utf16, blob, image], root=Path(d))
        self.assertIn(('notes.txt', 1, 'email address'), hits)
        self.assertIn(('data.bin', 0, 'binary or undecodable file that was not scanned'), hits)
        self.assertNotIn('logo.png', [h[0] for h in hits])

    def test_denylisted_word_in_file_name(self):
        with tempfile.TemporaryDirectory() as d:
            named = Path(d) / 'SecretServer-notes.md'
            named.write_text('nothing here\n', encoding='utf-8')
            hits = check_secrets.scan([named], ['secretserver'], root=Path(d))
        self.assertEqual(hits, [('SecretServer-notes.md', 0, 'denylisted word in file name')])

    def test_denylist_is_case_insensitive(self):
        self.assertEqual(self.scan_text('Posted in SecretServer today\n', ['secretserver']),
                         [('f.txt', 1, 'denylisted word')])

    def test_ordinary_urls_and_ids_pass(self):
        self.assertEqual(self.scan_text('https://example.org/a?utm_source=x 123456789012345678\n'), [])


if __name__ == '__main__':
    unittest.main()
