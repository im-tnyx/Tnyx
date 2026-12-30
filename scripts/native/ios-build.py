"""Exact-source unsigned QA compiler CLI using Owner-approved disposable macOS."""
import argparse
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from itertools import islice

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ios_contract import build_plan, compiler_preflight, require
from ios_compiler import Commands, ROOT, compile_app, environment, digest

SAFE_FAILURE_REASONS = frozenset({
    'Compiler helper bytes changed', 'Admitted source HEAD changed',
    'JS lockfile changed', 'Native lockfile changed during build',
    'Ambiguous compiled app output', 'Compiled preview identity mismatch',
    'Compiled OTA updates not disabled', 'Missing compiled app',
    'App symlinks require separate reviewed capture', 'App special file rejected',
    'App size limit exceeded', 'App member limit exceeded', 'Empty app',
    'Compressed app size exceeds limit', 'Invalid archive inventory',
    'Unsafe archive path', 'Unexpected app root', 'Encrypted or special archive entry',
    'Nested code needs separate signature/entitlement inspection',
    'Archive size exceeds limit', 'Missing app input', 'Archive size mismatch',
    'Preview bundle identity required', 'Expected application bundle',
    'Invalid executable name', 'Truncated Mach-O',
    'Expected thin x86_64/arm64 executable; fat binaries require separate inspection',
    'Invalid Mach-O load commands', 'Truncated load command',
    'Invalid load command size', 'Invalid build version command',
    'Explicit iOS platform required', 'Device executable requires arm64',
    'Simulator/device platform mismatch', 'Embedded JavaScript required',
    'Fat nested code requires separate capture',
    'Nested library architecture/platform mismatch', 'OTA must remain disabled',
    'Expected big-endian universal Mach-O', 'Invalid universal table',
    'Invalid universal reserved field', 'Unsupported or duplicate universal architecture',
    'Invalid universal slice alignment', 'Universal slice outside file',
    'Universal slice is not thin 64-bit Mach-O', 'Overlapping universal slices',
    'Universal table and Mach-O header disagree', 'Nested library platform mismatch',
    'Required simulator architecture absent', 'Expected nested 64-bit Mach-O library',
    'Captured architecture mismatch', 'Simulator launch receipt mismatch',
    'Simulator process liveness mismatch', 'Simulator acceptance failed',
    'Captured archive changed',
})


def error_code(exc):
    return type(exc).__name__ if type(exc).__name__ in (
        'ValueError', 'FileNotFoundError', 'OSError', 'KeyError', 'TypeError',
        'TimeoutExpired', 'PermissionError', 'BadZipFile') else 'OtherError'


def output_inventory(output=None, app=None):
    """Bounded metadata only; no file contents, absolute paths or raw names."""
    result = {}
    if output is not None:
        try:
            result['appCount'] = sum(1 for _ in islice(output.glob('*.app'), 20001))
        except OSError:
            result['appCount'] = 'unavailable'
    if app is None:
        return result
    if app.is_symlink():
        result['inspection'] = 'app-root-symlink'
        return result
    try:
        counts = dict(files=0, directories=0, symlinks=0, special=0, bytes=0)
        top = []
        for child in app.iterdir():
            if len(top) == 24:
                break
            top.append(child.name if re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', child.name)
                       else '<nonstandard>')
        result['topLevelNames'] = sorted(top)
        for root, dirs, files in os.walk(app, followlinks=False):
            for name in dirs + files:
                item = Path(root) / name
                mode = item.lstat().st_mode
                kind = ('symlinks' if stat.S_ISLNK(mode) else 'directories' if stat.S_ISDIR(mode)
                        else 'files' if stat.S_ISREG(mode) else 'special')
                counts[kind] += 1
                if kind == 'files':
                    counts['bytes'] = min(counts['bytes'] + item.stat().st_size, 1024**3 + 1)
                if sum(counts[k] for k in ('files', 'directories', 'symlinks', 'special')) > 20000:
                    counts['truncated'] = True
                    break
            if counts.get('truncated'):
                break
        result['entries'] = counts
        for name, key, field in (('Info.plist', 'bundleId', 'CFBundleIdentifier'),
                                 ('Info.plist', 'packageType', 'CFBundlePackageType'),
                                 ('Expo.plist', 'updatesEnabled', 'EXUpdatesEnabled')):
            path = app / name
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024**2:
                value = plistlib.loads(path.read_bytes()).get(field)
                expected = {'bundleId':'dev.tnyx.preview', 'packageType':'APPL',
                            'updatesEnabled':False}[key]
                result[key] = 'expected' if value == expected and type(value) == type(expected) else 'other'
            else:
                result[key] = 'missing-or-oversize'
        info_path = app / 'Info.plist'
        if not info_path.is_file() or info_path.is_symlink() or info_path.stat().st_size > 1024**2:
            return result
        info = plistlib.loads(info_path.read_bytes())
        executable = info.get('CFBundleExecutable')
        if isinstance(executable, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', executable):
            path = app / executable
            if path.is_file() and not path.is_symlink():
                with path.open('rb') as binary:
                    result['executableMagic'] = binary.read(4).hex()
        js = app / 'main.jsbundle'
        result['embeddedJsBytes'] = js.stat().st_size if js.is_file() and not js.is_symlink() else 0
    except (OSError, ValueError, TypeError, KeyError, plistlib.InvalidFileException):
        result['inspection'] = 'unavailable'
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('plan', 'preflight', 'build'))
    parser.add_argument('--admission', type=Path, required=True)
    args = parser.parse_args()
    admitted = json.loads(args.admission.read_text(encoding='utf-8-sig'))
    plan = build_plan(admitted)
    if args.operation == 'plan':
        print(json.dumps(plan, indent=2))
        return
    compiler_preflight(platform.system(), accepted_route=True)
    if admitted.get('executionMode') == 'reviewed-pr-ci':
        require(os.environ.get('GITHUB_EVENT_NAME') == 'pull_request', 'Ordinary PR CI required')
    else:
        require(os.environ.get('GITHUB_SHA') == admitted['base'], 'Trusted workflow mismatch')
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
            == admitted['trustedWorkflowRevision'], 'Trusted helper checkout mismatch')
    if args.operation == 'preflight':
        return
    temporary = Path(os.environ['RUNNER_TEMP']).resolve()
    work = Path(tempfile.mkdtemp(prefix='tnyx-ios-', dir=temporary))
    home, scratch = work / 'home', work / 'tmp'
    home.mkdir(mode=0o700)
    scratch.mkdir(mode=0o700)
    commands = Commands(environment(home, scratch, os.environ['PATH']), work / 'logs')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write(f'logs_dir={work / "logs"}\n')
    helpers = {name: digest(ROOT / 'scripts/native' / name)
               for name in ('ios-build.py', 'ios_compiler.py', 'ios_contract.py')}

    def revalidate():
        require(all(digest(ROOT / 'scripts/native' / name) == expected
                    for name, expected in helpers.items()), 'Compiler helper bytes changed')
        require(commands(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'],
                         cwd=work / 'source', capture=True) == admitted['head'],
                'Admitted source HEAD changed')

    diagnostic = {'schemaVersion': 1, 'sourceSha': admitted['head'],
                  'runId': admitted['runId'], 'stage': 'compiler-start',
                  'nativeCompilation': 'unverified', 'appCapture': 'unverified',
                  'simulatorLaunch': 'unverified'}
    def save():
        path = work / 'logs' / 'stage-diagnostic.json'
        pending = path.with_suffix('.tmp')
        pending.write_text(json.dumps(diagnostic, sort_keys=True) + '\n')
        pending.replace(path)

    def report(stage, **details):
        diagnostic['stage'] = stage
        outcome = details.get('commandOutcome')
        if isinstance(outcome, dict):
            diagnostic['commandOutcome'] = {key: outcome[key] for key in
                ('index', 'returnCode', 'durationMs', 'outputBytes', 'stopReason')
                if key in outcome}
        if stage == 'native-compilation-complete':
            diagnostic['nativeCompilation'] = 'completed'
        if stage in ('app-discovery', 'bundle-metadata', 'expo-policy', 'archive-packaging'):
            diagnostic['inventory'] = output_inventory(**details)
        if stage == 'macho-framework-inspection' and 'member' in details:
            member = details['member']
            parts = member.split('/') if isinstance(member, str) else []
            safe_member = (member if len(member) <= 256 and 1 <= len(parts) <= 8
                           and all(re.fullmatch(r'[A-Za-z0-9_.@+-]{1,80}', part)
                                   and part not in ('.', '..') for part in parts)
                           else '<nonstandard>')
            diagnostic['nestedBinary'] = {
                'member': safe_member,
                'fileType': details['fileType'] if details.get('fileType') in
                    ('framework', 'dylib', 'unclassified') else 'unclassified',
                'magic': details['magic'] if details.get('magic') in
                    ('cafebabe', 'cafebabf', 'cffaedfe', 'bebafeca', 'bfbafeca') else 'other',
                'architecture': details.get('architecture') if details.get('architecture') in
                    ('arm64', 'x86_64') else 'unavailable',
                'platform': details.get('platform') if details.get('platform') in
                    ('simulator', 'device') else 'unavailable',
            }
        save()

    def fail(exc, stage=None):
        diagnostic['failure'] = {'stage': stage or diagnostic['stage'],
                                 'category': error_code(exc),
                                 'reason': str(exc) if type(exc) is ValueError and
                                 str(exc) in SAFE_FAILURE_REASONS else 'redacted'}
        save()
        print(f'iOS stage failed: {diagnostic["failure"]["stage"]} '
              f'({diagnostic["failure"]["category"]}); see bounded diagnostic artifact.',
              file=sys.stderr)

    artifact = receipt = original_error = launch_error = None
    try:
        artifact, receipt = compile_app(admitted, work, run=commands, revalidate=revalidate,
            simulator_smoke=admitted.get('executionMode') == 'reviewed-pr-ci' and admitted['target'] == 'simulator', report=report)
        diagnostic['nativeCompilation'] = 'completed'
        diagnostic['appCapture'] = 'verified-unsigned-candidate'
        diagnostic['simulatorLaunch'] = receipt['simulator']['status']
        save()
        if receipt['simulator']['status'] == 'FAILED':
            launch_error = ValueError('Simulator acceptance failed')
            original_error = launch_error
            fail(launch_error, receipt['simulator']['stage'])
    except Exception as exc:
        original_error = exc
        fail(exc)
    cleanup_error = None
    try:
        report('cleanup')
        for name in ('source', 'derived', 'products', 'home', 'tmp', 'tools'):
            item = work / name
            if item.is_symlink():
                item.unlink()
            elif item.exists():
                shutil.rmtree(item)
    except Exception as exc:
        cleanup_error = exc
        if original_error is None:
            fail(exc, 'cleanup')
        else:
            diagnostic['cleanupErrorCategory'] = error_code(exc)
            save()
    if cleanup_error is not None:
        raise original_error if original_error is not None else cleanup_error
    output = os.environ.get('GITHUB_OUTPUT') if original_error is None or launch_error is not None else None
    if output and artifact is not None:
        with open(output, 'a') as stream:
            stream.write(f'artifact_dir={artifact}\narchive_sha256={receipt["appArchiveSha256"]}\n')
    if original_error is not None:
        raise original_error
    print('Unsigned iOS app captured; simulator result in receipt')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('iOS job failed; see bounded stage diagnostics.', file=sys.stderr)
        sys.exit(1)
