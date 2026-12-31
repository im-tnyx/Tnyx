"""Trusted-main-only native Actions integration. Never executes application code on host."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_contract as contract
from docker_lifecycle import Lifecycle, atomic_json

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('isolated_qa', ROOT / 'scripts/native/isolated-qa.py')
native = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(native)
EXECUTOR_FILES = sorted(set(native.IMAGE_FILES + [
    '.github/workflows/mobile-qa-build.yml', 'scripts/native/hosted-qa.py',
    'scripts/native/native_contract.py', 'scripts/native/isolated-qa.py',
    'scripts/native/docker_lifecycle.py', 'scripts/native/select-qa-source.mjs',
    'scripts/native/signing-policy.mjs', 'scripts/codespaces/pull-latest-pr.mjs',
    'scripts/native/toolchain/archive-urls.json',
]))


def run(*args, cwd=ROOT, env=None, timeout=90, stdout=subprocess.PIPE):
    result = subprocess.run(args, cwd=cwd, env=env, timeout=timeout, stdout=stdout,
                            stderr=subprocess.PIPE, check=False)
    contract.require(result.returncode == 0, 'Trusted native helper command failed')
    return result.stdout


def api(endpoint):
    contract.require(endpoint.startswith(('git/', 'pulls/', 'compare/', 'actions/')), 'Invalid API endpoint')
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'GH_TOKEN', 'SYSTEMROOT') if k in os.environ}
    return json.loads(run('gh', 'api', f'repos/{contract.REPOSITORY}/{endpoint}', timeout=30, env=env))


def executor_hashes():
    return {p: contract.digest(ROOT / p) for p in EXECUTOR_FILES}


def trusted_checkout(env):
    admitted = contract.context(env)
    contract.require(run('git', 'rev-parse', 'HEAD').decode().strip() == admitted['trustedWorkflowRevision'],
                     'Trusted checkout HEAD mismatch')
    origin = run('git', 'remote', 'get-url', 'origin').decode().strip()
    canonical = f'https://github.com/{contract.REPOSITORY}'
    contract.require(origin in (canonical, canonical + '.git'), 'Trusted checkout origin mismatch')
    contract.require(not run('git', 'status', '--porcelain=v1', '--untracked-files=all').strip(),
                     'Trusted checkout must be clean')
    return admitted


def selected_admission(env=os.environ):
    trusted_checkout(env)
    # Trusted selector sees read-only API token. No input is interpolated into code.
    selector_env = {k: v for k, v in env.items()
                    if (k.startswith(('GITHUB_', 'QA_')) or k in ('PATH', 'HOME', 'LANG', 'GH_TOKEN', 'SYSTEMROOT'))
                    and k not in ('GITHUB_ENV', 'GITHUB_PATH', 'GITHUB_OUTPUT', 'GITHUB_STEP_SUMMARY')}
    selected = json.loads(run('node', 'scripts/native/select-qa-source.mjs', '--json', env=selector_env))
    admitted = contract.admission(env, selected)
    contract.validate_run(api(f'actions/runs/{admitted["runId"]}'), admitted)
    return admitted


def job_output(**values):
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as stream:
            for key, value in values.items():
                value = str(value)
                contract.require('\n' not in value and '\r' not in value, 'Invalid trusted output')
                stream.write(f'{key}={value}\n')


def task_root():
    temporary = Path(os.environ['RUNNER_TEMP']).resolve()
    contract.require(temporary.is_dir() and not temporary.is_relative_to(ROOT), 'Invalid Actions temp root')
    result = temporary / ('tnyx-native-' + os.environ['GITHUB_JOB'])
    result.mkdir(exist_ok=True)
    return result


def capacity(info, available_bytes, workspace_free, docker_free, *, signing=False):
    contract.require(info.get('OSType') == 'linux' and info.get('Architecture') in ('x86_64', 'amd64')
                     and info.get('NCPU', 0) >= 2 and str(info.get('CgroupVersion')) == '2',
                     'Linux amd64 Docker with cgroup v2 and two CPUs required')
    required = (4 if signing else native.TOTAL_GIB) * 1024**3
    contract.require(info.get('MemTotal', 0) >= required - 512 * 1024**2
                     and available_bytes >= (3 if signing else native.AVAILABLE_GIB) * 1024**3,
                     'Insufficient measured native runner memory; no direct-runner fallback')
    contract.require(min(workspace_free, docker_free) >= 20 * 1024**3,
                     'At least 20 GiB free on workspace and Docker storage required')


def prepare(work, *, signing=False):
    contract.require(os.environ.get('ANDROID_SDK_LICENSE_ACCEPTED') == 'android-sdk-license',
                     'Explicit Owner hosted SDK license acceptance is required')
    contract.require(sys.platform == 'linux', 'Hosted native preparation requires Linux')
    info = json.loads(run('docker', 'info', '--format', '{{json .}}'))
    memory = dict(re.findall(r'^(\w+):\s+(\d+) kB', Path('/proc/meminfo').read_text(), re.M))
    docker_root = Path(info['DockerRootDir'])
    free = int(run('df', '-B1', '--output=avail', str(docker_root)).decode().splitlines()[-1])
    capacity(info, int(memory['MemAvailable']) * 1024, shutil.disk_usage(work).free, free, signing=signing)
    atomic_json(work / 'hosted-capacity.json', {'docker': {k: info.get(k) for k in (
        'ServerVersion', 'OSType', 'Architecture', 'NCPU', 'MemTotal', 'CgroupVersion', 'SecurityOptions')},
        'availableMemoryBytes': int(memory['MemAvailable']) * 1024,
        'workspaceFreeBytes': shutil.disk_usage(work).free, 'dockerFreeBytes': free})
    run('docker', 'buildx', 'version')
    cache = work / 'archives'
    cache.mkdir(exist_ok=True)
    specs = json.loads((ROOT / 'scripts/native/toolchain/archives.json').read_text())
    urls = json.loads((ROOT / 'scripts/native/toolchain/archive-urls.json').read_text())
    contract.require(set(specs) == set(urls), 'Reviewed archive URL inventory differs')
    for name, spec in specs.items():
        target = cache / name
        if target.exists():
            contract.require(contract.digest(target) == spec['sha256'], 'Cached archive checksum mismatch')
            continue
        with urllib.request.urlopen(urls[name], timeout=60) as source, target.open('xb') as output:
            total = 0
            deadline = time.monotonic() + 600
            while data := source.read(1024**2):
                total += len(data)
                contract.require(total <= 1024**3 and time.monotonic() <= deadline, 'Archive download exceeds bounds')
                output.write(data)
        contract.require(contract.digest(target) == spec['sha256'], 'Reviewed archive checksum mismatch')
    return cache


def fetch_source(work, head):
    source = work / 'source.git'
    contract.require(not source.exists(), 'Source object repository already exists')
    run('git', 'init', '--bare', str(source))
    run('git', 'remote', 'add', 'origin', 'https://github.com/im-tnyx/Tnyx.git', cwd=source)
    run('git', '-c', 'credential.helper=', '-c', 'core.hooksPath=/dev/null',
        'fetch', '--no-tags', '--depth=1', 'origin', head, cwd=source, timeout=180)
    run('git', 'update-ref', 'refs/heads/admitted', head, cwd=source)
    run('git', 'symbolic-ref', 'HEAD', 'refs/heads/admitted', cwd=source)
    contract.require(run('git', 'rev-parse', 'HEAD', cwd=source).decode().strip() == head, 'Fetched source mismatch')
    return source


def build():
    admitted = selected_admission()
    work = task_root()
    atomic_json(work / 'admission.json', admitted)
    hashes = executor_hashes()
    cache = prepare(work)
    source = fetch_source(work, admitted['head'])
    contract.require(selected_admission() == admitted, 'Source changed during preparation')
    # No API token or Actions command file is inherited by the local orchestrator.
    child_env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'TMPDIR') if k in os.environ}
    args = [sys.executable, '-I', '-B', str(ROOT / 'scripts/native/isolated-qa.py'),
            '--source-sha', admitted['head'], '--source-repo', str(source),
            '--source-mode', admitted['source'], '--pr-number', admitted['prNumber'],
            '--cache', str(cache), '--work', str(work / 'native-work'),
            '--output', str(work / 'native-output'), '--accept-android-sdk-license']
    with (work / 'executor.log').open('wb') as log:
        run(*args, env=child_env, timeout=7500, stdout=log)
    contract.require(executor_hashes() == hashes, 'Trusted executor changed during execution')
    contract.require(selected_admission() == admitted, 'Source changed before artifact capture/export')
    receipts = list((work / 'native-output').glob('*/provenance.json'))
    contract.require(len(receipts) == 1, 'Ambiguous native execution receipt')
    receipt = json.loads(receipts[0].read_text())
    # Re-read committed lock independently from the fetched bare source repository.
    lock = hashlib.sha256(run('git', 'cat-file', 'blob', admitted['head'] + ':pnpm-lock.yaml', cwd=source)).hexdigest()
    contract.require(receipt.get('lockSha256') == lock, 'Committed source lockfile mismatch')
    archive = work / 'native-work' / receipt['executionId'] / 'source.tar'
    contract.require(contract.digest(archive) == receipt.get('sourceArchiveSha256'), 'Source archive changed')
    contract.require(contract.digest(archive.with_name('TNYX-unsigned.apk')) == receipt.get('unsignedApkSha256'),
                     'Captured unsigned APK changed')
    bundle = work / 'artifact'
    receipt_hash = contract.write_bundle(bundle, receipts[0].parent / 'TNYX-debug.apk', receipt, admitted, hashes)
    job_output(artifact_dir=str(bundle), receipt_sha256=receipt_hash, head=admitted['head'],
               base=admitted['base'], source=admitted['source'], signing=admitted['signing'], pr_number=admitted['prNumber'])


def service_metadata(admitted):
    artifact_id = os.environ.get('NATIVE_ARTIFACT_ID', '')
    service_digest = os.environ.get('NATIVE_ARTIFACT_DIGEST', '')
    contract.require(contract.positive(artifact_id), 'Invalid artifact ID')
    if contract.hex_value(service_digest):
        service_digest = 'sha256:' + service_digest
    meta = api(f'actions/artifacts/{artifact_id}')
    run_data = api(f'actions/runs/{admitted["runId"]}')
    contract.validate_artifact(meta, run_data, admitted, artifact_id, service_digest)
    return meta, service_digest


def bind():
    admitted = selected_admission()
    meta, service_digest = service_metadata(admitted)
    work = task_root()
    bundle = work / ('signed' if os.environ.get('NATIVE_FINAL_SIGNED') == 'true' else 'artifact')
    expected = os.environ.get('NATIVE_RECEIPT_SHA256', '')
    contract.require(contract.digest(bundle / 'provenance.json') == expected, 'Upload receipt hash mismatch')
    if os.environ.get('NATIVE_FINAL_SIGNED') == 'true':
        contract.verify_final_bundle(bundle, admitted, expected, executor_hashes(), os.environ['ANDROID_CERT_SHA256'])
    else:
        contract.verify_bundle(bundle, admitted, expected, executor_hashes())
    atomic_json(work / 'artifact-service-binding.json', {
        'artifactId': meta['id'], 'archiveDigest': service_digest, 'receiptSha256': expected,
        'admission': admitted, 'note': 'Archive service digest differs from APK digest; attempt comes from trusted run/receipt'})
    job_output(artifact_id=meta['id'], artifact_digest=service_digest, receipt_sha256=expected)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def download_artifact(meta, archive, archive_digest):
    token = os.environ['GH_TOKEN']
    request = urllib.request.Request(
        f'https://api.github.com/repos/{contract.REPOSITORY}/actions/artifacts/{meta["id"]}/zip',
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    try:
        urllib.request.build_opener(NoRedirect).open(request, timeout=30)
        raise ValueError('Expected artifact service redirect')
    except urllib.error.HTTPError as error:
        contract.require(error.code == 302, 'Artifact download unavailable')
        location = error.headers.get('Location', '')
    url = urllib.parse.urlparse(location)
    contract.require(url.scheme == 'https' and url.port in (None, 443) and not url.username
                     and (url.hostname or '').endswith(('.blob.core.windows.net', '.githubusercontent.com')),
                     'Unexpected artifact service destination')
    # The GitHub token is never sent to the signed external storage URL.
    with urllib.request.build_opener(NoRedirect).open(location, timeout=60) as response, archive.open('xb') as output:
        size = 0
        deadline = time.monotonic() + 180
        while data := response.read(1024**2):
            size += len(data)
            contract.require(size <= contract.MAX_APK + 2 * 1024**2 and time.monotonic() <= deadline,
                             'Artifact archive exceeds bounds')
            output.write(data)
    contract.require(size == meta['size_in_bytes'] and contract.digest(archive) == archive_digest[7:],
                     'Artifact archive byte/digest mismatch')


def inspect_apk(image, apk, admitted, certificate, work):
    execution = uuid.uuid4().hex
    folder = work / ('inspection-' + execution)
    folder.mkdir()
    life = Lifecycle(execution, folder / 'lifecycle.json')
    receipt = {'sourceSha': admitted['head'], 'expectedCertificateSha256': certificate}
    script = """import importlib.util,json
from pathlib import Path
s=importlib.util.spec_from_file_location('verifier','/opt/tnyx/scripts/native/verify-apk.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
print(json.dumps(m.verify(Path('/input/TNYX-debug.apk'))))
"""
    with life.session(receipt, folder / 'receipt.json'):
        result = life.run('verifier', '--mount', f'type=bind,src={apk},dst=/input/TNYX-debug.apk,readonly',
                          '--env', f'ANDROID_CERT_SHA256={certificate}', '--env', f'QA_SOURCE_SHA={admitted["head"]}',
                          '--env', f'QA_SOURCE={admitted["source"]}', '--env', f'QA_PR_NUMBER={admitted["prNumber"]}',
                          *native.isolated_args(image, memory='3g', user=native.trusted_user()),
                          'python3', '-I', '-B', '-c', script, timeout=300)
        receipt['inspection'] = json.loads(result.stdout)
        contract.check_inspection(receipt['inspection'], contract.digest(apk), admitted)
    return receipt['inspection']


def pre_sign():
    admitted = selected_admission()
    contract.require(admitted['source'] == 'main' and admitted['signing'] == 'persistent-test',
                     'Persistent signing is main-only')
    work = task_root()
    cache = prepare(work, signing=True)
    image_work = work / 'image'
    image_work.mkdir()
    image, manifest, scripts = native.toolchain(cache, image_work)
    contract.require(image == manifest, 'Signer toolchain identity mismatch')
    meta, archive_digest = service_metadata(admitted)
    archive = work / 'download.zip'
    download_artifact(meta, archive, archive_digest)
    bundle = work / 'input'
    contract.extract_artifact(archive, bundle, archive_digest)
    provenance = contract.verify_bundle(bundle, admitted, os.environ['NATIVE_RECEIPT_SHA256'], executor_hashes())
    original = provenance['native']
    # Fresh VMs can rebuild different image bytes from the same reviewed inputs.
    # Bind the build image and independently measured signer image separately.
    contract.require(original['trustedScriptSha256'] == scripts, 'Input artifact/trusted tool scripts mismatch')
    inspect_apk(image, bundle / 'TNYX-debug.apk', admitted, original['inspection']['certificateSha256'], work)
    # Revalidate immediately before producing a trusted pre-secret gate.
    contract.require(selected_admission() == admitted, 'Source changed before key admission')
    atomic_json(work / 'pre-sign-gate.json', {'admission': admitted, 'image': image,
        'receiptSha256': os.environ['NATIVE_RECEIPT_SHA256'], 'artifactId': meta['id'],
        'archiveDigest': archive_digest, 'executorHashes': executor_hashes(),
        'apkSha256': original['apkSha256'], 'inspectionComplete': True,
        'signerManifestDigest': manifest, 'signerTrustedScriptSha256': scripts})


def persistent_sign():
    # This step alone receives key values. Admission/API calls remain read-only.
    admitted = selected_admission()
    work = task_root()
    gate = json.loads((work / 'pre-sign-gate.json').read_text())
    contract.require(admitted['source'] == 'main' and admitted['signing'] == 'persistent-test'
                     and gate['admission'] == admitted and gate['inspectionComplete'] is True
                     and os.environ.get('MOBILE_SIGNING_ENABLED') == 'true', 'Protected signing gate failed')
    contract.require(gate['executorHashes'] == executor_hashes(), 'Signing executor changed')
    meta, archive_digest = service_metadata(admitted)
    contract.require(meta['id'] == gate['artifactId'] and archive_digest == gate['archiveDigest']
                     and os.environ['NATIVE_RECEIPT_SHA256'] == gate['receiptSha256'], 'Signing artifact changed')
    bundle = work / 'input'
    provenance = contract.verify_bundle(bundle, admitted, gate['receiptSha256'], executor_hashes())
    expected_cert = os.environ.get('ANDROID_CERT_SHA256', '')
    contract.require(contract.hex_value(expected_cert), 'Expected test certificate required')
    alias = os.environ.get('ANDROID_KEY_ALIAS', '')
    contract.require(bool(re.fullmatch('[A-Za-z0-9_.-]{1,100}', alias)), 'Invalid test-key alias')
    encoded = os.environ.get('ANDROID_KEYSTORE_BASE64', '')
    contract.require(0 < len(encoded) <= 2 * 1024**2, 'Invalid keystore input size')
    key = base64.b64decode(encoded, validate=True)
    contract.require(0 < len(key) <= 1024**2, 'Invalid decoded keystore size')
    contract.require(all(os.environ.get(k) for k in ('ANDROID_KEYSTORE_PASSWORD', 'ANDROID_KEY_PASSWORD')),
                     'Test signing passwords required')
    output = work / 'signed'
    output.mkdir()
    execution = uuid.uuid4().hex
    receipt = {'executionId': execution, 'admission': admitted, 'signing': 'persistent-test',
               'inputReceiptSha256': gate['receiptSha256'], 'inputArtifactId': meta['id'],
               'inputArchiveDigest': archive_digest, 'inputApkSha256': gate['apkSha256'],
               'signerToolchainImageId': gate['image'], 'signerManifestDigest': gate['signerManifestDigest'],
               'signerTrustedScriptSha256': gate['signerTrustedScriptSha256']}
    life = Lifecycle(execution, work / 'signing-lifecycle.json')
    with life.session(receipt, work / 'signing-receipt.json'):
        with tempfile.TemporaryDirectory(prefix='tnyx-key-', dir=work) as folder:
            keys = Path(folder)
            keys.chmod(0o700)
            keyfile = keys / 'test.jks'
            keyfile.write_bytes(key)
            keyfile.chmod(0o600)
            # Only a trusted, network-disabled signer gets this read-only key mount.
            life.run('persistent-signer', '--mount', f'type=bind,src={keys},dst=/keys,readonly',
                     '--mount', f'type=bind,src={bundle / "TNYX-debug.apk"},dst=/input/TNYX-debug.apk,readonly',
                     '--mount', f'type=bind,src={output},dst=/signed',
                     '--env', 'ANDROID_KEYSTORE_PASSWORD', '--env', 'ANDROID_KEY_PASSWORD',
                     '--env', 'ANDROID_KEY_ALIAS',
                     *native.isolated_args(gate['image'], user=native.trusted_user()), 'bash',
                     '/opt/tnyx/scripts/native/toolchain/sign-persistent.sh', timeout=300)
        receipt['inspection'] = inspect_apk(gate['image'], output / 'TNYX-debug.apk', admitted, expected_cert, work)
        contract.require(receipt['inspection']['certificateSha256'] == expected_cert, 'Final certificate mismatch')
        contract.require(selected_admission() == admitted, 'Source changed before signed artifact export')
    # Signing tmp material and Docker cleanup must both finish before final metadata.
    provenance['artifactKind'] = 'final-qa'
    provenance['persistentSigning'] = receipt
    provenance['finalApkSha256'] = contract.digest(output / 'TNYX-debug.apk')
    (output / 'provenance.json').write_text(json.dumps(provenance, sort_keys=True, indent=2) + '\n')
    (output / 'build-info.json').write_text(json.dumps(receipt['inspection'], sort_keys=True, indent=2) + '\n')
    (output / 'SHA256SUMS').write_text(provenance['finalApkSha256'] + '  TNYX-debug.apk\n')
    job_output(artifact_dir=str(output), receipt_sha256=contract.digest(output / 'provenance.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('admit', 'build', 'bind', 'pre-sign', 'sign'))
    args = parser.parse_args()
    if args.operation == 'admit':
        selected = selected_admission()
        job_output(**{k: selected[k] for k in ('head', 'base', 'source', 'signing', 'prNumber')})
    elif args.operation == 'build':
        build()
    elif args.operation == 'bind':
        bind()
    elif args.operation == 'pre-sign':
        pre_sign()
    else:
        persistent_sign()
    print('Trusted native operation completed; hosted acceptance still requires reviewed execution.')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt):
        # Never forward source logs, parser diagnostics, command arguments or credentials.
        print('Trusted native operation failed closed. Inspect retained trusted local diagnostics privately.', file=sys.stderr)
        sys.exit(1)
