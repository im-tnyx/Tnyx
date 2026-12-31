"""Fail-closed Docker supervision readback for an independent trusted watchdog.

Creation is separate from activation. Readiness always requires fresh runtime
inspection and a heartbeat from the current boot.
"""

from datetime import datetime, timezone
import json
import os
import stat
from protected_install import require_existing_ledger
import re
import subprocess


class SupervisionError(ValueError):
    pass


def local_docker(command, **options):
    if command[0] != 'docker':
        raise SupervisionError('Local Docker operation required')
    return subprocess.run(['/usr/bin/docker', '--host=unix:///var/run/docker.sock',
                           *command[1:]], env={'PATH': '/usr/bin:/bin',
                                                'HOME': '/nonexistent'},
                          cwd='/', stdin=subprocess.DEVNULL, **options)


class DockerSupervisorProof:
    def __init__(self, *, name, container_id, image, control_sha, ledger,
                 expected_mounts, expected_entrypoint, expected_command,
                 expected_healthcheck, runner=local_docker, clock=None):
        if (not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{2,80}', name)
                or not re.fullmatch(r'[a-f0-9]{64}', container_id)
                or not re.fullmatch(r'(?:[^\s]+@)?sha256:[a-f0-9]{64}', image)
                or not re.fullmatch(r'[a-f0-9]{40}', control_sha)
                or not callable(runner) or not isinstance(expected_mounts, dict)
                or '/trusted-state' not in expected_mounts
                or '/var/run/docker.sock' not in expected_mounts
                or not isinstance(expected_entrypoint, list) or not expected_entrypoint
                or not isinstance(expected_command, list)
                or not isinstance(expected_healthcheck, list)
                or not expected_healthcheck or expected_healthcheck[0] != 'CMD'):
            raise SupervisionError('Exact trusted watchdog supervision required')
        self.name, self.container_id, self.image = name, container_id, image
        self.control_sha, self.ledger = control_sha, ledger
        self.expected_mounts = expected_mounts
        self.expected_entrypoint = expected_entrypoint
        self.expected_command = expected_command
        self.expected_healthcheck = expected_healthcheck
        self.runner = runner
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    @classmethod
    def create_disabled(cls, *, ledger, image, control_sha, install_digest,
                        runner=local_docker):
        """Create, never wake or start. The reviewed image owns its CMD healthcheck."""
        state = require_existing_ledger(ledger.directory)
        socket = '/var/run/docker.sock'
        identity = state / 'watchdog.json'
        if (not re.fullmatch(r'[a-z0-9][a-z0-9./:_-]*@sha256:[a-f0-9]{64}', image)
                or not re.fullmatch(r'[a-f0-9]{40}', control_sha)
                or not re.fullmatch(r'[a-f0-9]{64}', install_digest)
                or not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(state))
                or not stat.S_ISSOCK(os.lstat(socket).st_mode)
                or identity.exists() or identity.is_symlink()):
            raise SupervisionError('Protected deployment prerequisites missing')
        root = '/opt/tnyx'
        entry = ['/usr/bin/python3']
        args = ['-ISB', root + '/protected_install.py', root]
        name = 'tnyx-preview-watchdog'
        command = ['docker', 'create', '--pull=never', '--name', name,
                   '--restart=always', '--network=none', '--user=0:0', '--read-only',
                   '--cap-drop=ALL', '--security-opt=no-new-privileges',
                   '--pids-limit=64', '--memory=256m', '--memory-swap=256m',
                   '--cpus=0.5', '--log-driver=none',
                   '--label', 'dev.tnyx.watchdog.control=' + control_sha,
                   '--mount', f'type=bind,src={state},dst=/trusted-state',
                   '--mount', f'type=bind,src={socket},dst={socket}',
                   '--entrypoint', entry[0], image, *args, 'serve-watchdog']
        result = runner(command, capture_output=True, text=True, timeout=20, check=False)
        cid = result.stdout.strip()
        if result.returncode or not re.fullmatch(r'[a-f0-9]{64}', cid):
            raise SupervisionError('Creation ambiguous, reconcile before retry')
        # Only a complete fsynced receipt permits the later explicit start by ID.
        fd = os.open(identity, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as out:
            json.dump(dict(containerId=cid, installDigest=install_digest), out)
            out.flush()
            os.fsync(out.fileno())
        return cls(name=name, container_id=cid, image=image, control_sha=control_sha,
                   ledger=ledger, expected_entrypoint=entry,
                   expected_command=[*args, 'serve-watchdog'],
                   expected_healthcheck=['CMD', *entry, *args, 'health'],
                   expected_mounts={'/trusted-state': (str(state), True),
                                    socket: (socket, True)}, runner=runner)

    def require_ready(self):
        result = self.runner(['docker', 'inspect', '--type', 'container', self.name],
                             capture_output=True, text=True, timeout=15, check=False)
        if result.returncode != 0:
            raise SupervisionError('Watchdog container inspection unavailable')
        try:
            values = json.loads(result.stdout)
            info = values[0] if len(values) == 1 else None
            started = datetime.fromisoformat(info['State']['StartedAt'].replace('Z', '+00:00'))
            mounts = {m['Destination']: (m['Source'], m['RW']) for m in info['Mounts']}
            heartbeat = self.ledger.read_watchdog_heartbeat()
            beat = datetime.fromisoformat(heartbeat['at'])
            now = self.ledger.observe_time(self.clock())
        except (ValueError, TypeError, IndexError, KeyError, OSError) as error:
            raise SupervisionError('Watchdog state or heartbeat unverifiable') from error
        if (info['Id'] != self.container_id or info['Name'] != '/' + self.name
                or info['Config']['Image'] != self.image
                or self.image.startswith('sha256:') and info.get('Image') != self.image
                or info['Config']['Entrypoint'] != self.expected_entrypoint
                or info['Config']['Cmd'] != self.expected_command
                or info['Config']['Healthcheck']['Test'] != self.expected_healthcheck
                or info['Config']['User'] != '0:0'
                or info['Config']['Labels'].get('dev.tnyx.watchdog.control') != self.control_sha
                or info['HostConfig']['RestartPolicy'].get('Name') != 'always'
                or info['HostConfig']['AutoRemove']
                or not info['HostConfig']['ReadonlyRootfs']
                or info['HostConfig']['Privileged']
                or info['HostConfig']['NetworkMode'] != 'none'
                or 'ALL' not in info['HostConfig']['CapDrop']
                or 'no-new-privileges' not in info['HostConfig']['SecurityOpt']
                or not info['State']['Running']
                or info['State'].get('Health', {}).get('Status') != 'healthy'
                or info['HostConfig'].get('PortBindings')
                or info['HostConfig'].get('PidsLimit') != 64
                or info['HostConfig'].get('Memory') != 256 * 1024**2
                or info['HostConfig'].get('MemorySwap') != 256 * 1024**2
                or info['HostConfig'].get('NanoCpus') != 500_000_000
                or info['HostConfig'].get('LogConfig', {}).get('Type') != 'none'
                or any(m.get('Type') != 'bind' for m in info['Mounts'])
                or info['HostConfig'].get('CapAdd')
                or info['HostConfig'].get('PidMode')
                or info['HostConfig'].get('VolumesFrom')
                or info['HostConfig'].get('Devices')
                or info['State'].get('Paused') or info['State'].get('Restarting')
                or len(info['Mounts']) != len(mounts)
                or mounts != self.expected_mounts
                or started.tzinfo is None or beat.tzinfo is None
                or (now - started).total_seconds() < 10
                or beat < started or beat > now
                or (now - beat).total_seconds() > 60
                or heartbeat.get('containerId') != self.container_id
                or not re.fullmatch(r'[a-f0-9]{32}', heartbeat.get('boot', ''))):
            raise SupervisionError('Watchdog supervision or heartbeat not current')
        return {'containerId': info['Id'], 'heartbeatBoot': heartbeat['boot']}
