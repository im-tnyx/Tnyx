"""Explicit trusted-main installation and credential-free preparation; never activates Live.

Callers authenticate current main and exact reviewed source before invoking these
helpers. Container images require separately configured immutable digest pins.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import shlex
import stat
import subprocess
import tempfile
import uuid

from protected_install import ProtectedInstallation, InstallError, protected_path, _directory, _file, MODULES, read_protected_json

NODE_IMAGE = 'node:24.22.3-bookworm@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98'
ROOT = '/var/lib/tnyx-control'


def require(ok, reason):
    if not ok:
        raise InstallError(reason)


def command(args, *, timeout=120):
    result = subprocess.run(args, capture_output=True, timeout=timeout, check=False,
        env={'PATH':'/usr/bin:/bin', 'HOME':'/nonexistent'}, cwd='/', stdin=subprocess.DEVNULL)
    require(result.returncode == 0, 'Trusted deployment command failed')
    return result.stdout


def image_pin(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-z0-9][a-zA-Z0-9._/:+-]*@sha256:[a-f0-9]{64}', value),
            'Immutable configured image required')
    return value


def control_image_pin(value):
    if isinstance(value, str) and re.fullmatch(r'sha256:[a-f0-9]{64}', value):
        return value
    return image_pin(value)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def install_control(source_repo, root, *, main_sha, expected_tree, modules, config,
                    signature_format, trust_file, run=command):
    """Install exact signed main Git blobs; worktree bytes are never executable input.

    Git verify-commit must succeed using a preconfigured authorized signer. The
    caller must separately authenticate freshness of origin/main through GitHub.
    This function does not fetch, trust a PR, issue authority or initialize ledger.
    """
    require(os.name == 'posix' and os.geteuid() == 0, 'Root POSIX installer required')
    require(all(isinstance(x, str) and re.fullmatch('[a-f0-9]{40}', x)
                for x in (main_sha, expected_tree)), 'Exact main identity required')
    source_repo, root = Path(source_repo), Path(root)
    require(source_repo.is_absolute() and not source_repo.is_symlink(), 'Exact Git repository required')
    _directory(source_repo,0o700)
    _directory(source_repo/'.git',0o700)
    trust_file = protected_path(Path(trust_file))
    _file(trust_file,0o600)
    require(signature_format in ('ssh','openpgp'), 'Explicit supported signature format required')
    _directory(root, 0o700)
    require(set(modules) == MODULES and len(modules) == len(MODULES), 'Exact control closure required')
    require(not any(root.iterdir()), 'Fresh empty installation root required')
    require(type(config) is dict and config.get('repositoryId') == 1496080772
            and config.get('codespaceId') == 55382543
            and config.get('workspace') == 'orange-guide-69j74gg74vjpf5r9v'
            and config.get('liveEnabled') is False, 'Disabled dedicated configuration required')
    require(set(config) == {'repositoryId','codespaceId','workspace','stateDirectory','liveEnabled'},
            'Exact initial configuration required')
    state = Path(config['stateDirectory'])
    require(state.is_absolute() and '..' not in state.parts, 'Protected state path required')
    _directory(state, 0o700)
    git = ['/usr/bin/git', '--no-replace-objects','-c', 'safe.directory=' + str(source_repo), '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
           '-c', 'core.useReplaceRefs=false', '-C', str(source_repo)]
    for ref in ('HEAD', 'refs/remotes/origin/main'):
        require(run(git + ['rev-parse', ref]).decode().strip() == main_sha, 'Trusted main revision drift')
    require(run(git + ['rev-parse', main_sha + '^{tree}']).decode().strip() == expected_tree,
            'Trusted main tree mismatch')
    # Root-provisioned trust files, fixed programs and no user GPG options. A
    # repository-local gpg.* override cannot execute a program or choose keys.
    with tempfile.TemporaryDirectory(prefix='tnyx-verify-') as directory:
        verification = Path(directory)
        verification.chmod(0o700)
        wrapper = verification/'gpg'
        script = ('#!/bin/sh\nexec /usr/bin/gpg --no-options --homedir ' + shlex.quote(directory)
            + ' --no-default-keyring --keyring ' + shlex.quote(str(trust_file))
            + ' --no-auto-key-retrieve --no-auto-key-import --trust-model always "$@"\n')
        write(wrapper,script.encode(),0o500)
        verification_git = git + ['-c','gpg.format=' + signature_format,
            '-c','gpg.ssh.program=/usr/bin/ssh-keygen','-c','gpg.ssh.allowedSignersFile=' + str(trust_file),
            '-c','gpg.program=' + str(wrapper),'-c','gpg.openpgp.program=' + str(wrapper),
            '-c','gpg.x509.program=/usr/bin/false','-c','gpg.minTrustLevel=undefined']
        raw = run(git + ['cat-file','commit',main_sha])
        expected_marker = b'gpgsig -----BEGIN ' + (b'SSH SIGNATURE-----' if signature_format == 'ssh' else b'PGP SIGNATURE-----')
        require(expected_marker in raw.split(b'\n\n',1)[0], 'Commit signature format mismatch')
        run(verification_git + ['verify-commit', main_sha])
    launcher = run(git + ['show', main_sha + ':scripts/codespaces/trusted_launcher.py'])
    require(0 < len(launcher) <= 16 * 1024**2, 'Launcher size invalid')
    recipe = run(git + ['show', main_sha + ':scripts/codespaces/live-control.Dockerfile'])
    require(0 < len(recipe) <= 65536, 'Image recipe size invalid')
    closure = {}
    # ProtectedInstallation expects a staging directory protected from worker writes.
    with tempfile.TemporaryDirectory(prefix='.source-', dir=root) as directory:
        stage = Path(directory)
        stage.chmod(0o700)
        for name in sorted(modules):
            data = run(git + ['show', main_sha + ':scripts/codespaces/' + name])
            require(0 < len(data) <= 16 * 1024**2, 'Control module size invalid')
            closure[name] = digest(data)
            write(stage / name, data, 0o500)
        install = ProtectedInstallation(source=stage, install_root=root, expected=closure)
        release = install.install()
    config = dict(config, installDigest=install.digest)
    # Existing deployment/ledger is never replaced or reset.
    write(root / 'manifest.json', (json.dumps(closure, sort_keys=True) + '\n').encode())
    write(root / 'control.json', (json.dumps(config, sort_keys=True) + '\n').encode())
    write(root / 'protected_install.py', (release / 'protected_install.py').read_bytes(), 0o500)
    write(root / 'trusted_launcher.py', launcher, 0o500)
    write(root / 'live-control.Dockerfile',recipe,0o500)
    provenance = dict(mainSha=main_sha, tree=expected_tree, releaseDigest=install.digest,
                      modules=closure, launcherSha256=digest(launcher), signatureFormat=signature_format,
                      dockerfileSha256=digest(recipe),trustFileSha256=digest(trust_file.read_bytes()),
                      liveEnabled=False, ledgerInitialized=False)
    write(root / 'deployment.json', (json.dumps(provenance, sort_keys=True) + '\n').encode())
    return provenance


def installed_recipe(context):
    context=Path(context)
    _directory(context,0o700)
    _file(context/'live-control.Dockerfile',0o500)
    provenance=read_protected_json(context/'deployment.json')
    data=(context/'live-control.Dockerfile').read_bytes()
    require(provenance.get('dockerfileSha256') == digest(data), 'Trusted-main image recipe changed')
    return data


def build_control_image(context, *, python_image, docker_cli_image, run=command):
    """Build a tool-only watchdog image; same installed host release is mounted by supervisor."""
    python_image, docker_cli_image = image_pin(python_image), image_pin(docker_cli_image)
    dockerfile = installed_recipe(context)
    # Docker context contains only the trusted Dockerfile, no repository, keys or source.
    with tempfile.TemporaryDirectory(prefix='tnyx-image-') as directory:
        stage = Path(directory)
        write(stage / 'Dockerfile', dockerfile)
        iid = stage / 'image.id'
        run(['/usr/bin/docker','--host=unix:///var/run/docker.sock','build','--pull','--target','control',
             '--build-arg','PYTHON_IMAGE=' + python_image,
             '--build-arg','DOCKER_CLI_IMAGE=' + docker_cli_image,
             '--build-arg','NODE_IMAGE=' + NODE_IMAGE,
             '--iidfile',str(iid),str(stage)], timeout=600)
        identity = iid.read_text().strip()
    require(re.fullmatch('sha256:[a-f0-9]{64}', identity), 'Built image identity unavailable')
    return dict(imageId=identity, imageRef=identity, pythonImage=python_image, dockerCliImage=docker_cli_image,
                dockerfileSha256=digest(dockerfile), releaseMount=ROOT, liveEnabled=False)


def build_worker_image(context, *, run=command):
    """Pinned standard Node/pnpm image; runtime Corepack network is disabled."""
    dockerfile=installed_recipe(context)
    with tempfile.TemporaryDirectory(prefix='tnyx-worker-image-') as directory:
        stage=Path(directory)
        write(stage/'Dockerfile',dockerfile)
        iid=stage/'image.id'
        # Unselected control stages are never built. Valid pinned placeholder
        # arguments allow the common Dockerfile to parse without external input.
        run(['/usr/bin/docker','--host=unix:///var/run/docker.sock','build','--pull','--target','worker',
             '--build-arg','NODE_IMAGE='+NODE_IMAGE,'--build-arg','PYTHON_IMAGE='+NODE_IMAGE,
             '--build-arg','DOCKER_CLI_IMAGE='+NODE_IMAGE,'--iidfile',str(iid),str(stage)],timeout=600)
        identity=iid.read_text().strip()
    require(re.fullmatch('sha256:[a-f0-9]{64}',identity), 'Worker image identity unavailable')
    return dict(imageId=identity,imageRef=identity,nodeImage=NODE_IMAGE,pnpm='10.34.10',
                runtimeDownloads=False,dockerfileSha256=digest(dockerfile))


def session_home(parent, generation, *, uid=1000, gid=1000):
    """New authority for one exact generation; never reuse auth across PRs/sessions."""
    parent = Path(parent)
    _directory(parent, 0o700)
    require(re.fullmatch('[a-f0-9]{32}', generation) and uid == 1000 and gid == 1000,
            'Exact worker generation/identity required')
    path = parent / generation
    path.mkdir(mode=0o700)
    os.chown(path, uid, gid)
    return path


def cleanup_home(parent, generation, *, stopped, image=None, run=command):
    parent = Path(parent)
    _directory(parent, 0o700)
    require(stopped is True and re.fullmatch('[a-f0-9]{32}', generation), 'Verified Stop required')
    path = parent / generation
    if not path.exists() and not path.is_symlink():
        return
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 1000 and not path.is_mount(),
            'Unexpected session authority root')
    if image is not None:
        control_image_pin(image)
        # The trusted watchdog drops every capability and cannot bypass the
        # worker's0700 permissions. A fixed, equally unprivileged cleanup worker
        # sees only this stopped generation, no credentials or other host paths.
        docker=['/usr/bin/docker','--host=unix:///var/run/docker.sock']
        script=("import pathlib,shutil; r=pathlib.Path('/session-home'); "
                "assert shutil.rmtree.avoids_symlink_attacks; "
                "[(p.unlink() if p.is_symlink() or p.is_file() else shutil.rmtree(p)) for p in r.iterdir()]; "
                "assert not any(r.iterdir())")
        container=run(docker+['create','--pull=never','--network=none','--user=1000:1000',
            '--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=32',
            '--memory=128m','--memory-swap=128m','--cpus=0.5','--log-driver=none',
            '--mount','type=bind,src='+str(path)+',dst=/session-home',
            '--entrypoint','/usr/bin/python3',image,'-ISB','-c',script],timeout=20).decode().strip()
        require(re.fullmatch('[a-f0-9]{64}',container), 'Cleanup container identity unavailable')
        try:
            run(docker+['start','-a',container],timeout=30)
        finally:
            run(docker+['rm','--force',container],timeout=20)
            require(not run(docker+['container','ls','-aq','--filter','id='+container]).strip(),
                    'Cleanup container removal unverified')
        path.rmdir()
        require(not path.exists() and not path.is_symlink(), 'Session authority cleanup failed')
        return
    # Never traverse worker-created symlinks or nested mount points.
    for current, directories, files in os.walk(path, followlinks=False):
        require(not Path(current).is_mount(), 'Mounted session content blocks cleanup')
        for name in directories:
            require(not (Path(current) / name).is_mount(), 'Mounted session content blocks cleanup')
    require(shutil.rmtree.avoids_symlink_attacks, 'Safe session removal unavailable')
    shutil.rmtree(path)
    require(not path.exists() and not path.is_symlink(), 'Session authority cleanup failed')


def prepare_dependencies(source, destination, *, head, image=NODE_IMAGE, run=command):
    """Frozen no-lifecycle install inside a credential-free bounded Node container.

    Caller materializes exact reviewed source first. Destination retains the full
    pnpm symlink graph and must be mounted read-only as the worker source later.
    No source scripts, Expo authentication or host package commands execute here.
    """
    require(image == NODE_IMAGE or (isinstance(image,str) and re.fullmatch('sha256:[a-f0-9]{64}',image)),
            'Reviewed dependency Node image required')
    source, destination = Path(source), Path(destination)
    require(isinstance(head, str) and re.fullmatch('[a-f0-9]{40}', head) and source.is_absolute()
            and destination.is_absolute() and source.is_dir() and not source.is_symlink()
            and not destination.exists() and not destination.is_symlink(), 'Fresh source preparation required')
    _directory(destination.parent, 0o700)
    _directory(source, 0o700)
    require(not (source / 'node_modules').exists(), 'Fresh dependency-free source required')
    if (source / '.git').exists():
        git = ['/usr/bin/git','--no-replace-objects','-c','safe.directory=' + str(source),'-c','core.fsmonitor=false',
               '-c','core.hooksPath=/dev/null','-C',str(source)]
        require(run(git + ['rev-parse','HEAD']).decode().strip() == head
                and not run(git + ['status','--porcelain=v1','--untracked-files=all']).strip(),
                'Exact clean dependency source required')
    source_files = {}
    for path in [source, *source.rglob('*')]:
        if '.git' in path.relative_to(source).parts:
            continue
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), 'Nonregular source input')
        if path.is_file():
            source_files[path.relative_to(source).as_posix()] = digest(path.read_bytes())
    lock = digest((source / 'pnpm-lock.yaml').read_bytes())
    shutil.copytree(source, destination, ignore=lambda path, names: {'.git'} if '.git' in names else set())
    for path in [destination, *destination.rglob('*')]:
        os.chown(path, 1000, 1000)
        path.chmod(0o700 if path.is_dir() else 0o600 | (path.stat().st_mode & 0o111))
    docker = ['/usr/bin/docker','--host=unix:///var/run/docker.sock']
    name = 'tnyx-deps-' + uuid.uuid4().hex
    removable = True
    try:
        if image == NODE_IMAGE:
            # BuildKit's base cache is not always a runnable local image.
            run(docker+['pull',image],timeout=180)
        container = run(docker + ['create','--name',name,'--pull=never',
             '--network=bridge','--user=1000:1000','--read-only','--cap-drop=ALL',
             '--security-opt=no-new-privileges','--memory=2g','--memory-swap=2g','--cpus=2',
             '--pids-limit=256','--tmpfs','/tmp:rw,nosuid,nodev,size=1073741824,uid=1000,gid=1000',
             '--env','HOME=/tmp','--env','CI=1','--env','COREPACK_ENABLE_PROJECT_SPEC=0',
             '--mount','type=bind,src=' + str(destination) + ',dst=/workspace',
             '--workdir','/workspace',image,'corepack','pnpm@10.34.10','install',
             '--frozen-lockfile','--ignore-scripts','--ignore-pnpmfile'], timeout=30).decode().strip()
        require(re.fullmatch('[a-f0-9]{64}', container), 'Dependency container identity unavailable')
        removable = False
        try:
            run(docker + ['start','-a',container], timeout=900)
        finally:
            run(docker + ['rm','--force',container], timeout=30)
            require(not run(docker + ['container','ls','-aq','--filter','id=' + container]).strip(),
                    'Dependency container absence unverified')
            removable = True
        require(digest((destination / 'pnpm-lock.yaml').read_bytes()) == lock, 'Frozen dependency lock changed')
        require(all((destination / name).is_file() and not (destination / name).is_symlink()
                    and digest((destination / name).read_bytes()) == expected
                    for name, expected in source_files.items()), 'Prepared source changed')
        # Seal host authority after the unprivileged preparation container exits.
        for path in [destination, *destination.rglob('*')]:
            if path.is_symlink():
                require(path.resolve().is_relative_to(destination.resolve()), 'Dependency symlink escapes source')
                os.lchown(path, 0, 0)
            else:
                require(path.is_file() or path.is_dir(), 'Special dependency input')
                os.chown(path, 0, 0)
                path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644)
        return dict(head=head, lockSha256=lock, sourceFilesSha256=digest(json.dumps(source_files, sort_keys=True).encode()),
                    root=str(destination), image=image,
                    lifecycleScripts=False, credentialsProvided=False)
    except Exception:
        if removable and destination.exists():
            shutil.rmtree(destination)
        raise


def validate_runtime_config(config, *, main_sha, initial=True):
    fields={'repositoryId','codespaceId','workspace','controlSha','workflowId','liveEnabled','hostedAcceptance',
            'source','dependencies','archive','pr','head','base','archiveSha256','toolchain','identity',
            'workerProfile','dependencyMounts','workerImage','network','authHomeParent','stateDirectory',
            'expoAuthTemplate','controlImage'}
    require(type(config) is dict and fields <= set(config)
            and set(config) <= fields | {'installDigest','advisoryReviews'}, 'Exact protected runtime fields required')
    require(type(config) is dict and type(config.get('liveEnabled')) is bool
            and type(config.get('hostedAcceptance')) is bool
            and (not initial or (config['liveEnabled'] is False and config['hostedAcceptance'] is False))
            and config.get('controlSha') == main_sha
            and type(config.get('workflowId')) is int and config['workflowId'] > 0,
            'Disabled trusted runtime configuration required')
    require(config.get('repositoryId') == 1496080772 and config.get('codespaceId') == 55382543
            and config.get('workspace') == 'orange-guide-69j74gg74vjpf5r9v', 'Dedicated runtime identity required')
    require(type(config.get('pr')) is int and config['pr'] > 0
            and config.get('base') == main_sha
            and isinstance(config.get('head'), str) and re.fullmatch('[a-f0-9]{40}', config['head'])
            and isinstance(config.get('archiveSha256'), str) and re.fullmatch('[a-f0-9]{64}', config['archiveSha256'])
            and type(config.get('toolchain')) is dict and type(config.get('identity')) is dict
            and set(config['identity']) == {'owner','slug','projectId'}
            and all(isinstance(value,str) and value for value in config['identity'].values()),
            'Reviewed runtime source identity required')
    for name in ('workerImage', 'controlImage'):
        control_image_pin(config[name])
    for name in ('source','dependencies','archive','authHomeParent','stateDirectory','expoAuthTemplate'):
        path = Path(config[name])
        require(path.is_absolute() and '..' not in path.parts, 'Absolute protected assembly paths required')
    require(Path(config['dependencies']) != Path(config['source'])
            and not Path(config['dependencies']).is_relative_to(Path(config['source'])),
            'Dependencies must remain separate from source')
    require(type(config.get('dependencyMounts')) is dict and config['dependencyMounts'],
            'Prepared dependency mounts required')
    for target, source in config['dependencyMounts'].items():
        require(isinstance(target, str) and target.startswith('/workspace/') and target.endswith('/node_modules')
                and '..' not in Path(target).parts and Path(source).is_absolute()
                and Path(source).is_relative_to(Path(config['dependencies'])), 'Dependency mount escapes prepared root')
    require(isinstance(config.get('network'), str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{2,80}', config['network'])
            and config['network'] not in ('host','bridge','none'), 'Dedicated worker network required')
    expected = dict(image=config['workerImage'], network=config['network'], source=config['source'],
        dependencies=config['dependencies'], authHomeParent=config['authHomeParent'], mounts=config['dependencyMounts'])
    require(config.get('workerProfile') == expected, 'Reviewed worker profile mismatch')
    return config


def install_runtime_config(root, config, *, main_sha):
    """Write reviewed protected assembly inputs without permitting activation."""
    root = Path(root)
    _directory(root, 0o700)
    validate_runtime_config(config, main_sha=main_sha)
    deployed=read_protected_json(root/'deployment.json')
    control=read_protected_json(root/'control.json')
    require(config.get('installDigest') == deployed['releaseDigest'] == control['installDigest']
            and config['controlSha'] == deployed['mainSha'], 'Runtime and installed release differ')
    write(root / 'runtime.json', (json.dumps(config, sort_keys=True) + '\n').encode())
    return {'liveEnabled':False, 'hostedAcceptance':False, 'controlSha':main_sha}


def prepare_source(root, config, request, *, run=command):
    """Materialize an already authenticated exact PR; never interpret a request as authority.

    The runtime caller authenticates GitHub/main/run/Owner approval before this
    call. No token is persisted or provided to Git or the preparation container.
    New source roots are generation scoped; previous source is not overwritten.
    """
    root = Path(root)
    _directory(root, 0o700)
    validate_runtime_config(config,main_sha=config.get('controlSha'),initial=False)
    deployed=read_protected_json(root/'deployment.json')
    require(config.get('installDigest') == deployed['releaseDigest']
            and config['controlSha'] == deployed['mainSha'], 'Preparation control release changed')
    require(type(request) is dict and request.get('operation') == 'prepare'
            and type(request.get('pr')) is int and request['pr'] > 0
            and request.get('controlSha') == config['controlSha']
            and isinstance(request.get('head'), str) and re.fullmatch('[a-f0-9]{40}', request['head']),
            'Exact authenticated preparation selection required')
    prepared = root / 'prepared'
    if not prepared.exists():
        prepared.mkdir(mode=0o700)
    _directory(prepared, 0o700)
    package = prepared / uuid.uuid4().hex
    package.mkdir(mode=0o700)
    source, dependencies, archive = package/'source', package/'dependencies', package/'source.tar'
    git = ['/usr/bin/git','--no-replace-objects','-c','credential.helper=','-c','core.hooksPath=/dev/null',
           '-c','core.fsmonitor=false','-c','core.useReplaceRefs=false','-c','protocol.file.allow=never']
    # Empty templates prevent global Git hooks/configuration from becoming input.
    run(git + ['-c','init.templateDir=','init',str(source)])
    source.chmod(0o700)
    git += ['-C',str(source)]
    run(git + ['remote','add','origin','https://github.com/im-tnyx/Tnyx.git'])
    run(git + ['fetch','--no-tags','--depth=1','origin',request['head']], timeout=180)
    inventory = run(git + ['ls-tree','-r','-z',request['head']]).decode().split('\0')
    require(0 < len(inventory) <= 20001, 'Bounded source inventory required')
    for item in inventory:
        if not item:
            continue
        metadata, name = item.split('\t',1)
        mode, kind, oid = metadata.split()
        require(mode in ('100644','100755') and kind == 'blob' and '\\' not in name
                and not name.startswith('/') and '..' not in Path(name).parts
                and not any(part in ('.git','node_modules') for part in Path(name).parts),
                'Unsupported executable source entry')
    run(git + ['checkout','--detach',request['head']])
    require(run(git + ['rev-parse','HEAD']).decode().strip() == request['head']
            and not run(git + ['status','--porcelain=v1','--untracked-files=all']).strip(),
            'Prepared Git revision changed')
    # Archive identity must describe every admitted tracked blob. PR-authored
    # export-ignore/export-subst attributes cannot alter the captured source.
    info=source/'.git/info'
    info.mkdir(mode=0o700,exist_ok=True)
    write(info/'attributes',b'* -export-ignore -export-subst\n',0o600)
    data = run(git + ['archive','--worktree-attributes','--format=tar',request['head']])
    require(0 < len(data) <= 256 * 1024**2, 'Source archive exceeds limit')
    write(archive,data,0o400)
    dependency_receipt = prepare_dependencies(source,dependencies,head=request['head'],image=config['workerImage'],run=run)
    for path in [source,*source.rglob('*')]:
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), 'Source changed during dependency preparation')
        os.chown(path,0,0)
        executable=bool(path.stat().st_mode&0o111)
        path.chmod((0o700 if path.is_dir() else 0o600) if '.git' in path.relative_to(source).parts
                   else (0o755 if path.is_dir() or executable else 0o644))
    mounts = {}
    for current, directories, files in os.walk(dependencies, followlinks=False):
        if 'node_modules' in directories:
            location = Path(current)/'node_modules'
            relative = location.relative_to(dependencies).as_posix()
            mounts['/workspace/' + relative] = str(location)
            directories.remove('node_modules')
    require('/workspace/node_modules' in mounts and '/workspace/apps/mobile/node_modules' in mounts,
            'Workspace dependency graph incomplete')
    # runc must not create mount targets under a readonly source bind. Empty
    # ignored directories do not alter the tracked executable-file inventory.
    for target in list(mounts) + ['/workspace/apps/mobile/.expo']:
        mountpoint=source/Path(target).relative_to('/workspace')
        mountpoint.mkdir(parents=True,exist_ok=True)
        mountpoint.chmod(0o755)
    updated = dict(config, source=str(source), dependencies=str(dependencies), archive=str(archive),
        pr=request['pr'],head=request['head'],base=config['controlSha'],archiveSha256=digest(data),dependencyMounts=mounts)
    updated['workerProfile'] = dict(image=updated['workerImage'], network=updated['network'],
        source=str(source), dependencies=str(dependencies),authHomeParent=updated['authHomeParent'],mounts=mounts)
    validate_runtime_config(updated,main_sha=config['controlSha'],initial=False)
    pending = root / ('.runtime-' + uuid.uuid4().hex)
    write(pending,(json.dumps(updated,sort_keys=True)+'\n').encode())
    os.replace(pending,root/'runtime.json')
    return updated


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    install = commands.add_parser('install')
    for name in ('source','root','config'):
        install.add_argument('--' + name, type=Path, required=True)
    install.add_argument('--main-sha', required=True)
    install.add_argument('--tree', required=True)
    install.add_argument('--initialize-ledger', action='store_true')
    install.add_argument('--signature-format',choices=('ssh','openpgp'),required=True)
    install.add_argument('--trust-file',type=Path,required=True)
    image = commands.add_parser('build-image')
    image.add_argument('--context', type=Path, required=True)
    image.add_argument('--python-image', required=True)
    image.add_argument('--docker-cli-image', required=True)
    worker=commands.add_parser('build-worker-image')
    worker.add_argument('--context',type=Path,required=True)
    deps = commands.add_parser('prepare-deps')
    deps.add_argument('--source', type=Path, required=True)
    deps.add_argument('--destination', type=Path, required=True)
    deps.add_argument('--head', required=True)
    preparation=commands.add_parser('prepare-source')
    for name in ('root','config','request'):
        preparation.add_argument('--'+name,type=Path,required=True)
    for operation in ('session-home','cleanup-home'):
        home = commands.add_parser(operation)
        home.add_argument('--parent', type=Path, required=True)
        home.add_argument('--generation', required=True)
        if operation == 'cleanup-home':
            home.add_argument('--verified-stopped', action='store_true', required=True)
            home.add_argument('--image')
    args = parser.parse_args(argv)
    require(os.name == 'posix' and os.geteuid() == 0, 'Root POSIX deployment required')
    if args.operation == 'install':
        require(args.root == Path(ROOT), 'Fixed control installation root required')
        from protected_install import MODULES, read_protected_json, require_existing_ledger
        from trust_ledger import TrustLedger
        runtime = read_protected_json(args.config)
        validate_runtime_config(runtime,main_sha=args.main_sha)
        control = {name:runtime[name] for name in
            ('repositoryId','codespaceId','workspace','stateDirectory','liveEnabled')}
        state = Path(control['stateDirectory'])
        _directory(state, 0o700)
        if args.initialize_ledger:
            require(not any(state.iterdir()), 'Only an empty initial state may initialize a ledger')
        else:
            require_existing_ledger(state)
        result = install_control(args.source,args.root,main_sha=args.main_sha,expected_tree=args.tree,
                                 modules=sorted(MODULES),config=control,signature_format=args.signature_format,
                                 trust_file=args.trust_file)
        if args.initialize_ledger:
            TrustLedger(state)
        runtime=dict(runtime,installDigest=result['releaseDigest'])
        result['runtime'] = install_runtime_config(args.root,runtime,main_sha=args.main_sha)
    elif args.operation == 'build-image':
        result = build_control_image(args.context,python_image=args.python_image,docker_cli_image=args.docker_cli_image)
    elif args.operation == 'prepare-deps':
        result = prepare_dependencies(args.source,args.destination,head=args.head)
    elif args.operation == 'build-worker-image':
        result = build_worker_image(args.context)
    elif args.operation == 'prepare-source':
        from protected_install import read_protected_json
        updated=prepare_source(args.root,read_protected_json(args.config),read_protected_json(args.request))
        result={name:updated[name] for name in ('source','dependencies','archive','pr','head','base','archiveSha256','dependencyMounts')}
    elif args.operation == 'session-home':
        result = {'path':str(session_home(args.parent,args.generation))}
    else:
        cleanup_home(args.parent,args.generation,stopped=args.verified_stopped,image=args.image)
        result = {'status':'REMOVED'}
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Protected deployment rejected; inspect reviewed configuration and provenance')
