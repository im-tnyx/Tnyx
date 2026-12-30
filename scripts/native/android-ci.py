"""One reviewed PR3 ephemeral Android candidate; never a protected signing producer."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_contract as contract

ROOT = Path(__file__).resolve().parents[2]
PREVIOUS_HEAD = '7210b75eabfdf0746c81e7a2a4d92b09d23426bd'


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hosted = load('android_hosted_helpers', 'hosted-qa.py')
identity = load('android_ci_identity', 'ios-ci.py')
CLEANUP_ROOTS = ('/usr/share/dotnet', '/usr/share/swift', '/usr/local/lib/android/sdk')


def admission(env, event, pr, main):
    selected = identity.admission(env, event, pr, main)
    contract.require(event.get('action') == 'synchronize'
                     and event.get('before') == PREVIOUS_HEAD
                     and env.get('GITHUB_TRIGGERING_ACTOR') == 'im-tnyx', 'Reviewed synchronize event required')
    return {**selected, 'platform':'android', 'target':'apk', 'signing':'ephemeral',
            'artifactKind':'ordinary-ephemeral-qa-candidate', 'persistentSigningEligible':False}


def selected():
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    value = admission(os.environ, event, hosted.api('pulls/3'),
                      hosted.api('git/ref/heads/main')['object']['sha'])
    contract.require(hosted.run('git', 'rev-parse', 'HEAD').decode().strip() == value['head'],
                     'Exact head checkout required')
    return value


def work_root():
    temporary = Path(os.environ['RUNNER_TEMP']).resolve()
    contract.require(not temporary.is_relative_to(ROOT), 'Temporary directory outside repo required')
    work = temporary / 'tnyx-android-pr3'
    work.mkdir(exist_ok=True)
    return work


def snapshot(work):
    info = json.loads(hosted.run('docker','info','--format','{{json .}}'))
    memory = dict(__import__('re').findall(r'^(\w+):\s+(\d+) kB',Path('/proc/meminfo').read_text(),__import__('re').M))
    docker_root = Path(info['DockerRootDir'])
    docker_free = int(hosted.run('df','-B1','--output=avail',str(docker_root)).decode().splitlines()[-1])
    return dict(docker={k:info.get(k) for k in ('OSType','Architecture','NCPU','MemTotal','CgroupVersion')},
                availableMemoryBytes=int(memory['MemAvailable'])*1024,
                workspaceFreeBytes=shutil.disk_usage(work).free,dockerFreeBytes=docker_free)


def cleanup_host(work):
    contract.require(sys.platform == 'linux' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
                     and os.environ.get('ANDROID_SDK_LICENSE_ACCEPTED') == 'android-sdk-license',
                     'Accepted disposable hosted Linux required')
    record = {'before':snapshot(work),'removed':[],'skipped':[]}
    report = work / 'runner-capacity.json'
    report.write_text(json.dumps(record,indent=2))
    try:
        for name in CLEANUP_ROOTS:
            path=Path(name)
            if not path.exists():
                continue
            if path.is_symlink() or path.is_mount() or path.resolve() != path:
                record['skipped'].append(name)
                continue
            # Fixed reviewed disposable host tools only; never traverse mounts.
            hosted.run('sudo','rm','-rf','--one-file-system','--',name,timeout=180)
            record['removed'].append(name)
    finally:
        record['after']=snapshot(work)
        report.write_text(json.dumps(record,indent=2))
    after=record['after']
    hosted.capacity(after['docker'],after['availableMemoryBytes'],
                    after['workspaceFreeBytes'],after['dockerFreeBytes'])


def run_compiler(args, env, log, timeout):
    with subprocess.Popen(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
        try:
            code=proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Let the existing Lifecycle signal handler stop daemon-managed
            # containers before a last-resort termination of this client.
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=120)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
            raise
        contract.require(code==0,'Native compiler failed; see bounded diagnostics')


def build(work, admitted):
    contract.require(admitted['platform']=='android' and admitted['signing']=='ephemeral'
                     and admitted['artifactKind']=='ordinary-ephemeral-qa-candidate'
                     and admitted['persistentSigningEligible'] is False, 'Ephemeral candidate only')
    deadline=time.monotonic()+108*60
    hashes=hosted.executor_hashes()
    hashes['scripts/native/android-ci.py']=contract.digest(Path(__file__))
    budget = {'profile':'bounded-13GiB-experiment','provenPeakAvailable':False,
              'builderLimitBytes':hosted.native.BUILDER_GIB*1024**3,
              'minimumAvailableBytes':hosted.native.AVAILABLE_GIB*1024**3,
              'proxyLimitBytes':256*1024**2,'keeperLimitBytes':128*1024**2,
              'outputTmpfsLimitBytes':512*1024**2,'additionalAvailableReserveBytes':128*1024**2,
              'note':'builder work/tmp tmpfs are charged within builder cgroup; no swap'}
    (work/'resource-budget.json').write_text(json.dumps(budget,indent=2))
    cache=hosted.prepare(work)
    source=hosted.fetch_source(work,admitted['head'])
    before_compile=snapshot(work)
    (work/'precompile-capacity.json').write_text(json.dumps(before_compile,indent=2))
    hosted.capacity(before_compile['docker'],before_compile['availableMemoryBytes'],
                    before_compile['workspaceFreeBytes'],before_compile['dockerFreeBytes'])
    remaining=int(deadline-time.monotonic())
    # Preserve existing 1800s image-build and 1200s capture/sign/verify/cleanup budgets.
    contract.require(remaining>3060,'Insufficient bounded compilation time remains')
    child_env={k:os.environ[k] for k in ('PATH','HOME','LANG','TMPDIR') if k in os.environ}
    args=[sys.executable,'-I','-B',str(ROOT/'scripts/native/isolated-qa.py'),
          '--source-sha',admitted['head'],'--source-repo',str(source),'--source-mode','pr','--pr-number','3',
          '--cache',str(cache),'--work',str(work/'native-work'),'--output',str(work/'native-output'),
          '--timeout',str(min(5400,remaining-3000)), '--accept-android-sdk-license']
    with (work/'executor.log').open('wb') as log:
        run_compiler(args,child_env,log,remaining)
    current=hosted.executor_hashes()
    current['scripts/native/android-ci.py']=contract.digest(Path(__file__))
    contract.require(current==hashes,'Reviewed executor changed')
    receipts=list((work/'native-output').glob('*/provenance.json'))
    contract.require(len(receipts)==1,'Exactly one native receipt required')
    receipt=json.loads(receipts[0].read_text())
    contract.validate_native(receipt,admitted,hashes)
    lock=hashlib.sha256(hosted.run('git','cat-file','blob',admitted['head']+':pnpm-lock.yaml',cwd=source)).hexdigest()
    archive=work/'native-work'/receipt['executionId']/'source.tar'
    contract.require(receipt['lockSha256']==lock and contract.digest(archive)==receipt['sourceArchiveSha256']
                     and contract.digest(archive.with_name('TNYX-unsigned.apk'))==receipt['unsignedApkSha256'],
                     'Immutable source or unsigned capture changed')
    apk=receipts[0].parent/'TNYX-debug.apk'
    contract.require(contract.digest(apk)==receipt['apkSha256'],'Final APK digest mismatch')
    bundle=work/'artifact'
    bundle.mkdir()
    shutil.copyfile(apk,bundle/'TNYX-debug.apk')
    shutil.copyfile(work/'runner-capacity.json',bundle/'runner-capacity.json')
    (bundle/'candidate-receipt.json').write_text(json.dumps(dict(admission=admitted,native=receipt,
        executorHashes=hashes,artifactKind='ordinary-ephemeral-qa-candidate',persistentSigningEligible=False,
        independentProvenance=False,emulatorAccepted=False,physicalDeviceAccepted=False),indent=2)+'\n')
    (bundle/'SHA256SUMS').write_text(receipt['apkSha256']+'  TNYX-debug.apk\n')
    hosted.job_output(artifact_dir=bundle,apk_sha256=receipt['apkSha256'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('admit','capacity','build','verify'))
    args=parser.parse_args()
    work=work_root()
    admitted_file=work/'admission.json'
    if args.operation=='admit':
        admitted_file.write_text(json.dumps(selected()))
    elif args.operation=='verify':
        contract.require(json.loads(admitted_file.read_text())==selected(),'Reviewed PR changed before export')
    elif args.operation=='capacity':
        cleanup_host(work)
    else:
        build(work,json.loads(admitted_file.read_text()))


if __name__=='__main__':
    try:main()
    except Exception as error:
        work=work_root()
        (work/'failure.json').write_text(json.dumps({'errorType':type(error).__name__,
            'capacityBlocked':isinstance(error,ValueError) and any(x in str(error) for x in ('memory','GiB','CPU'))})+'\n')
        print('Android candidate failed; bounded diagnostic artifact records outcome.',file=sys.stderr)
        sys.exit(1)
