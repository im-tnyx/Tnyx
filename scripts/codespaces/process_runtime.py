"""Credential-free Linux process-group lifecycle fixture, not an Expo backend.

Production uses the generation-owned Docker container. A process group cannot
contain a child that deliberately escapes it, so this class is for local proof.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time


class ProcessError(ValueError):
    pass


_LAUNCHER = ("import os,sys; fd=int(sys.argv[1]); go=os.read(fd,1); os.close(fd); "
             "sys.exit(111) if go!=b'G' else None; "
             "os.execvpe(sys.argv[2],sys.argv[2:],os.environ)")


def _stat(pid):
    try:
        raw = (Path('/proc') / str(pid) / 'stat').read_text()
    except (FileNotFoundError, ProcessLookupError):
        return None
    fields = raw[raw.rfind(')') + 2:].split()
    if len(fields) < 20:
        raise ProcessError('Incomplete process identity')
    return dict(state=fields[0], pgrp=int(fields[2]), start=int(fields[19]))


def _members(group):
    members = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            info = _stat(int(entry.name))
        except (PermissionError, ProcessError):
            raise ProcessError('Process group inventory incomplete') from None
        if info is not None and info['pgrp'] == group and info['state'] != 'Z':
            members.append(int(entry.name))
    return members


def _boot_id():
    value = (Path('/proc/sys/kernel/random/boot_id')).read_text().strip()
    if not re.fullmatch(r'[a-f0-9-]{36}', value):
        raise ProcessError('Linux boot identity unavailable')
    return value


class ProcessRuntime:
    def __init__(self, directory, command, *, grace_seconds=1, kill_seconds=2,
                 before_record=None, worker_uid=None):
        if os.name != 'posix' or not Path('/proc').is_dir():
            raise ProcessError('Linux procfs required')
        self.directory = Path(directory)
        info = self.directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o700):
            raise ProcessError('Protected process state required')
        if not isinstance(command, (list, tuple)) or not command or any(
                not isinstance(part, str) or not part for part in command):
            raise ProcessError('Reviewed fixed command required')
        self.command = list(command)
        self.grace_seconds = grace_seconds
        self.kill_seconds = kill_seconds
        self._children = {}
        self.before_record = before_record
        if worker_uid is not None and (os.geteuid() != 0 or worker_uid != 1000):
            raise ProcessError('Synthetic worker must run as UID 1000')
        self.worker_uid = worker_uid

    def matches_probe(self, _probe, actual):
        return actual.get('workerProfile') == {'profile': 'synthetic-digest'}

    def _path(self, generation):
        if not re.fullmatch(r'[a-f0-9]{32}', generation):
            raise ProcessError('Invalid generation')
        return self.directory / ('process-' + generation + '.json')

    @staticmethod
    def _digest(selected):
        return hashlib.sha256(json.dumps(selected, sort_keys=True,
                                         separators=(',', ':')).encode()).hexdigest()

    def _read(self, generation, selected):
        path = self._path(generation)
        if not path.exists():
            return None
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise ProcessError('Unprotected process identity record')
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError):
            raise ProcessError('Corrupt process identity record') from None
        if (record.get('generation') != generation
                or record.get('selectedSha256') != self._digest(selected)
                or record.get('selected') != selected
                or record.get('bootId') != _boot_id()
                or type(record.get('pid')) is not int
                or type(record.get('start')) is not int
                or record.get('pgrp') != record['pid']):
            raise ProcessError('Process identity mismatch')
        return record

    def start(self, generation, selected):
        path = self._path(generation)
        if path.exists():
            raise ProcessError('Existing process generation requires recovery')
        read_fd, write_fd = os.pipe()
        try:
            child = subprocess.Popen([sys.executable, '-ISB', '-c', _LAUNCHER,
                                      str(read_fd), *self.command], start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, close_fds=True,
                                     pass_fds=(read_fd,), user=self.worker_uid,
                                     group=self.worker_uid,
                                     extra_groups=[] if self.worker_uid else None,
                                     env={'PATH': '/usr/bin:/bin', 'HOME': '/tmp'})
        finally:
            os.close(read_fd)
        try:
            identity = _stat(child.pid)
            if identity is None or identity['pgrp'] != child.pid:
                raise ProcessError('Worker session identity unavailable')
            if self.before_record:
                self.before_record(child.pid)
            record = dict(generation=generation, selectedSha256=self._digest(selected),
                          selected=selected,
                          bootId=_boot_id(),
                          pid=child.pid, pgrp=child.pid, start=identity['start'])
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'w') as stream:
                json.dump(record, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            self._children[generation] = child
            os.write(write_fd, b'G')
            return record
        except BaseException:
            os.close(write_fd)
            try:
                if _stat(child.pid) is not None:
                    os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=1)
            raise
        finally:
            try:
                os.close(write_fd)
            except OSError:
                pass

    def _owned(self, record):
        actual = _stat(record['pid'])
        if actual is None:
            if _members(record['pgrp']):
                raise ProcessError('Leader absent while descendants remain; ownership uncertain')
            return False
        if actual['start'] != record['start'] or actual['pgrp'] != record['pgrp']:
            raise ProcessError('PID reused or process escaped ownership')
        return bool(_members(record['pgrp']))

    def exists(self, generation, selected):
        record = self._read(generation, selected)
        return False if record is None else self._owned(record)

    def healthy(self, generation, selected):
        record = self._read(generation, selected)
        if not record or not self._owned(record):
            return False
        current = _stat(record['pid'])
        return bool(current and current['state'] not in ('T', 't', 'Z', 'X'))

    def identity(self, generation, selected):
        record = self._read(generation, selected)
        if record is None or not self._owned(record):
            raise ProcessError('Owned process identity unavailable')
        return f"{record['pid']}:{record['start']}"

    def stop(self, generation, selected):
        record = self._read(generation, selected)
        if record is None:
            return
        if not self._owned(record):
            child = self._children.pop(generation, None)
            if child is not None:
                child.wait(timeout=1)
            self._path(generation).unlink()
            return
        for signum, seconds in ((signal.SIGTERM, self.grace_seconds),
                                (signal.SIGKILL, self.kill_seconds)):
            if not self._owned(record):
                break
            os.killpg(record['pgrp'], signum)
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if not self._owned(record):
                    break
                time.sleep(.02)
        if self._owned(record):
            raise ProcessError('Process group termination unverified')
        child = self._children.pop(generation, None)
        if child is not None:
            child.wait(timeout=1)
        self._path(generation).unlink()

    def contain_all(self):
        """Trusted emergency cleanup from protected ownership records only."""
        for path in sorted(self.directory.glob('process-*.json')):
            generation = path.name[len('process-'):-len('.json')]
            try:
                record = json.loads(path.read_text())
                self.stop(generation, record['selected'])
            except (OSError, ValueError, KeyError, TypeError):
                raise ProcessError('Owned process containment unverifiable') from None
        return not any(self.directory.glob('process-*.json'))
