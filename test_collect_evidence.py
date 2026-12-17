"""Offline tests for collect_evidence.py's own rules (no subprocesses of the suite itself)."""
import subprocess
import unittest
from unittest import mock

import collect_evidence as ce


class FingerprintTests(unittest.TestCase):
    def test_line_endings_do_not_change_fingerprint(self):
        lf, crlf, mixed = b'a\nb\nc\n', b'a\r\nb\r\nc\r\n', b'a\r\nb\nc\r\n'
        self.assertEqual(ce.normalized(lf), ce.normalized(crlf))
        self.assertEqual(ce.normalized(lf), ce.normalized(mixed))

    def test_real_edit_changes_fingerprint(self):
        self.assertNotEqual(ce.git_blob_id(ce.normalized(b'a\nb\n')), ce.git_blob_id(ce.normalized(b'a\nc\n')))

    def test_blob_id_matches_git(self):
        try:
            done = subprocess.run(['git', 'rev-parse', 'HEAD:cleaner.py'], cwd=ce.ROOT,
                                  capture_output=True, text=True, timeout=30)
            committed = subprocess.run(['git', 'show', 'HEAD:cleaner.py'], cwd=ce.ROOT,
                                       capture_output=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            self.skipTest('git not available')
        if done.returncode != 0:
            self.skipTest('not a git checkout')
        self.assertEqual(ce.git_blob_id(committed), done.stdout.strip())
        self.assertEqual(ce.git_blob_id(ce.normalized(committed.replace(b'\n', b'\r\n'))), done.stdout.strip())


class StrictnessTests(unittest.TestCase):
    def test_outside_git_checkout_fails(self):
        with mock.patch.object(ce, 'run', return_value=(128, '', 'fatal: not a git repository')):
            result = ce.matches_commit()
        self.assertFalse(result['pass'])
        self.assertIn('not a git checkout', result['detail'])

    def test_too_few_tests_fails(self):
        fake = (0, '', f'Ran {ce.MIN_TESTS - 1} tests in 0.1s\n\nOK\n')
        with mock.patch.object(ce, 'run', return_value=fake):
            result, count = ce.test_suite()
        self.assertEqual(count, ce.MIN_TESTS - 1)
        self.assertFalse(result['pass'])

    def test_enough_tests_pass(self):
        with mock.patch.object(ce, 'run', return_value=(0, '', f'Ran {ce.MIN_TESTS} tests in 0.1s\n\nOK\n')):
            result, _ = ce.test_suite()
        self.assertTrue(result['pass'])

    def test_fixture_pack_needs_full_count(self):
        for line, ok in (('12/12 passed; self-check 7/7', True), ('3/3 passed; self-check 7/7', False),
                         ('11/12 passed; self-check 7/7', False), ('12/12 passed; self-check 6/7', False),
                         ('nothing useful', False)):
            with self.subTest(line=line), mock.patch.object(ce, 'run', return_value=(0, line + '\n', '')):
                result, _ = ce.fixture_pack('/nonexistent-dir')
                self.assertEqual(result['pass'], ok)


if __name__ == '__main__':
    unittest.main()
