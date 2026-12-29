"""Independent read-only source/dependency inventory for controller admission.

This probes bytes and Git identity; human review and grant issuance are separate.
"""

import hashlib
import os
from pathlib import Path
import stat
import subprocess

from trusted_admission import REQUIRED_CLOSURE, REPOSITORY, REPOSITORY_ID


class SourceError(ValueError):
    pass


def _git(root, *args):
    result = subprocess.run(['git', '-c', f'safe.directory={root}', '-C', str(root), *args],
                            capture_output=True, timeout=20, check=False)
    if result.returncode:
        raise SourceError('Git source verification failed')
    return result.stdout


def _regular(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise SourceError('Nonregular executable source input')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    after = path.lstat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
        raise SourceError('Executable input changed while hashing')
    return digest


def _category(path):
    name = path.rsplit('/', 1)[-1]
    if name in ('package.json', 'pnpm-workspace.yaml', '.npmrc'):
        return 'manifests'
    if name in ('pnpm-lock.yaml', 'package-lock.json', 'yarn.lock'):
        return 'lockfiles'
    if name.startswith(('app.config.', 'app.json')):
        return 'expoConfig'
    if name.startswith('metro.config.'):
        return 'metroConfig'
    if name.startswith('babel.config.'):
        return 'babelConfig'
    if path.startswith(('plugins/', 'apps/mobile/plugins/')):
        return 'expoPlugins'
    if path.startswith(('apps/mobile/android/', 'apps/mobile/ios/')):
        return 'nativeConfig'
    if name in ('preinstall', 'install', 'postinstall', 'prepare') or path.startswith('scripts/'):
        return 'lifecycleScripts'
    if path.startswith(('apps/mobile/', 'packages/')):
        return 'application'
    return 'otherRuntimeInputs'


def _inventory(root, excluded, *, allow_internal_links=False):
    entries = {}
    errors = []
    def onerror(error):
        errors.append(error)
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False, onerror=onerror):
        parent = Path(current)
        dirs[:] = sorted(d for d in dirs if (parent / d).relative_to(root).as_posix() not in excluded)
        for name in list(dirs):
            path = parent / name
            if path.is_symlink():
                if not allow_internal_links:
                    raise SourceError('Symlink directory in source')
                entries[path.relative_to(root).as_posix() + '/'] = _link_digest(path, root)
                dirs.remove(name)
        for name in sorted(files):
            path = parent / name
            relative = path.relative_to(root).as_posix()
            if relative in excluded:
                continue
            entries[relative] = _link_digest(path, root) if path.is_symlink() and allow_internal_links else _regular(path)
    if errors:
        raise SourceError('Executable input inventory incomplete')
    return entries


def _link_digest(path, root):
    target = path.resolve(strict=True)
    if root not in target.parents or not os.readlink(path):
        raise SourceError('Dependency symlink escapes closure')
    return hashlib.sha256(('link:' + target.relative_to(root).as_posix()).encode()).hexdigest()


class TrustedSourceProbe:
    """Controller-owned probe of a sealed checkout plus prepared dependency tree.

    Caller supplies authoritative PR/base/archive and reviewed tool/identity/profile
    inputs. They are never read from PR-generated receipts.
    """
    def __init__(self, source, dependencies, archive, *, pr, head, base, archive_sha256,
                 codespace_id, workspace, platform, toolchain, identity,
                 worker_profile, policy_version):
        if any(Path(path).is_symlink() for path in (source, dependencies, archive)):
            raise SourceError('Executable input root must not be a symlink')
        self.source = Path(source).resolve(strict=True)
        self.dependencies = Path(dependencies).resolve(strict=True)
        self.archive = Path(archive).resolve(strict=True)
        if self.dependencies == self.source or self.source in self.dependencies.parents:
            raise SourceError('Dependencies must be outside immutable source')
        self.fields = dict(pr=pr, head=head, base=base, archiveSha256=archive_sha256,
                           codespaceId=codespace_id, workspace=workspace,
                           platform=platform, toolchain=toolchain, identity=identity,
                           workerProfile=worker_profile, policyVersion=policy_version)

    def __call__(self):
        source = self.source
        if source.is_symlink() or not source.is_dir():
            raise SourceError('Invalid source root')
        if _regular(self.archive) != self.fields['archiveSha256']:
            raise SourceError('Immutable source archive changed')
        head = _git(source, 'rev-parse', 'HEAD').decode().strip()
        if head != self.fields['head']:
            raise SourceError('Exact source HEAD changed')
        tree = _git(source, 'rev-parse', 'HEAD^{tree}').decode().strip()
        staged = _git(source, 'ls-tree', '-r', '-z', 'HEAD').decode().split('\0')
        tracked = set()
        for line in staged:
            if not line:
                continue
            metadata, path = line.split('\t', 1)
            mode, kind, object_id = metadata.split()
            if mode not in ('100644', '100755') or kind != 'blob':
                raise SourceError('Unsupported source Git mode')
            tracked.add(path)
        entries = _inventory(source, {'.git'})
        if set(entries) != tracked:
            raise SourceError('Unexpected tracked or untracked source input')
        # Git status can trust assume-unchanged/skip-worktree index bits. Compare
        # every executable byte directly with the immutable HEAD blob instead.
        for line in staged:
            if not line:
                continue
            metadata, path = line.split('\t', 1)
            mode, _kind, object_id = metadata.split()
            if hashlib.sha256(_git(source, 'cat-file', 'blob', object_id)).hexdigest() != entries[path]:
                raise SourceError('Executable source differs from HEAD blob')
            executable = bool((source / path).stat().st_mode & 0o111)
            if os.name == 'posix' and executable != (mode == '100755'):
                raise SourceError('Executable source mode differs from HEAD')
        if _git(source, 'status', '--porcelain', '-z'):
            raise SourceError('Source checkout is not immutable clean HEAD')
        deps = _inventory(self.dependencies, set(), allow_internal_links=True)
        if not deps:
            raise SourceError('Dependency closure missing')
        closure = {category: {} for category in REQUIRED_CLOSURE}
        for path, digest in entries.items():
            closure[_category(path)][path] = digest
        closure['transitiveDependencies'] = {'dependency/' + path: digest for path, digest in deps.items()}
        if not closure['application'] or not closure['manifests'] or not closure['lockfiles']:
            raise SourceError('Required executable input category missing')
        lock_digest = closure['lockfiles'].get('pnpm-lock.yaml')
        if not lock_digest:
            raise SourceError('Root lockfile missing')
        return dict(repository=REPOSITORY, repositoryId=REPOSITORY_ID, tree=tree,
                    lockSha256=lock_digest, closure=closure, **self.fields)
