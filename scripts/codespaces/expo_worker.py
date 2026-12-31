"""Standard SDK 58 Expo CLI worker adapter for a separately trusted controller.

No account values or credentials are read here. The dedicated preview home is a
worker-visible authority: reviewed source can access it. Never mount controller
state, host home, GitHub agent sockets or Docker socket into this container.
"""

import json
from pathlib import Path
import re
from supervision import local_docker


class WorkerError(ValueError):
    pass


def expo_command():
    # SDK 58 defaults to the Expo account-managed tunnel. Explicit `ngrok` changes it.
    return ['pnpm', '--dir', '/workspace/apps/mobile', 'exec', 'expo', 'start',
            '--go', '--tunnel', '--port', '8084']


class DockerWorkerStop:
    """Removal requires only protected session ownership, never an Expo home."""

    def __init__(self, runner=local_docker):
        self.runner = runner

    def _run(self, *args, allowed=(0,)):
        result = self.runner(['docker', *args], capture_output=True, text=True,
                             timeout=15, check=False)
        if result.returncode not in allowed:
            raise WorkerError('Owned Docker operation failed')
        return result.stdout

    @staticmethod
    def _name(generation):
        if not re.fullmatch(r'[a-f0-9]{32}', generation):
            raise WorkerError('Invalid worker generation')
        return 'tnyx-live-' + generation

    @staticmethod
    def _head(selected):
        head = selected.get('head') if type(selected) is dict else None
        if not isinstance(head, str) or not re.fullmatch(r'[a-f0-9]{40}', head):
            raise WorkerError('Invalid exact worker source')
        return head

    def _owned(self, generation, selected, container_id=None):
        name = container_id or self._name(generation)
        head = self._head(selected)
        result = self.runner(['docker', 'inspect', '--type', 'container', name],
                             capture_output=True, text=True, timeout=15, check=False)
        if result.returncode == 1 and result.stderr.strip() in (
                'Error: No such object: ' + name, 'Error: No such container: ' + name,
                'Error response from daemon: No such container: ' + name,
                'Error response from daemon: No such object: ' + name):
            return None
        if result.returncode != 0 or not result.stdout.strip():
            raise WorkerError('Docker inspection unavailable; worker absence unverified')
        try:
            items = json.loads(result.stdout)
            info = items[0] if len(items) == 1 else None
            labels = info['Config']['Labels']
        except (ValueError, KeyError, TypeError, IndexError):
            raise WorkerError('Unverifiable worker ownership') from None
        if ((container_id is None and info['Name'] != '/' + name)
                or (container_id is not None and info['Id'] != container_id)
                or labels.get('dev.tnyx.live.generation') != generation
                or labels.get('dev.tnyx.live.head') != head):
            raise WorkerError('Worker ownership mismatch')
        return info

    def exists(self, generation, selected):
        return self._owned(generation, selected) is not None

    def stop(self, generation, selected):
        self.stop_owned(generation, selected, None)

    def stop_owned(self, generation, selected, container_id):
        if container_id is not None and not re.fullmatch(r'[a-f0-9]{64}', container_id):
            raise WorkerError('Invalid persisted worker ID')
        owned = self._owned(generation, selected, container_id)
        if owned is None:
            if container_id and self.exists(generation, selected):
                raise WorkerError('Unexpected replacement worker')
            return
        if not re.fullmatch(r'[a-f0-9]{64}', owned.get('Id', '')):
            raise WorkerError('Cannot verify removal target')
        self._run('rm', '--force', owned['Id'])
        if (self._owned(generation, selected, owned['Id']) is not None
                or self.exists(generation, selected)):
            raise WorkerError('Owned worker removal unverified')


class ExpoDockerWorker(DockerWorkerStop):
    """Exact-generation Docker ownership. Caller supplies a reviewed assembly.

    `health_probe` must independently verify Metro manifest/bundle/assets and
    tunnel health. A Docker Running flag alone is never accepted as healthy.
    """

    def __init__(self, *, source, dependency_mounts, preview_home, image, network,
                 health_probe, runner=local_docker, identity=None):
        if not callable(health_probe) or not callable(runner):
            raise WorkerError('Independent Expo health probe and command runner required')
        if not re.fullmatch(r'(?:[^\s]+@)?sha256:[a-f0-9]{64}', image):
            raise WorkerError('Digest-pinned worker image required')
        self.source = Path(source).resolve(strict=True)
        self.home = Path(preview_home).resolve(strict=True)
        self.mounts = {destination: Path(path).resolve(strict=True)
                       for destination, path in dependency_mounts.items()}
        if (not self.source.is_dir() or not self.home.is_dir()
                or not self.mounts or network in ('host', 'bridge', 'none')
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{2,80}', network)):
            raise WorkerError('Invalid immutable worker assembly')
        if (self.source == self.home or self.source in self.home.parents
                or self.home in self.source.parents):
            raise WorkerError('Preview authority overlaps source')
        for destination, path in self.mounts.items():
            if (not destination.startswith('/workspace/') or not destination.endswith('/node_modules')
                    or not path.is_dir() or self.home == path or self.home in path.parents):
                raise WorkerError('Invalid dependency mount')
        self.image = image
        self.expo_identity = identity
        if identity is not None and (type(identity) is not dict
                or set(identity) != {'owner', 'slug', 'projectId'}
                or any(not isinstance(identity[k], str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', identity[k])
                       for k in ('owner', 'slug'))
                or not isinstance(identity['projectId'], str)
                or not re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', identity['projectId'])):
            raise WorkerError('Repository-variable Expo identity required')
        self.network = network
        self.health_probe = health_probe
        self.runner = runner

    def matches_probe(self, probe, actual):
        if (getattr(probe, 'source', None) != self.source
                or getattr(probe, 'dependencies', None) is None):
            return False
        dependency_root = probe.dependencies
        if any(path != dependency_root and dependency_root not in path.parents
               for path in self.mounts.values()):
            return False
        expected = {'image': self.image, 'network': self.network,
                    'source': str(self.source), 'dependencies': str(dependency_root),
                    'previewHome': str(self.home),
                    'mounts': {destination: str(path) for destination, path in self.mounts.items()}}
        return actual.get('workerProfile') == expected

    def _inspect(self, generation, selected):
        info = self._owned(generation, selected)
        if info is None:
            return None
        if (info['Config']['Image'] != self.image
                or self.image.startswith('sha256:') and info.get('Image') != self.image
                or info['Config']['Cmd'] != expo_command()
                or info['Config']['User'] != '1000:1000'
                or not info['HostConfig']['ReadonlyRootfs']
                or info['HostConfig']['Privileged']
                or info['HostConfig']['NetworkMode'] != self.network
                or info['HostConfig']['PortBindings']
                or info['HostConfig']['RestartPolicy'].get('Name') not in ('no', '')
                or info.get('RestartCount') != 0
                or info['HostConfig'].get('PidMode', '') != ''
                or info['HostConfig'].get('IpcMode', '') not in ('', 'private')
                or info['HostConfig'].get('CapAdd')
                or info['HostConfig'].get('Devices')
                or info['HostConfig'].get('DeviceRequests')
                or info['HostConfig'].get('GroupAdd')
                or info['HostConfig'].get('VolumesFrom')
                or info['HostConfig']['Memory'] != 2 * 1024**3
                or info['HostConfig']['MemorySwap'] != 2 * 1024**3
                or info['HostConfig']['NanoCpus'] != 2 * 10**9
                or info['HostConfig']['PidsLimit'] != 256
                or info['HostConfig']['CapDrop'] != ['ALL']
                or info['HostConfig']['SecurityOpt'] not in (['no-new-privileges'], ['no-new-privileges=true'])
                or set(info['NetworkSettings']['Networks']) != {self.network}):
            raise WorkerError('Worker identity or isolation drift')
        forbidden_env = {'GH_TOKEN', 'GITHUB_TOKEN', 'CODESPACES_TOKEN', 'SSH_AUTH_SOCK',
                         'GITHUB_OUTPUT', 'GITHUB_ENV', 'AWS_ACCESS_KEY_ID', 'EXPO_TOKEN'}
        allowed_env = {'PATH', 'NODE_VERSION', 'YARN_VERSION', 'HOME', 'EXPO_NO_TELEMETRY',
                       'COREPACK_ENABLE_NETWORK', 'COREPACK_HOME', 'EXPO_NO_DOTENV', 'TNYX_APP_VARIANT'}
        environment = dict(item.split('=', 1) for item in info['Config']['Env'])
        identity_env = {} if self.expo_identity is None else dict(EXPO_OWNER=self.expo_identity['owner'],
            EXPO_SLUG=self.expo_identity['slug'], EAS_PROJECT_ID=self.expo_identity['projectId'])
        allowed_env.update(identity_env)
        if (forbidden_env & {item.split('=', 1)[0] for item in info['Config']['Env']}
                or any(environment.get(k) != v for k, v in identity_env.items())
                or environment.get('COREPACK_ENABLE_NETWORK', '0') != '0'
                or environment.get('COREPACK_HOME', '/opt/corepack') != '/opt/corepack'
                or environment.get('EXPO_NO_DOTENV', '1') != '1'
                or environment.get('TNYX_APP_VARIANT', 'preview') != 'preview'
                or not {item.split('=', 1)[0] for item in info['Config']['Env']} <= allowed_env
                or len(environment) != len(info['Config']['Env'])
                or environment.get('HOME') != '/preview-home'
                or environment.get('EXPO_NO_TELEMETRY') != '1'
                or any(mount['Type'] != 'bind' for mount in info['Mounts'])):
            raise WorkerError('Unrelated worker authority exposed')
        expected_mounts = {'/workspace': (str(self.source), False),
                           '/preview-home': (str(self.home), True)}
        expected_mounts.update({destination: (str(path), False)
                                for destination, path in self.mounts.items()})
        actual_mounts = {mount['Destination']: (mount['Source'], mount['RW'])
                         for mount in info['Mounts'] if mount['Type'] == 'bind'}
        if actual_mounts != expected_mounts:
            raise WorkerError('Worker bind mount drift')
        if info['HostConfig']['Tmpfs'] != {
                '/tmp': 'rw,nosuid,nodev,size=268435456,uid=1000,gid=1000',
                '/workspace/apps/mobile/.expo': 'rw,nosuid,nodev,size=67108864,uid=1000,gid=1000'}:
            raise WorkerError('Worker writable scratch drift')
        return info

    def identity(self, generation, selected):
        info = self._inspect(generation, selected)
        if info is None or not re.fullmatch(r'[a-f0-9]{64}', info.get('Id', '')):
            raise WorkerError('Exact Docker container ID unavailable')
        return info['Id']

    def start(self, generation, selected):
        name = self._name(generation)
        head = self._head(selected)
        if self.exists(generation, selected):
            raise WorkerError('Generation already exists')
        args = ['create', '--pull=never', '--name', name, '--network', self.network,
                '--read-only', '--user', '1000:1000', '--cap-drop', 'ALL',
                '--security-opt', 'no-new-privileges', '--pids-limit', '256',
                '--memory', '2g', '--memory-swap', '2g', '--cpus', '2', '--log-driver', 'none',
                '--label', 'dev.tnyx.live.generation=' + generation,
                '--label', 'dev.tnyx.live.head=' + head,
                '--mount', f'type=bind,src={self.source},dst=/workspace,readonly',
                '--mount', f'type=bind,src={self.home},dst=/preview-home',
                '--tmpfs', '/tmp:rw,nosuid,nodev,size=268435456,uid=1000,gid=1000',
                '--tmpfs', '/workspace/apps/mobile/.expo:rw,nosuid,nodev,size=67108864,uid=1000,gid=1000',
                '--env', 'HOME=/preview-home', '--env', 'EXPO_NO_TELEMETRY=1',
                '--env', 'EXPO_NO_DOTENV=1', '--env', 'TNYX_APP_VARIANT=preview']
        for destination, path in sorted(self.mounts.items()):
            args.extend(['--mount', f'type=bind,src={path},dst={destination},readonly'])
        if self.expo_identity is not None:
            for name, value in dict(EXPO_OWNER=self.expo_identity['owner'], EXPO_SLUG=self.expo_identity['slug'],
                                    EAS_PROJECT_ID=self.expo_identity['projectId']).items():
                args.extend(['--env', name+'='+value])
        args.extend([self.image, *expo_command()])
        created = self._run(*args).strip()
        if self.identity(generation, selected) != created:
            raise WorkerError('Created worker identity changed')
        self._run('start', created)
        if self._inspect(generation, selected) is None:
            raise WorkerError('Started worker missing')

    def healthy(self, generation, selected):
        info = self._inspect(generation, selected)
        return bool(info and info['State']['Running']
                    and self.health_probe(generation, selected, info))
