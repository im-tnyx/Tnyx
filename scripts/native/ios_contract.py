"""Credential-free iOS planning/inspection. No Apple authentication or code execution."""
import hashlib
from pathlib import PurePosixPath
import plistlib
import re
import stat
import struct
import zipfile
from datetime import datetime

BUNDLE_ID = 'dev.tnyx.preview'
MAX_FILE = 256 * 1024 * 1024
MAX_TOTAL = 1024 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def build_plan(admission):
    """Descriptive unsigned build plan; ios_compiler executes the admitted source."""
    require(admission.get('platform') == 'ios' and admission.get('target') in ('simulator', 'device'),
            'Invalid iOS target')
    for key in ('head', 'base', 'trustedWorkflowRevision'):
        require(re.fullmatch('[a-f0-9]{40}', admission.get(key, '')) is not None, 'Invalid revision')
    candidate = admission.get('executionMode') == 'reviewed-pr-ci'
    if candidate:
        require(admission['trustedWorkflowRevision'] == admission['head']
                and admission.get('source') == 'pr' and admission.get('prNumber') == '3'
                and admission['target'] == 'simulator', 'Candidate CI cannot authorize signing/device')
    else:
        require(admission['trustedWorkflowRevision'] == admission['base'], 'Executor must be trusted main')
    require(re.fullmatch('[1-9][0-9]{0,15}', admission.get('runId', '')) is not None
            and type(admission.get('runAttempt')) is int and admission['runAttempt'] == 1,
            'Invalid run identity')
    require(admission.get('source') in ('main', 'pr'), 'Invalid source mode')
    if admission['source'] == 'main':
        require(admission['head'] == admission['base'] and admission.get('prNumber') == '',
                'Main source mismatch')
    else:
        require(re.fullmatch('[1-9][0-9]*', admission.get('prNumber', '')) is not None
                and admission['head'] != admission['base'], 'Invalid PR selection')
    device = admission['target'] == 'device'
    require(admission.get('signing') == ('persistent-test' if device else 'ephemeral'), 'Wrong signing mode')
    require(not device or admission['source'] == 'main', 'Device signing requires main')
    sdk = 'iphoneos' if device else 'iphonesimulator'
    return {
        'schemaVersion': 1, 'admission': admission, 'bundleIdentifier': BUNDLE_ID,
        'artifactKind': 'ios-device-signing-input' if device else 'ios-simulator-app',
        'executionEnabled': False, 'compilerIsolation': 'disposable-hosted-job',
        'hostileCodeSandbox': False,
        'environment': {'TNYX_APP_VARIANT': 'qa', 'CI': '1', 'EXPO_NO_DOTENV': '1',
                        'EXPO_NO_TELEMETRY': '1'},
        'requiredToolchainPins': {'runner': 'macos-26', 'Xcode': '26.4.1 / 17E202',
                                 'SDK': '26.4', 'Node': '24.22.3', 'pnpm': '10.34.10',
                                 'CocoaPods': '1.17.0'},
        'commandsInsideAcceptedCompilerBoundary': [
            ['pnpm', 'install', '--frozen-lockfile', '--ignore-scripts'],
            ['pnpm', '--filter', '@tnyx/mobile', 'exec', 'expo', 'prebuild',
             '--platform', 'ios', '--no-install'],
            ['pod', 'install'],
            ['xcodebuild', '-workspace', '<discovered workspace>', '-scheme', '<discovered scheme>',
             '-configuration', 'Release', '-sdk', sdk, '-destination', 'generic/platform=iOS' +
             ('' if device else ' Simulator'), 'CODE_SIGNING_ALLOWED=NO', 'CODE_SIGNING_REQUIRED=NO',
             'build'],
        ],
        'prerequisites': ['exact reviewed source and Owner-approved disposable runner risk',
                          'capture generated Podfile.lock; first Pod resolution is not frozen',
                          'separate artifact-service/run verification before any later signing'],
        'embeddedJavaScriptRequired': True, 'otaEnabled': False,
        'deviceAccepted': False, 'nativeCompilationAccepted': False,
    }


def compiler_preflight(system, *, accepted_route=False):
    require(system == 'Darwin', 'macOS/Xcode runtime required')
    require(accepted_route is True, 'Explicit disposable hosted macOS risk acceptance required')


def macho_platforms(data, *, library=False):
    """Parse bounded little-endian 64-bit Mach-O LC_BUILD_VERSION commands."""
    require(len(data) >= 32, 'Truncated Mach-O')
    magic, cpu, _, filetype, count, size, _, _ = struct.unpack_from('<8I', data)
    require(magic == 0xfeedfacf and cpu in (0x1000007, 0x100000c)
            and filetype in ((6, 8) if library else (2,)),
            'Expected thin x86_64/arm64 executable; fat binaries require separate inspection')
    require(0 < count <= 4096 and 32 + size <= len(data), 'Invalid Mach-O load commands')
    offset, platforms = 32, []
    for _ in range(count):
        require(offset + 8 <= 32 + size, 'Truncated load command')
        command, length = struct.unpack_from('<2I', data, offset)
        require(length >= 8 and length % 4 == 0 and offset + length <= 32 + size,
                'Invalid load command size')
        if command == 0x32:
            require(length >= 24, 'Invalid build version command')
            platforms.append(struct.unpack_from('<I', data, offset + 8)[0])
        offset += length
    require(offset == 32 + size and len(platforms) == 1 and platforms[0] in (2, 7),
            'Explicit iOS platform required')
    require(platforms[0] != 2 or cpu == 0x100000c, 'Device executable requires arm64')
    return {'architecture': 'arm64' if cpu == 0x100000c else 'x86_64',
            'target': 'device' if platforms[0] == 2 else 'simulator'}


def inspect_app_archive(path, target, *, allow_frameworks=False,
                        on_stage=lambda stage: None):
    """Inspect data without extraction or execution; not a signature verifier."""
    require(target in ('simulator', 'device'), 'Invalid target')
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(0 < len(entries) <= 20000, 'Invalid archive inventory')
        names, folded_names, total = {}, set(), 0
        for item in entries:
            name, mode = item.filename, item.external_attr >> 16
            parts = PurePosixPath(name).parts
            require(name == item.orig_filename and name and '\\' not in name and not name.startswith('/')
                    and all(p not in ('..', '.', '') for p in name.rstrip('/').split('/'))
                    and name.casefold() not in folded_names
                    and not any(ord(c) < 32 for c in name), 'Unsafe archive path')
            require(len(parts) >= 2 and parts[:2] == ('Payload', 'TNYX.app'), 'Unexpected app root')
            require(not item.flag_bits & 1 and (stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR)),
                    'Encrypted or special archive entry')
            require(not any(p.endswith(('.appex', '.app')) or
                           (p.endswith('.framework') and not allow_frameworks) for p in parts[2:]),
                    'Nested code needs separate signature/entitlement inspection')
            total += item.file_size
            require(item.file_size <= MAX_FILE and total <= MAX_TOTAL, 'Archive size exceeds limit')
            names[name] = item
            folded_names.add(name.casefold())
        def read(name, limit=MAX_FILE):
            item = names.get('Payload/TNYX.app/' + name)
            require(item is not None and not item.is_dir() and item.file_size <= limit, 'Missing app input')
            data = archive.read(item)
            require(len(data) == item.file_size, 'Archive size mismatch')
            return data
        info = plistlib.loads(read('Info.plist', 1024 * 1024))
        require(info.get('CFBundleIdentifier') == BUNDLE_ID, 'Preview bundle identity required')
        require(info.get('CFBundlePackageType') == 'APPL', 'Expected application bundle')
        executable = info.get('CFBundleExecutable')
        require(isinstance(executable, str) and re.fullmatch('[A-Za-z0-9_-]{1,80}', executable),
                'Invalid executable name')
        on_stage('macho-framework-inspection')
        binary = macho_platforms(read(executable))
        require(binary['target'] == target, 'Simulator/device platform mismatch')
        on_stage('embedded-javascript-inspection')
        require(len(read('main.jsbundle')) > 0, 'Embedded JavaScript required')
        if allow_frameworks:
            on_stage('macho-framework-inspection')
            for name, entry in names.items():
                if entry.is_dir() or name == 'Payload/TNYX.app/' + executable:
                    continue
                with archive.open(entry) as stream:
                    magic = stream.read(4)
                require(magic not in (b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca',
                                      b'\xca\xfe\xba\xbf', b'\xbf\xba\xfe\xca'),
                        'Fat nested code requires separate capture')
                if magic == b'\xcf\xfa\xed\xfe':
                    nested = macho_platforms(archive.read(entry), library=True)
                    require(nested == binary, 'Nested library architecture/platform mismatch')
        if 'EXUpdatesEnabled' in info:
            require(info['EXUpdatesEnabled'] is False, 'OTA must remain disabled')
        return {**binary, 'bundleIdentifier': BUNDLE_ID, 'embeddedJavaScript': True,
                'entryCount': len(entries), 'signatureVerified': False,
                'deviceAccepted': False}


def validate_apple_metadata(profile, certificate, *, team, fingerprint, now):
    """Decoded fixtures only. CMS/certificate cryptographic validation is separate."""
    require(re.fullmatch('[A-Z0-9]{10}', team or '') is not None and sha(fingerprint), 'Invalid signing pins')
    require(certificate.get('teamId') == team and certificate.get('sha256') == fingerprint,
            'Certificate pin mismatch')
    require(profile.get('TeamIdentifier') == [team] and profile.get('UUID')
            and re.fullmatch('[A-Fa-f0-9-]{36}', profile['UUID']) is not None, 'Profile identity mismatch')
    require(profile.get('ProvisionsAllDevices') is not True
            and isinstance(profile.get('ProvisionedDevices'), list) and profile['ProvisionedDevices'],
            'Registered physical devices required; enterprise/App Store not supported')
    require(all(isinstance(x, str) and re.fullmatch('[A-Fa-f0-9-]{20,40}', x)
                for x in profile['ProvisionedDevices']), 'Invalid provisioned device')
    for record, key in ((profile, 'ExpirationDate'), (certificate, 'notAfter')):
        expiry = datetime.fromisoformat(record.get(key, '').replace('Z', '+00:00'))
        require(expiry.tzinfo is not None and expiry > now, 'Expired signing material')
    certs = profile.get('DeveloperCertificatesSha256')
    require(isinstance(certs, list) and fingerprint in certs, 'Certificate absent from profile')
    ent = profile.get('Entitlements', {})
    require(ent.get('application-identifier') == team + '.' + BUNDLE_ID
            and ent.get('com.apple.developer.team-identifier') == team,
            'Profile must explicitly permit preview identity')
    require(type(ent.get('get-task-allow')) is bool, 'Explicit development/ad-hoc entitlement required')
    # Do not inherit profile permissions into the app. This fixed minimal set is
    # the only planned signing entitlement set. Unsupported capabilities fail.
    require(set(ent) <= {'application-identifier', 'com.apple.developer.team-identifier',
                         'get-task-allow', 'keychain-access-groups'}, 'Unsupported profile capability')
    groups = ent.get('keychain-access-groups', [team + '.' + BUNDLE_ID])
    require(groups == [team + '.' + BUNDLE_ID], 'Wildcard keychain sharing not supported')
    return {key: ent[key] for key in ('application-identifier',
            'com.apple.developer.team-identifier', 'get-task-allow')}
