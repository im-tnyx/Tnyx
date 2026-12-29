"""Explicit opt-in synthetic Docker acceptance; never builds or signs an APK.

Windows host launches a separately owned, trusted Linux test controller. Only
that controller gets the daemon socket and CLI. Synthetic workloads get neither.
Run: python -B scripts/native/live_lifecycle_test.py --output <outside-repo-dir>
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from docker_lifecycle import Lifecycle, LifecycleError, LifecycleInterrupted, atomic_json

IMAGE = 'node@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98'
MARKER = b'synthetic-placeholder\n'

PROBE = '''import errno, os, socket, subprocess
from pathlib import Path
assert os.getuid() == 1000
assert 'TNYX_SYNTHETIC_SECRET' not in os.environ
assert not any(Path(p).exists() for p in (
    '/var/run/docker.sock', '/evidence/host-sentinel.txt', '/tests', '/opt/tnyx'))
try:
    Path('/home/node/.tnyx-rootfs-write-probe').write_text('synthetic')
except OSError as error:
    assert error.errno == errno.EROFS
else:
    raise AssertionError('Root filesystem writable')
try:
    with open('/output/quota-probe', 'wb') as stream:
        stream.write(b'x' * (2 * 1024 * 1024))
except OSError as error:
    assert error.errno == errno.ENOSPC
else:
    raise AssertionError('Output quota not enforced')
Path('/output/quota-probe').unlink(missing_ok=True)
socket.setdefaulttimeout(2)
try:
    socket.create_connection(('1.1.1.1', 443), timeout=2).close()
except OSError:
    pass
else:
    raise AssertionError('Direct external egress available')
try:
    socket.getaddrinfo('registry.npmjs.org', 443)
except OSError:
    pass
else:
    raise AssertionError('External DNS available')
# PID 1 exits while a child remains. The daemon must contain and terminate it.
subprocess.Popen(['sleep', '90'])
Path('/output/marker').write_bytes(b'synthetic-placeholder\\n')
'''


def command(*args, timeout=10):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'Synthetic fixture command failed ({result.returncode})')
    return result


def absent(resource):
    kind = resource['kind']
    args = ['docker', kind, 'ls'] + (['-a'] if kind == 'container' else [])
    result = command(*args, '--format', '{{.Names}}' if kind == 'container' else '{{.Name}}')
    return resource['name'] not in result.stdout.decode().splitlines()


def worker(output, scenario):
    output.mkdir()
    life = Lifecycle(output.name, output / 'lifecycle.json')
    receipt = {'fixture': scenario, 'synthetic': True, 'image': IMAGE}
    try:
        with life.session(receipt, output / 'receipt.json'):
            net = life.create('network', 'net', '--internal')
            volume = life.create('volume', 'output', '--driver', 'local', '--opt', 'type=tmpfs',
                                 '--opt', 'device=tmpfs', '--opt', 'o=size=1m,uid=1000,gid=1000,mode=0700')
            if scenario in ('normal', 'nonzero'):
                atomic_json(output / 'ready.json', {'pid': os.getpid()})
                common = ['--network', net, '--dns', '127.0.0.1', '--read-only',
                          '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                          '--user', '1000:1000', '--memory', '64m', '--memory-swap', '64m',
                          '--cpus', '.25', '--pids-limit', '32', '--log-driver', 'none',
                          '--mount', f'type=volume,src={volume},dst=/output']
                keeper = life.create('container', 'keeper', *common, IMAGE, 'sleep', '90')
                life.call('start', keeper)
                workload = life.create('container', 'workload', *common, IMAGE,
                                       'python3', '-I', '-B', '-c',
                                       PROBE if scenario == 'normal' else 'raise SystemExit(17)')
                policy = json.loads(life.call('inspect', workload).stdout)[0]
                assert policy['Config']['User'] == '1000:1000'
                assert policy['HostConfig']['ReadonlyRootfs']
                life.stage = 'workload'
                life.checkpoint()
                try:
                    life.call('start', '-a', workload, timeout=30)
                except LifecycleError:
                    if scenario != 'nonzero':
                        raise
                state = json.loads(life.call('container', 'inspect', '--format',
                                            '{{json .State}}', workload).stdout)
                receipt['workloadState'] = {k: state[k] for k in ('Running', 'ExitCode', 'OOMKilled')}
                assert not state['Running'] and not state['OOMKilled']
                assert state['ExitCode'] == (0 if scenario == 'normal' else 17)
                if scenario == 'nonzero':
                    raise LifecycleError('Expected synthetic workload exit 17')
                life.release(workload)
                inspector = "from pathlib import Path; import sys; p=Path('/output'); assert list(p.iterdir())==[p/'marker']; sys.stdout.buffer.write((p/'marker').read_bytes())"
                captured = life.run('capture', '--network', 'none', '--read-only',
                                    '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                                    '--user', '1000:1000', '--memory', '64m', '--pids-limit', '32',
                                    '--log-driver', 'none', '--mount',
                                    f'type=volume,src={volume},dst=/output,readonly',
                                    IMAGE, 'python3', '-I', '-B', '-c', inspector).stdout
                assert captured == MARKER
                receipt.update(artifactSha256=hashlib.sha256(captured).hexdigest(),
                               containmentProbe=True, backgroundChildStarted=True,
                               workloadExitedSuccessfully=True)
                return 0
            name = life.create('container', 'signer-fixture', '--network', net,
                               '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                               '--user', '1000:1000', '--memory', '64m', '--memory-swap', '64m',
                               '--cpus', '.25', '--pids-limit', '32', '--log-driver', 'none',
                               '--mount', f'type=volume,src={volume},dst=/output', IMAGE, 'sh', '-c',
                               'echo synthetic-placeholder > /output/marker; exec sleep 90')
            life.stage = 'signer-fixture'
            life.checkpoint()
            life.call('start', name)
            # Separately observed real daemon state, before timeout or signal.
            running = command('docker', 'container', 'inspect', '--format', '{{.State.Running}}', name)
            assert running.stdout.strip() == b'true'
            atomic_json(output / 'ready.json', {'name': name, 'running': True, 'pid': os.getpid()})
            if scenario == 'timeout':
                try:
                    life.call('wait', name, timeout=.5)
                except subprocess.TimeoutExpired:
                    active = command('docker', 'container', 'inspect', '--format', '{{.State.Running}}', name)
                    atomic_json(output / 'after-timeout.json', {'running': active.stdout.strip() == b'true'})
                    assert active.stdout.strip() == b'true'
                    raise
            while True:
                time.sleep(.05)
    except (subprocess.TimeoutExpired, LifecycleInterrupted):
        return 2
    except LifecycleError:
        if scenario != 'nonzero' or receipt.get('workloadState', {}).get('ExitCode') != 17:
            raise
        return 2
    return 0


def controller(output):
    output.mkdir(exist_ok=True)
    # Sentinel belongs to this outer harness, never to the worker executions.
    outer = Lifecycle(uuid.uuid4().hex, output / 'sentinel-lifecycle.json')
    summary = {'image': IMAGE, 'platform': sys.platform, 'scenarios': []}
    with outer.session(summary, output / 'controller-receipt.json'):
        (output / 'host-sentinel.txt').write_text('synthetic-host-only')
        os.environ['TNYX_SYNTHETIC_SECRET'] = 'synthetic-placeholder'
        sentinel = outer.create('volume', 'sentinel')
        for scenario in ('normal', 'nonzero', 'timeout', 'sigint', 'sigterm'):
            folder = output / uuid.uuid4().hex
            args = [sys.executable, '-B', __file__, '--worker', scenario, '--output', str(folder)]
            with (output / (scenario + '.log')).open('wb') as log:
                process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
                try:
                    end = time.monotonic() + 25
                    while not (folder / 'ready.json').exists():
                        if process.poll() is not None or time.monotonic() > end:
                            raise RuntimeError('Worker did not become ready')
                        time.sleep(.05)
                    if scenario in ('sigint', 'sigterm'):
                        os.kill(process.pid, signal.SIGINT if scenario == 'sigint' else signal.SIGTERM)
                    code = process.wait(timeout=65)
                finally:
                    if process.poll() is None:
                        process.send_signal(signal.SIGTERM)
                        try:
                            process.wait(timeout=65)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
                assert code == (0 if scenario == 'normal' else 2), (scenario, code)
            receipt = json.loads((folder / 'receipt.json').read_text())
            resources = receipt['lifecycle']['resources']
            independent = [{'kind': r['kind'], 'name': r['name'], 'absent': absent(r)} for r in resources]
            assert all(item['absent'] for item in independent)
            assert receipt['lifecycle']['verified']
            assert receipt['primaryOutcome'] == ('completed' if scenario == 'normal' else 'failed')
            assert receipt['status'] == ('verified' if scenario == 'normal' else 'failed')
            if scenario == 'normal':
                assert receipt['artifactSha256'] == hashlib.sha256(MARKER).hexdigest()
                assert receipt['containmentProbe'] and receipt['workloadExitedSuccessfully']
            if scenario == 'nonzero':
                assert receipt['primaryFailureStage'] == 'workload'
                assert receipt['workloadState']['ExitCode'] == 17
            sentinel_check = command('docker', 'volume', 'inspect', '--format', '{{.Name}}', sentinel)
            assert sentinel_check.stdout.decode().strip() == sentinel
            summary['scenarios'].append({'scenario': scenario, 'executionId': folder.name,
                                         'command': args, 'exitStatus': code,
                                         'independentAbsence': independent, 'sentinelPreserved': True})
    atomic_json(output / 'live-summary.json', summary)


def host(output):
    root = Path(__file__).resolve().parents[2]
    output = output.resolve() / uuid.uuid4().hex
    if output.is_relative_to(root):
        raise ValueError('Evidence must be outside the repository')
    output.mkdir(parents=True)
    life = Lifecycle(output.name, output / 'host-lifecycle.json')
    receipt = {'synthetic': True, 'image': IMAGE}
    with life.session(receipt, output / 'host-receipt.json'):
        args = [
            '--network', 'none', '--read-only', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--memory', '512m', '--memory-swap', '512m',
            '--cpus', '1', '--pids-limit', '128', '--log-driver', 'none',
            '--tmpfs', '/tmp:rw,nosuid,size=16777216',
            '--mount', f'type=bind,src={Path(__file__).parent.resolve()},dst=/tests,readonly',
            '--mount', f'type=bind,src={output},dst=/evidence',
            '--mount', 'type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock',
            '--mount', 'type=bind,src=/mnt/host/wsl/docker-desktop/cli-tools/usr/bin/docker,dst=/usr/local/bin/docker,readonly',
            IMAGE, 'python3', '-B', '/tests/live_lifecycle_test.py', '--controller', '--output', '/evidence',
        ]
        receipt['command'] = ['docker', 'create', '<execution-owned-name-and-labels>', *args]
        with (output / 'controller.log').open('wb') as log:
            life.run('trusted-test-controller', *args, timeout=480, stdout=log)
    print(json.dumps({'output': str(output), 'status': receipt['status']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--controller', action='store_true')
    parser.add_argument('--worker', choices=['normal', 'nonzero', 'timeout', 'sigint', 'sigterm'])
    options = parser.parse_args()
    if options.worker:
        sys.exit(worker(options.output, options.worker))
    elif options.controller:
        controller(options.output)
    else:
        host(options.output)
