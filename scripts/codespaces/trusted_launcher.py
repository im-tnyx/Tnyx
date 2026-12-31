"""Separately installed root trust anchor. Invoke with a reviewed Python -ISB.

Approval comes from the Owner's protected directory, never the release checkout.
No PR code is imported until all pinned bytes and configuration are admitted.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from datetime import datetime, timezone


class LauncherError(ValueError):
    pass


def protected(path, *, mode, directory=False):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise LauncherError('Absolute protected path required')
    for parent in path.parents:
        info = parent.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            raise LauncherError('Unprotected path')
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or info.st_uid != 0
            or stat.S_IMODE(info.st_mode) != mode
            or not directory and info.st_nlink != 1):
        raise LauncherError('Protected file identity invalid')
    return path


def digest(path):
    if path.stat().st_size > 268435456:
        raise LauncherError('Input exceeds approved size limit')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1048576):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    path = protected(path, mode=0o600)
    if path.stat().st_size > 16384:
        raise LauncherError('Control input too large')

    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise LauncherError('Duplicate control key')
        return data
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def launch(root, authority, operation):
    if (os.name != 'posix' or os.geteuid() != 0 or not sys.flags.isolated
            or not sys.flags.no_site or not sys.dont_write_bytecode):
        raise LauncherError('Isolated root interpreter required')
    executable = protected(Path(__file__).absolute(), mode=0o500)
    root = protected(root, mode=0o700, directory=True)
    authority = protected(authority, mode=0o700, directory=True)
    if root == authority or root in authority.parents or authority in root.parents:
        raise LauncherError('Independent approval location required')
    if operation.startswith('transport-'):
        # Root-owned installation is populated only from verified landed main.
        # Runtime independently authenticates the exact workflow dispatch artifact.
        deployment=read_json(root/'deployment.json')
        expected=read_json(root/'manifest.json')
        names={name+'.py' for name in ('production_entrypoint','protected_install','trusted_admission',
            'local_session','trusted_controller','trusted_source','trust_ledger','owner_authorization',
            'expo_worker','remote_stop','github_remote','process_runtime','watchdog','supervision',
            'launcher_proof','live_runtime','live_deployment','live_proof')}
        if set(expected)!=names or deployment['modules']!=expected or deployment['launcherSha256']!=digest(executable):
            raise LauncherError('Landed main control closure required')
        closure=hashlib.sha256(''.join(k+':'+expected[k]+'\n' for k in sorted(expected)).encode()).hexdigest()
        release=protected(root/'releases'/closure,mode=0o700,directory=True)
        pointer = root/'current'
        if (not pointer.is_symlink() or pointer.lstat().st_uid != 0
                or os.readlink(pointer) != 'releases/'+closure
                or {p.name for p in release.iterdir()} != names
                or deployment.get('releaseDigest') != closure):
            raise LauncherError('Installed release pointer or provenance changed')
        for name,value in expected.items():
            if digest(protected(release/name,mode=0o500))!=value:
                raise LauncherError('Installed runtime changed')
        sys.path.insert(0,str(release))
        from live_runtime import dispatch
        action=operation.removeprefix('transport-')
        request=None
        if action not in ('watchdog','health'):
            raw=sys.stdin.buffer.read(65537)
            if len(raw)>65536:raise LauncherError('Operation request too large')
            request=json.loads(raw)
        return dispatch(root,action,request)
    approval = read_json(authority / 'authorization.json')
    if type(approval) is not dict:
        raise LauncherError('Protected authorization object required')
    fields = {'repositoryId', 'ownerId', 'reviewerId', 'head', 'base',
              'candidateSha256', 'artifactSha256', 'launcherSha256', 'releaseDigest',
              'configSha256', 'operations', 'issuedAt', 'expiresAt', 'revoked',
              'codespaceId', 'workspace'}
    # v2 is an explicit root-provisioned Owner policy, never a fabricated human
    # reviewer. This still permits only disabled-Live operations below.
    solo = type(approval) is dict and approval.get('policyVersion') == 'solo-owner-v2'
    if solo:
        fields = (fields - {'reviewerId'}) | {'policyVersion', 'ownerDecisionId', 'advisorySha256'}
    reviewer_valid = (solo and isinstance(approval.get('ownerDecisionId'), str)
        and re.fullmatch(r'[a-f0-9]{32}', approval['ownerDecisionId']) is not None
        and isinstance(approval.get('advisorySha256'), str)
        and re.fullmatch(r'[a-f0-9]{64}', approval['advisorySha256']) is not None) or (
        not solo and type(approval.get('reviewerId')) is int
        and approval['reviewerId'] > 0 and approval['reviewerId'] != 271889561)
    if (type(approval) is not dict or set(approval) != fields
            or type(approval['repositoryId']) is not int or approval['repositoryId'] != 1496080772
            or type(approval['ownerId']) is not int or approval['ownerId'] != 271889561
            or not reviewer_valid
            or type(approval['codespaceId']) is not int or approval['codespaceId'] != 55382543
            or approval['workspace'] != 'orange-guide-69j74gg74vjpf5r9v'
            or approval['revoked'] is not False
            or type(approval['operations']) is not list or not approval['operations']
            or any(op not in ('recover', 'stop', 'health', 'synthetic-proof')
                   for op in approval['operations'])
            or operation not in approval['operations']):
        raise LauncherError('Owner operation approval unavailable')
    for name in ('head', 'base', 'candidateSha256', 'artifactSha256',
                 'launcherSha256', 'releaseDigest', 'configSha256'):
        if not isinstance(approval[name], str) or not re.fullmatch(
                r'[a-f0-9]{%d}' % (40 if name in ('head', 'base') else 64), approval[name]):
            raise LauncherError('Exact reviewed identity required')
    start, end = (datetime.fromisoformat(approval[k].replace('Z', '+00:00'))
                  for k in ('issuedAt', 'expiresAt'))
    now = datetime.now(timezone.utc)
    if (start.tzinfo is None or end.tzinfo is None or not start <= now < end
            or not 0 < (end-start).total_seconds() <= 1200):
        raise LauncherError('Approval expired')
    if digest(executable) != approval['launcherSha256']:
        raise LauncherError('Launcher provenance changed')
    artifact = protected(root / 'candidate.tar', mode=0o600)
    if digest(artifact) != approval['artifactSha256']:
        raise LauncherError('Reviewed artifact changed')
    # Candidate metadata is data only, never executable configuration.
    candidate = read_json(root / 'candidate.json')
    if (type(candidate) is not dict or type(candidate.get('repositoryId')) is not int
            or candidate != {k: approval[k] for k in ('repositoryId', 'head', 'base', 'candidateSha256')}):
        raise LauncherError('Candidate identity changed')
    expected = read_json(root / 'manifest.json')
    modules = {name+'.py' for name in (
        'production_entrypoint', 'protected_install', 'trusted_admission', 'local_session',
        'trusted_controller', 'trusted_source', 'trust_ledger', 'owner_authorization',
        'expo_worker', 'remote_stop', 'github_remote', 'process_runtime', 'watchdog',
        'supervision', 'launcher_proof', 'live_runtime', 'live_deployment', 'live_proof')}
    if (type(expected) is not dict or set(expected) != modules
            or any(not isinstance(v, str) or not re.fullmatch(r'[a-f0-9]{64}', v)
                   for v in expected.values())):
        raise LauncherError('Reviewed module closure required')
    closure = hashlib.sha256(''.join(k+':'+expected[k]+'\n'
                             for k in sorted(expected)).encode()).hexdigest()
    if closure != approval['releaseDigest']:
        raise LauncherError('Unapproved executable closure')
    releases = protected(root / 'releases', mode=0o700, directory=True)
    pointer = root / 'current'
    if (not pointer.is_symlink() or pointer.lstat().st_uid != 0
            or os.readlink(pointer) != 'releases/'+closure):
        raise LauncherError('Release pointer changed')
    release = protected(releases / closure, mode=0o700, directory=True)
    if {p.name for p in release.iterdir()} != modules:
        raise LauncherError('Executable file set changed')
    for name, hashed in expected.items():
        if digest(protected(release/name, mode=0o500)) != hashed:
            raise LauncherError('Executable integrity changed')
    config = read_json(root / 'control.json')
    if (type(config) is not dict or set(config) != {'repositoryId', 'codespaceId', 'workspace', 'installDigest',
                        'stateDirectory', 'liveEnabled'}
            or type(config.get('repositoryId')) is not int
            or type(config.get('codespaceId')) is not int
            or not isinstance(config.get('stateDirectory'), str)
            or not Path(config['stateDirectory']).is_absolute()
            or digest(root / 'control.json') != approval['configSha256']
            or type(config) is not dict or config.get('liveEnabled') is not False
            or config.get('repositoryId') != approval['repositoryId']
            or config.get('codespaceId') != approval['codespaceId']
            or config.get('workspace') != approval['workspace']
            or config.get('installDigest') != closure):
        raise LauncherError('Untrusted control configuration')
    # The only new import path is the fully checked, root-owned release.
    if any(name[:-3] in sys.modules for name in modules):
        raise LauncherError('Fresh interpreter required')
    sys.path.insert(0, str(release))
    from protected_install import ProtectedInstallation, require_existing_ledger
    installation = ProtectedInstallation(source=root, install_root=root, expected=expected)
    installation.current()
    require_existing_ledger(config['stateDirectory'])
    if operation == 'synthetic-proof':
        from launcher_proof import prove
        admitted = (authority / 'authorization.json').read_bytes()

        def still_authorized():
            try:
                return (read_json(authority / 'authorization.json') == approval
                        and (authority / 'authorization.json').read_bytes() == admitted
                        and datetime.now(timezone.utc) < end)
            except Exception:
                return False
        return prove(installation, config, approval, still_authorized)
    from production_entrypoint import installed_operation
    return installed_operation(installation, operation)


if __name__ == '__main__':
    try:
        if len(sys.argv) != 4:
            raise LauncherError('Fixed operation arguments required')
        print(json.dumps(launch(*sys.argv[1:])))
    except BaseException:
        print('{"status":"DENIED"}')
        sys.exit(1)
