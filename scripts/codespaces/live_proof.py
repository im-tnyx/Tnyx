"""Fixed credential-free Docker lifecycle proof. No TNYX source or account executes.

Synthetic grant records authorize only this fixture's sleeping Docker worker.
The dedicated proof ledger, worker and independent watchdog are removed finally.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import uuid
import signal

sys.path.insert(0,str(Path(__file__).resolve().parent))
from expo_worker import DockerWorkerStop
from supervision import local_docker
from trust_ledger import TrustLedger
from trusted_admission import REQUIRED_CLOSURE
from trusted_controller import TrustedController

DEADLINE=None


def require(ok, message):
    if not ok:raise ValueError(message)


def docker(*args, timeout=15):
    if DEADLINE is not None:
        require(time.monotonic()<DEADLINE,'Docker proof authorization expired')
        timeout=min(timeout,max(.1,DEADLINE-time.monotonic()))
    value=local_docker(['docker',*args],capture_output=True,text=True,timeout=timeout,check=False)
    require(value.returncode==0,'Credential-free Docker proof command failed')
    return value.stdout.strip()


def fixed_inputs():
    return dict(repository='im-tnyx/Tnyx',repositoryId=1496080772,pr=3,head='a'*40,base='b'*40,
        tree='c'*40,archiveSha256='d'*64,lockSha256='e'*64,
        closure={k:({k+'/fixture':'f'*64} if k in ('application','manifests','lockfiles','transitiveDependencies') else {})
                 for k in REQUIRED_CLOSURE},toolchain={'fixture':'python'},identity={'fixture':'no-credentials'},
        workerProfile={'fixture':'no-source-no-network'},codespaceId=123,workspace='synthetic-space',
        platform='all',policyVersion='proof-fixture-v1')


class FixtureWorker(DockerWorkerStop):
    def __init__(self, image):super().__init__();self.image=image
    def matches_probe(self,probe,actual):return actual==fixed_inputs()
    def start(self,generation,selected):
        docker('create','--pull=never','--name',self._name(generation),'--network=none','--read-only',
            '--user=1000:1000','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=32',
            '--memory=64m','--memory-swap=64m','--cpus=0.25','--log-driver=none',
            '--label','dev.tnyx.live.generation='+generation,'--label','dev.tnyx.live.head='+selected['head'],
            '--entrypoint','/usr/bin/python3',self.image,'-I','-S','-B','-c','import time;time.sleep(120)')
        docker('start',self._name(generation))
    def identity(self,generation,selected):
        item=self._owned(generation,selected)
        require(item is not None,'Proof worker absent')
        return item['Id']
    def healthy(self,generation,selected):
        item=self._owned(generation,selected)
        return item is not None and item['State']['Running'] and not item['State'].get('Paused')


class FixtureSupervisor:
    def __init__(self,spec):self.spec=spec
    def require_ready(self):
        state=json.loads(docker('inspect','--format','{{json .State}}',self.spec['watchdog']))
        heartbeat=json.loads(Path(self.spec['heartbeat']).read_text())
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(heartbeat['at'])).total_seconds()
        require(state['Running'] and 0<=age<4,'Proof watchdog unavailable')


def controller(spec, supervised=True):
    ledger=TrustLedger(spec['state'])
    return TrustedController('synthetic-space',ledger,fixed_inputs,FixtureWorker(spec['image']),
        lambda:datetime.now(timezone.utc),lock_directory=ledger.directory,
        supervisor=FixtureSupervisor(spec) if supervised else None)


def watchdog(spec):
    control=controller(spec,False)
    control.recover()  # Restart must stop any existing generation before polling.
    try:
        while datetime.now(timezone.utc)<datetime.fromisoformat(spec['expiresAt']):
            crash=Path(spec['crashFlag'])
            if crash.exists():
                crash.unlink();os._exit(42)  # One unexpected process failure, not Docker manual Stop.
            control.watchdog_once()
            path=Path(spec['heartbeat']);pending=path.with_suffix('.tmp')
            pending.write_text(json.dumps({'at':datetime.now(timezone.utc).isoformat()}));pending.replace(path)
            time.sleep(.5)
    finally:
        control.stop()
        # The fixture is self-expiring even if its SSH/controller parent died.
        docker('update','--restart=no',spec['watchdog'])


def until(predicate, seconds=15):
    end=time.monotonic()+seconds
    if DEADLINE is not None:end=min(end,DEADLINE)
    while time.monotonic()<end:
        try:
            if predicate():return True
        except (ValueError,OSError,KeyError):pass
        time.sleep(.2)
    raise ValueError('Credential-free proof deadline exceeded')


def grant_for(ledger, lifetime=12):
    now=datetime.now(timezone.utc);end=now+timedelta(seconds=lifetime)
    grant=dict(version=1,grantId=uuid.uuid4().hex,operation='codespaces_live',issuer='authenticated-owner',
        reviewer='synthetic-fixture-only',reviewEvidence='not-a-human-approval',
        reviewConclusion=dict(humanReviewed=True,blockingFindings=0,residualCredentialExposureAccepted=True),
        issuedAt=now.isoformat(),expiresAt=end.isoformat(),sessionExpiresAt=end.isoformat(),
        revocationEpoch=ledger.epoch,status='ACTIVE',inputs=fixed_inputs())
    # This callback is confined to the fixture's isolated ledger and no-credential worker.
    ledger.issue(grant,{'decisionId':uuid.uuid4().hex},lambda *_:True)
    return grant


def ledger_permission_denied(path):
    child=os.fork()
    if child==0:
        try:
            os.setgroups([]);os.setgid(1000);os.setuid(1000)
            Path(path).open('rb').close()
        except PermissionError:os._exit(0)
        except BaseException:os._exit(2)
        os._exit(1)
    require(os.waitpid(child,0)[1]==0,'UID1000 filesystem permission denial unverified')


def prove(config,deadline=None):
    global DEADLINE
    require(os.name=='posix' and os.geteuid()==0,'Root Linux Docker proof required')
    image=config['controlImage']
    require(re.fullmatch(r'(?:sha256:[a-f0-9]{64}|[^\s]+@sha256:[a-f0-9]{64})',image), 'Pinned proof image required')
    remaining=300 if deadline is None else min(300,(deadline-datetime.now(timezone.utc)).total_seconds())
    require(remaining>0,'Proof authorization expired')
    DEADLINE=time.monotonic()+remaining
    docker('image','inspect',image)
    results={};resources=[]
    active=[];children=[]
    base=Path(tempfile.mkdtemp(prefix='tnyx-docker-proof-',dir=config['stateDirectory']))
    base.chmod(0o700)
    script=str(Path(__file__).resolve())
    release=str(Path(__file__).resolve().parent)
    try:
        for case in ('explicitStop','expiry','revocation','hungWorker','controllerFailure','watchdogFailure'):
            require(time.monotonic()<DEADLINE,'Docker proof overall deadline exceeded')
            folder=base/case;folder.mkdir(mode=0o700)
            state=folder/'state';state.mkdir(mode=0o700)
            name='tnyx-proof-watchdog-'+uuid.uuid4().hex
            print('Docker proof case '+case+' started',file=sys.stderr,flush=True)
            spec=dict(state=str(state),image=image,watchdog=name,heartbeat=str(folder/'heartbeat.json'),
                crashFlag=str(folder/'crash-once'),expiresAt=(datetime.now(timezone.utc)+
                    timedelta(seconds=max(1,DEADLINE-time.monotonic()))).isoformat())
            active.append(spec)
            specpath=folder/'spec.json';specpath.write_text(json.dumps(spec));specpath.chmod(0o600)
            docker('create','--pull=never','--name',name,'--restart=always','--network=none','--read-only',
                '--user=0:0','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=32',
                '--memory=128m','--memory-swap=128m','--cpus=0.25','--log-driver=none',
                '--mount',f'type=bind,src={base},dst={base}',
                '--mount',f'type=bind,src={release},dst={release},readonly',
                '--mount','type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock',
                '--entrypoint','/usr/bin/python3',image,'-I','-S','-B',script,'watchdog',str(specpath))
            resources.append(name);docker('start',name)
            until(lambda:FixtureSupervisor(spec).require_ready() is None)
            control=controller(spec);grant=grant_for(control.ledger,8 if case in ('expiry','controllerFailure') else 45)
            ledger_permission_denied(control.ledger.path)
            selected={k:grant['inputs'][k] for k in ('repositoryId','pr','head','base','archiveSha256','lockSha256')}
            if case=='controllerFailure':
                child=os.fork()
                if child==0:
                    try:control.live(selected,grant['grantId']);os._exit(0)
                    except BaseException:os._exit(1)
                children.append(child)
                ended=[]
                until(lambda:ended.append(os.waitpid(child,os.WNOHANG)) or bool(ended[-1][0]),15)
                require(ended[-1][1]==0,'Fixture controller startup failed')
                children.remove(child)
                record=control.ledger.session('synthetic-space')[1]
            else:record=control.live(selected,grant['grantId'])
            generation=record['generation'];worker='tnyx-live-'+generation;resources.append(worker)
            inspect=json.loads(docker('inspect',worker))[0]
            require(inspect['Mounts']==[] and inspect['HostConfig']['NetworkMode']=='none', 'Proof worker authority exposed')
            denied=local_docker(['docker','exec',worker,'/usr/bin/python3','-I','-S','-B','-c',
                'from pathlib import Path;Path('+repr(str(state/'live-trust.sqlite3'))+').open("rb")'],
                capture_output=True,text=True,timeout=5,check=False)
            require(denied.returncode!=0,'Worker reached protected proof ledger')
            if case=='explicitStop':
                reused=controller(spec).live(selected,grant['grantId'],expected_generation=generation,observer=True)
                require(reused['generation']==generation,'Cross-process healthy reuse changed generation')
                results['healthyReuse']='PASS'
                stopped=control.stop();require(stopped['state']=='STOPPED','Explicit Stop failed')
                control.stop()  # Verify repeated Stop is safe.
            elif case=='revocation':control.ledger.revoke(grant['grantId'])
            elif case=='hungWorker':docker('pause',worker)
            elif case=='watchdogFailure':
                # Docker only arms restart policies after a successful startup.
                time.sleep(11)
                Path(spec['crashFlag']).touch(mode=0o600)
            until(lambda:control.ledger.session('synthetic-space')[1]['state']=='STOPPED',20)
            require(not FixtureWorker(image).exists(generation,selected),'Proof worker cleanup unverified')
            if case=='watchdogFailure':require(int(docker('inspect','--format','{{.RestartCount}}',name))>=1,
                'Unexpected watchdog failure did not automatically restart')
            results[case]='PASS'
            print('Docker proof case '+case+' passed',file=sys.stderr,flush=True)
            docker('rm','--force',name);resources.remove(name);resources.remove(worker)
        results['status']='PASS';results['credentialFree']=True;results['realDocker']=True
        results['fileSystemPermissionDenied']=True;results['workerLedgerNotMounted']=True
        results['remoteCodespaceStopAccepted']=False;results['authorization']='synthetic-fixture-only'
        results['expoAccepted']=False;results['privateSourceExecuted']=False
        return results
    finally:
        failed=[]
        DEADLINE=None  # Containment is mandatory even after approval expiry.
        for child in children:
            try:os.kill(child,signal.SIGKILL);os.waitpid(child,0)
            except ProcessLookupError:pass
            except ChildProcessError:pass
        for spec in active:
            try:controller(spec,False).stop()
            except BaseException:failed.append('fixture-controller-cleanup')
        for name in reversed(resources):
            value=local_docker(['docker','rm','--force',name],capture_output=True,text=True,timeout=15,check=False)
            check=local_docker(['docker','inspect',name],capture_output=True,text=True,timeout=10,check=False)
            if check.returncode==0:failed.append(name)
        require(not failed,'Proof Docker resources remain; preserve protected evidence')
        shutil.rmtree(base)


if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1]=='watchdog','Fixed proof operation required')
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    watchdog(json.loads(Path(sys.argv[2]).read_text()))
