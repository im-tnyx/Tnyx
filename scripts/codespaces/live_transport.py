"""External trusted-main operator transport; fixed root command, bounded JSON only.

The root ingress must independently authenticate the ephemeral read-only token and
seal/recheck executable inputs. Transport validation alone does not grant trust.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlparse

REPOSITORY = 'im-tnyx/Tnyx'
REPOSITORY_ID = 1496080772
OWNER_ID = 271889561
SPACE_ID = 55382543
SPACE = 'orange-guide-69j74gg74vjpf5r9v'
WORKFLOW = '.github/workflows/expo-pr-preview.yml'
OPERATIONS = frozenset({'prepare', 'live', 'refresh', 'stop', 'proof', 'emergencyStop'})
REMOTE_PREFIX = ['/usr/bin/sudo', '-n', '/usr/bin/python3', '-I', '-S', '-B',
    '/var/lib/tnyx-control/trusted_launcher.py', '/var/lib/tnyx-control', '/var/lib/tnyx-owner-authority']


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(value, length=40):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{%d}' % length, value) is not None


def instant(value):
    require(isinstance(value, str), 'Timestamp required')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'Timezone required')
    return parsed.astimezone(timezone.utc)


def read_api(path, env):
    require(path.startswith(('repos/im-tnyx/Tnyx/', 'user/codespaces/')), 'Unsupported API path')
    clean = {k: env[k] for k in ('PATH', 'HOME', 'SYSTEMROOT', 'GH_TOKEN') if k in env}
    if path.startswith('user/codespaces/'):
        require(bool(env.get('CODESPACES_TOKEN')), 'Operator credential required')
        clean['GH_TOKEN'] = env['CODESPACES_TOKEN']
    result = subprocess.run(['gh', 'api', path], env=clean, capture_output=True, timeout=30, check=False)
    require(result.returncode == 0 and len(result.stdout) <= 2 * 1024**2, 'Authenticated API unavailable')
    return json.loads(result.stdout)


def build_request(operation, request, env, get, now):
    require(operation in OPERATIONS and type(request) is dict, 'Unsupported operation')
    require(set(request) == {'pr', 'head', 'expectedGeneration', 'expiresAt', 'approval'}, 'Exact request fields required')
    require(env.get('GITHUB_REPOSITORY') == REPOSITORY and env.get('GITHUB_REPOSITORY_ID') == str(REPOSITORY_ID)
        and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_REF') == 'refs/heads/main'
        and env.get('GITHUB_ACTOR') == 'im-tnyx' and env.get('GITHUB_TRIGGERING_ACTOR') == 'im-tnyx'
        and env.get('GITHUB_RUN_ATTEMPT') == '1' and sha(env.get('GITHUB_SHA'))
        and env.get('GITHUB_WORKFLOW_SHA') == env['GITHUB_SHA']
        and env.get('GITHUB_WORKFLOW_REF') == f'{REPOSITORY}/{WORKFLOW}@refs/heads/main'
        and re.fullmatch('[1-9][0-9]{0,15}', env.get('GITHUB_RUN_ID', '')) is not None,
        'Exact trusted-main Owner dispatch required')
    require(not env.get('CODESPACES') and env.get('CODESPACE_NAME', '').lower() != SPACE,
            'External operator required')
    require(get(f'repos/{REPOSITORY}/git/ref/heads/main')['object']['sha'] == env['GITHUB_SHA'], 'Main moved')
    run = get(f'repos/{REPOSITORY}/actions/runs/{env["GITHUB_RUN_ID"]}')
    require(type(run.get('id')) is int and run['id'] == int(env['GITHUB_RUN_ID'])
        and run.get('run_attempt') == 1 and type(run.get('run_attempt')) is int
        and run.get('repository', {}).get('id') == REPOSITORY_ID
        and run.get('head_sha') == env['GITHUB_SHA'] and run.get('head_branch') == 'main'
        and run.get('event') == 'workflow_dispatch' and run.get('path') == WORKFLOW
        and run.get('actor', {}).get('id') == OWNER_ID and run.get('triggering_actor', {}).get('id') == OWNER_ID
        and run.get('status') == 'in_progress' and type(run.get('workflow_id')) is int,
        'Authenticated run mismatch')
    space = get('user/codespaces/' + SPACE)
    require(type(space.get('id')) is int and space['id'] == SPACE_ID and space.get('name') == SPACE
        and space.get('repository', {}).get('id') == REPOSITORY_ID
        and space.get('repository', {}).get('full_name') == REPOSITORY
        and space.get('owner', {}).get('id') == OWNER_ID and space.get('state') == 'Available',
        'Exact available preview Codespace required; no automatic wake')
    lifetime = (instant(request['expiresAt']) - now).total_seconds()
    require(0 < lifetime <= 1200, 'Operation expiry exceeds twenty minutes')
    if operation in ('prepare', 'live', 'refresh'):
        require(type(request['pr']) is int and request['pr'] > 0 and sha(request['head']), 'Exact PR selection required')
        pr = get(f'repos/{REPOSITORY}/pulls/{request["pr"]}')
        open_source = (pr.get('state') == 'open' and pr.get('head', {}).get('sha') == request['head']
                       and pr.get('base', {}).get('sha') == env['GITHUB_SHA'])
        landed_source = (request['pr'] == 3 and pr.get('state') == 'closed' and pr.get('merged') is True
                         and pr.get('merge_commit_sha') == env['GITHUB_SHA'] == request['head'])
        require(pr.get('number') == request['pr'] and (open_source or landed_source)
            and pr.get('user', {}).get('id') == OWNER_ID
            and pr.get('head', {}).get('repo', {}).get('id') == REPOSITORY_ID
            and pr.get('base', {}).get('repo', {}).get('id') == REPOSITORY_ID
            and pr['base']['ref'] == 'main', 'PR source mismatch')
    else:
        require(request['pr'] is None and request['head'] is None, 'Operation takes no PR selection')
    generation = request['expectedGeneration']
    require(generation is None or sha(generation, 32), 'Invalid generation')
    require(operation != 'refresh' or generation is not None, 'Refresh requires running generation')
    require(operation != 'stop' or generation is not None, 'Orderly Stop requires exact generation')
    if operation in ('live', 'refresh'):
        require(env.get('CODESPACES_LIVE_ENABLED') == 'true', 'Live activation disabled')
        approval = request['approval']
        require(type(approval) is dict and set(approval) == {'inputsSha256', 'advisoryReviews', 'residualCredentialExposureAccepted'}
            and sha(approval['inputsSha256'], 64) and type(approval['advisoryReviews']) is list
            and approval['residualCredentialExposureAccepted'] is True, 'Explicit executable risk approval required')
    else:
        require(request['approval'] is None, 'No implicit Live approval')
    token = env.get('GH_TOKEN')
    require(isinstance(token, str) and 0 < len(token) <= 8192 and '\n' not in token and '\r' not in token,
            'Ephemeral authenticated read-only token required')
    identity = None
    if operation in ('prepare', 'live', 'refresh'):
        identity = dict(owner=env.get('EXPO_OWNER'), slug=env.get('EXPO_SLUG'), projectId=env.get('EAS_PROJECT_ID'))
        require(all(isinstance(identity[k], str) and re.fullmatch('[a-zA-Z0-9_-]+', identity[k]) for k in ('owner','slug'))
            and isinstance(identity['projectId'], str)
            and re.fullmatch('[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', identity['projectId']),
            'Admitted repository-variable Expo identity required')
    return dict(operation=operation, runId=run['id'], runAttempt=1, workflowId=run['workflow_id'], identity=identity,
        controlSha=env['GITHUB_SHA'], repositoryId=REPOSITORY_ID, codespaceId=SPACE_ID, workspace=SPACE,
        issuedAt=now.isoformat(), **request, token=token)


def transmit(payload, runner=subprocess.run):
    require(type(payload) is dict and payload.get('operation') in OPERATIONS, 'Unsupported request')
    require(type(payload.get('requestArtifactId')) is int and payload['requestArtifactId'] > 0
            and sha(payload.get('requestArtifactDigest'), 64), 'Request artifact required')
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    require(len(encoded) <= 65536, 'Request exceeds bounds')
    # gh sends fixed argv via SSH; neither user JSON nor token enters shell text.
    args = ['gh', 'codespace', 'ssh', '--codespace', SPACE, '--', *REMOTE_PREFIX,
            'transport-' + payload['operation']]
    clean = {k: os.environ[k] for k in ('PATH', 'HOME', 'SYSTEMROOT', 'GH_TOKEN') if k in os.environ}
    require(bool(os.environ.get('CODESPACES_TOKEN')), 'Operator credential required')
    clean['GH_TOKEN'] = os.environ['CODESPACES_TOKEN']
    result = runner(args, input=encoded, env=clean, capture_output=True, timeout=1200, check=False)
    require(result.returncode == 0 and len(result.stdout) <= 65536, 'Remote operation failed')
    response = json.loads(result.stdout)
    require(type(response) is dict and response.get('operation') == payload['operation']
            and response.get('status') in ('PREPARED', 'RUNNING', 'STOPPED', 'PASS', 'READY'), 'Remote response unverified')
    require(response.get('generation') is None or sha(response['generation'], 32), 'Invalid response generation')
    require('inputsSha256' not in response or sha(response['inputsSha256'], 64), 'Invalid response source digest')
    # Preserve only bounded safe status fields; remote output may contain secrets.
    if response.get('previewUrl') is not None:
        url = urlparse(response['previewUrl'])
        require(url.scheme == 'exp' and not url.username and not url.password and url.port is None
                and (url.hostname or '').endswith('.exp.direct') and len(response['previewUrl']) <= 2048,
                'Unverified managed preview URL')
    return {k: response[k] for k in ('operation', 'status', 'generation', 'inputsSha256', 'previewUrl') if k in response}


def package_payload(payload):
    """Public immutable approval envelope; never serialize either token."""
    return {key:value for key,value in payload.items() if key != 'token'}


def bind_artifact(payload, env):
    identifier = env.get('REQUEST_ARTIFACT_ID', '')
    digest = env.get('REQUEST_ARTIFACT_DIGEST', '').removeprefix('sha256:')
    require(re.fullmatch('[1-9][0-9]{0,15}', identifier) is not None and sha(digest, 64),
            'Authenticated request artifact binding required')
    return dict(payload, requestArtifactId=int(identifier), requestArtifactDigest=digest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=sorted(OPERATIONS))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--request', type=Path)
    source.add_argument('--package', type=Path)
    parser.add_argument('--package-only', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    path = args.request or args.package
    require(path.stat().st_size <= 32768, 'Request exceeds bounds')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if args.package:
        require(not args.package_only and type(data) is dict and 'token' not in data
                and 'requestArtifactId' not in data and 'requestArtifactDigest' not in data,
                'Invalid public approval package')
        request = {key:data[key] for key in ('pr','head','expectedGeneration','expiresAt','approval')}
    else:
        request = data
    now = datetime.now(timezone.utc)
    payload = build_request(args.operation, request, os.environ,
        lambda endpoint: read_api(endpoint, os.environ), now)
    if args.package:
        # Revalidate all authenticated fields, preserving the original bounded
        # approval issue instant used by the uploaded artifact.
        issued = instant(data['issuedAt'])
        require(issued <= now < instant(data['expiresAt'])
                and 0 < (instant(data['expiresAt']) - issued).total_seconds() <= 1200,
                'Approval package expired')
        payload['issuedAt'] = data['issuedAt']
        require(package_payload(payload) == data, 'Approval package changed')
    if args.package_only:
        require(args.output is not None, 'Package output required')
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(package_payload(payload), output, sort_keys=True, separators=(',', ':'))
        print('Public request package prepared')
        return
    require(args.package is not None, 'Uploaded public package required before transport')
    receipt = transmit(bind_artifact(payload, os.environ))
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(receipt, output, sort_keys=True)
    print(json.dumps(receipt))

if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('Trusted Codespace operation denied', file=sys.stderr)
        sys.exit(1)
