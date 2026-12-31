"""Offline trusted Live controller. Run only outside PR and worker filesystems.

The backend must own a deterministic generation resource and verify its removal.
The watchdog entrypoint must be supervised independently of this process.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
import os
from pathlib import Path
import re
import stat
import threading
import time
import uuid

try:
    import fcntl
except ImportError:  # Windows can still run the source/adapter fixtures.
    fcntl = None

from trusted_admission import validate_grant


class ControllerError(ValueError):
    pass


class TrustedController:
    def __init__(self, workspace, ledger, probe, backend, clock, *, lock_directory,
                 supervisor=None):
        if os.name != 'posix' or not re.fullmatch(r'[a-z][a-z0-9-]{2,60}', workspace):
            raise ControllerError('POSIX protected controller and managed workspace required')
        self.workspace = workspace
        self.ledger = ledger
        self.probe = probe
        self.backend = backend
        self.clock = clock
        self.supervisor = supervisor
        self.boot = uuid.uuid4().hex
        self.stop_requested = threading.Event()
        directory = Path(lock_directory)
        if directory.resolve(strict=True) != ledger.directory.resolve(strict=True):
            raise ControllerError('Controller lock must be alongside protected ledger')
        self.lock_path = directory / 'controller.lock'
        try:
            fd = os.open(self.lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        info = self.lock_path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise ControllerError('Unprotected controller lock')

    @contextmanager
    def _exclusive(self):
        fd = os.open(self.lock_path, os.O_RDWR | os.O_NOFOLLOW)
        try:
            deadline = time.monotonic() + 10
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ControllerError('Controller operation lock unavailable') from None
                    time.sleep(.05)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)

    def _stop_worker(self, record):
        generation, selected = record['generation'], record['selected']
        if hasattr(self.backend, 'stop_owned'):
            self.backend.stop_owned(generation, selected, record.get('workerIdentity'))
        else:
            self.backend.stop(generation, selected)

    def _emergency_stop(self):
        """Fence persisted generation before cleanup when a controller holds the lock.

        This path must never select a new worker or clear FAILED. A live writer
        with an older SQLite revision cannot commit RUNNING after this fence.
        """
        current = self.ledger.session(self.workspace)
        if current is None:
            raise ControllerError('No authoritative session to terminate')
        revision, record = current
        if record['state'] == 'STOPPED':
            # A Live caller may hold flock before STARTING is persisted. Bump
            # the durable revision/epoch so its stale request cannot commit.
            record['stopEpoch'] += 1
            self._save(revision, record)
            return record
        grant_id, generation, selected = (record[key] for key in ('grantId', 'generation', 'selected'))
        error = None
        if grant_id is not None:
            try:
                self.ledger.revoke(grant_id)
            except BaseException as failure:
                error = failure
        record['state'] = 'FAILED'
        record['stopEpoch'] = record.get('stopEpoch', 0) + 1
        try:
            self._save(revision, record)
        except BaseException as failure:
            if error is None:
                error = failure
        try:
            if generation is not None:
                self._stop_worker(record)
                if self.backend.exists(generation, selected):
                    raise ControllerError('Emergency termination unverified')
        except BaseException as failure:
            if error is None:
                error = failure
        if error is not None:
            raise error
        return record

    def _state(self):
        current = self.ledger.session(self.workspace)
        if current is None:
            record = dict(workspace=self.workspace, state='STOPPED', generation=None,
                          grantId=None, selected=None, boot=self.boot, leaseUntil=None,
                          stopEpoch=0, workerIdentity=None)
            return self.ledger.save_session(self.workspace, None, record), record
        revision, record = current
        if (record.get('state') not in ('STOPPED', 'STARTING', 'RUNNING', 'STOPPING', 'FAILED')
                or record.get('workspace') != self.workspace
                or type(record.get('stopEpoch')) is not int or record['stopEpoch'] < 0):
            raise ControllerError('Unrecognized controller state')
        return revision, record

    def _save(self, revision, record):
        return self.ledger.save_session(self.workspace, revision, record)

    def _check(self, grant_id, selected, generation):
        actual = self.probe()
        if not self.backend.matches_probe(self.probe, actual):
            raise ControllerError('Worker assembly differs from independently probed source')
        keys = ('repositoryId', 'pr', 'head', 'base', 'archiveSha256', 'lockSha256')
        if (type(selected) is not dict or set(selected) != set(keys)
                or any(actual.get(key) != selected.get(key) for key in keys)
                or actual.get('workspace') != self.workspace):
            raise ControllerError('Selected exact source changed')
        record = self.ledger.read(grant_id)
        if record is None:
            raise ControllerError('Missing Owner authorization')
        validate_grant(record, actual, generation,
                       self.ledger.observe_time(self.clock()), self.ledger.epoch)
        return record

    def _terminate(self, revision, record, *, revoke):
        grant_id = record['grantId']
        generation = record['generation']
        selected = record['selected']
        first_error = None
        if revoke and grant_id is not None:
            try:
                self.ledger.revoke(grant_id)
            except BaseException as error:
                first_error = error
        record['state'] = 'STOPPING'
        record['stopEpoch'] += 1
        try:
            revision = self._save(revision, record)
        except BaseException as error:
            if first_error is None:
                first_error = error
        try:
            if generation is not None:
                # Exact generation identity is verified independently; a stale PID is insufficient.
                self._stop_worker(record)
                if self.backend.exists(generation, selected):
                    raise ControllerError('Worker termination unverified')
        except BaseException as error:
            if first_error is None:
                first_error = error
        if first_error is not None:
            record['state'] = 'FAILED'
            try:
                self._save(revision, record)
            except BaseException:
                pass
            raise first_error
        if generation is not None:
            record['stoppedGeneration'] = generation
        record.update(state='STOPPED', generation=None, selected=None, grantId=None,
                      leaseUntil=None, boot=self.boot, workerIdentity=None)
        self._save(revision, record)
        return record

    def recover(self):
        """On process restart, terminate old ownership; never adopt an old PID."""
        with self._exclusive():
            revision, record = self._state()
            if record['state'] != 'STOPPED':
                return self._terminate(revision, record, revoke=False)
            return record

    def live(self, selected, grant_id, *, expected_generation=None, observer=False):
        if observer and expected_generation is None:
            raise ControllerError('Running observer requires exact generation')
        if observer:
            return self._observe_running(selected, grant_id, expected_generation)
        arrival = self.ledger.session(self.workspace)
        arrival_epoch = 0 if arrival is None else arrival[1].get('stopEpoch')
        try:
            if self.supervisor is None:
                raise ControllerError('Independent watchdog supervision unavailable')
            self.supervisor.require_ready()
        except BaseException:
            self.stop()
            raise
        if self.stop_requested.is_set():
            raise ControllerError('Stop requested')
        with self._exclusive():
            revision, record = self._state()
            if self.stop_requested.is_set() or arrival_epoch != record['stopEpoch']:
                raise ControllerError('Stop requested')
            if record['state'] == 'FAILED':
                raise ControllerError('Failed worker termination requires reconciliation')
            if expected_generation is not None and expected_generation != record['generation']:
                raise ControllerError('Stale generation')
            if record['state'] == 'RUNNING':
                if (record['boot'] == self.boot and record['selected'] == selected
                        and record['grantId'] == grant_id):
                    try:
                        if (record['leaseUntil'] is None
                                or self.clock() >= datetime.fromisoformat(record['leaseUntil'])):
                            raise ControllerError('Controller lease expired')
                        self._check(grant_id, selected, record['generation'])
                        if (self.ledger.bound_generation(grant_id) != record['generation']
                                or self.backend.identity(record['generation'], selected)
                                != record.get('workerIdentity')
                                or not self.backend.healthy(record['generation'], selected)):
                            raise ControllerError('Worker identity or health changed')
                        self._check(grant_id, selected, record['generation'])
                        if self.ledger.bound_generation(grant_id) != record['generation']:
                            raise ControllerError('Grant generation changed during health')
                    except BaseException:
                        self._terminate(revision, record, revoke=True)
                        raise
                    return record
                self._terminate(revision, record, revoke=False)
                raise ControllerError('Explicit Live replacement requires a new request')
            if record['state'] != 'STOPPED':
                raise ControllerError('Prior generation requires recovery')
            generation = uuid.uuid4().hex
            self._check(grant_id, selected, generation)
            self.ledger.reserve(grant_id, generation)
            if self.stop_requested.is_set():
                raise ControllerError('Stop requested before worker startup')
            record.update(state='STARTING', generation=generation, grantId=grant_id,
                          selected=dict(selected), boot=self.boot,
                          leaseUntil=(self.clock() + timedelta(seconds=120)).isoformat(),
                          workerIdentity=None)
            revision = self._save(revision, record)
            try:
                self._check(grant_id, selected, generation)
                self.supervisor.require_ready()
                self.backend.start(generation, selected)
                record['workerIdentity'] = self.backend.identity(generation, selected)
                if not record['workerIdentity']:
                    raise ControllerError('Worker process identity unavailable')
                self._check(grant_id, selected, generation)
                self.supervisor.require_ready()
                if (self.stop_requested.is_set() or self.ledger.bound_generation(grant_id) != generation
                        or not self.backend.healthy(generation, selected)):
                    raise ControllerError('Startup invalidated or unhealthy')
                self._check(grant_id, selected, generation)
                if self.stop_requested.is_set() or self.ledger.bound_generation(grant_id) != generation:
                    raise ControllerError('Startup authorization changed during health')
                if self.clock() >= datetime.fromisoformat(record['leaseUntil']):
                    raise ControllerError('Bounded startup lease expired')
                record['state'] = 'RUNNING'
                record['leaseUntil'] = (self.clock() + timedelta(seconds=120)).isoformat()
                self._save(revision, record)
                return record
            except BaseException:
                self._terminate(revision, record, revoke=True)
                raise

    def _observe_running(self, selected, grant_id, generation):
        """Validate a running generation without holding flock across network I/O.

        The watchdog remains free to validate/renew its lease. Stop and replacement
        fence the final readback; a failed old observation never stops a newer one.
        """
        try:
            if self.supervisor is None:
                raise ControllerError('Independent watchdog supervision unavailable')
            self.supervisor.require_ready()
            with self._exclusive():
                _, record = self._state()
                if (record['state'] != 'RUNNING' or record['generation'] != generation
                        or record['grantId'] != grant_id or record['selected'] != selected):
                    raise ControllerError('Observer requires exact running authorization')
                snapshot = dict(record)
            self._check(grant_id, selected, generation)
            if (self.ledger.bound_generation(grant_id) != generation
                    or self.backend.identity(generation, selected) != snapshot['workerIdentity']
                    or not self.backend.healthy(generation, selected)):
                raise ControllerError('Observed worker identity or health changed')
            self._check(grant_id, selected, generation)
            self.supervisor.require_ready()
            with self._exclusive():
                _, current = self._state()
                if (any(current.get(k) != snapshot.get(k) for k in
                        ('state','generation','grantId','selected','boot','stopEpoch','workerIdentity'))
                        or current['leaseUntil'] is None
                        or self.clock() >= datetime.fromisoformat(current['leaseUntil'])
                        or self.ledger.bound_generation(grant_id) != generation):
                    raise ControllerError('Running session changed during observation')
                grant = self.ledger.read(grant_id)
                if grant is None:
                    raise ControllerError('Observed authorization missing')
                validate_grant(grant, grant['inputs'], generation,
                               self.ledger.observe_time(self.clock()), self.ledger.epoch)
                return current
        except BaseException:
            with self._exclusive():
                revision, current = self._state()
                if (current['state'] == 'RUNNING' and current['generation'] == generation
                        and current['grantId'] == grant_id):
                    self._terminate(revision, current, revoke=True)
            raise

    def stop(self):
        self.stop_requested.set()
        try:
            with self._exclusive():
                revision, record = self._state()
                return self._terminate(revision, record, revoke=True)
        except ControllerError as error:
            if str(error) != 'Controller operation lock unavailable':
                raise
            return self._emergency_stop()

    def _observe_starting_writer(self):
        """Observe a starting writer only within its existing fixed lease.

        No lease renewal, source adoption, worker start or session mutation occurs.
        If a crashed writer releases flock, normal watchdog recovery still stops it.
        """
        current = self.ledger.session(self.workspace)
        if current is None:
            raise ControllerError('Missing startup ownership')
        record = current[1]
        now = self.ledger.observe_time(self.clock())
        if (record.get('state') != 'STARTING' or record.get('leaseUntil') is None
                or not 0 < (datetime.fromisoformat(record['leaseUntil']) - now).total_seconds() <= 120):
            raise ControllerError('Startup lease unavailable')
        # The active writer performs the full sealed-input probe before and
        # after startup/health. Do not spend the watchdog's remaining tick
        # budget hashing the dependency tree while that writer holds flock.
        grant = self.ledger.read(record['grantId'])
        if grant is None:
            raise ControllerError('Missing startup authorization')
        admitted = grant['inputs']
        keys = ('repositoryId','pr','head','base','archiveSha256','lockSha256')
        if (record['selected'] != {key:admitted.get(key) for key in keys}
                or admitted.get('workspace') != self.workspace
                or not self.backend.matches_probe(self.probe, admitted)):
            raise ControllerError('Busy writer source binding changed')
        validate_grant(grant, admitted, record['generation'], now, self.ledger.epoch)
        if self.ledger.bound_generation(record['grantId']) != record['generation']:
            raise ControllerError('Startup authorization changed')
        exists = self.backend.exists(record['generation'], record['selected'])
        if exists:
            identity = self.backend.identity(record['generation'], record['selected'])
            if record.get('workerIdentity') not in (None, identity):
                raise ControllerError('Startup worker identity changed')
        return record

    def watchdog_once(self):
        """One independently scheduled poll; supervisor must enforce <=60s cadence."""
        try:
            with self._exclusive():
                revision, record = self._state()
                if record['state'] == 'STOPPED':
                    return record
                if record['state'] != 'RUNNING':
                    return self._terminate(revision, record, revoke=False)
                try:
                    if (record['leaseUntil'] is None
                            or self.clock() >= datetime.fromisoformat(record['leaseUntil'])):
                        raise ControllerError('Watchdog lease expired')
                    self._check(record['grantId'], record['selected'], record['generation'])
                    if (self.ledger.bound_generation(record['grantId']) != record['generation']
                            or self.backend.identity(record['generation'], record['selected'])
                            != record.get('workerIdentity')
                            or not self.backend.healthy(record['generation'], record['selected'])):
                        raise ControllerError('Watchdog worker identity invalid')
                    self._check(record['grantId'], record['selected'], record['generation'])
                    if self.ledger.bound_generation(record['grantId']) != record['generation']:
                        raise ControllerError('Watchdog grant changed during health')
                except BaseException:
                    return self._terminate(revision, record, revoke=True)
                record['leaseUntil'] = (self.clock() + timedelta(seconds=120)).isoformat()
                self._save(revision, record)
                return record
        except ControllerError as error:
            if str(error) != 'Controller operation lock unavailable':
                raise
            try:
                return self._observe_starting_writer()
            except Exception:
                pass
            return self._emergency_stop()
