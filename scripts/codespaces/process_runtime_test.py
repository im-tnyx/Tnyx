"""Actual credential-free Linux process and descendant termination checks."""

import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock
import uuid

from process_runtime import ProcessError, ProcessRuntime, _members


@unittest.skipUnless(os.name == 'posix' and Path('/proc').is_dir(), 'Linux procfs required')
class ProcessRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        command = [sys.executable, '-I', '-B', '-c',
                   "import subprocess,time; subprocess.Popen(['sleep','120']); time.sleep(120)"]
        self.backend = ProcessRuntime(self.directory, command,
                                      grace_seconds=.2, kill_seconds=1)
        self.generation = uuid.uuid4().hex
        self.selected = {'head': 'a'*40}

    def test_real_child_process_terminated_and_verified(self):
        record = self.backend.start(self.generation, self.selected)
        try:
            deadline = time.monotonic() + 2
            while len(_members(record['pgrp'])) < 2 and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertGreaterEqual(len(_members(record['pgrp'])), 2)
            self.backend.stop(self.generation, self.selected)
            self.assertFalse(self.backend.exists(self.generation, self.selected))
            self.assertEqual(_members(record['pgrp']), [])
        finally:
            self.backend.contain_all()

    def test_stale_pid_identity_never_signals_group(self):
        record = self.backend.start(self.generation, self.selected)
        path = self.backend._path(self.generation)
        try:
            forged = dict(record, start=record['start'] + 1)
            path.write_text(json.dumps(forged))
            with mock.patch('process_runtime.os.killpg') as signaller:
                with self.assertRaisesRegex(ProcessError, 'PID reused'):
                    self.backend.stop(self.generation, self.selected)
                signaller.assert_not_called()
            path.write_text(json.dumps(record))
            self.assertTrue(self.backend.exists(self.generation, self.selected))
        finally:
            path.write_text(json.dumps(record))
            self.backend.contain_all()

    def test_stale_boot_identity_never_signals_group(self):
        record = self.backend.start(self.generation, self.selected)
        path = self.backend._path(self.generation)
        try:
            path.write_text(json.dumps(dict(record, bootId='0'*36)))
            with mock.patch('process_runtime.os.killpg') as signaller:
                with self.assertRaises(ProcessError):
                    self.backend.stop(self.generation, self.selected)
                signaller.assert_not_called()
        finally:
            path.write_text(json.dumps(record))
            self.backend.contain_all()

    def test_failed_signal_keeps_identity_for_recovery(self):
        self.backend.start(self.generation, self.selected)
        try:
            with mock.patch('process_runtime.os.killpg', side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    self.backend.stop(self.generation, self.selected)
            self.assertTrue(self.backend.exists(self.generation, self.selected))
        finally:
            self.backend.contain_all()

    def test_controller_killed_before_record_never_executes_worker(self):
        marker = self.directory / 'pre-record-pid'
        parent = os.fork()
        if parent == 0:
            backend = ProcessRuntime(self.directory, [sys.executable, '-c',
                "import time; time.sleep(120)"],
                before_record=lambda pid: (marker.write_text(str(pid)), time.sleep(120)))
            backend.start(self.generation, self.selected)
            os._exit(0)
        try:
            deadline = time.monotonic() + 2
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(marker.exists())
            launcher_pid = int(marker.read_text())
            os.kill(parent, signal.SIGKILL)
            os.waitpid(parent, 0)
            deadline = time.monotonic() + 2
            while _members(launcher_pid) and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertEqual(_members(launcher_pid), [])
            self.assertFalse(self.backend._path(self.generation).exists())
        finally:
            try:
                os.kill(parent, signal.SIGKILL)
                os.waitpid(parent, 0)
            except (ProcessLookupError, ChildProcessError):
                pass


if __name__ == '__main__': unittest.main()
