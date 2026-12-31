"""Install already acquired, SHA256-pinned official archives without networking."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import zipfile
from xml.dom import minidom

archives = Path('/archives')
specifications = json.loads(Path('/opt/tnyx/scripts/native/toolchain/archives.json').read_text())
for name, spec in specifications.items():
    package = archives / name
    with package.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != spec['sha256']:
            raise ValueError(f'Toolchain archive checksum mismatch: {name}')
    destination = Path('/opt') / spec['destination']
    if package.suffix == '.tgz':
        destination.mkdir(parents=True, exist_ok=True)
        subprocess.run(['tar', '-xzf', str(package), '--strip-components=1', '-C', str(destination)], check=True)
        continue
    if package.suffix != '.zip':
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(package, destination)
        continue
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(package) as archive:
        for member in archive.infolist():
            if not member.filename.startswith(spec['prefix']):
                raise ValueError(f'Unexpected archive prefix: {name}')
            relative = member.filename[len(spec['prefix']):]
            if not relative:
                continue
            target = destination / relative
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f'Unsafe archive path: {name}')
            mode = member.external_attr >> 16
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif stat.S_ISLNK(mode):
                link = archive.read(member).decode('utf-8')
                if not (target.parent / link).resolve().is_relative_to(destination.resolve()):
                    raise ValueError(f'Unsafe archive link: {name}')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(link)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open('wb') as output:
                    shutil.copyfileobj(source, output)
                # Official archives can contain owner-only files. The immutable
                # toolchain must be readable/executable by the non-root builder.
                target.chmod(0o444 | (mode & 0o111))
Path('/opt/android/cmdline-tools/latest').symlink_to('22.0')
Path('/usr/local/bin/pnpm').symlink_to('/opt/pnpm/bin/pnpm.cjs')

# Android's direct Ninja invocation otherwise sees all host CPU cores.
ninja = Path('/opt/android/cmake/3.22.1/bin/ninja')
ninja.rename(ninja.with_name('ninja.real'))
ninja.write_text('#!/bin/sh\nexec /opt/android/cmake/3.22.1/bin/ninja.real -j1 "$@"\n')
ninja.chmod(0o555)

# The Owner must accept the SDK agreement explicitly for this local image.
if os.environ.get('ACCEPT_ANDROID_SDK_LICENSE') != 'owner-accepted':
    raise ValueError('Explicit Android SDK license acceptance required')
catalog = minidom.parse('/opt/tnyx/repository2-3.xml')
packages = {
    'platforms;android-37.0', 'build-tools;37.0.0', 'build-tools;36.0.0',
    'ndk;27.1.12297006', 'cmake;3.22.1', 'cmdline-tools;22.0',
}
licenses = {node.getAttribute('id'): node for node in catalog.getElementsByTagName('license')}
accepted = set()
for remote in catalog.getElementsByTagName('remotePackage'):
    path = remote.getAttribute('path')
    if path not in packages:
        continue
    document = minidom.Document()
    root = document.createElementNS('http://schemas.android.com/repository/android/common/02', 'local:repository')
    for name, value in catalog.documentElement.attributes.items():
        if name.startswith('xmlns'):
            root.setAttribute(name, value)
    root.setAttribute('xmlns:local', 'http://schemas.android.com/repository/android/common/02')
    document.appendChild(root)
    local = document.createElement('localPackage')
    local.setAttribute('path', path)
    local.setAttribute('obsolete', 'false')
    for child in remote.childNodes:
        if child.nodeType != child.ELEMENT_NODE or child.tagName in {'archives', 'channelRef'}:
            continue
        if child.tagName == 'uses-license':
            license_id = child.getAttribute('ref')
            if license_id != 'android-sdk-license':
                raise ValueError('SDK package requires an additional unapproved license')
            root.appendChild(document.importNode(licenses[license_id], True))
            accepted.add(license_id)
        local.appendChild(document.importNode(child, True))
    root.appendChild(local)
    directory = Path('/opt/android').joinpath(*path.split(';'))
    (directory / 'package.xml').write_text(document.toxml(), encoding='utf-8')
    packages.remove(path)
if packages:
    raise ValueError('Pinned SDK catalog is missing required packages')
license_dir = Path('/opt/android/licenses')
license_dir.mkdir()
for license_id in sorted(accepted):
    node = licenses[license_id]
    text = ''.join(child.data for child in node.childNodes
                   if child.nodeType in (child.TEXT_NODE, child.CDATA_SECTION_NODE)).strip()
    # Android's accepted-license format uses this compatibility digest.
    digest = hashlib.sha1(text.encode('utf-8')).hexdigest()
    (license_dir / license_id).write_text(digest + '\n', encoding='utf-8')
