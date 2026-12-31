"""Trusted operation boundary for the existing Hybrid controller.

The host must assemble this object from a reviewed, root-owned release. This
module neither grants Owner authority nor enables Live from PR input alone.
"""

import os
from pathlib import Path
import re
from datetime import datetime, timezone
from expo_worker import DockerWorkerStop
from github_remote import TARGET
from owner_authorization import OwnerAuthorizationAdapter, SoloOwnerAuthorizationAdapter
from process_runtime import ProcessRuntime
from watchdog import WatchdogService, run_monitored
from protected_install import InstallError, read_protected_json, require_existing_ledger
from remote_stop import RemoteStopAdapter
from trusted_admission import REPOSITORY_ID
from trusted_controller import TrustedController
from trust_ledger import TrustLedger


class EntrypointError(ValueError):
    pass


REQUIRED_CONFIG = frozenset({'repositoryId', 'codespaceId', 'workspace',
                             'installDigest', 'stateDirectory', 'liveEnabled'})
OPERATIONS = frozenset({'preflight', 'issue', 'live', 'refresh', 'stop',
                        'watchdog', 'recover'})


def load_control_config(path):
    if os.name != 'posix' or os.geteuid() != 0:
        raise EntrypointError('Protected POSIX control identity required')
    try:
        config = read_protected_json(path)
    except (OSError, ValueError, RecursionError):
        raise EntrypointError('Protected control configuration invalid') from None
    if (type(config) is not dict or set(config) != REQUIRED_CONFIG
            or type(config['repositoryId']) is not int or config['repositoryId'] != REPOSITORY_ID
            or type(config['codespaceId']) is not int or config['codespaceId'] <= 0
            or not isinstance(config['workspace'], str)
            or not re.fullmatch(r'[a-z][a-z0-9-]{2,60}', config['workspace'])
            or not isinstance(config['installDigest'], str)
            or not re.fullmatch(r'[a-f0-9]{64}', config['installDigest'])
            or not isinstance(config['stateDirectory'], str)
            or not Path(config['stateDirectory']).is_absolute()
            or type(config['liveEnabled']) is not bool):
        raise EntrypointError('Protected control configuration incomplete')
    try:
        require_existing_ledger(config['stateDirectory'])
    except InstallError:
        raise EntrypointError('Protected trust history unavailable') from None
    return config


class ProductionEntrypoint:
    def __init__(self, *, config, installation, ledger, controller, authorize=None):
        if (type(config) is not dict or set(config) != REQUIRED_CONFIG
                or config.get('repositoryId') != REPOSITORY_ID
                or type(config.get('codespaceId')) is not int
                or config['codespaceId'] <= 0
                or type(config.get('liveEnabled')) is not bool
                or config.get('installDigest') != installation.digest
                or not isinstance(ledger, TrustLedger)
                or not isinstance(controller, TrustedController)
                or controller.ledger is not ledger
                or controller.workspace != config.get('workspace')
                or ledger.directory != Path(config.get('stateDirectory', ''))
                or not Path(config.get('stateDirectory', '')).is_absolute()):
            raise EntrypointError('Trusted controller assembly mismatch')
        try:
            installation.current()
            require_existing_ledger(ledger.directory)
        except (InstallError, OSError):
            raise EntrypointError('Protected installation or ledger unavailable') from None
        self.installation = installation
        self.config, self.ledger = dict(config), ledger
        self.controller, self.authorize = controller, authorize

    def execute(self, operation, request=None):
        if not isinstance(operation, str) or operation not in OPERATIONS or request is not None and type(request) is not dict:
            raise EntrypointError('Unsupported trusted operation')
        request = request or {}
        try:
            self.installation.current()
            require_existing_ledger(self.ledger.directory)
            if operation == 'stop':
                if request:
                    raise EntrypointError('Stop takes no caller-controlled selection')
                record = self.controller.stop()
            elif operation == 'watchdog':
                if request:
                    raise EntrypointError('Watchdog takes no caller-controlled selection')
                record = self.controller.watchdog_once()
            elif operation == 'recover':
                if request:
                    raise EntrypointError('Recover takes no caller-controlled selection')
                record = self.controller.recover()
            else:
                # A config bit cannot activate an Expo worker. Only the offline
                # process fixture may exercise admission until hosted acceptance.
                if (not self.config['liveEnabled']
                        or type(self.controller.backend) is not ProcessRuntime
                        or self.controller.backend.worker_uid != 1000
                        or self.controller.workspace != 'synthetic-space'
                        or self.config['codespaceId'] != 123):
                    raise EntrypointError('Credential-bearing Live activation disabled')
                if operation == 'preflight':
                    if request or self.controller.supervisor is None:
                        raise EntrypointError('Independent supervisor unavailable')
                    self.controller.supervisor.require_ready()
                    return {'operation': operation, 'status': 'READY'}
                if operation == 'issue':
                    if set(request) != {'grant', 'decision'} or type(self.authorize) not in (OwnerAuthorizationAdapter, SoloOwnerAuthorizationAdapter):
                        raise EntrypointError('Authenticated Owner decision unavailable')
                    if (type(request['grant']) is not dict
                            or type(request['grant'].get('inputs')) is not dict
                            or request['grant']['inputs'].get('codespaceId') !=
                            self.config['codespaceId']):
                        raise EntrypointError('Grant targets another Codespace')
                    self.ledger.issue(request['grant'], request['decision'], self.authorize)
                    return {'operation': operation, 'status': 'ISSUED'}
                if operation not in ('live', 'refresh') or set(request) != {
                        'selected', 'grantId', 'expectedGeneration'}:
                    raise EntrypointError('Exact Live selection required')
                if operation == 'refresh' and request['expectedGeneration'] is None:
                    raise EntrypointError('Refresh requires running generation')
                if self.controller.probe().get('codespaceId') != self.config['codespaceId']:
                    raise EntrypointError('Source targets another Codespace')
                record = self.controller.live(
                    request['selected'], request['grantId'],
                    expected_generation=request['expectedGeneration'],
                    observer=(operation == 'refresh'))
            if type(record) is not dict or record.get('state') not in (
                    'STOPPED', 'STARTING', 'RUNNING', 'STOPPING', 'FAILED'):
                raise EntrypointError('Controller result unverified')
            if record.get('generation') is not None and not re.fullmatch(
                    r'[a-f0-9]{32}', record['generation']):
                raise EntrypointError('Controller generation unverified')
            return {'operation': operation, 'status': record['state'],
                    'generation': record.get('generation')}
        except EntrypointError:
            raise
        except Exception:
            raise EntrypointError('Trusted operation failed') from None


def monitored_watchdog(entry, container_id, silence=75, **timings):
    if not re.fullmatch(r'[a-f0-9]{64}', container_id):
        raise EntrypointError('Watchdog identity required')

    def contain():
        return entry.execute('stop')['status'] == 'STOPPED'

    def beat(boot):
        entry.ledger.watchdog_heartbeat(boot, entry.controller.clock(), container_id)

    service = WatchdogService(tick=lambda: entry.execute('watchdog'),
                              heartbeat=beat, contain=contain, **timings)
    if silence <= service.poll_seconds + service.tick_timeout_seconds + service.heartbeat_timeout_seconds:
        raise EntrypointError('Watchdog silence limit too short')
    try:
        run_monitored(lambda: service, max_silence_seconds=silence)
    finally:
        if not service._bounded(contain, 20, require_true=True):
            raise EntrypointError('Parent containment unverified')


def installed_operation(installation, operation):
    """Disabled-Live production path keeps independent recovery and Stop usable."""
    config = load_control_config(installation.root / 'control.json')
    if ((config['codespaceId'], config['workspace']) != TARGET[:2]
            or config['installDigest'] != installation.digest
            or (config['liveEnabled'] and operation not in ('stop', 'recover'))):
        raise EntrypointError('Dedicated disabled installation required')
    ledger = TrustLedger(config['stateDirectory'])

    def unavailable():
        raise EntrypointError('Hosted source and acceptance unavailable')

    clock = lambda: datetime.now(timezone.utc)
    controller = TrustedController(config['workspace'], ledger, unavailable,
                                   DockerWorkerStop(), clock, lock_directory=ledger.directory)
    entry = ProductionEntrypoint(config=config, installation=installation,
                                 ledger=ledger, controller=controller)
    if operation.startswith('stop-generation='):
        generation = operation.partition('=')[2]
        if not re.fullmatch(r'[a-f0-9]{32}', generation) or config['liveEnabled']:
            raise EntrypointError('Disabled generation Stop required')
        with controller._exclusive():
            RemoteStopAdapter.terminate_locked(controller, generation)
        return dict(workspace=controller.workspace, status='STOPPED',
                    generation=generation, activation='DISABLED')
    if operation in ('serve-watchdog', 'health'):
        if ledger.directory != Path('/trusted-state'):
            raise EntrypointError('Watchdog state mount missing')
        identity = read_protected_json(ledger.directory / 'watchdog.json')
        if (set(identity) != {'containerId', 'installDigest'}
                or identity['installDigest'] != installation.digest
                or not re.fullmatch(r'[a-f0-9]{64}', identity['containerId'])):
            raise EntrypointError('Watchdog deployment mismatch')
        if operation == 'serve-watchdog':
            entry.execute('recover')
            monitored_watchdog(entry, identity['containerId'])
        beat = ledger.read_watchdog_heartbeat()
        age = (clock() - datetime.fromisoformat(beat['at'])).total_seconds()
        if (beat['containerId'] != identity['containerId'] or not 0 <= age <= 60
                or not re.fullmatch(r'[a-f0-9]{32}', beat['boot'])):
            raise EntrypointError('Watchdog heartbeat stale')
        return {'operation': 'health', 'status': 'HEALTHY'}
    return entry.execute(operation)
