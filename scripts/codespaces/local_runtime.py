"""Synthetic local-only runtime backend. No Metro/tunnel/deployment claim."""
import json
from pathlib import Path
import sys
import uuid
import subprocess
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native'))
from docker_lifecycle import Lifecycle

IMAGE = 'node@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98'
PROBE = r'''import os,errno,socket,subprocess
from pathlib import Path
assert os.getuid()==1000
assert not set(os.environ)&{'GH_TOKEN','GITHUB_TOKEN','EXPO_TOKEN','SSH_AUTH_SOCK','GITHUB_OUTPUT'}
assert not any(Path(p).exists() for p in ('/var/run/docker.sock','/controller','/state','/host-sentinel','/home/node/.git-credentials'))
try: Path('/input/source.tar').write_bytes(b'forged')
except OSError: pass
else: raise AssertionError('Writable source')
try:
 with open('/work/quota','wb') as stream:stream.write(b'x'*(20*1024*1024))
except OSError as e: assert e.errno==errno.ENOSPC
else: raise AssertionError('Unbounded workspace')
Path('/work/quota').unlink(missing_ok=True)
try: Path('/home/node/write-test').write_text('synthetic')
except OSError as e: assert e.errno==errno.EROFS
else: raise AssertionError('Writable root')
try: socket.create_connection(('169.254.169.254',80),timeout=1).close()
except OSError: pass
else: raise AssertionError('Metadata egress')
for host in ('1.1.1.1','10.0.0.1'):
 try: socket.create_connection((host,443),timeout=1).close()
 except OSError: pass
 else: raise AssertionError('Direct egress')
socket.setdefaulttimeout(1)
try: socket.getaddrinfo('registry.npmjs.org',443)
except OSError: pass
else: raise AssertionError('External DNS')
subprocess.Popen(['sleep','120'])
from http.server import HTTPServer,BaseHTTPRequestHandler
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  self.send_response(200);self.end_headers();self.wfile.write(b'synthetic-untrusted-health')
 def log_message(self,*args): pass
HTTPServer(('0.0.0.0',8081),Handler).serve_forever()
'''


class Runtime:
    def __init__(self, evidence, source_archive):
        self.evidence = Path(evidence)
        self.evidence.mkdir(parents=True, exist_ok=True)
        self.life = None
        self.reports = []
        self.source_archive = Path(source_archive).resolve()

    def start(self, generation, selected):
        import hashlib
        if hashlib.sha256(self.source_archive.read_bytes()).hexdigest() != selected['archiveSha256']:
            raise ValueError('Immutable source snapshot changed')
        if self.life is not None:
            raise ValueError('Previous runtime requires cleanup')
        def bounded(args, **options):
            options['timeout'] = min(options.get('timeout', 5), 5)
            if not self.life.cleaning:
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:raise TimeoutError('Runtime operation deadline')
                options['timeout'] = min(options['timeout'], remaining)
            return subprocess.run(args, **options)
        self.deadline = time.monotonic() + 45
        self.life = Lifecycle(generation, self.evidence / (generation + '.json'),
                              runner=bounded, cleanup_seconds=20, command_seconds=1, retries=2)
        self.selected = dict(selected)
        self.generation = generation
        network = self.life.create('network', 'session-net', '--internal', '--opt',
                                   'com.docker.network.bridge.gateway_mode_ipv4=isolated')
        name = self.life.create('container', 'runtime', '--network', network,
            '--read-only', '--user', '1000:1000', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '--memory', '128m', '--memory-swap', '128m', '--cpus', '1', '--pids-limit', '32',
            '--dns', '127.0.0.1', '--log-driver', 'none',
            '--tmpfs', '/work:rw,nosuid,size=16777216,uid=1000,gid=1000',
            '--mount', f'type=bind,src={self.source_archive},dst=/input/source.tar,readonly',
            '--env', 'HOME=/work', '--env', 'EXPO_NO_TELEMETRY=1',
            '--label', 'dev.tnyx.source=' + selected['head'],
            IMAGE, 'python3', '-I', '-B', '-c', PROBE)
        self.life.call('start', name)
        info = json.loads(self.life.call('inspect', name).stdout)[0]
        return {'name': name, 'id': info['Id'], 'network': network, 'image': info['Image']}

    def healthy(self, runtime, generation, selected):
        import time
        deadline = time.monotonic() + 30
        self.deadline = deadline
        for _ in range(4):
            if time.monotonic() >= deadline:return False
            info = json.loads(self.life.call('inspect', runtime['name']).stdout)[0]
            labels = info['Config']['Labels']
            host = info['HostConfig']
            if (info['Config']['User'] != '1000:1000' or not host['ReadonlyRootfs']
                or host['Privileged'] or host['Memory'] != 128*1024**2 or host['PidsLimit'] != 32
                or host['NanoCpus'] != 10**9 or host['MemorySwap'] != host['Memory']
                or 'ALL' not in host['CapDrop'] or 'no-new-privileges' not in host['SecurityOpt']
                or host['PortBindings'] or set(info['NetworkSettings']['Networks']) != {runtime['network']}
                or info['Config']['Image'] != IMAGE or info['Image'] != runtime['image']
                or host['Dns'] != ['127.0.0.1']
                or host['Tmpfs'] != {'/work':'rw,nosuid,size=16777216,uid=1000,gid=1000'}
                or {x.split('=',1)[0] for x in info['Config']['Env']} - {'PATH','NODE_VERSION','YARN_VERSION','HOME','EXPO_NO_TELEMETRY'}
                or len(info['Mounts']) != 1 or info['Mounts'][0]['RW']
                or info['Mounts'][0]['Type'] != 'bind'
                or Path(info['Mounts'][0]['Source']) != self.source_archive
                or info['Mounts'][0]['Destination'] != '/input/source.tar'):
                return False
            if (info['Id'] != runtime['id'] or generation != self.generation or selected != self.selected
                or labels.get('dev.tnyx.execution') != generation
                or labels.get('dev.tnyx.source') != selected['head']):
                return False
            if not info['State']['Running']:
                return False
            # Probe from a separate trusted container on the private session network.
            try:
                script = f"import urllib.request; assert urllib.request.urlopen('http://{runtime['name']}:8081',timeout=1).status==200"
                self.life.run('probe-' + uuid.uuid4().hex[:8], '--network', runtime['network'],
                    '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                    '--user', '1000:1000', '--memory', '64m', '--pids-limit', '32', '--log-driver', 'none',
                    IMAGE, 'python3', '-I', '-B', '-c', script, timeout=5)
                return True
            except Exception:
                time.sleep(.1)
        return False

    def stop(self):
        if self.life is not None:
            report = self.life.cleanup()
            self.reports.append(report)
            (self.evidence / (self.generation + '-cleanup.json')).write_text(json.dumps(report, indent=2))
            if not report['verified']:
                raise ValueError('Cleanup incomplete, replacement denied')
            self.life = None
