"""Trusted-main QA signing. No application code, package scripts or PR inputs execute here."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from ios_contract import BUNDLE_ID, build_plan, inspect_app_archive, require, sha, validate_apple_metadata

REPO = 'im-tnyx/Tnyx'
WORKFLOW = '.github/workflows/mobile-qa-build.yml'
MAX_ARCHIVE = 1024**3


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def command(args, *, data=None):
    # Tools receive no GitHub token, certificate password or other inherited secrets.
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'TMPDIR', 'LANG', 'DEVELOPER_DIR') if k in os.environ}
    result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env, timeout=120, check=False)
    require(result.returncode == 0 and len(result.stdout) <= 4 * 1024**2
            and len(result.stderr) <= 4 * 1024**2, 'Apple tool command failed')
    return result.stdout


def api(endpoint):
    return json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/{endpoint}'],
        timeout=30, stderr=subprocess.DEVNULL))


def configuration(env):
    require(env.get('IOS_SIGNING_ENABLED') == 'true', 'iOS signing disabled')
    pins = dict(enabled=True, teamId=env.get('IOS_TEAM_ID'),
                certificateSha256=env.get('IOS_CERTIFICATE_SHA256'), profileUuid=env.get('IOS_PROFILE_UUID'))
    require(re.fullmatch('[A-Z0-9]{10}', pins['teamId'] or '') is not None
            and sha(pins['certificateSha256'])
            and re.fullmatch('[a-fA-F0-9-]{36}', pins['profileUuid'] or '') is not None
            and env.get('IOS_BUNDLE_ID') == BUNDLE_ID
            and re.fullmatch('[a-fA-F0-9-]{20,40}', env.get('IOS_DEVICE_UDID', '')) is not None,
            'Invalid protected iOS configuration')
    return pins


def trusted_context(env, admission, service, get=api):
    require(build_plan(admission)['artifactKind'] == 'ios-device-signing-input'
            and admission['source'] == 'main' and admission['head'] == admission['base']
            and admission['trustedWorkflowRevision'] == admission['base']
            and env.get('GITHUB_REPOSITORY') == REPO and env.get('GITHUB_REPOSITORY_ID') == '1496080772'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_REF') == 'refs/heads/main'
            and env.get('GITHUB_SHA') == admission['base']
            and env.get('GITHUB_WORKFLOW_SHA') == admission['base']
            and env.get('GITHUB_WORKFLOW_REF') == f'{REPO}/{WORKFLOW}@refs/heads/main'
            and env.get('GITHUB_ACTOR') == 'im-tnyx' and env.get('GITHUB_TRIGGERING_ACTOR') == 'im-tnyx'
            and env.get('GITHUB_RUN_ID') == admission['runId'] and env.get('GITHUB_RUN_ATTEMPT') == '1',
            'Trusted main signing dispatch required')
    require(get('git/ref/heads/main')['object']['sha'] == admission['base'], 'Main moved')
    run = get('actions/runs/' + admission['runId'])
    require(run['repository']['id'] == 1496080772 and run['head_sha'] == admission['base']
            and run['id'] == int(admission['runId']) and run['head_branch'] == 'main' and run['path'] == WORKFLOW
            and run['event'] == 'workflow_dispatch' and run['run_attempt'] == 1
            and run['actor']['id'] == 271889561 and run['triggering_actor']['id'] == 271889561,
            'Signing run identity mismatch')
    jobs = get(f'actions/runs/{admission["runId"]}/jobs?per_page=100')['jobs']
    require(any(j['name'] == 'ios-compile' and j['conclusion'] == 'success' for j in jobs),
            'Successful trusted compiler job required')
    require(type(service.get('id')) is int and service['id'] > 0 and sha(service.get('receiptSha256')),
            'Artifact binding missing')
    # upload-artifact emits hex; REST and archive verification use the algorithm prefix.
    expected_digest = service['digest']
    if sha(expected_digest):
        expected_digest = 'sha256:' + expected_digest
    meta = get(f'actions/artifacts/{service["id"]}')
    require(meta['id'] == service['id'] and not meta['expired']
            and meta['name'] == f'TNYX-iOS-device-unsigned-{admission["runId"]}-1'
            and meta['workflow_run']['id'] == int(admission['runId'])
            and meta['workflow_run']['repository_id'] == 1496080772
            and meta['workflow_run']['head_repository_id'] == 1496080772
            and meta['workflow_run']['head_sha'] == admission['base']
            and meta['workflow_run']['head_branch'] == 'main'
            and meta['digest'] == expected_digest
            and re.fullmatch('sha256:[0-9a-f]{64}', meta['digest']) is not None
            and 0 < meta['size_in_bytes'] <= MAX_ARCHIVE, 'Artifact service identity mismatch')
    return meta


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(meta, destination):
    request = urllib.request.Request(f'https://api.github.com/repos/{REPO}/actions/artifacts/{meta["id"]}/zip',
        headers={'Authorization': 'Bearer ' + os.environ['GH_TOKEN'], 'Accept': 'application/vnd.github+json'})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=30):
            raise ValueError('Expected artifact redirect')
    except urllib.error.HTTPError as error:
        require(error.code == 302, 'Artifact unavailable')
        location = error.headers.get('Location', '')
    url = urllib.parse.urlparse(location)
    require(url.scheme == 'https' and url.port in (None, 443) and not url.username
            and (url.hostname or '').endswith(('.blob.core.windows.net', '.githubusercontent.com')),
            'Unexpected artifact destination')
    count, deadline = 0, time.monotonic() + 180
    # Do not forward GitHub authentication to artifact storage.
    with opener.open(location, timeout=30) as source, destination.open('xb') as output:
        while block := source.read(1024**2):
            count += len(block)
            require(count <= meta['size_in_bytes'] and time.monotonic() < deadline, 'Download bounds exceeded')
            output.write(block)
    require(count == meta['size_in_bytes'] and digest(destination) == meta['digest'][7:], 'Artifact digest mismatch')


def unpack_bundle(archive, work, admission, receipt_hash):
    allowed = {'compiler-receipt.json', 'Podfile.lock', 'SHA256SUMS', 'TNYX.app.zip'}
    with zipfile.ZipFile(archive) as z:
        require(len(z.infolist()) == 4 and set(z.namelist()) == allowed, 'Unexpected artifact inventory')
        for item in z.infolist():
            require(not item.flag_bits & 1 and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                    and 0 < item.file_size <= (MAX_ARCHIVE if item.filename.endswith('.zip') else 1024**2),
                    'Unsafe artifact entry')
            with z.open(item) as source, (work / item.filename).open('xb') as target:
                shutil.copyfileobj(source, target, 1024**2)
    require(digest(work / 'compiler-receipt.json') == receipt_hash, 'Trusted receipt digest mismatch')
    receipt = json.loads((work / 'compiler-receipt.json').read_text())
    require(receipt['repositoryId'] == 1496080772 and receipt['admission'] == admission
            and receipt['kind'] == 'ios-device-unsigned'
            and receipt['appArchiveSha256'] == digest(work / 'TNYX.app.zip')
            and receipt['appArchiveBytes'] == (work / 'TNYX.app.zip').stat().st_size,
            'Compiler source or archive binding mismatch')
    root = Path(__file__).resolve().parent
    require(receipt['executorSha256'] == {name: digest(root / name) for name in
            ('ios-build.py', 'ios_compiler.py', 'ios_contract.py')}, 'Compiler executor mismatch')
    require((work / 'SHA256SUMS').read_text() == receipt['appArchiveSha256'] + '  TNYX.app.zip\n'
            and digest(work / 'Podfile.lock') == receipt['podLockSha256'], 'Compiler checksum mismatch')
    inspect_app_archive(work / 'TNYX.app.zip', 'device', allow_frameworks=True)
    extract_app(work / 'TNYX.app.zip', work)
    return receipt


def extract_app(archive, destination):
    inspect_app_archive(archive, 'device', allow_frameworks=True)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            path = destination / entry.filename
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(entry) as source, path.open('xb') as target:
                    shutil.copyfileobj(source, target, 1024**2)
                path.chmod(0o755 if entry.external_attr >> 16 & 0o111 else 0o644)


def verify_material(work, env, pins, run=command):
    for name, key in (('identity.p12', 'IOS_CERTIFICATE_P12_BASE64'), ('profile.mobileprovision', 'IOS_PROFILE_BASE64')):
        data = base64.b64decode(env.get(key, ''), validate=True)
        require(0 < len(data) <= 4 * 1024**2, 'Missing signing material')
        (work / name).write_bytes(data)
        (work / name).chmod(0o600)
    roots = run(['/usr/bin/security', 'find-certificate', '-a', '-p', '-c', 'Apple Root CA',
                 '/System/Library/Keychains/SystemRootCertificates.keychain'])
    require(b'BEGIN CERTIFICATE' in roots, 'Apple trust anchors unavailable')
    (work / 'roots.pem').write_bytes(roots)
    run(['/usr/bin/openssl', 'smime', '-verify', '-inform', 'DER', '-in', str(work / 'profile.mobileprovision'),
         '-CAfile', str(work / 'roots.pem'), '-purpose', 'any', '-signer', str(work / 'profile-signer.pem'),
         '-out', str(work / 'profile.plist')])
    signer = work / 'profile-signer.pem'
    require(signer.read_bytes().count(b'BEGIN CERTIFICATE') == 1, 'One Apple profile signer required')
    subject = run(['/usr/bin/openssl', 'x509', '-in', str(signer), '-noout', '-subject', '-issuer',
                   '-nameopt', 'RFC2253']).decode()
    require(re.search(r'(?:^|[,=])CN=Apple iPhone OS Provisioning Profile Signing(?:,|\n|$)', subject)
            or re.search(r'subject=\s*CN=Apple iPhone OS Provisioning Profile Signing(?:,|\n|$)', subject),
            'Not an Apple provisioning profile signer')
    require('CN=Apple iPhone Certification Authority' in subject, 'Unexpected profile issuer')
    profile = plistlib.loads((work / 'profile.plist').read_bytes())
    require(isinstance(profile.get('DeveloperCertificates'), list), 'Profile certificates missing')
    certs = profile['DeveloperCertificates']
    selected = [c for c in certs if hashlib.sha256(c).hexdigest() == pins['certificateSha256']]
    require(len(selected) == 1, 'Certificate absent from profile')
    cert = work / 'distribution.cer'
    cert.write_bytes(selected[0])
    run(['/usr/bin/security', 'verify-cert', '-c', str(cert), '-p', 'codeSign'])
    run(['/usr/bin/openssl', 'x509', '-inform', 'DER', '-in', str(cert), '-checkend', '0', '-noout'])
    details = run(['/usr/bin/openssl', 'x509', '-inform', 'DER', '-in', str(cert), '-noout',
                   '-subject', '-enddate', '-nameopt', 'RFC2253']).decode()
    require(re.search(r'(?:^|,)OU=' + pins['teamId'] + r'(?:,|\n|$)', details) is not None,
            'Certificate Team ID mismatch')
    profile['DeveloperCertificatesSha256'] = [hashlib.sha256(c).hexdigest() for c in certs]
    require(isinstance(profile.get('ExpirationDate'), datetime), 'Profile expiry missing')
    profile['ExpirationDate'] = profile['ExpirationDate'].replace(tzinfo=timezone.utc).isoformat()
    expiry = re.search(r'notAfter=(.+)', details)
    require(expiry is not None, 'Certificate expiry missing')
    certificate = dict(teamId=pins['teamId'], sha256=pins['certificateSha256'], notAfter=
        datetime.strptime(expiry.group(1).strip(), '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc).isoformat())
    # A profile may grant TEAM.*; generate only this application's exact grant.
    ent_profile = dict(profile, Entitlements=dict(profile.get('Entitlements', {})))
    if ent_profile['Entitlements'].get('keychain-access-groups') == [pins['teamId'] + '.*']:
        ent_profile['Entitlements']['keychain-access-groups'] = [pins['teamId'] + '.' + BUNDLE_ID]
    ent = validate_apple_metadata(ent_profile, certificate, team=pins['teamId'],
        fingerprint=pins['certificateSha256'], now=datetime.now(timezone.utc))
    require(profile['UUID'] == pins['profileUuid'] and env['IOS_DEVICE_UDID'] in profile['ProvisionedDevices']
            and ent['get-task-allow'] is False, 'Ad Hoc profile or registered device mismatch')
    return ent


def sign_app(work, entitlements, env, pins, run=command):
    app = work / 'Payload/TNYX.app'
    keychain = work / 'qa-signing.keychain-db'
    original = shlex.split(run(['/usr/bin/security', 'list-keychains', '-d', 'user']).decode())
    require(original, 'Keychain search list unavailable')
    original_default = shlex.split(run(['/usr/bin/security', 'default-keychain', '-d', 'user']).decode())
    require(len(original_default) == 1, 'Default keychain unavailable')
    password = secrets.token_urlsafe(32)
    ent_file = work / 'entitlements.plist'
    ent_file.write_bytes(plistlib.dumps(entitlements))
    created = False
    try:
        # Mark before creation so partial command failure still attempts deletion.
        created = True
        run(['/usr/bin/security', 'create-keychain', '-p', password, str(keychain)])
        run(['/usr/bin/security', 'set-keychain-settings', '-lut', '600', str(keychain)])
        run(['/usr/bin/security', 'unlock-keychain', '-p', password, str(keychain)])
        run(['/usr/bin/security', 'list-keychains', '-d', 'user', '-s', str(keychain), *original])
        run(['/usr/bin/security', 'import', str(work / 'identity.p12'), '-k', str(keychain), '-P',
             env['IOS_CERTIFICATE_PASSWORD'], '-T', '/usr/bin/codesign'])
        run(['/usr/bin/security', 'set-key-partition-list', '-S', 'apple-tool:,apple:,codesign:',
             '-s', '-k', password, str(keychain)])
        identities = run(['/usr/bin/security', 'find-identity', '-v', '-p', 'codesigning', str(keychain)]).decode()
        found = re.findall(r'\) ([A-Fa-f0-9]{40}) "', identities)
        require(len(found) == 1, 'Exactly one valid signing identity required')
        # SHA-1 here is the Apple keychain identity selector, never a security pin.
        identity = found[0]
        require(identity.lower() == hashlib.sha1((work / 'distribution.cer').read_bytes()).hexdigest(),
                'Imported private key does not match pinned identity')
        exported = run(['/usr/bin/security', 'find-certificate', '-a', '-p', str(keychain)])
        pems = re.findall(b'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', exported, re.S)
        require(any(hashlib.sha256(base64.b64decode(b''.join(p.splitlines()[1:-1]))).hexdigest()
                    == pins['certificateSha256'] for p in pems), 'Imported certificate pin mismatch')
        shutil.copyfile(work / 'profile.mobileprovision', app / 'embedded.mobileprovision')
        targets = sorted([p for p in app.rglob('*') if p.suffix in ('.framework', '.dylib')],
                         key=lambda p: (-len(p.parts), str(p)))
        for target in targets + [app]:
            args = ['/usr/bin/codesign', '--force', '--sign', identity, '--keychain', str(keychain), '--timestamp=none']
            if target == app:
                args += ['--entitlements', str(ent_file), '--generate-entitlement-der']
            run(args + [str(target)])
        for target in targets + [app]:
            run(['/usr/bin/codesign', '--verify', '--strict', '--verbose=2', str(target)])
            prefix = work / ('verified-' + secrets.token_hex(6))
            run(['/usr/bin/codesign', '-d', '--extract-certificates', str(prefix), str(target)])
            require(digest(Path(str(prefix) + '0')) == pins['certificateSha256'], 'Signed certificate mismatch')
        actual = plistlib.loads(run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(app)]))
        require(actual == entitlements, 'Signed entitlements mismatch')
        require(digest(app / 'embedded.mobileprovision') == digest(work / 'profile.mobileprovision'),
                'Embedded profile mismatch')
    finally:
        errors = []
        for args in (['/usr/bin/security', 'default-keychain', '-d', 'user', '-s', original_default[0]],
                     ['/usr/bin/security', 'list-keychains', '-d', 'user', '-s', *original],
                     ['/usr/bin/security', 'delete-keychain', str(keychain)] if created else None):
            if args:
                try:
                    run(args)
                except Exception:
                    errors.append('cleanup')
        require(not errors and not keychain.exists()
                and shlex.split(run(['/usr/bin/security', 'list-keychains', '-d', 'user']).decode()) == original
                and shlex.split(run(['/usr/bin/security', 'default-keychain', '-d', 'user']).decode()) == original_default,
                'Signing keychain cleanup failed')


def execute(env):
    require(os.uname().sysname == 'Darwin', 'macOS signing required')
    pins = configuration(env)
    admission = json.loads(env['IOS_ADMISSION'])
    service = dict(id=int(env['IOS_ARTIFACT_ID']), digest=env['IOS_ARTIFACT_DIGEST'],
                   receiptSha256=env['IOS_RECEIPT_SHA256'])
    meta = trusted_context(env, admission, service)
    require(command(['/usr/bin/git', 'rev-parse', 'HEAD']).decode().strip() == admission['base'], 'Checkout mismatch')
    output = Path(env['RUNNER_TEMP']) / 'tnyx-ios-signed'
    require(not output.exists(), 'Final output already exists')
    with tempfile.TemporaryDirectory(prefix='tnyx-ios-sign-', dir=env['RUNNER_TEMP']) as directory:
        work = Path(directory)
        work.chmod(0o700)
        download(meta, work / 'artifact.zip')
        receipt = unpack_bundle(work / 'artifact.zip', work, admission, service['receiptSha256'])
        entitlements = verify_material(work, env, pins)
        trusted_context(env, admission, service)  # Freshness immediately before key import.
        sign_app(work, entitlements, env, pins)
        # No credential or keychain file is copied to the deliverable directory.
        ipa = work / 'TNYX-QA.ipa'
        with zipfile.ZipFile(ipa, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted((work / 'Payload').rglob('*')):
                if path.is_file():
                    z.write(path, path.relative_to(work).as_posix())
        inspect_app_archive(ipa, 'device', allow_frameworks=True)
        trusted_context(env, admission, service)
        final = dict(schemaVersion=1, sourceSha=admission['head'], runId=admission['runId'], runAttempt=1,
            workflowRevision=admission['base'], inputArtifactId=meta['id'], inputArtifactDigest=meta['digest'],
            inputReceiptSha256=service['receiptSha256'], inputAppSha256=receipt['appArchiveSha256'],
            ipaSha256=digest(ipa), ipaBytes=ipa.stat().st_size, bundleIdentifier=BUNDLE_ID,
            certificateSha256=pins['certificateSha256'], profileUuid=pins['profileUuid'],
            cmsVerified=True, signatureVerified=True, registeredDeviceEligible=True,
            keychainCleanupVerified=True, physicalDeviceAccepted=False)
        # Publish only after TemporaryDirectory has removed credentials below.
        staging = Path(env['RUNNER_TEMP']) / ('tnyx-ipa-' + secrets.token_hex(8))
        staging.mkdir(mode=0o700)
        shutil.copyfile(ipa, staging / ipa.name)
        (staging / 'signing-receipt.json').write_text(json.dumps(final, indent=2) + '\n')
        (staging / 'SHA256SUMS').write_text(final['ipaSha256'] + '  TNYX-QA.ipa\n')
    staging.rename(output)
    with open(env['GITHUB_OUTPUT'], 'a') as stream:
        stream.write(f'artifact_dir={output}\n')
