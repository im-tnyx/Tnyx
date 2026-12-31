"""Local Android proof with immutable Git input and a separately trusted signer.

Run from the repository with --cache pointing to the reviewed archives. All build
and signing outputs belong outside the repository. No hosted workflow is invoked.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import uuid
# Isolated Python omits the script directory. Restore only this trusted location.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from docker_lifecycle import Lifecycle

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / 'scripts/native'
MAX_APK = 512 * 1024 * 1024
# Bounded hosted validation experiment; tmpfs pages count within this cgroup.
BUILDER_GIB = 13
AVAILABLE_GIB = 14
TOTAL_GIB = 15


def memory_sample(telemetry, record):
    telemetry['samples'] += 1
    telemetry['maxObservedBytes']=max(telemetry['maxObservedBytes'],int(record['memory.current']))
    telemetry['cgroupPeakBytes']=max(telemetry['cgroupPeakBytes'],int(record['memory.peak']))
    for key,value in (line.split() for line in record['memory.events'].splitlines()):
        telemetry['events'][key]=max(telemetry['events'].get(key,0),int(value))
IMAGE_FILES = [
    'scripts/mobile/common.mjs', 'scripts/native/prepare-android.mjs',
    'scripts/native/local-network.mjs', 'scripts/native/verify-apk.py',
    'scripts/native/toolchain/archives.json', 'scripts/native/toolchain/install.py',
    'scripts/native/toolchain/Dockerfile', 'scripts/native/toolchain/build-qa.sh',
    'scripts/native/toolchain/sign-qa.sh', 'scripts/native/toolchain/dependency-proxy.py',
    'scripts/native/toolchain/sign-persistent.sh',
]


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def command(*args, timeout=90, check=True, **options):
    output = options.pop('stdout', subprocess.PIPE)
    result = subprocess.run(args, check=False, timeout=timeout,
                            stdout=output, stderr=subprocess.PIPE, **options)
    if check and result.returncode:
        message = result.stderr.decode('utf-8', errors='replace')[-6000:]
        raise RuntimeError(f'{args[0]} {args[1]} failed ({result.returncode}): {message}')
    return result


def git(*args):
    return command('git', '--no-optional-locks', *args, cwd=ROOT).stdout


def docker(*args, **options):
    return command('docker', *args, **options)


def isolated_args(image, *, network='none', memory='2g', pids='128', user='1000:1000'):
    return [
        '--network', network, '--read-only', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges', '--user', user,
        '--pids-limit', pids, '--memory', memory, '--memory-swap', memory,
        '--cpus', '2', '--log-driver', 'none',
        '--tmpfs', '/tmp:rw,nosuid,size=1073741824,uid=1000,gid=1000',
        '--env', 'HOME=/tmp', '--env', 'JAVA_TOOL_OPTIONS=-Duser.home=/tmp', image,
    ]


def validate_build_policy(inspect, network, source, volume, image):
    host = inspect['HostConfig']
    names = {item.split('=', 1)[0] for item in inspect['Config']['Env']}
    allowed = {'PATH', 'NODE_VERSION', 'YARN_VERSION', 'JAVA_HOME', 'ANDROID_HOME',
               'ANDROID_SDK_ROOT', 'HOME', 'JAVA_TOOL_OPTIONS',
               'DEPENDENCY_PROXY_IP', 'SOURCE_LOCK_SHA256'}
    mounts = inspect['Mounts']
    if (
        inspect['Config']['User'] != '1000:1000' or host['Privileged']
        or not host['ReadonlyRootfs'] or host['NetworkMode'] != network
        or host['Memory'] != BUILDER_GIB * 1024**3 or host['PidsLimit'] != 1024
        or host['MemorySwap'] != host['Memory'] or host['NanoCpus'] != 2 * 10**9
        or host['Dns'] != ['127.0.0.1']
        or host['Tmpfs'] != {
            '/tmp': 'rw,nosuid,size=1073741824,uid=1000,gid=1000',
            '/work': 'rw,exec,nosuid,size=10737418240,uid=1000,gid=1000',
        }
        or inspect['Image'] != image
        or set(inspect['NetworkSettings']['Networks']) != {network}
        or 'ALL' not in host['CapDrop']
        or 'no-new-privileges' not in host['SecurityOpt']
        or not names <= allowed
        or len(inspect['Config']['Env']) != len(names)
        or any(mount['Type'] == 'bind' and (mount['RW'] or mount['Destination'] != '/input/source.tar') for mount in mounts)
        or len(mounts) != 2
        or any(mount['Destination'] not in {'/input/source.tar', '/output'} for mount in mounts)
        or len([m for m in mounts if m['Destination'] == '/input/source.tar'
                   and m['Type'] == 'bind' and not m['RW']
                   and Path(m['Source']) == Path(source)]) != 1
        or len([m for m in mounts if m['Destination'] == '/output'
                   and m['Type'] == 'volume' and m['RW'] and m['Name'] == volume]) != 1
    ):
        raise ValueError('Untrusted native container policy differs from the admitted boundary')


def source_snapshot(head, target, source_repo=None):
    source_git = git if source_repo is None else lambda *args: command(
        'git', '--no-optional-locks', *args, cwd=source_repo).stdout
    if not re.fullmatch('[0-9a-f]{40}', head):
        raise ValueError('Exact lowercase source SHA required')
    if source_git('rev-parse', 'HEAD').decode().strip() != head:
        raise ValueError('Local HEAD differs from admitted source')
    if source_git('remote', 'get-url', 'origin').decode().strip() != 'https://github.com/im-tnyx/Tnyx.git':
        raise ValueError('Unexpected repository origin')
    inventory = {}
    for row in source_git('ls-tree', '-r', '-z', head).split(b'\0'):
        if not row:
            continue
        properties, path = row.split(b'\t', 1)
        mode, kind, oid = properties.split()
        if mode not in (b'100644', b'100755') or kind != b'blob':
            raise ValueError('Source snapshot must contain regular Git blobs only')
        name = path.decode('utf-8')
        if (name.startswith('/') or '\\' in name or ':' in name
                or any(part in ('', '.', '..') for part in name.split('/'))
                or any(ord(c) < 32 for c in name)):
            raise ValueError('Unsafe Git archive path')
        inventory[name] = (oid.decode(), mode)
    # Construct directly from blobs. git archive can apply Windows EOL conversion.
    with tarfile.open(target, 'w') as archive:
        for path, (oid, mode) in sorted(inventory.items()):
            raw = source_git('cat-file', 'blob', oid)
            member = tarfile.TarInfo(path)
            member.mode = 0o755 if mode == b'100755' else 0o644
            member.uid = member.gid = 1000
            member.size = len(raw)
            archive.addfile(member, io.BytesIO(raw))
    lock = source_git('cat-file', 'blob', f'{head}:pnpm-lock.yaml')
    return hashlib.sha256(lock).hexdigest()


def toolchain(cache, workspace):
    context = workspace / 'context'
    context.mkdir()
    (context / 'archives').mkdir()
    specs = json.loads((NATIVE / 'toolchain/archives.json').read_text())
    for name, spec in specs.items():
        source = cache / name
        if sha256(source) != spec['sha256']:
            raise ValueError(f'Acquired archive differs from pinned SHA256: {name}')
        shutil.copyfile(source, context / 'archives' / name)
    script_hashes = {}
    for relative in IMAGE_FILES:
        source = ROOT / relative
        destination = context / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Git line-ending conversion must not change the reviewed Linux scripts.
        data = source.read_bytes().replace(b'\r\n', b'\n')
        destination.write_bytes(data)
        script_hashes[relative] = hashlib.sha256(data).hexdigest()
    metadata = workspace / 'image-metadata.json'
    tag = f'tnyx-native-local:{workspace.name}'
    print('QA_HOST_STEP=toolchain-image', flush=True)
    with (workspace / 'image-build.log').open('wb') as log:
        result = subprocess.run([
            'docker', 'buildx', 'build', '--load', '--network=none',
            '--build-arg', 'ACCEPT_ANDROID_SDK_LICENSE=owner-accepted',
            '--provenance=false', '--metadata-file', str(metadata),
            '--tag', tag, '--file', str(context / 'scripts/native/toolchain/Dockerfile'),
            str(context),
        ], stdout=log, stderr=subprocess.STDOUT, timeout=1800, check=False)
    if result.returncode:
        raise RuntimeError('Toolchain image failed; inspect image-build.log')
    image = docker('image', 'inspect', '--format', '{{.Id}}', tag).stdout.decode().strip()
    manifest = json.loads(metadata.read_text()).get('containerimage.digest', '')
    if not all(re.fullmatch('sha256:[0-9a-f]{64}', value) for value in (image, manifest)):
        raise ValueError('Immutable image identity missing')
    return image, manifest, script_hashes


def wait_for_build(name, log_path, timeout):
    """Drain output while retaining only the last 256 KiB on the host."""
    with subprocess.Popen(['docker', 'start', '-a', name], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as process:
        tail = bytearray()
        def drain():
            while data := process.stdout.read(4096):
                tail.extend(data)
                del tail[:-262144]
        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        stopped = threading.Event()
        telemetry = {'profile':'bounded-13GiB-experiment', 'samples':0, 'unavailableSamples':0,
                     'observation':'sampled cgroup values; final peak/events may be unavailable after exit',
                     'includesTelemetryProcess':True, 'finalCgroupObservationAvailable':False,
                     'maxObservedBytes':0, 'cgroupPeakBytes':0, 'events':{}}
        def sample_memory():
            while not stopped.is_set():
                try:
                    result = docker('exec', name, 'python3', '-I', '-B', '-c',
                        "import json,pathlib; p=pathlib.Path('/sys/fs/cgroup'); "
                        "print(json.dumps({k:(p/k).read_text() for k in ('memory.current','memory.peak','memory.events')}))",
                        timeout=5, check=False)
                    if result.returncode:
                        raise ValueError('cgroup unavailable')
                    record=json.loads(result.stdout)
                    memory_sample(telemetry,record)
                except Exception:
                    telemetry['unavailableSamples'] += 1
                log_path.with_name('memory-observation.json').write_text(json.dumps(telemetry,indent=2)+'\n')
                stopped.wait(5)
        monitor=threading.Thread(target=sample_memory,daemon=True)
        monitor.start()
        try:
            process.wait(timeout=timeout)
        except BaseException:
            # Killing this client does not terminate the daemon-managed container.
            # The outer Lifecycle session owns termination and verified removal.
            process.kill()
            process.wait(timeout=5)
            raise
        finally:
            stopped.set()
            monitor.join(timeout=7)
            reader.join(timeout=1)
            log_path.write_bytes(tail)
    state = json.loads(docker('inspect', '--format', '{{json .State}}', name).stdout)
    telemetry['finalDockerOOMKilled']=state['OOMKilled']
    telemetry['finalDockerExitCode']=state['ExitCode']
    log_path.with_name('memory-observation.json').write_text(json.dumps(telemetry,indent=2)+'\n')
    log_path.with_name('execution-state.json').write_text(json.dumps(state, indent=2) + '\n')
    if state['Running'] or state['ExitCode'] != 0 or state['OOMKilled']:
        raise RuntimeError(f'Native execution failed; inspect build.log; state={state["Status"]}, exit={state["ExitCode"]}, OOM={state["OOMKilled"]}')
    return {key: state[key] for key in ('StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled')}


def execute(image, source, lock, workspace, timeout, *, lifecycle):
    network = lifecycle.create('network', 'net', '--internal', '--opt',
           'com.docker.network.bridge.gateway_mode_ipv4=isolated')
    proxy = lifecycle.create('container', 'proxy', *isolated_args(image, network='bridge', memory='256m'),
           'python3', '-I', '-B', '/opt/tnyx/scripts/native/toolchain/dependency-proxy.py')
    docker('network', 'connect', network, proxy)
    docker('start', proxy)
    networks = json.loads(docker('inspect', '--format', '{{json .NetworkSettings.Networks}}', proxy).stdout)
    address = networks[network]['IPAddress']
    volume = lifecycle.create('volume', 'output', '--driver', 'local', '--opt', 'type=tmpfs', '--opt',
           'device=tmpfs', '--opt', 'o=size=512m,uid=1000,gid=1000,mode=0700')
    volume_mount = f'type=volume,src={volume},dst=/output'
    keeper = lifecycle.create('container', 'keeper', '--mount', volume_mount,
           *isolated_args(image, memory='128m', pids='32'), 'sleep', 'infinity')
    docker('start', keeper)
    args = [
        '--init', '--dns', '127.0.0.1',
        '--mount', f'type=bind,src={source},dst=/input/source.tar,readonly',
        '--mount', volume_mount,
        '--tmpfs', '/work:rw,exec,nosuid,size=10737418240,uid=1000,gid=1000',
        '--env', f'DEPENDENCY_PROXY_IP={address}', '--env', f'SOURCE_LOCK_SHA256={lock}',
        *isolated_args(image, network=network, memory=f'{BUILDER_GIB}g', pids='1024'),
        'bash', '/opt/tnyx/scripts/native/toolchain/build-qa.sh',
    ]
    builder = lifecycle.create('container', 'builder', *args)
    inspect = json.loads(docker('inspect', builder).stdout)[0]
    (workspace / 'container-policy.json').write_text(json.dumps(inspect, indent=2) + '\n')
    validate_build_policy(inspect, network, source, volume, image)
    print('QA_HOST_STEP=native-build', flush=True)
    lifecycle.stage = 'builder'
    lifecycle.checkpoint()
    state = wait_for_build(builder, workspace / 'build.log', timeout)
    # Removal kills all remaining container processes before trusted capture.
    lifecycle.release(builder, proxy)
    inspector = '''import os, shutil, stat, sys
path='/output/TNYX-unsigned.apk'
if os.listdir('/output') != ['TNYX-unsigned.apk']: raise ValueError('Output inventory')
s=os.lstat(path)
if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or not 0 < s.st_size <= 536870912: raise ValueError('Output file type or size')
with open(path, 'rb') as stream:
    if stream.read(4) != b'PK\\x03\\x04': raise ValueError('Output APK type')
    stream.seek(0)
    shutil.copyfileobj(stream, sys.stdout.buffer)
'''
    target = workspace / 'TNYX-unsigned.apk'
    with target.open('wb') as output:
        lifecycle.run('capture', '--mount', volume_mount + ',readonly',
               *isolated_args(image), 'python3', '-I', '-B', '-c', inspector,
               stdout=output, timeout=180)
    if not 0 < target.stat().st_size <= MAX_APK:
        raise ValueError('Captured APK exceeds limits')
    lifecycle.release(keeper, volume, network)
    return target, state


def sign_and_verify(image, unsigned, output, head, *, lifecycle, source_mode='pr', pr_number='3'):
    print('QA_HOST_STEP=trusted-sign-and-verify', flush=True)
    result = lifecycle.run('signer', '--mount',
                    f'type=bind,src={unsigned},dst=/input/TNYX-unsigned.apk,readonly',
                    '--mount', f'type=bind,src={output},dst=/signed',
                    *isolated_args(image, user=trusted_user()), 'bash',
                    '/opt/tnyx/scripts/native/toolchain/sign-qa.sh', timeout=300)
    cert = result.stdout.decode().strip()
    if not re.fullmatch('[0-9a-f]{64}', cert):
        raise ValueError('Trusted ephemeral certificate fingerprint missing')
    apk = output / 'TNYX-debug.apk'
    script = '''import importlib.util,json
spec=importlib.util.spec_from_file_location('verifier','/opt/tnyx/scripts/native/verify-apk.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
from pathlib import Path
print(json.dumps(module.verify(Path('/input/TNYX-debug.apk'))))
'''
    result = lifecycle.run('verifier', '--mount', f'type=bind,src={apk},dst=/input/TNYX-debug.apk,readonly',
                    '--env', f'ANDROID_CERT_SHA256={cert}', '--env', f'QA_SOURCE_SHA={head}',
                    '--env', f'QA_SOURCE={source_mode}', '--env', f'QA_PR_NUMBER={pr_number}',
                    *isolated_args(image, memory='3g', user=trusted_user()), 'python3', '-I', '-B', '-c', script, timeout=300)
    inspection = json.loads(result.stdout)
    if inspection['apkSha256'] != sha256(apk) or inspection['certificateSha256'] != cert:
        raise ValueError('Independent artifact digest or signer mismatch')
    return apk, inspection


def trusted_user():
    # Linux bind outputs/keys remain owned by the non-root trusted runner account.
    if hasattr(os, 'getuid') and os.getuid() != 0:
        return f'{os.getuid()}:{os.getgid()}'
    return '1000:1000'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sha', required=True)
    parser.add_argument('--source-repo', type=Path)
    parser.add_argument('--source-mode', choices=('main', 'pr'), default='pr')
    parser.add_argument('--pr-number', default='3')
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=5400)
    parser.add_argument('--accept-android-sdk-license', action='store_true')
    args = parser.parse_args()
    if not args.accept_android_sdk_license:
        raise ValueError('Owner acceptance of the Android SDK License Agreement is required')
    if not 1 <= args.timeout <= 5400:
        raise ValueError('Native execution time limit must be between 1 and 5400 seconds')
    if ((args.source_mode == 'main' and args.pr_number != '')
            or (args.source_mode == 'pr' and not re.fullmatch('[1-9][0-9]*', args.pr_number))):
        raise ValueError('Source mode and PR number mismatch')
    execution = uuid.uuid4().hex
    workspace = args.work.resolve() / execution
    output = args.output.resolve() / execution
    if any(path.is_relative_to(ROOT) for path in (workspace, output)):
        raise ValueError('Build and artifact directories must be outside the repository')
    workspace.mkdir(parents=True)
    output.mkdir(parents=True)
    receipt = {'executionId': execution, 'sourceSha': args.source_sha, 'status': 'started',
               'sourceMode': args.source_mode, 'prNumber': args.pr_number,
               'buildMode': 'android-debug-qa',
               'orchestratorSha256': sha256(__file__),
               'androidSdkLicense': 'Owner-authorized android-sdk-license acceptance'}
    lifecycle = Lifecycle(execution, output / 'lifecycle.json')
    receipt['lifecycleControllerSha256'] = sha256(NATIVE / 'docker_lifecycle.py')
    with lifecycle.session(receipt, output / 'provenance.json'):
        lifecycle.stage = 'source-admission'
        source = workspace / 'source.tar'
        lock = source_snapshot(args.source_sha, source, args.source_repo)
        receipt.update(repository='im-tnyx/Tnyx', repositoryId=1496080772,
                       sourceTree=command('git', 'rev-parse', f'{args.source_sha}^{{tree}}',
                                          cwd=args.source_repo or ROOT).stdout.decode().strip(),
                       lockSha256=lock, sourceArchiveSha256=sha256(source))
        lifecycle.stage = 'toolchain-preparation'
        image, manifest, scripts = toolchain(args.cache.resolve(), workspace)
        receipt.update(toolchainImageId=image, toolchainManifestDigest=manifest,
                       trustedScriptSha256=scripts, architecture='linux/amd64')
        unsigned, state = execute(image, source, lock, workspace, args.timeout, lifecycle=lifecycle)
        receipt.update(untrustedExecution=state, unsignedApkSha256=sha256(unsigned))
        apk, inspection = sign_and_verify(image, unsigned, output, args.source_sha, lifecycle=lifecycle,
                                          source_mode=args.source_mode, pr_number=args.pr_number)
        receipt.update(apk=apk.name, apkBytes=apk.stat().st_size,
                       apkSha256=sha256(apk), inspection=inspection,
                       signing='isolated-ephemeral', deviceAccepted=False)
        (output / 'SHA256SUMS').write_text(receipt['apkSha256'] + '  ' + apk.name + '\n')
        receipt['recordedAt'] = datetime.now(timezone.utc).isoformat()
    print(json.dumps({'status': 'verified', 'apk': str(apk), 'sha256': receipt['apkSha256']}), flush=True)
    print(f'QA_RECEIPT={output / "provenance.json"}', flush=True)


if __name__ == '__main__':
    main()
