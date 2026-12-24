"""Execution-scoped Docker ownership, bounded teardown and fail-closed receipts.

The Docker daemon and other host administrators are trusted. Labels are an
ownership check, not authentication against another privileged host process.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid


class LifecycleError(RuntimeError):
    pass


class LifecycleInterrupted(LifecycleError):
    pass


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Lifecycle:
    def __init__(self, execution, journal, *, runner=subprocess.run,
                 cleanup_seconds=60, command_seconds=3, retries=3):
        if not re.fullmatch('[0-9a-f]{32}', execution):
            raise ValueError('A fresh 32-character execution ID is required')
        if not 0 < command_seconds <= cleanup_seconds <= 120 or not 1 <= retries <= 5:
            raise ValueError('Invalid cleanup bounds')
        self.execution = execution
        self.journal = Path(journal)
        if self.journal.exists():
            raise ValueError('Refusing to overwrite an existing execution journal')
        self.runner = runner
        self.cleanup_seconds = cleanup_seconds
        self.command_seconds = command_seconds
        self.retries = retries
        self.resources = []
        self.stage = 'admission'
        self.cleaning = False
        self.interruptions = []
        self.journal_errors = []

    def checkpoint(self):
        atomic_json(self.journal, {
            'executionId': self.execution, 'stage': self.stage,
            'resources': self.resources, 'interruptions': self.interruptions,
            'journalErrors': self.journal_errors,
        })

    def _safe_checkpoint(self):
        try:
            self.checkpoint()
        except Exception as error:
            self.journal_errors.append(type(error).__name__)

    def call(self, *args, timeout=90, stdout=subprocess.PIPE):
        result = self.runner(['docker', *args], timeout=timeout,
                             stdout=stdout, stderr=subprocess.PIPE, check=False)
        if result.returncode:
            # Never copy command arguments, environment, or daemon stderr into receipts.
            raise LifecycleError(f'Docker {args[0]} returned {result.returncode}')
        return result

    def _observe(self, resource, timeout):
        kind, name = resource['kind'], resource['name']
        args = [kind, 'ls'] + (['-a'] if kind == 'container' else [])
        listing = self.call(*args, '--filter', f'name={name}', '--format',
                            '{{.Names}}' if kind == 'container' else '{{.Name}}',
                            timeout=timeout)
        names = listing.stdout.decode().splitlines()
        if name not in names:
            return None
        template = ('{{json .Config.Labels}}' if kind == 'container' else '{{json .Labels}}')
        labels = json.loads(self.call(kind, 'inspect', '--format', template,
                                      name, timeout=timeout).stdout)
        if labels is None or any(labels.get(k) != v for k, v in resource['labels'].items()):
            raise LifecycleError('Resource ownership mismatch')
        identity = name if kind == 'volume' else self.call(
            kind, 'inspect', '--format', '{{.Id}}', name, timeout=timeout).stdout.decode().strip()
        if kind != 'volume' and not re.fullmatch('[0-9a-f]{64}', identity):
            raise LifecycleError('Invalid resource identity')
        if resource.get('id') and resource['id'] != identity:
            raise LifecycleError('Resource identity changed')
        resource['id'] = identity
        resource['observed'] = True
        return identity

    def create(self, kind, role, *args, timeout=90):
        if kind not in ('container', 'volume', 'network') or not re.fullmatch('[a-z][a-z0-9-]{0,24}', role):
            raise ValueError('Invalid resource kind or role')
        name = f'tnyx-lc-{self.execution}-{role}'
        if any(r['name'] == name for r in self.resources):
            raise ValueError('Duplicate resource role')
        resource = {'kind': kind, 'name': name, 'role': role, 'eligible': False,
                    'observed': False, 'createAcknowledged': False, 'attempts': [],
                    'absence': 'pending', 'labels': {
                        'dev.tnyx.controller': 'native-lifecycle-v1',
                        'dev.tnyx.execution': self.execution, 'dev.tnyx.role': role}}
        self.resources.append(resource)
        self.stage = role + '-create'
        # The write-ahead inventory MUST be durable before a create request is sent.
        self.checkpoint()
        # A collision is preserved even when it carries matching labels.
        if self._observe(resource, self.command_seconds) is not None:
            resource['absence'] = 'preexisting-preserved'
            raise LifecycleError('Pre-existing resource collision')
        resource['eligible'] = True
        self.checkpoint()
        labels = [flag for k, v in resource['labels'].items() for flag in ('--label', f'{k}={v}')]
        command = (['create', '--name', name, *labels, *args] if kind == 'container'
                   else [kind, 'create', *labels, *args, name])
        self.call(*command, timeout=timeout)
        resource['createAcknowledged'] = True
        if self._observe(resource, self.command_seconds) is None:
            raise LifecycleError('Created resource was not observed')
        self.checkpoint()
        return name

    def run(self, role, *args, timeout=300, stdout=subprocess.PIPE):
        name = self.create('container', role, *args)
        self.stage = role
        self.checkpoint()
        result = self.call('start', '-a', name, timeout=timeout, stdout=stdout)
        state = json.loads(self.call('container', 'inspect', '--format', '{{json .State}}', name).stdout)
        if state['Running'] or state['ExitCode'] != 0 or state.get('OOMKilled'):
            raise LifecycleError(f'{role} execution failed')
        self.release(name)
        return result

    def cleanup(self, resources=None):
        selected = self.resources if resources is None else resources
        ordered = [r for kind in ('container', 'volume', 'network')
                   for r in reversed(selected) if r['kind'] == kind]
        deadline = time.monotonic() + self.cleanup_seconds
        old_cleaning = self.cleaning
        self.cleaning = True
        try:
            for index, resource in enumerate(ordered):
                if not resource['eligible']:
                    continue
                # Reserve a share for every later resource; a hung first resource
                # cannot consume the entire cleanup deadline.
                end = time.monotonic() + max(0, deadline - time.monotonic()) / (len(ordered) - index)
                resource['absence'] = 'unverified'
                for attempt in range(self.retries):
                    record = {'attempt': attempt + 1}
                    resource['attempts'].append(record)
                    def budget():
                        remaining = end - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError('Resource cleanup budget exhausted')
                        # Each attempt may need listing, labels, ID, rm and listing.
                        return min(self.command_seconds, remaining / 5)
                    try:
                        identity = self._observe(resource, budget())
                        if identity is not None:
                            if resource['kind'] == 'container':
                                self.call('container', 'rm', '-f', identity, timeout=budget())
                            else:
                                self.call(resource['kind'], 'rm', identity, timeout=budget())
                        if self._observe(resource, budget()) is not None:
                            raise LifecycleError('Resource remains present')
                        # An unacknowledged create that was never seen might still
                        # complete in the daemon after the client disappeared.
                        if not resource['observed'] and not resource['createAcknowledged']:
                            raise LifecycleError('Create outcome remains uncertain')
                        resource['absence'] = 'verified-absent'
                        record['outcome'] = 'verified-absent'
                        break
                    except Exception as error:
                        record.update(outcome='failed', errorType=type(error).__name__,
                                      reason=str(error) if isinstance(error, LifecycleError) else 'Docker operation unavailable')
                self._safe_checkpoint()
        finally:
            self.cleaning = old_cleaning
        unresolved = [r['name'] for r in selected if r['eligible'] and r['absence'] != 'verified-absent']
        return {'verified': not unresolved, 'unresolved': unresolved,
                'resources': selected, 'journalErrors': self.journal_errors,
                'interruptions': self.interruptions}

    def release(self, *names):
        report = self.cleanup([r for r in self.resources if r['name'] in names])
        if not report['verified']:
            raise LifecycleError('Required resource removal could not be verified')

    @contextmanager
    def signals(self):
        previous = {}
        def handle(number, _frame):
            self.interruptions.append(signal.Signals(number).name)
            if not self.cleaning and len(self.interruptions) == 1:
                raise LifecycleInterrupted(signal.Signals(number).name)
        try:
            for number in (signal.SIGINT, signal.SIGTERM):
                previous[number] = signal.signal(number, handle)
            yield
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)

    @contextmanager
    def session(self, receipt, receipt_path):
        """Keep handlers active through teardown AND atomic receipt publication."""
        primary = None
        with self.signals():
            receipt.update(executionId=self.execution, status='in-progress', finalAcceptance='pending')
            atomic_json(receipt_path, receipt)
            self.checkpoint()
            try:
                yield self
            except BaseException as error:
                primary = error
                receipt.update(primaryOutcome='failed', primaryFailureStage=self.stage,
                               primaryErrorType=type(error).__name__)
            else:
                receipt.update(primaryOutcome='completed', primaryFailureStage=None)
            finally:
                # Deferring all further handled signals preserves bounded teardown.
                self.cleaning = True
                report = self.cleanup()
                receipt['lifecycle'] = report
                accepted = (primary is None and report['verified'] and not self.interruptions
                            and not self.journal_errors)
                receipt.update(status='verified' if accepted else 'failed',
                               finalAcceptance='accepted' if accepted else 'rejected')
                try:
                    atomic_json(receipt_path, receipt)
                    # A signal received during the write must invalidate success.
                    if self.interruptions and receipt['status'] == 'verified':
                        receipt.update(status='failed', finalAcceptance='rejected')
                        atomic_json(receipt_path, receipt)
                        accepted = False
                except Exception as error:
                    accepted = False
                    # Separate reporting; never print success on receipt failure.
                    diagnostic = {'executionId': self.execution, 'status': 'receipt-publication-failed',
                                  'primaryErrorType': type(primary).__name__ if primary else None,
                                  'errorType': type(error).__name__, 'cleanupVerified': report['verified']}
                    print(json.dumps(diagnostic), file=sys.stderr, flush=True)
                    try:
                        atomic_json(Path(receipt_path).with_name('receipt-failure.json'), diagnostic)
                    except Exception:
                        pass
                    if primary is None:
                        primary = error
                self.cleaning = False
            if primary is not None:
                raise primary
            if not accepted:
                raise LifecycleError('Execution acceptance failed; inspect lifecycle receipt')
