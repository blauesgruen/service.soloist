"""Real pipe failures and bounded ownership cleanup for the Soloist child."""

import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'service.soloist.native'))
from soloist_process import SoloistProcess


class ProcessOutputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        self.binary = self.root / 'child'
        self.binary.write_text('placeholder')
        self.binary.chmod(0o755)
        self.children = []
        self.addCleanup(self.cleanup_children)

    def cleanup_children(self):
        for child in self.children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=2)
            if child.stdout is not None:
                child.stdout.close()

    def owner(self, logger=lambda message: None, factory=None):
        return SoloistProcess(str(self.binary), str(self.root / 'data'),
                              str(self.root / 'cache'), logger, factory)

    def popen_factory(self, script):
        def factory(arguments, **kwargs):
            child = subprocess.Popen([sys.executable, '-c', script], **kwargs)
            self.children.append(child)
            return child
        return factory

    def test_invalid_utf8_and_large_pipe_keeps_draining(self):
        script = "import os; os.write(1, b'\\xff\\n'); " \
                 "[os.write(1, b'error line\\n') for _ in range(20000)]"
        owner = self.owner(factory=self.popen_factory(script))
        self.assertEqual('started', owner.start('test', 'secret'))
        child = self.children[-1]
        child.wait(timeout=2)
        owner.output_thread.join(timeout=1)
        self.assertFalse(owner.output_thread.is_alive())
        self.assertIn('Ersatzzeichen=1', owner.output_diagnostics())
        self.assertIn('eof=True', owner.output_diagnostics())

    def test_log_queue_is_bounded_and_reader_never_calls_logger(self):
        calls = []
        script = "import os; [os.write(1,b'error detail\\n') for _ in range(20000)]"
        owner = self.owner(calls.append, self.popen_factory(script))
        self.assertEqual('started', owner.start('test', 'secret'))
        self.children[-1].wait(timeout=2)
        owner.output_thread.join(timeout=1)
        self.assertFalse(owner.output_thread.is_alive())
        self.assertEqual(64, owner._output_queue.qsize())
        self.assertEqual([], calls)
        self.assertIn('dropped=19936', owner.output_diagnostics())
        self.assertEqual(3, owner.forward_output(limit=3))
        self.assertEqual(3, len(calls))
        self.assertEqual(61, owner._output_queue.qsize())

    def test_blocking_logger_does_not_block_later_pipe_output(self):
        entered, release = threading.Event(), threading.Event()
        gate = self.root / 'continue'
        def logger(message):
            entered.set()
            release.wait(timeout=5)
        script = ("import os,time; os.write(1,b'error first\\n')\n"
                  "while not os.path.exists({!r}): time.sleep(.01)\n"
                  "for _ in range(20000): os.write(1,b'error more\\n')\n").format(str(gate))
        owner = self.owner(logger, self.popen_factory(script))
        forwarder = None
        try:
            self.assertEqual('started', owner.start('test', 'secret'))
            deadline = time.monotonic() + 1
            while owner._output_queue.empty() and time.monotonic() < deadline:
                time.sleep(.005)
            forwarder = threading.Thread(target=lambda: owner.forward_output(limit=1), daemon=True)
            forwarder.start()
            self.assertTrue(entered.wait(timeout=1))
            gate.touch()  # The child now writes far more than the OS pipe can hold.
            self.children[-1].wait(timeout=2)
            owner.output_thread.join(timeout=1)
            self.assertFalse(owner.output_thread.is_alive())
            self.assertTrue(forwarder.is_alive())  # The Kodi logger is still blocked.
        finally:
            release.set()
            gate.touch()
            if forwarder is not None:
                forwarder.join(timeout=1)

    def test_throwing_logger_does_not_stop_drain_or_expose_error_text(self):
        calls = []
        def logger(message):
            calls.append(message)
            if len(calls) == 1:
                raise RuntimeError('private secret failure text')
        owner = self.owner(logger, self.popen_factory("print('error secret'); print('error next')"))
        self.assertEqual('started', owner.start('test', 'secret'))
        self.children[-1].wait(timeout=2)
        owner.output_thread.join(timeout=1)
        self.assertEqual(2, owner.forward_output())
        self.assertEqual(2, len(calls))
        self.assertIn('Loggerfehler=1', owner.output_diagnostics())
        self.assertNotIn('secret', owner.output_diagnostics())
        self.assertTrue(all('secret' not in message for message in calls))

    def blocked_owner(self):
        entered, release = threading.Event(), threading.Event()
        class Pipe:
            def __iter__(self):
                entered.set()
                release.wait(timeout=5)
                return iter(())
        class Child:
            stdout = Pipe()
            def poll(self):
                return 0
        owner = self.owner(factory=lambda *args, **kwargs: Child())
        self.assertEqual('started', owner.start('test', 'secret'))
        self.assertTrue(entered.wait(timeout=1))
        return owner, release

    def test_poll_exit_does_not_wait_for_inherited_open_pipe(self):
        owner, release = self.blocked_owner()
        completed = threading.Event()
        result = []
        def poll():
            result.append(owner.poll_exit())
            completed.set()
        caller = threading.Thread(target=poll, daemon=True)
        try:
            caller.start()
            self.assertTrue(completed.wait(timeout=.3), 'exit poll waited for reader EOF')
            self.assertEqual([None], result)
            self.assertIsNotNone(owner.process)
            self.assertEqual('start_failed', owner.start('test', 'another-key'))
        finally:
            release.set()
            caller.join(timeout=1)
        if owner.output_thread is not None:
            owner.output_thread.join(timeout=1)
            self.assertEqual(0, owner.poll_exit())

    def test_stop_reports_timeout_and_preserves_reader_ownership(self):
        owner, release = self.blocked_owner()
        completed = threading.Event()
        errors = []
        def stop():
            try:
                owner.stop(timeout=.05)
            except RuntimeError as error:
                errors.append(type(error).__name__)
            finally:
                completed.set()
        caller = threading.Thread(target=stop, daemon=True)
        try:
            caller.start()
            self.assertTrue(completed.wait(timeout=.3), 'stop waited indefinitely for reader EOF')
            self.assertEqual(['RuntimeError'], errors)
            self.assertIsNotNone(owner.process)
            self.assertIsNotNone(owner.output_thread)
        finally:
            release.set()
            caller.join(timeout=1)
        if owner.process is not None:
            self.assertEqual('stopped:0', owner.stop(timeout=1))

    def test_kill_timeout_preserves_owned_process_and_prevents_duplicate_start(self):
        import io
        class Child:
            stdout = io.StringIO('')
            returncode = None
            kills = 0
            def poll(self):
                return self.returncode
            def terminate(self):
                pass
            def kill(self):
                self.kills += 1
            def wait(self, timeout=None):
                if self.returncode is None:
                    raise subprocess.TimeoutExpired('owned-test-child', timeout)
                return self.returncode
        child = Child()
        calls = []
        def factory(*args, **kwargs):
            calls.append(True)
            return child
        owner = self.owner(factory=factory)
        try:
            self.assertEqual('started', owner.start('test', 'secret'))
            owner.output_thread.join(timeout=1)
            with self.assertRaisesRegex(RuntimeError, 'process stop timed out'):
                owner.stop(timeout=.01)
            self.assertEqual(1, child.kills)
            self.assertIs(child, owner.process)
            self.assertEqual('already_running', owner.start('test', 'secret'))
            self.assertEqual(1, len(calls))
            self.assertIn('process_stop_timeout', owner.output_diagnostics())
        finally:
            child.returncode = -9
            owner.stop(timeout=1)

    def test_redaction_uses_key_captured_for_that_child(self):
        entered, release = threading.Event(), threading.Event()
        class Pipe:
            def __iter__(self):
                entered.set()
                release.wait(timeout=2)
                return iter(['error old-secret\n'])
        class Child:
            stdout = Pipe()
            def poll(self):
                return 0
        logs = []
        owner = self.owner(logs.append, lambda *args, **kwargs: Child())
        try:
            self.assertEqual('started', owner.start('test', 'old-secret'))
            self.assertTrue(entered.wait(timeout=1))
            owner.api_key = 'new-secret'
            release.set()
            owner.output_thread.join(timeout=1)
            owner.forward_output()
            self.assertEqual(['Soloist: error [redacted]'], logs)
        finally:
            release.set()
            owner.stop(timeout=1)


if __name__ == '__main__':
    unittest.main()
