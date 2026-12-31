"""Regression checks for admission, egress and the native container policy."""
import ast
import copy
import importlib.util
from pathlib import Path
import hashlib
import io
import subprocess
import sys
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
    def test_memory_experiment_limit_and_no_swap_are_consistent(self):
        self.assertEqual(runner.BUILDER_GIB,13)
        self.assertEqual(runner.AVAILABLE_GIB,14)
        args=runner.isolated_args('fixture',memory=f'{runner.BUILDER_GIB}g')
        self.assertEqual(args[args.index('--memory')+1],'13g')
        self.assertEqual(args[args.index('--memory-swap')+1],'13g')

    def test_cgroup_samples_retain_peak_and_event_maxima(self):
        observation={'samples':0,'maxObservedBytes':0,'cgroupPeakBytes':0,'events':{}}
        for current,peak,oom in ((100,150,1),(50,120,0)):
            runner.memory_sample(observation,{'memory.current':str(current),'memory.peak':str(peak),
                'memory.events':f'oom {oom}\noom_kill {oom}\n'})
        self.assertEqual(observation['cgroupPeakBytes'],150)
        self.assertEqual(observation['events']['oom_kill'],1)
    def test_isolated_python_entrypoints(self):
        for name in ('isolated-qa.py', 'live_lifecycle_test.py'):
            result = subprocess.run([sys.executable, '-I', '-B',
                                     str(Path(__file__).parent / name), '--help'],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr.decode())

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

    def test_source_admission_rejects_identity_and_unsupported_git_entries(self):
        head = 'a' * 40
        for mode, kind in ((b'120000', b'blob'), (b'160000', b'commit')):
            def git(*args):
                if args == ('rev-parse', 'HEAD'):
                    return head.encode()
                if args == ('remote', 'get-url', 'origin'):
                    return b'https://github.com/im-tnyx/Tnyx.git'
                return mode + b' ' + kind + b' ' + b'b' * 40 + b'\tunsafe\0'
            with tempfile.TemporaryDirectory() as folder, patch.object(runner, 'git', side_effect=git):
                with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, 'regular Git blobs'):
                    runner.source_snapshot(head, Path(folder) / 'source.tar')
        for responses in ((b'b' * 40,),
                          (head.encode(), b'https://github.com/unrelated/repository.git')):
            with patch.object(runner, 'git', side_effect=responses), self.assertRaises(ValueError):
                runner.source_snapshot(head, Path('unused.tar'))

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

    def test_proxy_rejects_methods_headers_and_mixed_private_dns(self):
        class Request:
            def __init__(self, payload):
                self.payload = payload
                self.response = b''
            def settimeout(self, timeout):
                pass
            def makefile(self, mode):
                return io.BytesIO(self.payload)
            def sendall(self, data):
                self.response += data
        for payload in (b'GET / HTTP/1.1\r\n\r\n',
                        b'CONNECT registry.npmjs.org:80 HTTP/1.1\r\n\r\n',
                        b'CONNECT registry.npmjs.org:443 HTTP/1.1\r\n' + b'x' * 17000):
            request = Request(payload)
            with patch.object(proxy.socket, 'create_connection') as connect:
                proxy.Connection(request, ('127.0.0.1', 1), None)
                self.assertTrue(request.response.startswith(b'HTTP/1.1 403'))
                connect.assert_not_called()
        for address in ('0.0.0.0', '10.0.0.1', '127.0.0.1', '169.254.169.254',
                        '172.16.0.1', '192.168.1.1', '192.0.2.1'):
            records = [(2, 1, 6, '', ('104.16.26.34', 443)),
                       (2, 1, 6, '', (address, 443))]
            with patch.object(proxy.socket, 'getaddrinfo', return_value=records):
                with self.subTest(address=address), self.assertRaises(ValueError):
                    proxy.dependency_address('registry.npmjs.org:443')

    def test_build_policy_rejects_mount_credentials_network_and_privilege_changes(self):
        valid = {
            'Config': {'User': '1000:1000', 'Env': ['HOME=/tmp']},
            'HostConfig': {
                'Privileged': False, 'ReadonlyRootfs': True, 'NetworkMode': 'execution-network',
                'Memory': 13 * 1024**3, 'PidsLimit': 1024,
                'MemorySwap': 13 * 1024**3, 'NanoCpus': 2 * 10**9,
                'Dns': ['127.0.0.1'],
                'Tmpfs': {
                    '/tmp': 'rw,nosuid,size=1073741824,uid=1000,gid=1000',
                    '/work': 'rw,exec,nosuid,size=10737418240,uid=1000,gid=1000',
                },
                'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges'],
            },
            'Image': 'sha256:synthetic',
            'NetworkSettings': {'Networks': {'execution-network': {}}},
            'Mounts': [{'Type': 'bind', 'RW': False, 'Destination': '/input/source.tar',
                        'Source': '/admitted/source.tar'},
                       {'Type': 'volume', 'RW': True, 'Destination': '/output',
                        'Name': 'execution-output'}],
        }
        def validate(policy):
            runner.validate_build_policy(policy, 'execution-network', '/admitted/source.tar',
                                         'execution-output', 'sha256:synthetic')
        validate(valid)
        for key, value in [('Privileged', True), ('ReadonlyRootfs', False),
                           ('NetworkMode', 'host'), ('Memory', 0), ('CapDrop', []),
                           ('MemorySwap', -1), ('NanoCpus', 0), ('Dns', ['8.8.8.8']),
                           ('Tmpfs', {})]:
            changed = copy.deepcopy(valid)
            changed['HostConfig'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(changed)
        for name in ('EXPO_TOKEN', 'GITHUB_OUTPUT', 'SSH_AUTH_SOCK', 'UNEXPECTED'):
            changed = copy.deepcopy(valid)
            changed['Config']['Env'].append(name + '=synthetic')
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate(changed)
        changed = copy.deepcopy(valid)
        changed['Mounts'][0]['RW'] = True
        with self.assertRaises(ValueError):
            validate(changed)
        for index, key, value in [(0, 'Source', '/unrelated/sentinel'),
                                  (1, 'Name', 'unrelated-volume')]:
            changed = copy.deepcopy(valid)
            changed['Mounts'][index][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(changed)
        for key, value in [('Image', 'sha256:other'),
                           ('NetworkSettings', {'Networks': {'host': {}}})]:
            changed = copy.deepcopy(valid)
            changed[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(changed)
        for destination in ('/work', '/tmp'):
            changed = copy.deepcopy(valid)
            changed['Mounts'].append({'Type': 'volume', 'RW': True,
                                      'Destination': destination, 'Name': 'unrelated-volume'})
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                validate(changed)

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
