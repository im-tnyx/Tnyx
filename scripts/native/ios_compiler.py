"""Disposable macOS job compiler. Reviewed source shares the runner trust boundary.

No hostile-code sandbox or independently authenticated build provenance is claimed.
No signing credentials are consumed. Invoke only after trusted iOS admission.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import signal
import stat
import subprocess
import time
import zipfile

from ios_contract import BUNDLE_ID, MAX_FILE, MAX_TOTAL, build_plan, inspect_app_archive, require

XCODE = '/Applications/Xcode_26.4.1.app/Contents/Developer'
XCODE_VERSION = 'Xcode 26.4.1\nBuild version 17E202'
SDK_VERSION = '26.4'
MIN_DISK = 25 * 1024**3
ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024**2):
            h.update(chunk)
    return h.hexdigest()


def environment(home, temporary, path):
    # Allowlist child env; no tokens, Actions command files or platform secrets.
    return dict(PATH=path, HOME=str(home), TMPDIR=str(temporary), LANG='en_US.UTF-8',
                CI='1', TNYX_APP_VARIANT='qa', EXPO_NO_DOTENV='1', EXPO_NO_TELEMETRY='1',
                EXPO_NO_GIT_STATUS='1', DEVELOPER_DIR=XCODE, RCT_NO_LAUNCH_PACKAGER='1',
                COCOAPODS_DISABLE_STATS='true', PNPM_HOME=str(home / '.pnpm'))


class Commands:
    def __init__(self, env, logs):
        self.env, self.logs, self.index, self.last_result = env, logs, 0, None
        logs.mkdir()

    def __call__(self, args, *, cwd, timeout=120, capture=False):
        self.index += 1
        self.last_result = None
        log = self.logs / f'{self.index:02d}.log'
        start = time.monotonic()
        stop_reason = None
        # Never stream untrusted compiler output to GitHub command processing.
        with log.open('wb') as output:
            try:
                proc = subprocess.Popen(args, cwd=cwd, env=self.env, stdout=output,
                                        stderr=subprocess.STDOUT, start_new_session=True)
            except OSError:
                self.last_result = {'index': self.index, 'returnCode': None,
                                    'durationMs': int((time.monotonic() - start) * 1000),
                                    'outputBytes': 0, 'stopReason': 'spawn-error'}
                (self.logs / f'{self.index:02d}.meta.json').write_text(
                    json.dumps(self.last_result, sort_keys=True) + '\n')
                raise
            try:
                deadline = time.monotonic() + timeout
                while proc.poll() is None:
                    if time.monotonic() >= deadline:
                        stop_reason = 'timeout'
                        break
                    if log.stat().st_size > 128 * 1024**2:
                        stop_reason = 'output-limit'
                        break
                    time.sleep(.2)
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait(timeout=10)
        size = log.stat().st_size
        self.last_result = {'index': self.index, 'returnCode': proc.returncode,
                            'durationMs': int((time.monotonic() - start) * 1000),
                            'outputBytes': size, 'stopReason': stop_reason or 'completed'}
        (self.logs / f'{self.index:02d}.meta.json').write_text(
            json.dumps(self.last_result, sort_keys=True) + '\n')
        require(stop_reason != 'timeout', 'Build command timed out')
        require(stop_reason != 'output-limit' and size <= 128 * 1024**2,
                'Build log limit exceeded')
        require(proc.returncode == 0, f'Build command failed; see bounded log {self.index}')
        if capture:
            require(log.stat().st_size <= 2 * 1024**2, 'Command metadata exceeds limit')
            return log.read_text().strip()
        return ''


def select_workspace(ios):
    projects = [p for p in ios.glob('*.xcworkspace') if p.is_dir() and not p.is_symlink()]
    require(len(projects) == 1, 'Expected one generated app workspace')
    return projects[0]


def select_scheme(listing, workspace):
    # Expo generates a shared app scheme matching its workspace stem.
    schemes = listing.get('workspace', {}).get('schemes', [])
    name = workspace.stem
    require(name in schemes and name and all(c.isalnum() or c in '_-' for c in name),
            'Generated shared app scheme unavailable')
    return name


def package_app(app, archive):
    require(app.is_dir() and not app.is_symlink(), 'Missing compiled app')
    members, size = [], 0
    for root, dirs, files in os.walk(app, followlinks=False):
        for name in dirs + files:
            file = Path(root) / name
            require(not file.is_symlink(), 'App symlinks require separate reviewed capture')
            if file.is_dir():
                continue
            require(stat.S_ISREG(file.stat().st_mode), 'App special file rejected')
            size += file.stat().st_size
            require(file.stat().st_size <= MAX_FILE and size <= MAX_TOTAL, 'App size limit exceeded')
            members.append(file)
            require(len(members) <= 20000, 'App member limit exceeded')
    require(members, 'Empty app')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as output:
        for file in sorted(members):
            output.write(file, 'Payload/TNYX.app/' + file.relative_to(app).as_posix())
    require(archive.stat().st_size <= MAX_TOTAL, 'Compressed app size exceeds limit')
    return digest(archive)


def compile_app(admitted, work, *, run, revalidate, system=None, simulator_smoke=False,
                report=lambda stage, **details: None):
    build_plan(admitted)  # Retain all source/mode/run safety checks.
    require((system or platform.system()) == 'Darwin', 'macOS runner required')
    require(os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'Disposable hosted runner required')
    require(shutil.disk_usage(work).free >= MIN_DISK, 'At least 25 GiB free required')
    sdk = 'iphoneos' if admitted['target'] == 'device' else 'iphonesimulator'
    architecture = 'arm64' if admitted['target'] == 'device' else platform.machine()
    require(architecture in ('arm64', 'x86_64'), 'Unsupported compiler architecture')
    version = run(['xcodebuild', '-version'], cwd=work, capture=True)
    require(version == XCODE_VERSION, 'Pinned Xcode build unavailable')
    sdk_value = run(['xcrun', '--sdk', sdk, '--show-sdk-version'], cwd=work, capture=True)
    require(sdk_value == SDK_VERSION, 'Pinned iOS SDK unavailable')
    source = work / 'source'
    run(['git', '-c', 'core.hooksPath=/dev/null', 'init', str(source)], cwd=work)
    run(['git', '-c', 'credential.helper=', '-c', 'core.hooksPath=/dev/null',
         'fetch', '--no-tags', '--depth=1', 'https://github.com/im-tnyx/Tnyx.git', admitted['head']],
        cwd=source, timeout=180)
    run(['git', '-c', 'core.hooksPath=/dev/null', 'checkout', '--detach', 'FETCH_HEAD'], cwd=source)
    require(run(['git', 'rev-parse', 'HEAD'], cwd=source, capture=True) == admitted['head'],
            'Compiler source revision mismatch')
    require(not any(source.rglob('.gitmodules')), 'Submodules not supported')
    require(not any(p.is_symlink() for p in source.rglob('*') if '.git' not in p.parts),
            'Source symlinks not supported by compiler capture')
    # Expo prebuild/CocoaPods/build phases run only after all source pin checks.
    lock_hash = digest(source / 'pnpm-lock.yaml')
    package = json.loads((source / 'package.json').read_text())
    require(package.get('packageManager') == 'pnpm@10.34.10', 'Frozen pnpm version mismatch')
    versions = json.loads((source / 'apps/mobile/package.json').read_text())['dependencies']
    require(versions.get('expo') == '58.1.3' and versions.get('react-native') == '0.88.2',
            'Reviewed Expo/React Native versions changed')
    report('source-revalidation')
    revalidate()
    run(['npm', 'install', '--global', '--prefix', str(work / 'tools'), 'pnpm@10.34.10',
         '--ignore-scripts', '--no-audit', '--no-fund'], cwd=work, timeout=180)
    pnpm = str(work / 'tools/bin/pnpm')
    run([pnpm, 'install', '--frozen-lockfile', '--ignore-scripts'], cwd=source, timeout=600)
    mobile = source / 'apps/mobile'
    run([pnpm, 'exec', 'expo', 'prebuild', '--platform', 'ios', '--no-install',
         '--skip-dependency-update', 'react-native,react'], cwd=mobile, timeout=300)
    ios = mobile / 'ios'
    require(ios.is_dir() and not ios.is_symlink(), 'Expo native project missing')
    require(run(['pod', '--version'], cwd=ios, capture=True) == '1.17.0', 'Pinned CocoaPods unavailable')
    pod_args = ['pod', 'install']
    had_pod_lock = (ios / 'Podfile.lock').exists()
    if had_pod_lock:
        pod_args.append('--deployment')
    run(pod_args, cwd=ios, timeout=900)
    require((ios / 'Podfile.lock').is_file(), 'CocoaPods lock missing after install')
    pod_hash = digest(ios / 'Podfile.lock')
    workspace = select_workspace(ios)
    listing = json.loads(run(['xcodebuild', '-list', '-json', '-workspace', str(workspace)],
                             cwd=ios, capture=True))
    scheme = select_scheme(listing, workspace)
    # Keep CocoaPods' per-configuration/per-platform product layout intact.
    # A global CONFIGURATION_BUILD_DIR overrides pod target directories while
    # Swift module-map search paths still reference DerivedData/Build/Products.
    output = work / 'derived/Build/Products' / ('Release-' + sdk)
    run(['xcodebuild', '-workspace', str(workspace), '-scheme', scheme, '-configuration', 'Release',
         '-sdk', sdk + SDK_VERSION, '-destination', 'generic/platform=iOS' +
         ('' if admitted['target'] == 'device' else ' Simulator'),
         '-derivedDataPath', str(work / 'derived'),
         'ARCHS=' + architecture, 'ONLY_ACTIVE_ARCH=YES', 'CODE_SIGNING_ALLOWED=NO',
         'CODE_SIGNING_REQUIRED=NO', 'CODE_SIGN_IDENTITY=', 'DEVELOPMENT_TEAM=', 'build'],
        cwd=ios, timeout=3600)
    report('native-compilation-complete')
    report('source-revalidation')
    revalidate()
    report('lockfile-verification')
    require(digest(source / 'pnpm-lock.yaml') == lock_hash, 'JS lockfile changed')
    require(digest(ios / 'Podfile.lock') == pod_hash, 'Native lockfile changed during build')
    report('app-discovery', output=output)
    apps = list(output.glob('*.app'))
    require(len(apps) == 1, 'Ambiguous compiled app output')
    report('bundle-metadata', app=apps[0])
    info = plistlib.loads((apps[0] / 'Info.plist').read_bytes())
    require(info.get('CFBundleIdentifier') == BUNDLE_ID, 'Compiled preview identity mismatch')
    # Expo stores update policy in Expo.plist rather than always Info.plist.
    report('expo-policy', app=apps[0])
    updates = plistlib.loads((apps[0] / 'Expo.plist').read_bytes())
    require(updates.get('EXUpdatesEnabled') is False, 'Compiled OTA updates not disabled')
    artifact = work / 'artifact'
    artifact.mkdir()
    archive = artifact / 'TNYX.app.zip'
    report('archive-packaging', app=apps[0])
    archive_hash = package_app(apps[0], archive)
    report('archive-inspection')
    inspection = inspect_app_archive(archive, admitted['target'], allow_frameworks=True,
                                     on_stage=lambda name, **details: report(name, **details))
    require(inspection['architecture'] == architecture, 'Captured architecture mismatch')
    smoke = {'status': 'NOT_RUN'}
    if simulator_smoke:
        require(admitted['target'] == 'simulator', 'Device launch not authorized')
        def simulator_error(stage, exc):
            result = {'status':'FAILED','stage':stage,
                    'errorCode':type(exc).__name__ if type(exc).__name__ in
                    ('ValueError','FileNotFoundError','OSError','TimeoutExpired','KeyError','TypeError')
                    else 'OtherError', 'functionalAcceptance':False}
            if str(exc) in ('Simulator launch receipt mismatch',
                            'Simulator process liveness mismatch'):
                result['failureReason'] = str(exc)
            outcome = getattr(run, 'last_result', None)
            if isinstance(outcome, dict):
                result['commandOutcome'] = outcome
                report(stage, commandOutcome=outcome)
            return result
        try:
            report('simulator-selection')
            devices = json.loads(run(['xcrun','simctl','list','devices','available','-j'],
                                     cwd=work,capture=True))['devices']
            candidates = [d for runtime, items in devices.items() if 'iOS-26-4' in runtime
                          for d in items if d.get('isAvailable') is True
                          and d.get('name','').startswith('iPhone')]
            if candidates:
                import uuid
                udid = str(uuid.UUID(candidates[0]['udid']))
        except Exception as exc:
            smoke = simulator_error('simulator-selection', exc)
            candidates = []
        if candidates:
            current_stage, failure = 'simulator-boot', None
            try:
                if candidates[0].get('state') != 'Booted':
                    report(current_stage)
                    run(['xcrun','simctl','boot',udid],cwd=work,timeout=120)
                report(current_stage)
                run(['xcrun','simctl','bootstatus',udid,'-b'],cwd=work,timeout=180)
                current_stage = 'simulator-install'
                report(current_stage)
                run(['xcrun','simctl','install',udid,str(apps[0])],cwd=work,timeout=120)
                current_stage = 'simulator-launch'
                report(current_stage)
                launch=run(['xcrun','simctl','launch',udid,BUNDLE_ID],cwd=work,capture=True,timeout=60)
                match = re.fullmatch(re.escape(BUNDLE_ID) + r': ([1-9][0-9]{0,9})', launch)
                require(match is not None, 'Simulator launch receipt mismatch')
                pid = int(match.group(1))
                current_stage = 'simulator-liveness'
                report(current_stage)
                time.sleep(5)
                process = run(['/bin/ps','-p',str(pid),'-o','comm='],cwd=work,capture=True,timeout=15)
                require(Path(process).name == info['CFBundleExecutable'],
                        'Simulator process liveness mismatch')
                current_stage = 'simulator-screenshot'
                report(current_stage)
                run(['xcrun','simctl','io',udid,'screenshot',str(artifact / 'simulator.png')],
                    cwd=work,timeout=30)
                screenshot = artifact / 'simulator.png'
                require(screenshot.is_file() and 8 <= screenshot.stat().st_size <= 16 * 1024**2,
                        'Invalid simulator screenshot')
                with screenshot.open('rb') as image:
                    require(image.read(8) == b'\x89PNG\r\n\x1a\n', 'Invalid simulator screenshot')
                smoke={'screenshotSha256':digest(screenshot),'status':'LAUNCHED','udid':udid,'launchReceipt':launch,
                       'processLiveness':'VERIFIED','pid':pid,'functionalAcceptance':False}
            except Exception as exc:
                failure = simulator_error(current_stage, exc)
            finally:
                try:
                    report('simulator-shutdown')
                    run(['xcrun','simctl','shutdown',udid],cwd=work,timeout=60)
                    shutdown = {'status':'SUCCEEDED'}
                except Exception as exc:
                    shutdown = {'status':'FAILED','errorCode':simulator_error(
                        'simulator-shutdown', exc)['errorCode']}
                    if failure is None:
                        failure = simulator_error('simulator-shutdown', exc)
            if failure is not None:
                smoke = failure
            smoke['shutdown'] = shutdown
        elif smoke['status'] != 'FAILED':
            smoke={'status':'PENDING','reason':'No compatible available iOS26.4 iPhone simulator device'}
    report('receipt-creation')
    shutil.copyfile(ios / 'Podfile.lock', artifact / 'Podfile.lock')
    receipt = dict(schemaVersion=1, repositoryId=1496080772, admission=admitted,
        createdAt=datetime.now(timezone.utc).isoformat(), kind='ios-' + admitted['target'] + '-unsigned',
        appArchiveSha256=archive_hash, appArchiveBytes=archive.stat().st_size,
        lockSha256=lock_hash, podLockSha256=pod_hash, podResolutionFrozen=had_pod_lock,
        toolchain=dict(xcode=version, sdk=sdk_value, architecture=architecture,
                       imageVersion=os.environ.get('ImageVersion', 'unavailable'),
                       node=run(['node', '--version'], cwd=work, capture=True),
                       ruby=run(['ruby', '--version'], cwd=work, capture=True)),
        inspection=inspection, provenanceTrust='same-disposable-runner-observation',
        simulator=smoke,
        hostileCodeSandbox=False, independentProvenance=False, signatureVerified=False,
        physicalDeviceAccepted=False)
    receipt['executorSha256'] = {name: digest(ROOT / 'scripts/native' / name)
                                for name in ('ios-build.py', 'ios_compiler.py', 'ios_contract.py')}
    (artifact / 'compiler-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    (artifact / 'SHA256SUMS').write_text(archive_hash + '  TNYX.app.zip\n')
    require(digest(archive) == archive_hash, 'Captured archive changed')
    return artifact, receipt
