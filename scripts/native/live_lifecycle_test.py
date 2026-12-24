"""Explicit opt-in synthetic Docker acceptance; never builds or signs an APK.

Windows host launches a separately owned, trusted Linux test controller. Only
that controller gets the daemon socket and CLI. Synthetic workloads get neither.
Run: python -B scripts/native/live_lifecycle_test.py --output <outside-repo-dir>
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

from docker_lifecycle import Lifecycle, LifecycleInterrupted, atomic_json

IMAGE = 'node@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98'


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
            if scenario == 'normal':
                return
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
    return 0


def controller(output):
    output.mkdir(exist_ok=True)
    # Sentinel belongs to this outer harness, never to the worker executions.
    outer = Lifecycle(uuid.uuid4().hex, output / 'sentinel-lifecycle.json')
    summary = {'image': IMAGE, 'platform': sys.platform, 'scenarios': []}
    with outer.session(summary, output / 'controller-receipt.json'):
        sentinel = outer.create('volume', 'sentinel')
        for scenario in ('normal', 'timeout', 'sigint', 'sigterm'):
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
    parser.add_argument('--worker', choices=['normal', 'timeout', 'sigint', 'sigterm'])
    options = parser.parse_args()
    if options.worker:
        sys.exit(worker(options.output, options.worker))
    elif options.controller:
        controller(options.output)
    else:
        host(options.output)
