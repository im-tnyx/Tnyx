"""Controller-only durable Live grant ledger. Never mount its directory in a worker.

The caller supplies an independently authenticated, exact-source Owner decision.
This module deliberately does not turn an Actions actor string into approval.
"""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import stat


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


class LedgerError(ValueError):
    pass


class TrustLedger:
    SCHEMA = 1

    def __init__(self, directory):
        if os.name != 'posix':
            raise LedgerError('Protected ledger requires POSIX ownership enforcement')
        self.directory = Path(directory)
        if not self.directory.exists():
            self.directory.mkdir(mode=0o700, parents=False)
        info = self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise LedgerError('Controller ledger directory ownership or mode invalid')
        self.path = self.directory / 'live-trust.sqlite3'
        if self.path.exists() or self.path.is_symlink():
            self._check_database_file()
        else:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        self._initialize()

    def _check_database_file(self):
        info = self.path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise LedgerError('Controller ledger file ownership or type invalid')

    def _connect(self):
        self._check_database_file()
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.execute('PRAGMA busy_timeout=5000')
        connection.execute('PRAGMA journal_mode=DELETE')
        connection.execute('PRAGMA synchronous=FULL')
        connection.execute('PRAGMA foreign_keys=ON')
        if connection.execute('PRAGMA integrity_check').fetchone() != ('ok',):
            connection.close()
            raise LedgerError('Controller ledger corruption')
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    def _initialize(self):
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            connection.execute('CREATE TABLE IF NOT EXISTS grants (id TEXT PRIMARY KEY, record TEXT NOT NULL, generation TEXT UNIQUE, revoked INTEGER NOT NULL DEFAULT 0)')
            connection.execute('CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, grant_id TEXT NOT NULL UNIQUE, receipt TEXT NOT NULL, FOREIGN KEY(grant_id) REFERENCES grants(id))')
            connection.execute('CREATE TABLE IF NOT EXISTS sessions (workspace TEXT PRIMARY KEY, revision INTEGER NOT NULL, record TEXT NOT NULL)')
            current = connection.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()
            if current is None:
                connection.execute('INSERT INTO metadata(key,value) VALUES (?,?)', ('schema', str(self.SCHEMA)))
                connection.execute('INSERT INTO metadata(key,value) VALUES (?,?)', ('epoch', '0'))
                connection.execute('INSERT INTO metadata(key,value) VALUES (?,?)', ('last_time_us', '0'))
                connection.execute('INSERT INTO metadata(key,value) VALUES (?,?)', ('watchdog_heartbeat', '{}'))
            elif current[0] != str(self.SCHEMA):
                raise LedgerError('Unsupported trust ledger schema')
            connection.commit()

    @property
    def epoch(self):
        with self._connection() as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key='epoch'").fetchone()
            if row is None or not row[0].isdigit():
                raise LedgerError('Invalid revocation epoch')
            return int(row[0])

    def observe_time(self, instant):
        """Durably reject wall-clock rollback across controller/watchdog restarts."""
        if not isinstance(instant, datetime) or instant.tzinfo is None:
            raise LedgerError('Timezone-aware trusted time required')
        observed = int(instant.astimezone(timezone.utc).timestamp() * 1_000_000)
        if observed <= 0:
            raise LedgerError('Invalid trusted time')
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("SELECT value FROM metadata WHERE key='last_time_us'").fetchone()
            if row is None or not row[0].isdigit():
                raise LedgerError('Trusted clock state missing')
            previous = int(row[0])
            if observed < previous:
                raise LedgerError('Trusted clock moved backwards')
            if observed > previous:
                connection.execute("UPDATE metadata SET value=? WHERE key='last_time_us'",
                                   (str(observed),))
            connection.commit()
            return instant

    def watchdog_heartbeat(self, boot, instant, container_id):
        if (not isinstance(boot, str) or len(boot) != 32
                or not isinstance(container_id, str) or len(container_id) != 64):
            raise LedgerError('Invalid watchdog boot')
        self.observe_time(instant)
        receipt = _encode({'boot': boot, 'at': instant.astimezone(timezone.utc).isoformat(),
                           'containerId': container_id})
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            updated = connection.execute("UPDATE metadata SET value=? WHERE key='watchdog_heartbeat'",
                                         (receipt,))
            if updated.rowcount != 1:
                raise LedgerError('Watchdog heartbeat state missing')
            connection.commit()

    def read_watchdog_heartbeat(self):
        with self._connection() as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key='watchdog_heartbeat'").fetchone()
            if row is None:
                raise LedgerError('Watchdog heartbeat state missing')
            try:
                result = json.loads(row[0])
            except json.JSONDecodeError:
                raise LedgerError('Corrupt watchdog heartbeat') from None
            if type(result) is not dict or set(result) not in ({}, {'boot', 'at', 'containerId'}):
                raise LedgerError('Invalid watchdog heartbeat')
            return result

    def issue(self, grant, decision, authorize):
        """Only a trusted controller may pass an authenticated decision verifier."""
        if not callable(authorize) or type(grant) is not dict or type(decision) is not dict:
            raise LedgerError('Authenticated Owner decision required')
        grant_bytes, decision_bytes = _encode(grant), _encode(decision)
        if not authorize(grant, decision):
            raise LedgerError('Owner decision not authenticated or not exact-source approved')
        if _encode(grant) != grant_bytes or _encode(decision) != decision_bytes:
            raise LedgerError('Authorization input changed during verification')
        grant_id = grant.get('grantId')
        decision_id = decision.get('decisionId')
        if not (isinstance(grant_id, str) and len(grant_id) == 32
                and isinstance(decision_id, str) and len(decision_id) == 32):
            raise LedgerError('Invalid grant or decision identity')
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("SELECT value FROM metadata WHERE key='epoch'").fetchone()
            if row is None or grant.get('revocationEpoch') != int(row[0]):
                raise LedgerError('Grant revocation epoch changed')
            connection.execute('INSERT INTO grants(id,record) VALUES (?,?)', (grant_id, grant_bytes))
            connection.execute('INSERT INTO decisions(id,grant_id,receipt) VALUES (?,?,?)',
                               (decision_id, grant_id, decision_bytes))
            connection.commit()

    def read(self, grant_id):
        with self._connection() as connection:
            row = connection.execute('SELECT record,revoked FROM grants WHERE id=?', (grant_id,)).fetchone()
            if row is None:
                return None
            try:
                result = json.loads(row[0])
            except json.JSONDecodeError:
                raise LedgerError('Corrupt grant record') from None
            if type(result) is not dict or result.get('grantId') != grant_id:
                raise LedgerError('Grant identity mismatch')
            if row[1]:
                result['status'] = 'REVOKED'
            return result

    def reserve(self, grant_id, generation):
        if not (isinstance(generation, str) and len(generation) == 32):
            raise LedgerError('Invalid generation')
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT generation,revoked FROM grants WHERE id=?', (grant_id,)).fetchone()
            if row is None or row[1] or row[0] is not None:
                raise LedgerError('Grant missing, revoked or already used')
            connection.execute('UPDATE grants SET generation=? WHERE id=? AND generation IS NULL AND revoked=0',
                               (generation, grant_id))
            connection.commit()

    def bound_generation(self, grant_id):
        with self._connection() as connection:
            row = connection.execute('SELECT generation FROM grants WHERE id=?', (grant_id,)).fetchone()
            return None if row is None else row[0]

    def revoke(self, grant_id):
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('UPDATE grants SET revoked=1 WHERE id=?', (grant_id,))
            connection.commit()

    def revoke_all(self):
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("SELECT value FROM metadata WHERE key='epoch'").fetchone()
            if row is None or not row[0].isdigit():
                raise LedgerError('Revocation epoch missing')
            epoch = int(row[0]) + 1
            connection.execute("UPDATE metadata SET value=? WHERE key='epoch'", (str(epoch),))
            connection.execute('UPDATE grants SET revoked=1 WHERE revoked=0')
            connection.commit()
            return epoch

    def session(self, workspace):
        with self._connection() as connection:
            row = connection.execute('SELECT revision,record FROM sessions WHERE workspace=?', (workspace,)).fetchone()
            if row is None:
                return None
            try:
                record = json.loads(row[1])
            except json.JSONDecodeError:
                raise LedgerError('Corrupt controller session record') from None
            if type(record) is not dict or record.get('workspace') != workspace:
                raise LedgerError('Controller session identity mismatch')
            return row[0], record

    def save_session(self, workspace, expected_revision, record):
        if type(record) is not dict or record.get('workspace') != workspace:
            raise LedgerError('Invalid controller session')
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if expected_revision is None:
                connection.execute('INSERT INTO sessions(workspace,revision,record) VALUES (?,?,?)',
                                   (workspace, 0, _encode(record)))
                result = 0
            else:
                updated = connection.execute(
                    'UPDATE sessions SET revision=revision+1,record=? WHERE workspace=? AND revision=?',
                    (_encode(record), workspace, expected_revision))
                if updated.rowcount != 1:
                    raise LedgerError('Concurrent controller state change')
                result = expected_revision + 1
            connection.commit()
            return result
