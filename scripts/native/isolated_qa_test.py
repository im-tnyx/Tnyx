"""Regression checks for admission, egress and the native container policy."""
import ast
import copy
import importlib.util
from pathlib import Path
import hashlib
import tarfile
import tempfile
import unittest
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parent / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load('isolated_qa', 'isolated-qa.py')
proxy = load('dependency_proxy', 'toolchain/dependency-proxy.py')


class BoundaryTests(unittest.TestCase):
    def test_missing_owner_license_acceptance_stops_before_preparation(self):
        args = ['isolated-qa.py', '--source-sha', 'a' * 40,
                '--cache', 'unused-cache', '--work', 'unused-work', '--output', 'unused-output']
        with patch('sys.argv', args), self.assertRaisesRegex(ValueError, 'Owner acceptance'):
            runner.main()

    def test_source_snapshot_preserves_raw_git_blob_bytes(self):
        head = 'a' * 40
        source = b'first line\nsecond line\n'
        def git(*args):
            responses = {
                ('rev-parse', 'HEAD'): head.encode() + b'\n',
                ('remote', 'get-url', 'origin'): b'https://github.com/im-tnyx/Tnyx.git\n',
                ('ls-tree', '-r', '-z', head): b'100755 blob ' + b'b' * 40 + b'\tbuild.sh\0',
                ('cat-file', 'blob', 'b' * 40): source,
                ('cat-file', 'blob', head + ':pnpm-lock.yaml'): b'lockfileVersion: 9\n',
            }
            return responses[args]
        with tempfile.TemporaryDirectory() as folder, patch.object(runner, 'git', side_effect=git):
            target = Path(folder) / 'source.tar'
            lock = runner.source_snapshot(head, target)
            self.assertEqual(lock, hashlib.sha256(b'lockfileVersion: 9\n').hexdigest())
            with tarfile.open(target) as archive:
                self.assertEqual(archive.getnames(), ['build.sh'])
                self.assertEqual(archive.extractfile('build.sh').read(), source)
                self.assertEqual(archive.getmember('build.sh').mode, 0o755)

    def test_dependency_destinations_require_public_catalog_origin(self):
        public = [(2, 1, 6, '', ('104.16.26.34', 443))]
        with patch.object(proxy.socket, 'getaddrinfo', return_value=public):
            self.assertEqual(proxy.dependency_address('registry.npmjs.org:443'), ('104.16.26.34', 443))
            self.assertEqual(proxy.dependency_address('repo.reactnative.dev:443'), ('104.16.26.34', 443))
        for authority in ('example.invalid:443', 'registry.npmjs.org:80', '127.0.0.1:443'):
            with self.subTest(authority=authority), self.assertRaises(ValueError):
                proxy.dependency_address(authority)
        with patch.object(proxy.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 443))]):
            with self.assertRaises(ValueError):
                proxy.dependency_address('registry.npmjs.org:443')

    def test_build_policy_rejects_mount_credentials_network_and_privilege_changes(self):
        valid = {
            'Config': {'User': '1000:1000', 'Env': ['HOME=/tmp']},
            'HostConfig': {
                'Privileged': False, 'ReadonlyRootfs': True, 'NetworkMode': 'execution-network',
                'Memory': 14 * 1024**3, 'PidsLimit': 1024,
                'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges'],
            },
            'Mounts': [{'Type': 'bind', 'RW': False, 'Destination': '/input/source.tar'},
                       {'Type': 'volume', 'RW': True, 'Destination': '/output'}],
        }
        runner.validate_build_policy(valid, 'execution-network')
        for key, value in [('Privileged', True), ('ReadonlyRootfs', False),
                           ('NetworkMode', 'host'), ('Memory', 0), ('CapDrop', [])]:
            changed = copy.deepcopy(valid)
            changed['HostConfig'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                runner.validate_build_policy(changed, 'execution-network')
        for name in ('EXPO_TOKEN', 'GITHUB_OUTPUT', 'SSH_AUTH_SOCK'):
            changed = copy.deepcopy(valid)
            changed['Config']['Env'].append(name + '=synthetic')
            with self.subTest(name=name), self.assertRaises(ValueError):
                runner.validate_build_policy(changed, 'execution-network')
        changed = copy.deepcopy(valid)
        changed['Mounts'][0]['RW'] = True
        with self.assertRaises(ValueError):
            runner.validate_build_policy(changed, 'execution-network')

    def test_capture_inspector_script_parses_and_reads_inside_with_block(self):
        source = (Path(__file__).parent / 'isolated-qa.py').read_text(encoding='utf-8')
        module = ast.parse(source)
        execute = next(
            node for node in module.body
            if isinstance(node, ast.FunctionDef) and node.name == 'execute'
        )
        inspector = next(
            node.value.value for node in ast.walk(execute)
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == 'inspector' for t in node.targets)
        )
        parsed = ast.parse(inspector)
        with_stmt = next(node for node in parsed.body if isinstance(node, ast.With))
        self.assertEqual(len(with_stmt.body), 3)


if __name__ == '__main__':
    unittest.main()
