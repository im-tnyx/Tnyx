"""Bounded watchdog and synthetic supervisor checks; no Expo credentials."""

from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
import uuid

from process_runtime import ProcessRuntime
from supervision import DockerSupervisorProof, SupervisionError
from trust_ledger import TrustLedger
from trusted_admission_test import NOW, grant, inputs, selection
from trusted_controller import TrustedController
from watchdog import WatchdogError, WatchdogService, run_monitored


@unittest.skipUnless(os.name == 'posix', 'Fork watchdog needs Linux/POSIX')
class WatchdogTests(unittest.TestCase):
    @contextmanager
    def live_process(self):
        import sys
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / 'protected'
            ledger = TrustLedger(directory)
            actual = inputs()
            record = grant(actual)
            ledger.issue(record, {'decisionId': uuid.uuid4().hex},
                         lambda _grant, _decision: True)
            backend = ProcessRuntime(directory, [sys.executable, '-I', '-B', '-c',
                "import subprocess,time; subprocess.Popen(['sleep','120']); time.sleep(120)"],
                grace_seconds=.2, kill_seconds=1)
            now = {'value': NOW}
            def controller():
                return TrustedController('synthetic-space', ledger, lambda: actual,
                    backend, lambda: now['value'], lock_directory=directory,
                    supervisor=type('SyntheticSupervisor', (),
                        {'require_ready': lambda _self: True})())
            state = controller().live(selection(actual), record['grantId'])
            try:
                yield ledger, actual, record, backend, now, controller, state
            finally:
                backend.contain_all()

    def test_forked_tick_heartbeat_and_failure_containment(self):
        with tempfile.TemporaryDirectory() as temp:
            beat, contained = Path(temp)/'beat', Path(temp)/'contained'
            service = WatchdogService(tick=lambda: True,
                                      contain=lambda: contained.write_text('yes') and True,
                                      heartbeat=lambda boot: beat.write_text(boot),
                                      tick_timeout_seconds=.5)
            self.assertTrue(service.run_once())
            self.assertEqual(beat.read_text(), service.boot)
            self.assertFalse(contained.exists())
            failed = WatchdogService(tick=lambda: (_ for _ in ()).throw(ValueError()),
                                     contain=lambda: contained.write_text('yes') and True,
                                     heartbeat=lambda _boot: None,
                                     tick_timeout_seconds=.5)
            with self.assertRaises(WatchdogError): failed.run_once()
            self.assertTrue(contained.exists())

    def test_hung_tick_is_killed_and_contained(self):
        import time
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp)/'contained'
            service = WatchdogService(tick=lambda: time.sleep(2),
                                      contain=lambda: marker.write_text('yes') and True,
                                      heartbeat=lambda _boot: None,
                                      tick_timeout_seconds=.1)
            with self.assertRaises(WatchdogError): service.run_once()
            self.assertTrue(marker.exists())

    @unittest.skipUnless(Path('/proc').is_dir(), 'Linux procfs required')
    def test_controller_process_exits_worker_survives_until_watchdog_expiry(self):
        import sys
        with tempfile.TemporaryDirectory() as temp:
            from pathlib import Path
            directory = Path(temp) / 'protected'
            ledger = TrustLedger(directory)
            actual = inputs()
            record = grant(actual)
            ledger.issue(record, {'decisionId': uuid.uuid4().hex},
                         lambda _grant, _decision: True)
            backend = ProcessRuntime(directory, [sys.executable, '-I', '-B', '-c',
                "import subprocess,time; subprocess.Popen(['sleep','120']); time.sleep(120)"],
                grace_seconds=.2, kill_seconds=1)
            now = {'value': NOW}
            def controller():
                return TrustedController('synthetic-space', ledger, lambda: actual,
                    backend, lambda: now['value'], lock_directory=directory,
                    supervisor=type('SyntheticSupervisor', (),
                        {'require_ready': lambda _self: True})())
            child = os.fork()
            if child == 0:
                try:
                    controller().live(selection(actual), record['grantId'])
                except BaseException:
                    os._exit(1)
                os._exit(0)
            try:
                _pid, status = os.waitpid(child, 0)
                self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
                persisted = ledger.session('synthetic-space')[1]
                self.assertEqual(persisted['state'], 'RUNNING')
                self.assertTrue(backend.exists(persisted['generation'], selection(actual)))
                now['value'] = NOW + timedelta(hours=2)
                watcher = WatchdogService(tick=lambda: controller().watchdog_once(),
                    contain=backend.contain_all,
                    heartbeat=lambda boot: ledger.watchdog_heartbeat(boot, now['value'], 'a'*64),
                    tick_timeout_seconds=2)
                self.assertTrue(watcher.run_once())
                self.assertEqual(ledger.session('synthetic-space')[1]['state'], 'STOPPED')
                self.assertFalse(backend.exists(persisted['generation'], selection(actual)))
            finally:
                backend.contain_all()

    @unittest.skipUnless(Path('/proc').is_dir(), 'Linux procfs required')
    def test_real_worker_revocation_and_source_mutation(self):
        for cause in ('revoked', 'source'):
            with self.subTest(cause=cause), self.live_process() as (
                    ledger, actual, record, backend, now, controller, state):
                if cause == 'revoked':
                    ledger.revoke(record['grantId'])
                else:
                    actual['identity']['expo'] = 'changed'
                watcher = WatchdogService(tick=lambda: controller().watchdog_once(),
                    contain=backend.contain_all,
                    heartbeat=lambda boot: ledger.watchdog_heartbeat(boot, now['value'], 'a'*64),
                    tick_timeout_seconds=2)
                self.assertTrue(watcher.run_once())
                self.assertEqual(ledger.session('synthetic-space')[1]['state'], 'STOPPED')
                self.assertFalse(backend.exists(state['generation'], selection(inputs())))

    @unittest.skipUnless(Path('/proc').is_dir(), 'Linux procfs required')
    def test_corrupt_ledger_containment_stops_real_worker(self):
        with self.live_process() as (ledger, _actual, _record, backend, now, controller, state):
            ledger.path.write_bytes(b'corrupt')
            watcher = WatchdogService(tick=lambda: controller().watchdog_once(),
                contain=backend.contain_all, heartbeat=lambda _boot: None,
                tick_timeout_seconds=2)
            with self.assertRaises(WatchdogError): watcher.run_once()
            self.assertFalse(backend.exists(state['generation'], selection(inputs())))

    @unittest.skipUnless(Path('/proc').is_dir(), 'Linux procfs required')
    def test_watchdog_process_killed_then_restarted_for_real_worker(self):
        with self.live_process() as (ledger, _actual, _record, backend, now, controller, state):
            def watcher():
                return WatchdogService(tick=lambda: controller().watchdog_once(),
                    contain=backend.contain_all,
                    heartbeat=lambda boot: ledger.watchdog_heartbeat(boot, now['value'], 'a'*64),
                    poll_seconds=3, tick_timeout_seconds=2,
                    heartbeat_timeout_seconds=.5)
            child = os.fork()
            if child == 0:
                watcher().run_forever()
                os._exit(0)
            try:
                import time
                time.sleep(.15)
                os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
                self.assertTrue(backend.exists(state['generation'], selection(inputs())))
                now['value'] = NOW + timedelta(hours=2)
                self.assertTrue(watcher().run_once())
                self.assertFalse(backend.exists(state['generation'], selection(inputs())))
            finally:
                try:
                    os.kill(child, signal.SIGKILL)
                    os.waitpid(child, 0)
                except (ProcessLookupError, ChildProcessError):
                    pass

    @unittest.skipUnless(Path('/proc').is_dir(), 'Linux procfs required')
    def test_controller_and_watchdog_interrupt_then_restart(self):
        import time
        with self.live_process() as (ledger, _actual, _record, backend, now, controller, state):
            controller_pid = os.fork()
            if controller_pid == 0:
                time.sleep(120)
                os._exit(0)
            watchdog_pid = os.fork()
            if watchdog_pid == 0:
                WatchdogService(tick=lambda: controller().watchdog_once(),
                    contain=backend.contain_all,
                    heartbeat=lambda boot: ledger.watchdog_heartbeat(boot, now['value'], 'a'*64),
                    poll_seconds=3, tick_timeout_seconds=2,
                    heartbeat_timeout_seconds=.5).run_forever()
                os._exit(0)
            try:
                time.sleep(.1)
                for pid in (controller_pid, watchdog_pid):
                    os.kill(pid, signal.SIGKILL)
                    os.waitpid(pid, 0)
                self.assertTrue(backend.exists(state['generation'], selection(inputs())))
                now['value'] = NOW + timedelta(hours=2)
                replacement = WatchdogService(tick=lambda: controller().watchdog_once(),
                    contain=backend.contain_all,
                    heartbeat=lambda boot: ledger.watchdog_heartbeat(boot, now['value'], 'a'*64),
                    tick_timeout_seconds=2)
                self.assertTrue(replacement.run_once())
                self.assertFalse(backend.exists(state['generation'], selection(inputs())))
            finally:
                for pid in (controller_pid, watchdog_pid):
                    try:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                    except (ProcessLookupError, ChildProcessError):
                        pass


@unittest.skipUnless(os.name == 'posix', 'POSIX process monitor required')
class WatchdogParentTests(unittest.TestCase):
    def test_child_crash_requests_supervisor_restart(self):
        def fail():
            raise ValueError('synthetic crash')
        with self.assertRaisesRegex(WatchdogError, 'exited|closed'):
            run_monitored(fail, max_silence_seconds=5)

    def test_hung_child_is_killed_within_bound(self):
        import time
        started = time.monotonic()
        def hang():
            time.sleep(120)
        with self.assertRaisesRegex(WatchdogError, 'deadline'):
            run_monitored(hang, max_silence_seconds=5)
        self.assertLess(time.monotonic() - started, 7)


class SupervisorTests(unittest.TestCase):
    def test_requires_monitored_restart_healthy_and_fresh_heartbeat(self):
        now = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)
        name, container_id, image = 'tnyx-watchdog', 'a'*64, 'node@sha256:'+'b'*64
        entrypoint = ['python3', '-I', '-B', '/opt/tnyx/watchdog.py']
        command = ['--workspace', 'synthetic-space']
        healthcheck = ['CMD', 'python3', '/opt/tnyx/check-watchdog.py']
        info = {'Id': container_id, 'Name': '/' + name,
                'Config': {'Image': image, 'Entrypoint': entrypoint, 'Cmd': command,
                           'Healthcheck': {'Test': healthcheck}, 'User': '0:0',
                           'Labels': {'dev.tnyx.watchdog.control': 'c'*40}},
                'HostConfig': {'RestartPolicy': {'Name': 'always'}, 'AutoRemove': False,
                               'PortBindings': {}, 'NetworkMode': 'none',
                               'PidsLimit': 64, 'NanoCpus': 500_000_000,
                               'Memory': 268435456, 'MemorySwap': 268435456,
                               'LogConfig': {'Type': 'none'},
                               'ReadonlyRootfs': True, 'Privileged': False,
                               'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges']},
                'State': {'Running': True, 'StartedAt': (now-timedelta(seconds=30)).isoformat(),
                          'Health': {'Status': 'healthy'}},
                'Mounts': [{'Type': 'bind', 'Destination': '/trusted-state', 'Source': '/trusted', 'RW': True},
                           {'Type': 'bind', 'Destination': '/var/run/docker.sock',
                            'Source': '/var/run/docker.sock', 'RW': True}]}
        heartbeat_source = {'containerId': container_id}
        class Ledger:
            def read_watchdog_heartbeat(self):
                return {'boot': 'd'*32, 'at': (now-timedelta(seconds=2)).isoformat(),
                        'containerId': heartbeat_source['containerId']}
            def observe_time(self, instant):
                return instant
        def runner(_command, **_options):
            from subprocess import CompletedProcess
            return CompletedProcess([], 0, json.dumps([info]), '')
        proof = DockerSupervisorProof(name=name, container_id=container_id,
            image=image, control_sha='c'*40, ledger=Ledger(), clock=lambda: now,
            expected_entrypoint=entrypoint, expected_command=command,
            expected_healthcheck=healthcheck,
            expected_mounts={'/trusted-state': ('/trusted', True),
                             '/var/run/docker.sock': ('/var/run/docker.sock', True)}, runner=runner)
        self.assertEqual(proof.require_ready()['containerId'], container_id)
        info['HostConfig']['PidsLimit'] = 0
        with self.assertRaises(SupervisionError): proof.require_ready()
        info['HostConfig']['PidsLimit'] = 64
        info['HostConfig']['RestartPolicy']['Name'] = 'no'
        with self.assertRaises(SupervisionError): proof.require_ready()
        info['HostConfig']['RestartPolicy']['Name'] = 'always'
        info['State']['StartedAt'] = (now-timedelta(seconds=3)).isoformat()
        with self.assertRaises(SupervisionError): proof.require_ready()
        info['State']['StartedAt'] = (now-timedelta(seconds=30)).isoformat()
        info['Config']['Cmd'] = ['sleep', '120']
        with self.assertRaises(SupervisionError): proof.require_ready()
        info['Config']['Cmd'] = command
        heartbeat_source['containerId'] = 'f'*64
        with self.assertRaises(SupervisionError): proof.require_ready()


if __name__ == '__main__': unittest.main()
