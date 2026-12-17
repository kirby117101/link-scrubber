"""Local command-only pilot window. Tokens are used in memory, never persisted."""
import argparse
import asyncio
from pathlib import Path
import queue
import threading

from pilot import create_client
from policy import PolicyStore


class AlreadyRunning(Exception):
    pass


class RunnerLock:
    """Hold a one-byte Windows lock for this candidate's whole window lifetime."""

    def __init__(self, path):
        self.path, self.file = path, None

    def acquire(self):
        import msvcrt
        handle = open(self.path, 'a+b')
        try:
            handle.seek(0, 2)
            if handle.tell() == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise AlreadyRunning() from None
            self.file = handle
        except BaseException:
            handle.close()
            raise

    def release(self):
        if self.file is not None:
            import msvcrt
            try:
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            finally:
                self.file.close()
                self.file = None


class BotSession:
    """Own the Discord loop and settings connection on one worker thread."""

    def __init__(self, guild, channel, settings_path=None, *, client_factory=create_client,
                 store_factory=PolicyStore, allow_automatic=False):
        if type(guild) is not int or type(channel) is not int or min(guild, channel) <= 0:
            raise ValueError('Positive server and channel IDs are required.')
        self.guild, self.channel = guild, channel
        self.allow_automatic = bool(allow_automatic)
        self.settings_path = settings_path or Path(__file__).with_name('guild-settings.sqlite3')
        self.events = queue.Queue()
        self._client_factory, self._store_factory = client_factory, store_factory
        self._thread = None
        self._lock = threading.Lock()
        self._loop = self._stop_signal = None
        self._stop_requested = threading.Event()

    @property
    def running(self):
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self, token):
        if not isinstance(token, str) or not token.strip():
            raise ValueError('Enter the bot token first.')
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError('The bot is already starting or running.')
            self._stop_requested.clear()
            self.events.put(('starting', 'Connecting to Discord.'))
            self._thread = threading.Thread(target=self._worker, args=(token.strip(),),
                                            name='Link-scrubber session', daemon=False)
            self._thread.start()

    def stop(self):
        self._stop_requested.set()
        with self._lock:
            loop, signal = self._loop, self._stop_signal
        if loop is not None and signal is not None:
            try:
                loop.call_soon_threadsafe(signal.set)
            except RuntimeError:
                pass  # The worker has already closed its loop.

    def _worker(self, token):
        try:
            asyncio.run(self._serve(token))
        except BaseException:
            self.events.put(('failed', 'The bot could not start. Check the token and local setup.'))
        finally:
            with self._lock:
                self._loop = self._stop_signal = None
            token = None

    async def _serve(self, token):
        client = store = connect_task = stop_task = None
        failed = False
        with self._lock:
            self._loop = asyncio.get_running_loop()
            self._stop_signal = asyncio.Event()
            signal = self._stop_signal
        try:
            if self._stop_requested.is_set():
                return
            store = self._store_factory(self.settings_path)
            # Message intents are requested only when the operator allowed Automatic at launch.
            if self.allow_automatic:
                client = self._client_factory(self.guild, self.channel, store=store, allow_automatic=True)
            else:
                client = self._client_factory(self.guild, self.channel, store=store)

            async def ready():
                if not self._stop_requested.is_set():
                    self.events.put(('online', 'Online. Use /linkstatus in the approved test channel.'))

            async def disconnected():
                if not self._stop_requested.is_set():
                    self.events.put(('connecting', 'Disconnected. Discord will be reconnected when available.'))

            client.on_ready, client.on_disconnect = ready, disconnected
            if self._stop_requested.is_set():
                return
            connect_task = asyncio.create_task(client.start(token))
            token = None
            stop_task = asyncio.create_task(signal.wait())
            done, _ = await asyncio.wait((connect_task, stop_task), return_when=asyncio.FIRST_COMPLETED)
            if connect_task in done:
                await connect_task
        except asyncio.CancelledError:
            pass
        except Exception:
            failed = True  # Never retain or display exception text or payloads.
        finally:
            for task in (connect_task, stop_task):
                if task is not None and not task.done():
                    task.cancel()
            await asyncio.gather(*(task for task in (connect_task, stop_task) if task is not None),
                                 return_exceptions=True)
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    failed = True
            if store is not None:
                try:
                    store.close()
                except Exception:
                    failed = True
            message = ('Could not connect or continue. Check the token, connection and local setup.'
                       if failed else 'Stopped. The token was not saved; enter it again to restart.')
            self.events.put(('failed' if failed else 'stopped', message))


def positive_id(value):
    try:
        result = int(value)
        if result <= 0:
            raise ValueError()
        return result
    except ValueError:
        raise argparse.ArgumentTypeError('Use a positive numeric Discord ID.') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--guild', required=True, type=positive_id)
    parser.add_argument('--channel', required=True, type=positive_id)
    parser.add_argument('--allow-automatic', action='store_true',
                        help='Let server managers turn on Automatic with /linkpolicy (needs the Message Content intent)')
    args = parser.parse_args(argv)

    lock = RunnerLock(Path(__file__).with_name('.desktop-runner.lock'))
    try:
        lock.acquire()
    except (AlreadyRunning, OSError):
        import tkinter as tk
        from tkinter import messagebox
        notice = tk.Tk()
        notice.withdraw()
        messagebox.showinfo('Link-scrubber Candidate',
                            'The candidate window is already open, or its local lock is unavailable. '
                            'Use the existing window; do not start competing bot processes.', parent=notice)
        notice.destroy()
        return 1
    try:
        return run_window(args)
    finally:
        lock.release()


def run_window(args):

    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title('Link-scrubber Candidate')
    root.geometry('610x330')
    root.minsize(550, 300)
    session = BotSession(args.guild, args.channel, allow_automatic=getattr(args, 'allow_automatic', False))
    frame = ttk.Frame(root, padding=18)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='Link-scrubber Candidate', font=('Segoe UI', 15, 'bold')).pack(anchor='w')
    ttk.Label(frame, text=f'Server: {args.guild}\nApproved channel: {args.channel}').pack(anchor='w', pady=(8, 8))
    mode_note = ('Automatic allowed: managers can switch a channel with /linkpolicy automatic.'
                 if getattr(args, 'allow_automatic', False) else 'Command-only launch.')
    ttk.Label(frame, text=f'{mode_note} Server policy still controls sharing.\n'
              'Paste your bot token below. It stays in memory for this session and is not saved.',
              wraplength=560).pack(anchor='w')
    token_value = tk.StringVar()
    entry = ttk.Entry(frame, textvariable=token_value, show='\u2022', width=65)
    entry.pack(fill='x', pady=(10, 10))
    buttons = ttk.Frame(frame)
    buttons.pack(anchor='w')
    status = tk.StringVar(value='Ready. Enter the dedicated bot token and choose Start.')
    closing = False

    def start():
        token = token_value.get().strip()
        token_value.set('')
        try:
            session.start(token)
        except (ValueError, RuntimeError) as error:
            status.set(str(error))  # These messages are fixed, local validation strings.
            return
        finally:
            token = None
        entry.configure(state='disabled')
        start_button.configure(state='disabled')
        stop_button.configure(state='normal')
        status.set('Connecting to Discord.')

    def stop():
        session.stop()
        stop_button.configure(state='disabled')
        status.set('Stopping and clearing the local session.')

    def close():
        nonlocal closing
        closing = True
        token_value.set('')
        start_button.configure(state='disabled')
        entry.configure(state='disabled')
        stop()
        if not session.running:
            root.destroy()

    def poll():
        try:
            while True:
                _state, message = session.events.get_nowait()
                status.set(message)
        except queue.Empty:
            pass
        if closing and not session.running:
            root.destroy()
            return
        if not session.running and not closing:
            entry.configure(state='normal')
            start_button.configure(state='normal')
            stop_button.configure(state='disabled')
        root.after(150, poll)

    start_button = ttk.Button(buttons, text='Start', command=start)
    start_button.pack(side='left', padx=(0, 8))
    stop_button = ttk.Button(buttons, text='Stop', command=stop, state='disabled')
    stop_button.pack(side='left')
    ttk.Label(frame, textvariable=status, wraplength=560).pack(anchor='w', pady=(14, 0))
    root.protocol('WM_DELETE_WINDOW', close)
    entry.focus_set()
    root.after(150, poll)
    root.mainloop()


if __name__ == '__main__':
    main()
