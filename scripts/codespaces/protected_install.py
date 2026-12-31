"""Root-owned, digest-pinned controller installation; no Codespace operation.

The trusted caller must supply reviewed hashes from outside the PR checkout.
This module never treats a hash from worker-controlled input as authorization.
"""

import hashlib
import json
import sys
import os
from pathlib import Path
import re
import shutil
import stat
import sqlite3
from contextlib import closing
import uuid


class InstallError(ValueError):
    pass


def protected_path(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise InstallError('Absolute protected path required')
    for parent in path.parents:
        info = parent.lstat()
        # A sticky root-owned /tmp may contain a root-owned private test tree.
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            raise InstallError('Replaceable protected path')
    return path


def _directory(path, mode):
    protected_path(path)
    try:
        info = path.lstat()
    except OSError:
        raise InstallError('Protected directory unavailable') from None
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
            or stat.S_IMODE(info.st_mode) != mode):
        raise InstallError('Protected directory ownership or mode invalid')


def _file(path, mode):
    try:
        info = path.lstat()
    except OSError:
        raise InstallError('Protected file unavailable') from None
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or stat.S_IMODE(info.st_mode) != mode or info.st_nlink != 1):
        raise InstallError('Protected file ownership or mode invalid')


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class ProtectedInstallation:
    """Only a root-owned installer may publish or roll back reviewed bytes."""

    def __init__(self, *, source, install_root, expected):
        if os.name != 'posix' or os.geteuid() != 0:
            raise InstallError('Root POSIX installer required')
        if (type(expected) is not dict or not expected
                or any(not re.fullmatch(r'[a-z][a-z0-9_]*\.py', path)
                       or not re.fullmatch(r'[a-f0-9]{64}', digest)
                       for path, digest in expected.items())):
            raise InstallError('Reviewed exact Python file hashes required')
        self.source, self.root = Path(source), Path(install_root)
        if self.source.is_symlink() or self.root.is_symlink():
            raise InstallError('Installation root cannot be a symlink')
        protected_path(self.source)
        source_info = self.source.lstat()
        if (not stat.S_ISDIR(source_info.st_mode) or source_info.st_uid != 0
                or stat.S_IMODE(source_info.st_mode) & 0o022):
            raise InstallError('Trusted source directory is writable or unowned')
        _directory(self.root, 0o700)
        self.releases = self.root / 'releases'
        if not self.releases.exists():
            self.releases.mkdir(mode=0o700)
        _directory(self.releases, 0o700)
        self.expected = dict(expected)
        self.digest = hashlib.sha256(
            ''.join(path + ':' + expected[path] + '\n'
                    for path in sorted(expected)).encode()).hexdigest()

    def _verify_release(self, release):
        _directory(release, 0o700)
        if {p.name for p in release.iterdir()} != set(self.expected):
            raise InstallError('Trusted release file set changed')
        for name, digest in self.expected.items():
            path = release / name
            _file(path, 0o500)
            if _hash(path) != digest:
                raise InstallError('Trusted release integrity mismatch')
        return release

    def current(self):
        _directory(self.root, 0o700)
        _directory(self.releases, 0o700)
        pointer = self.root / 'current'
        if not pointer.is_symlink() or pointer.lstat().st_uid != 0:
            raise InstallError('Trusted release pointer unavailable')
        target = os.readlink(pointer)
        if target != 'releases/' + self.digest:
            raise InstallError('Trusted release identity changed')
        return self._verify_release(self.releases / self.digest)

    def install(self):
        release = self.releases / self.digest
        if release.exists() or release.is_symlink():
            self._verify_release(release)
        else:
            stage = self.releases / ('.pending-' + uuid.uuid4().hex)
            stage.mkdir(mode=0o700)
            try:
                for name, digest in sorted(self.expected.items()):
                    src = self.source / name
                    info = src.lstat()
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                            or stat.S_IMODE(info.st_mode) & 0o022 or info.st_nlink != 1):
                        raise InstallError('Untrusted installation input')
                    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
                    try:
                        data = b''
                        while chunk := os.read(fd, 1_048_576):
                            data += chunk
                            if len(data) > 16_777_216:
                                raise InstallError('Controller source file too large')
                        after = os.fstat(fd)
                        if (after.st_ino != info.st_ino or after.st_size != info.st_size
                                or hashlib.sha256(data).hexdigest() != digest):
                            raise InstallError('Trusted source changed')
                    finally:
                        os.close(fd)
                    dst = stage / name
                    out = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o500)
                    try:
                        with os.fdopen(out, 'wb', closefd=False) as stream:
                            stream.write(data)
                            stream.flush()
                        os.fsync(out)
                    finally:
                        os.close(out)
                _sync_directory(stage)
                os.rename(stage, release)
                _sync_directory(self.releases)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        self._verify_release(release)
        pending = self.root / ('.current-' + uuid.uuid4().hex)
        pending.symlink_to('releases/' + self.digest)
        try:
            os.replace(pending, self.root / 'current')
            _sync_directory(self.root)
        finally:
            pending.unlink(missing_ok=True)
        return self.current()

    def remove_pointer(self, *, stopped):
        """Do not erase releases or the authoritative ledger on cleanup."""
        if stopped is not True:
            raise InstallError('Verified stopped state required')
        self.current()
        (self.root / 'current').unlink()
        _sync_directory(self.root)

    def remove_release(self, *, stopped):
        pointer = self.root / 'current'
        if stopped is not True or pointer.exists() or pointer.is_symlink():
            raise InstallError('Active release or unverified Stop blocks removal')
        release = self._verify_release(self.releases / self.digest)
        shutil.rmtree(release)
        _sync_directory(self.releases)


def require_existing_ledger(directory):
    """A rebuild must not initialize a fresh ledger over missing history."""
    if os.name != 'posix' or os.geteuid() != 0:
        raise InstallError('Protected POSIX ledger required')
    directory = Path(directory)
    _directory(directory, 0o700)
    database = directory / 'live-trust.sqlite3'
    _file(database, 0o600)
    try:
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True,
                                     timeout=2)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('BEGIN')
            metadata = dict(db.execute('SELECT key,value FROM metadata'))
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if (db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or tables != {'metadata', 'sessions', 'grants', 'decisions'}
                    or metadata.get('schema') != '1'
                    or not metadata.get('epoch', '').isdigit()
                    or not metadata.get('last_time_us', '').isdigit()
                    or 'watchdog_heartbeat' not in metadata):
                raise InstallError('Protected trust history invalid')
    except (sqlite3.Error, AttributeError):
        raise InstallError('Protected trust history unreadable') from None
    return directory

# Invoke this independently pinned bootstrap with python3 -ISB. No application
# import occurs before the installed closure has been checked.
MODULES = frozenset(name + '.py' for name in (
    'production_entrypoint', 'protected_install', 'trusted_admission', 'local_session',
    'trusted_controller', 'trusted_source', 'trust_ledger', 'owner_authorization',
    'expo_worker', 'remote_stop', 'github_remote', 'process_runtime', 'watchdog',
    'supervision', 'launcher_proof', 'live_runtime', 'live_deployment', 'live_proof'))


def read_protected_json(path):
    path = protected_path(path)
    _directory(path.parent, 0o700)
    _file(path, 0o600)
    if path.stat().st_size > 16384:
        raise InstallError('Protected input too large')

    def unique(items):
        data = dict(items)
        if len(data) != len(items):
            raise InstallError('Duplicate protected field')
        return data

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def launch(root, operation):
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise InstallError('Isolated interpreter required')
    root = protected_path(root)
    expected = read_protected_json(root / 'manifest.json')
    if type(expected) is not dict or set(expected) != MODULES:
        raise InstallError('Incomplete control release')
    installation = ProtectedInstallation(source=root, install_root=root, expected=expected)
    release = installation.current()
    if _hash(Path(__file__)) != expected['protected_install.py']:
        raise InstallError('Bootstrap differs from trusted release')
    sys.path.insert(0, str(release))
    from production_entrypoint import installed_operation
    return installed_operation(installation, operation)


if __name__ == '__main__':
    try:
        _, root, operation = sys.argv
        print(json.dumps(launch(root, operation)))
    except Exception:
        print('{"status":"DENIED"}')
        sys.exit(1)
