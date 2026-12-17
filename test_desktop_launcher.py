"""Offline lifecycle regressions. No Tk windows, credentials, or network."""
import asyncio
import queue
from pathlib import Path
import sys
import tempfile
import threading
import unittest

from launch_desktop import AlreadyRunning, BotSession, RunnerLock, positive_id


class FakeStore:
    def __init__(self, path):
        self.owner = threading.get_ident()
        self.closed = 0

    def close(self):
        assert threading.get_ident() == self.owner
        self.closed += 1


class FakeClient:
    def __init__(self, failure=False):
        self.failure = failure
        self.closed = 0

    async def start(self, token):
        if self.failure:
            raise RuntimeError('Never display this fake payload: ' + token)
        await self.on_ready()
        await asyncio.Event().wait()

    async def close(self):
        self.closed += 1


class DesktopLifecycleTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'Windows local file locking')
    def test_duplicate_runner_is_blocked_until_first_releases_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            first = RunnerLock(Path(folder) / 'runner.lock')
            second = RunnerLock(Path(folder) / 'runner.lock')
            first.acquire()
            try:
                with self.assertRaises(AlreadyRunning):
                    second.acquire()
            finally:
                first.release()
            second.acquire()
            second.release()
            self.assertEqual((Path(folder) / 'runner.lock').read_bytes(), b'0')

    def build(self, failure=False, factory_failure=False):
        stores, clients = [], []

        def store_factory(path):
            value = FakeStore(path)
            stores.append(value)
            return value

        def client_factory(guild, channel, **kwargs):
            self.assertEqual((guild, channel), (1, 2))
            self.assertEqual(set(kwargs), {'store'})
            if factory_failure:
                raise RuntimeError('Fake setup failure')
            value = FakeClient(failure)
            clients.append(value)
            return value

        return BotSession(1, 2, client_factory=client_factory, store_factory=store_factory), stores, clients

    def join(self, session):
        session._thread.join(timeout=3)
        self.assertFalse(session.running)

    def messages(self, session):
        result = []
        while True:
            try:
                result.append(session.events.get_nowait())
            except queue.Empty:
                return result

    def test_connect_stop_and_restart_close_worker_owned_resources(self):
        session, stores, clients = self.build()
        for _ in range(2):
            session.start('FAKE-NOT-A-CREDENTIAL')
            try:
                while session.events.get(timeout=3)[0] != 'online':
                    pass
                with self.assertRaises(RuntimeError):
                    session.start('FAKE-SECOND')
            finally:
                session.stop()
                self.join(session)
        self.assertEqual([store.closed for store in stores], [1, 1])
        self.assertEqual([client.closed for client in clients], [1, 1])

    def test_failed_login_closes_everything_without_echoing_error(self):
        session, stores, clients = self.build(failure=True)
        session.start('FAKE-PRIVATE-MARKER')
        self.join(session)
        events = self.messages(session)
        self.assertEqual(events[-1][0], 'failed')
        self.assertNotIn('FAKE-PRIVATE-MARKER', repr(events))
        self.assertNotIn('payload', repr(events))
        self.assertEqual(stores[0].closed, 1)
        self.assertEqual(clients[0].closed, 1)

    def test_setup_failure_closes_store_and_is_generic(self):
        session, stores, clients = self.build(factory_failure=True)
        session.start('FAKE-PRIVATE-MARKER')
        self.join(session)
        self.assertEqual(stores[0].closed, 1)
        self.assertEqual(clients, [])
        events = self.messages(session)
        self.assertEqual(events[-1][0], 'failed')
        self.assertNotIn('Fake setup failure', repr(events))

    def test_immediate_stop_does_not_leave_a_worker_running(self):
        session, stores, clients = self.build()
        session.start('FAKE-NOT-A-CREDENTIAL')
        session.stop()
        self.join(session)
        self.assertTrue(all(store.closed == 1 for store in stores))
        self.assertTrue(all(client.closed == 1 for client in clients))

    def test_invalid_launch_values_are_rejected(self):
        for value in ('0', '-1', 'not-an-id'):
            with self.assertRaises(Exception):
                positive_id(value)
        self.assertEqual(positive_id('123'), 123)
        session, _, _ = self.build()
        with self.assertRaises(ValueError):
            session.start('   ')
