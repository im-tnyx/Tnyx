"""Exercise the installed isolated interpreter, without Docker, SSH or credentials."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import socket
from unittest.mock import patch
from supervision import DockerSupervisorProof, SupervisionError
import sys
import tempfile
import unittest

from github_remote import TARGET
from expo_worker import DockerWorkerStop, WorkerError
from protected_install import MODULES, ProtectedInstallation
from trust_ledger import TrustLedger


@unittest.skipUnless(os.name == 'posix' and os.geteuid() == 0, 'Root Linux proof')
class DeploymentTests(unittest.TestCase):
    def test_renamed_worker_stopped_by_id_without_deleting_replacement(self):
        cid, generation, head = 'a'*64, 'c'*32, 'd'*40
        removed = []

        def docker(cmd, **kwargs):
            if cmd[1] == 'rm':
                removed.append(cmd[-1])
                return subprocess.CompletedProcess(cmd, 0, '', '')
            if cmd[-1] == cid and removed:
                return subprocess.CompletedProcess(cmd, 1, '', 'Error: No such container: '+cid)
            info = dict(Id=cid if cmd[-1] == cid else 'b'*64,
                        Name='/renamed' if cmd[-1] == cid else '/tnyx-live-'+generation,
                        Config={'Labels': {'dev.tnyx.live.generation': generation,
                                           'dev.tnyx.live.head': head}})
            return subprocess.CompletedProcess(cmd, 0, json.dumps([info]), '')

        with self.assertRaises(WorkerError):
            DockerWorkerStop(docker).stop_owned(generation, {'head': head}, cid)
        self.assertEqual(removed, [cid])

    def test_offline_docker_creation_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = TrustLedger(Path(tmp)/'state')
            path = Path(tmp)/'fixture.sock'
            with socket.socket(socket.AF_UNIX) as sock:
                sock.bind(str(path))
                original = os.lstat

                def inspect(name, **kwargs):
                    return original(path if name == '/var/run/docker.sock' else name, **kwargs)

                calls = []

                def fixture(command, **kwargs):
                    calls.append(command)
                    return subprocess.CompletedProcess(command, 0, 'b'*64, '')

                with patch('os.lstat', inspect):
                    params = dict(ledger=state, image='synthetic@sha256:'+'a'*64,
                                  control_sha='c'*40, install_digest='d'*64, runner=fixture)
                    proof = DockerSupervisorProof.create_disabled(**params)
                    with self.assertRaises(SupervisionError):
                        DockerSupervisorProof.create_disabled(**params)
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0][:2], ['docker', 'create'])
                self.assertIn('--network=none', calls[0])
                self.assertIn('--restart=always', calls[0])
                self.assertEqual(proof.expected_healthcheck[-1], 'health')
                receipt = json.loads((state.directory/'watchdog.json').read_text())
                self.assertEqual(receipt['containerId'], proof.container_id)

    def test_installed_bootstrap_recovery_denial_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = Path(__file__).resolve().parent
            expected = {p: hashlib.sha256((source/p).read_bytes()).hexdigest()
                        for p in MODULES}
            installer = ProtectedInstallation(source=source, install_root=root,
                                              expected=expected)
            release = installer.install()
            state = TrustLedger(root / 'state')
            config = dict(repositoryId=1496080772, codespaceId=TARGET[0],
                workspace=TARGET[1], installDigest=installer.digest,
                stateDirectory=str(state.directory), liveEnabled=False)
            for path, data in [('control.json', config), ('manifest.json', expected)]:
                (root/path).write_text(json.dumps(data))
                (root/path).chmod(0o600)

            def invoke(op, code=0):
                result = subprocess.run([sys.executable, '-ISB', str(source/'protected_install.py'),
                    str(root), op], cwd=root, capture_output=True, text=True, timeout=25)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(result.stderr, '')
                return json.loads(result.stdout)['status']

            self.assertEqual(invoke('recover'), 'STOPPED')
            self.assertEqual(invoke('live', 1), 'DENIED')
            self.assertEqual(invoke('preflight', 1), 'DENIED')
            self.assertEqual(invoke('health', 1), 'DENIED')
            self.assertEqual(invoke('stop'), 'STOPPED')
            self.assertEqual(invoke('stop-generation='+'a'*32, 1), 'DENIED')
            revision, stopped = state.session(TARGET[1])
            stopped['stoppedGeneration'] = 'a'*32
            state.save_session(TARGET[1], revision, stopped)
            self.assertEqual(invoke('stop-generation='+'a'*32), 'STOPPED')
            self.assertEqual(invoke('stop-generation='+'b'*32, 1), 'DENIED')
            (release/'trusted_controller.py').write_bytes(b'raise RuntimeError("untrusted")')
            self.assertEqual(invoke('recover', 1), 'DENIED')
