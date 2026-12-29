"""Disposable POSIX installation and UID boundary tests."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from trust_ledger import TrustLedger
from protected_install import InstallError, ProtectedInstallation, require_existing_ledger


@unittest.skipUnless(os.name == 'posix' and os.geteuid() == 0,
                     'Root POSIX installer proof required')
class ProtectedInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'reviewed'
        self.target = self.root / 'install'
        self.state = self.root / 'state'
        for directory in (self.root, self.source, self.target, self.state):
            if not directory.exists():
                directory.mkdir(mode=0o700)
        os.chmod(self.root, 0o700)
        self.data = b'print("synthetic trusted control")\n'
        (self.source / 'control.py').write_bytes(self.data)
        os.chmod(self.source / 'control.py', 0o600)
        self.expected = {'control.py': hashlib.sha256(self.data).hexdigest()}

    def installer(self):
        return ProtectedInstallation(source=self.source, install_root=self.target,
                                     expected=self.expected)

    def test_atomic_install_verify_rollback_and_cleanup(self):
        installer = self.installer()
        release = installer.install()
        self.assertEqual(installer.current(), release)
        self.assertEqual(installer.install(), release)  # known-good rollback/reattach
        with self.assertRaises(InstallError):
            installer.remove_pointer(stopped=False)
        newer = self.data + b'# second release\n'
        (self.source / 'control.py').write_bytes(newer)
        self.expected = {'control.py': hashlib.sha256(newer).hexdigest()}
        update = self.installer()
        self.assertNotEqual(update.install(), release)
        self.assertEqual(installer.install(), release)
        installer.remove_pointer(stopped=True)
        update.remove_release(stopped=True)
        installer.remove_release(stopped=True)
        self.assertFalse(release.exists())
        self.assertTrue(self.state.exists())  # authoritative state is not deleted

    def test_source_tampering_and_release_tampering_rejected(self):
        installer = self.installer()
        release = installer.install()
        os.chmod(release / 'control.py', 0o700)
        with self.assertRaises(InstallError):
            installer.current()
        os.chmod(release / 'control.py', 0o500)
        (self.source / 'control.py').write_bytes(b'changed')
        installer.remove_pointer(stopped=True)
        installer.remove_release(stopped=True)
        with self.assertRaises(InstallError):
            installer.install()

    def test_worker_uid_cannot_read_protected_install_or_ledger(self):
        installer = self.installer()
        release = installer.install()
        ledger = self.state / 'live-trust.sqlite3'
        TrustLedger(self.state)
        os.chmod(ledger, 0o600)
        require_existing_ledger(self.state)
        def demote():
            os.setgroups([])
            os.setgid(1000)
            os.setuid(1000)
        for path in (release / 'control.py', ledger):
            for operation in ('read_bytes()', "write_bytes(b'bad')"):
                result = subprocess.run([sys.executable, '-c',
                    'import pathlib,sys; pathlib.Path(sys.argv[1]).' + operation, str(path)],
                    capture_output=True, text=True, preexec_fn=demote, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('PermissionError', result.stderr)

    def test_truncated_or_redirected_history_rejected(self):
        TrustLedger(self.state).path.write_bytes(b'')
        with self.assertRaises(InstallError):
            require_existing_ledger(self.state)
        link = self.root / 'redirect'
        link.symlink_to(self.root)
        with self.assertRaises(InstallError):
            ProtectedInstallation(source=self.source, install_root=link / 'install',
                                  expected=self.expected)

    def test_missing_ledger_rejected(self):
        with self.assertRaises(InstallError):
            require_existing_ledger(self.state)


if __name__ == '__main__':
    unittest.main()
