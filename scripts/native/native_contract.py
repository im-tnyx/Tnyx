"""Trusted native admission, receipt and artifact validation. No source execution."""
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

REPOSITORY = 'im-tnyx/Tnyx'
REPOSITORY_ID = 1496080772
WORKFLOW_PATH = '.github/workflows/mobile-qa-build.yml'
WORKFLOW_REF = f'{REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main'
INVENTORY = {'TNYX-debug.apk', 'SHA256SUMS', 'build-info.json', 'provenance.json'}
MAX_APK = 512 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hex_value(value, size=64):
    return isinstance(value, str) and re.fullmatch(f'[0-9a-f]{{{size}}}', value) is not None


def positive(value):
    return isinstance(value, str) and re.fullmatch('[1-9][0-9]{0,15}', value) is not None


def context(env):
    required = {'GITHUB_REPOSITORY': REPOSITORY, 'GITHUB_REPOSITORY_ID': str(REPOSITORY_ID),
                'GITHUB_REPOSITORY_OWNER': 'im-tnyx', 'GITHUB_REPOSITORY_OWNER_ID': '271889561',
                'GITHUB_ACTOR': 'im-tnyx', 'GITHUB_ACTOR_ID': '271889561',
                'GITHUB_TRIGGERING_ACTOR': 'im-tnyx', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
                'GITHUB_REF': 'refs/heads/main', 'GITHUB_RUN_ATTEMPT': '1',
                'GITHUB_WORKFLOW_REF': WORKFLOW_REF}
    require(all(env.get(k) == v for k, v in required.items()), 'Invalid trusted native dispatch')
    revision = env.get('GITHUB_SHA')
    require(hex_value(revision, 40) and env.get('GITHUB_WORKFLOW_SHA') == revision,
            'Trusted workflow revision mismatch')
    require(positive(env.get('GITHUB_RUN_ID')), 'Invalid native run identity')
    require(env.get('QA_PLATFORM') == 'android' and env.get('QA_MODE') == 'build',
            'Only Android build mode is supported')
    return {'repository': REPOSITORY, 'repositoryId': REPOSITORY_ID,
            'trustedWorkflowRevision': revision, 'workflowRef': WORKFLOW_REF,
            'runId': env['GITHUB_RUN_ID'], 'runAttempt': '1', 'platform': 'android', 'mode': 'build'}


def admission(env, selected):
    result = {'version': 1, **context(env), **selected}
    require(result.get('source') in ('main', 'pr') and result.get('signing') in ('ephemeral', 'persistent-test'),
            'Invalid source/signing mode')
    require(hex_value(result.get('head'), 40) and result.get('base') == result['trustedWorkflowRevision'],
            'Invalid source/base identity')
    require((result['source'] == 'main' and result['head'] == result['base'] and result.get('prNumber') == '')
            or (result['source'] == 'pr' and positive(result.get('prNumber'))
                and result['head'] == env.get('QA_EXPECTED_SHA') and result['head'] != result['base']
                and result['signing'] == 'ephemeral'), 'Invalid exact source admission')
    require(result['source'] == env.get('QA_SOURCE') and result['signing'] == env.get('QA_SIGNING'),
            'Selected dispatch differs from request')
    return result


def validate_run(run, admitted):
    require(str(run.get('id')) == admitted['runId'] and str(run.get('run_attempt')) == admitted['runAttempt'],
            'Workflow run or attempt mismatch')
    require(run.get('repository', {}).get('id') == REPOSITORY_ID
            and run.get('repository', {}).get('full_name') == REPOSITORY,
            'Workflow run repository mismatch')
    require(run.get('event') == 'workflow_dispatch' and run.get('head_branch') == 'main'
            and run.get('head_sha') == admitted['trustedWorkflowRevision']
            and run.get('path') == WORKFLOW_PATH,
            'Workflow run origin mismatch')
    require(run.get('actor', {}).get('id') == 271889561
            and run.get('triggering_actor', {}).get('id') == 271889561, 'Workflow run actor mismatch')


def validate_artifact(meta, run, admitted, artifact_id, archive_digest):
    require(positive(str(artifact_id)) and meta.get('id') == int(artifact_id), 'Artifact ID mismatch')
    require(isinstance(archive_digest, str) and re.fullmatch('sha256:[0-9a-f]{64}', archive_digest),
            'Artifact service digest required')
    require(meta.get('digest') == archive_digest and meta.get('expired') is False,
            'Artifact digest mismatch or expired artifact')
    require(type(meta.get('size_in_bytes')) is int and 0 < meta['size_in_bytes'] <= MAX_APK + 2 * 1024**2,
            'Artifact service size outside bounds')
    origin = meta.get('workflow_run', {})
    require(str(origin.get('id')) == admitted['runId']
            and origin.get('repository_id') == REPOSITORY_ID
            and origin.get('head_repository_id') == REPOSITORY_ID
            and origin.get('head_branch') == 'main'
            and origin.get('head_sha') == admitted['trustedWorkflowRevision'], 'Artifact origin mismatch')
    validate_run(run, admitted)


def successful_cleanup(receipt):
    life = receipt.get('lifecycle', {})
    require(receipt.get('status') == 'verified' and receipt.get('finalAcceptance') == 'accepted'
            and receipt.get('primaryOutcome') == 'completed' and life.get('verified') is True
            and life.get('unresolved') == [] and not life.get('journalErrors')
            and not life.get('interruptions') and bool(life.get('resources')), 'Missing successful cleanup')
    require(all(r.get('eligible') is True and r.get('absence') == 'verified-absent'
                for r in life['resources']), 'Incomplete resource removal')


def validate_native(receipt, admitted, executor_hashes):
    successful_cleanup(receipt)
    require(receipt.get('repository') == REPOSITORY and receipt.get('repositoryId') == REPOSITORY_ID
            and receipt.get('sourceSha') == admitted['head'] and receipt.get('sourceMode') == admitted['source']
            and receipt.get('prNumber') == admitted['prNumber'], 'Native source receipt mismatch')
    require(receipt.get('orchestratorSha256') == executor_hashes['scripts/native/isolated-qa.py']
            and receipt.get('lifecycleControllerSha256') == executor_hashes['scripts/native/docker_lifecycle.py'],
            'Native executor mismatch')
    require(receipt.get('toolchainImageId') == receipt.get('toolchainManifestDigest')
            and re.fullmatch('sha256:[0-9a-f]{64}', receipt.get('toolchainImageId', '')) is not None,
            'Native image identity mismatch')
    for key in ('sourceArchiveSha256', 'lockSha256', 'unsignedApkSha256', 'apkSha256'):
        require(hex_value(receipt.get(key)), 'Missing native digest')
    require(receipt.get('signing') == 'isolated-ephemeral' and receipt.get('buildMode') == 'android-debug-qa',
            'Invalid native build/signing mode')
    state = receipt.get('untrustedExecution', {})
    require(state.get('ExitCode') == 0 and state.get('OOMKilled') is False, 'Unsuccessful native compilation')
    check_inspection(receipt.get('inspection', {}), receipt['apkSha256'], admitted)


def check_inspection(inspection, apk_hash, admitted):
    require(inspection.get('apkSha256') == apk_hash and inspection.get('sourceSha') == admitted['head']
            and inspection.get('source') == admitted['source'] and inspection.get('prNumber') == admitted['prNumber']
            and inspection.get('applicationId') == 'dev.tnyx.preview'
            and hex_value(inspection.get('certificateSha256')) and inspection.get('deviceAccepted') is False,
            'Independent APK inspection mismatch')


def write_bundle(destination, apk, receipt, admitted, executor_hashes):
    """Only a trusted host may export this inventory, after native cleanup."""
    import shutil
    validate_native(receipt, admitted, executor_hashes)
    require(digest(apk) == receipt['apkSha256'], 'Captured APK differs from receipt')
    destination = Path(destination)
    destination.mkdir(exist_ok=False)
    shutil.copyfile(apk, destination / 'TNYX-debug.apk')
    provenance = {'version': 1, 'admission': admitted, 'executorHashes': executor_hashes,
                  'buildMode': 'android-debug-qa', 'requestedSigning': admitted['signing'],
                  'artifactKind': 'signing-input' if admitted['signing'] == 'persistent-test' else 'final-qa',
                  'native': receipt}
    (destination / 'provenance.json').write_text(json.dumps(provenance, sort_keys=True, indent=2) + '\n')
    (destination / 'build-info.json').write_text(json.dumps(receipt['inspection'], sort_keys=True, indent=2) + '\n')
    (destination / 'SHA256SUMS').write_text(receipt['apkSha256'] + '  TNYX-debug.apk\n')
    return digest(destination / 'provenance.json')


def verify_bundle(directory, admitted, receipt_hash, executor_hashes):
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), 'Invalid artifact directory')
    require({p.name for p in directory.iterdir()} == INVENTORY, 'Unexpected artifact inventory')
    for entry in directory.iterdir():
        info = entry.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0,
                'Artifact must contain only plain regular files')
        require(info.st_size <= (MAX_APK if entry.name.endswith('.apk') else 1024**2), 'Artifact file too large')
    require(hex_value(receipt_hash) and digest(directory / 'provenance.json') == receipt_hash,
            'Trusted receipt hash mismatch')
    receipt = json.loads((directory / 'provenance.json').read_text())
    require(receipt.get('version') == 1 and receipt.get('admission') == admitted
            and receipt.get('executorHashes') == executor_hashes
            and receipt.get('requestedSigning') == admitted['signing'], 'Artifact trusted context mismatch')
    native = receipt['native']
    validate_native(native, admitted, executor_hashes)
    apk_hash = digest(directory / 'TNYX-debug.apk')
    require(apk_hash == native['apkSha256'], 'Artifact APK digest mismatch')
    require((directory / 'SHA256SUMS').read_text() == apk_hash + '  TNYX-debug.apk\n', 'Checksum inventory mismatch')
    require(json.loads((directory / 'build-info.json').read_text()) == native['inspection'], 'Forged build metadata')
    return receipt


def verify_final_bundle(directory, admitted, receipt_hash, executor_hashes, certificate):
    """Persistent finals retain build provenance and add an independently verified signer receipt."""
    directory = Path(directory)
    require({p.name for p in directory.iterdir()} == INVENTORY, 'Unexpected final inventory')
    for path in directory.iterdir():
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <=
                (MAX_APK if path.name.endswith('.apk') else 1024**2), 'Invalid final artifact file')
    require(hex_value(receipt_hash) and digest(directory / 'provenance.json') == receipt_hash,
            'Final trusted receipt hash mismatch')
    receipt = json.loads((directory / 'provenance.json').read_text())
    require(admitted['source'] == 'main' and admitted['signing'] == 'persistent-test'
            and receipt.get('admission') == admitted and receipt.get('executorHashes') == executor_hashes
            and receipt.get('requestedSigning') == 'persistent-test' and receipt.get('artifactKind') == 'final-qa',
            'Final signing admission mismatch')
    validate_native(receipt['native'], admitted, executor_hashes)
    signing = receipt['persistentSigning']
    successful_cleanup(signing)
    require(signing.get('admission') == admitted and signing.get('signing') == 'persistent-test'
            and signing.get('inputApkSha256') == receipt['native']['apkSha256'], 'Final signer input mismatch')
    require(signing.get('signerToolchainImageId') == signing.get('signerManifestDigest')
            and re.fullmatch('sha256:[0-9a-f]{64}', signing.get('signerToolchainImageId', ''))
            and signing.get('signerTrustedScriptSha256') == receipt['native'].get('trustedScriptSha256'),
            'Signer image or reviewed input mismatch')
    apk_hash = digest(directory / 'TNYX-debug.apk')
    require(receipt.get('finalApkSha256') == apk_hash, 'Final APK digest mismatch')
    check_inspection(signing['inspection'], apk_hash, admitted)
    require(hex_value(certificate) and signing['inspection']['certificateSha256'] == certificate,
            'Final signing certificate mismatch')
    require(json.loads((directory / 'build-info.json').read_text()) == signing['inspection']
            and (directory / 'SHA256SUMS').read_text() == apk_hash + '  TNYX-debug.apk\n', 'Final metadata mismatch')
    return receipt


def extract_artifact(archive_path, destination, archive_digest):
    require(isinstance(archive_digest, str) and re.fullmatch('sha256:[0-9a-f]{64}', archive_digest)
            and digest(archive_path) == archive_digest[7:], 'Downloaded archive digest mismatch')
    destination = Path(destination)
    require(not destination.exists(), 'Artifact extraction destination exists')
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        require(len(entries) == 4 and {e.filename for e in entries} == INVENTORY, 'Unsafe archive inventory')
        for entry in entries:
            mode = stat.S_IFMT(entry.external_attr >> 16) if entry.create_system == 3 else 0
            require(mode in (0, stat.S_IFREG) and not entry.is_dir() and not entry.flag_bits & 1,
                    'Unsafe archive entry type')
            require(0 < entry.file_size <= (MAX_APK if entry.filename.endswith('.apk') else 1024**2),
                    'Archive entry exceeds bounds')
        destination.mkdir()
        for entry in entries:
            with archive.open(entry) as source, (destination / entry.filename).open('xb') as output:
                remaining = entry.file_size
                while remaining:
                    data = source.read(min(1024**2, remaining))
                    require(bool(data), 'Truncated artifact entry')
                    output.write(data)
                    remaining -= len(data)
                require(source.read(1) == b'', 'Artifact size disagreement')
