"""Protected post-merge runtime assembly. No PR script is run on the host."""
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.request
import urllib.error
from urllib.parse import urlparse
import zipfile
import uuid
import stat

from protected_install import read_protected_json, require_existing_ledger
from github_remote import TARGET
from trusted_admission import REPOSITORY_ID
from trusted_source import TrustedSourceProbe
from trusted_controller import TrustedController
from trust_ledger import TrustLedger
from owner_authorization import SoloOwnerAuthorizationAdapter, reviewed_inputs_digest, reviewed_grant_digest
from expo_worker import ExpoDockerWorker, DockerWorkerStop, WorkerError
from supervision import DockerSupervisorProof, local_docker
from watchdog import WatchdogService, run_monitored
from live_deployment import session_home, cleanup_home


def require(ok, reason):
    if not ok:raise ValueError(reason)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):return None


def github(token, path, binary=False):
    require(isinstance(token,str) and token and '\n' not in token,'Authenticated repository token required')
    require(path.startswith('/repos/im-tnyx/Tnyx/'),'Fixed repository API required')
    request=urllib.request.Request('https://api.github.com'+path,headers={
        'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
        'X-GitHub-Api-Version':'2022-11-28'})
    with urllib.request.build_opener(NoRedirect).open(request,timeout=20) as response:
        data=response.read(1024**2+1)
    require(len(data)<=1024**2,'API reply too large')
    return data if binary else json.loads(data)


def artifact_bytes(token, artifact):
    request=urllib.request.Request('https://api.github.com/repos/im-tnyx/Tnyx/actions/artifacts/'+str(artifact['id'])+'/zip',
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'})
    opener=urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request,timeout=20):raise ValueError('Artifact redirect required')
    except urllib.error.HTTPError as error:
        require(error.code==302,'Artifact unavailable')
        location=error.headers.get('Location','')
    url=urlparse(location)
    require(url.scheme=='https' and url.port in (None,443) and not url.username and not url.password
        and (url.hostname or '').endswith(('.blob.core.windows.net','.githubusercontent.com')),
        'Unexpected artifact destination')
    with opener.open(location,timeout=20) as response:data=response.read(1024**2+1)
    require(len(data)==artifact['size_in_bytes'] and len(data)<=1024**2
        and hashlib.sha256(data).hexdigest()==artifact['digest'][7:],'Dispatch archive changed')
    return data


def authenticate(request, config, api=github, download=artifact_bytes):
    emergency=type(request) is dict and request.get('operation')=='emergencyStop'
    require(type(request) is dict and request.get('repositoryId')==REPOSITORY_ID
            and request.get('codespaceId')==TARGET[0] and request.get('workspace')==TARGET[1]
            and isinstance(request.get('controlSha'),str) and re.fullmatch('[a-f0-9]{40}',request['controlSha'])
            and (emergency or request['controlSha']==config['controlSha']) and request.get('workflowId')==config['workflowId']
            and type(request.get('runId')) is int and request['runId']>0
            and type(request.get('runAttempt')) is int and request['runAttempt']==1,'Wrong trusted operation identity')
    now=datetime.now(timezone.utc)
    issued=datetime.fromisoformat(request['issuedAt'].replace('Z','+00:00'))
    expiry=datetime.fromisoformat(request['expiresAt'].replace('Z','+00:00'))
    require(issued<=now<expiry and 0<(expiry-issued).total_seconds()<=1200,'Operation expired')
    token=request['token'];base='/repos/im-tnyx/Tnyx/'
    run=api(token,base+'actions/runs/'+str(request['runId']))
    require(type(run.get('id')) is int and run['id']==request['runId']
            and type(run.get('workflow_id')) is int and run['workflow_id']==config['workflowId']
            and run['repository']['id']==REPOSITORY_ID and run['head_sha']==request['controlSha']
            and run['head_branch']=='main' and run['event']=='workflow_dispatch'
            and run['path']=='.github/workflows/expo-pr-preview.yml' and run['run_attempt']==1
            and run['actor']['id']==TARGET[2] and run['triggering_actor']['id']==TARGET[2]
            and run['status']=='in_progress','Owner main workflow required')
    if request['operation']!='emergencyStop':
        require(api(token,base+'git/ref/heads/main')['object']['sha']==config['controlSha'],'Main moved')
    require(type(request.get('requestArtifactId')) is int and request['requestArtifactId']>0
        and re.fullmatch(r'[a-f0-9]{64}',request.get('requestArtifactDigest','')) is not None,'Artifact binding required')
    artifact=api(token,base+'actions/artifacts/'+str(request['requestArtifactId']))
    require(type(artifact['id']) is int and artifact['id']==request['requestArtifactId']
            and artifact['name']==f'TNYX-Live-request-{request["runId"]}-1'
            and artifact['workflow_run']['id']==request['runId']
            and artifact['workflow_run']['head_sha']==request['controlSha']
            and artifact['workflow_run']['head_branch']=='main' and not artifact['expired']
            and artifact['workflow_run']['repository_id']==REPOSITORY_ID
            and artifact['workflow_run']['head_repository_id']==REPOSITORY_ID
            and artifact['digest']=='sha256:'+request['requestArtifactDigest']
            and 0<artifact['size_in_bytes']<=1024**2,'Trusted dispatch artifact mismatch')
    data=download(token,artifact)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.namelist()==['request.json'] and archive.getinfo('request.json').file_size<=65536,
                'Dispatch inventory mismatch')
        approved=json.loads(archive.read('request.json'))
    require(approved=={k:v for k,v in request.items() if k not in
            ('token','requestArtifactId','requestArtifactDigest')},'Operation was not approved by trusted workflow')
    if request['operation'] in ('prepare','live','refresh'):
        require(request.get('identity')==config.get('identity') and type(request.get('identity')) is dict,
                'Repository Expo identity differs from protected configuration')
        pr=api(token,base+'pulls/'+str(request['pr']))
        current_pr=pr['state']=='open' and pr['base']['sha']==config['controlSha'] and pr['head']['sha']==request['head']
        landed_pr=(pr['number']==3 and pr['state']=='closed' and pr.get('merged') is True
            and pr.get('merge_commit_sha')==config['controlSha'] and request['head']==config['controlSha'])
        require(type(request['pr']) is int and pr['number']==request['pr']
                and pr['user']['id']==TARGET[2] and pr['base']['ref']=='main'
                and pr['head']['repo']['id']==REPOSITORY_ID
                and pr['base']['repo']['id']==REPOSITORY_ID and (current_pr or landed_pr),'Reviewed PR source changed')
    return run


def load_runtime(root):
    config=read_protected_json(Path(root)/'runtime.json')
    require(config['codespaceId']==TARGET[0] and config['workspace']==TARGET[1]
            and type(config['liveEnabled']) is bool and type(config['hostedAcceptance']) is bool,
            'Protected dedicated runtime required')
    require(os.geteuid()==0,'Protected root runtime required')
    require_existing_ledger(config['stateDirectory'])
    return config


def probe_for(config):
    return TrustedSourceProbe(config['source'],config['dependencies'],config['archive'],
        pr=config['pr'],head=config['head'],base=config['base'],archive_sha256=config['archiveSha256'],
        codespace_id=TARGET[0],workspace=TARGET[1],platform='all',toolchain=config['toolchain'],
        identity=config['identity'],worker_profile=config['workerProfile'],policy_version='solo-owner-v2')


def managed_url(value):
    parsed=urlparse(value)
    require(parsed.scheme=='https' and parsed.port in (None,443) and not parsed.username and not parsed.password
        and (parsed.hostname or '').endswith('.exp.direct'), 'Official managed tunnel required')
    return parsed


def fetch_public(value, maximum):
    managed_url(value)
    with urllib.request.build_opener(NoRedirect).open(value,timeout=15) as response:
        require(response.status==200, 'Public Expo content unavailable')
        body=response.read(maximum+1)
    require(0<len(body)<=maximum, 'Public Expo content exceeds bounds')
    return body


def public_manifest(config, data, fetch=None):
    require(type(data) is dict and data.get('id') and data.get('slug')==config['identity']['slug']
        and data.get('owner')==config['identity']['owner'] and data.get('projectId')==config['identity']['projectId'], 'Expo identity mismatch')
    bundle=managed_url(data['url'])
    require(data.get('platform') in ('android','ios'), 'Manifest platform required')
    fetch=fetch or (lambda url,limit: public_fetch(config,url,limit))
    fetch(data['url'],64*1024**2)
    assets=data.get('assets')
    require(type(assets) is list and len(assets)<=2000, 'Bounded manifest assets required')
    for asset in assets:
        require(type(asset) is str and managed_url(asset).hostname==bundle.hostname, 'Asset tunnel changed')
        fetch(asset,16*1024**2)
    return 'exp://'+bundle.netloc


def public_fetch(config,url,limit):
    return public_fetch_many(config,[(url,limit)])


def public_fetch_many(config,urls):
    """Independent disposable network probe; no worker code, credentials or mounts."""
    require(0<len(urls)<=34,'Bounded public graph required')
    for url,limit in urls:managed_url(url)
    script="""import sys,urllib.request,json,time
class N(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
deadline=time.monotonic()+5;total=0
for url,limit in json.loads(sys.argv[1]):
 if time.monotonic()>=deadline:raise ValueError('deadline')
 with urllib.request.build_opener(N).open(url,timeout=max(.1,deadline-time.monotonic())) as r:
  data=r.read(limit+1);total+=len(data)
  if r.status!=200 or not 0<len(data)<=limit or total>134217728:raise ValueError('content')
print(json.dumps({'bytes':total}))
"""
    name='tnyx-health-'+uuid.uuid4().hex
    args=['docker','create','--pull=never','--name',name,'--network',config['network'],
        '--read-only','--user=1000:1000','--cap-drop=ALL','--security-opt=no-new-privileges',
        '--pids-limit=16','--memory=128m','--memory-swap=128m','--cpus=0.5','--log-driver=none',
        '--entrypoint','/usr/bin/python3',config['controlImage'],'-I','-S','-B','-c',script,json.dumps(urls)]
    created=False
    try:
        created=True  # A client timeout may follow successful daemon creation.
        result=local_docker(args,capture_output=True,text=True,timeout=1.5,check=False)
        require(result.returncode==0,'Health helper creation failed')
        result=local_docker(['docker','start','-a',name],capture_output=True,text=True,timeout=6,check=False)
        require(result.returncode==0 and len(result.stdout)<=256,'Public tunnel health unavailable')
        value=json.loads(result.stdout)
        require(type(value.get('bytes')) is int and 0<value['bytes']<=128*1024**2,'Public content bounds failed')
        return value
    finally:
        if created:
            stopped=local_docker(['docker','rm','--force',name],capture_output=True,text=True,timeout=1.5,check=False)
            check=local_docker(['docker','inspect','--type','container',name],capture_output=True,text=True,timeout=1.5,check=False)
            errors=(check.stderr or '').strip()
            require(check.returncode==1 and any(errors==prefix+name for prefix in
                ('Error: No such object: ','Error: No such container: ','Error response from daemon: No such container: ')),
                'Health helper cleanup unverified')


def metro_health(config, generation, selected, info):
    """Official CLI HTTP manifest; no undocumented tunnel/manifest implementation."""
    script="""const deadline=setTimeout(()=>process.exit(2),1800);const out=[];for(const platform of ['android','ios']){const r=await fetch('http://127.0.0.1:8084',{signal:AbortSignal.timeout(1500),headers:{Accept:'application/expo+json','expo-platform':platform}});if(!r.ok)process.exit(1);const reader=r.body.getReader();const parts=[];let size=0;while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>65536)process.exit(1);parts.push(Buffer.from(value));}const m=JSON.parse(Buffer.concat(parts).toString());out.push({id:m.id,url:m.launchAsset?.url,assets:(m.assets??[]).map(x=>x.url),slug:m.extra?.expoClient?.slug,owner:m.extra?.expoClient?.owner,projectId:m.extra?.eas?.projectId,platform});}process.stdout.write(JSON.stringify(out),()=>{clearTimeout(deadline);process.exit(0);});"""
    deadline=time.monotonic()+(14 if config.get('_watchdogMode') else 90)
    for _ in range(1 if config.get('_watchdogMode') else 18):
        if time.monotonic()>=deadline:return False
        result=local_docker(['docker','exec',info['Id'],'node','--input-type=module','-e',script],
            capture_output=True,text=True,timeout=3 if config.get('_watchdogMode') else 10,check=False)
        if result.returncode==0 and len(result.stdout)<65536:
            try:
                manifests=json.loads(result.stdout)
                require(type(manifests) is list and {x['platform'] for x in manifests}=={'android','ios'}, 'Both platform manifests required')
                urls=set();graph=[]
                for item in manifests:
                    require(item.get('id') and item.get('slug')==config['identity']['slug']
                        and item.get('owner')==config['identity']['owner']
                        and item.get('projectId')==config['identity']['projectId'],'Expo identity mismatch')
                    bundle=managed_url(item['url']);urls.add('exp://'+bundle.netloc)
                    graph.append((item['url'],64*1024**2))
                    assets=item.get('assets');require(type(assets) is list and len(assets)<=16,'Bounded assets required')
                    if not config.get('_watchdogMode'):
                        for asset in assets:
                            require(managed_url(asset).hostname==bundle.hostname,'Asset tunnel changed')
                            graph.append((asset,16*1024**2))
                require(len(urls)==1,'Platform tunnels differ')
                public_fetch_many(config,graph)
                config['_healthyPreviewUrl']=urls.pop()
                return True
            except (ValueError,KeyError,OSError,TypeError):pass
        if config.get('_watchdogMode'):return False
        time.sleep(2)
    return False


class SessionWorker:
    def __init__(self, config):self.config=config
    def worker(self,generation):
        return ExpoDockerWorker(source=self.config['source'],dependency_mounts=self.config['dependencyMounts'],
            preview_home=Path(self.config['authHomeParent'])/generation,image=self.config['workerImage'],
            network=self.config['network'],identity=self.config['identity'],
            health_probe=lambda *args:metro_health(self.config,*args))
    def matches_probe(self,probe,actual):
        source=Path(self.config['source']).resolve()
        dependencies=Path(self.config['dependencies']).resolve()
        expected=dict(image=self.config['workerImage'],network=self.config['network'],source=str(source),
            dependencies=str(dependencies),authHomeParent=str(Path(self.config['authHomeParent']).resolve()),
            mounts={k:str(Path(v).resolve()) for k,v in self.config['dependencyMounts'].items()})
        return (getattr(probe,'source',None)==source and getattr(probe,'dependencies',None)==dependencies
            and all(Path(v)==dependencies or dependencies in Path(v).parents for v in expected['mounts'].values())
            and actual.get('workerProfile')==expected and self.config['workerProfile']==expected)
    def start(self,generation,selected):
        home=session_home(self.config['authHomeParent'],generation)
        try:
            template=Path(self.config['expoAuthTemplate'])
            # Protected account state is copied only into this admitted generation.
            content=read_protected_json(template)
            target=home/'.expo';target.mkdir(mode=0o700);os.chown(target,1000,1000)
            state=target/'state.json';state.write_text(json.dumps(content));state.chmod(0o600);os.chown(state,1000,1000)
            self.worker(generation).start(generation,selected)
        except BaseException:
            self.stop(generation,selected);raise
    def identity(self,generation,selected):return self.worker(generation).identity(generation,selected)
    def healthy(self,generation,selected):return self.worker(generation).healthy(generation,selected)
    def exists(self,generation,selected):return DockerWorkerStop().exists(generation,selected)
    def stop(self,generation,selected):
        DockerWorkerStop().stop(generation,selected)
        self.clean_home(generation)
    def stop_owned(self,generation,selected,container_id):
        DockerWorkerStop().stop_owned(generation,selected,container_id)
        self.clean_home(generation)

    def clean_home(self,generation):
        require(re.fullmatch('[a-f0-9]{32}',generation) is not None,'Invalid generation')
        home=Path(self.config['authHomeParent'])/generation
        if not home.exists() and not home.is_symlink():return
        cleanup_home(self.config['authHomeParent'],generation,stopped=True,image=self.config['controlImage'])


def watchdog_mounts(config):
    root='/opt/tnyx-control'
    mounts={root:(root,False),config['stateDirectory']:(config['stateDirectory'],True),
        '/trusted-state':(config['stateDirectory'],True),
        '/var/lib/tnyx-owner-authority':('/var/lib/tnyx-owner-authority',False),
        '/var/run/docker.sock':('/var/run/docker.sock',True)}
    for key in ('source','dependencies','archive'):
        mounts[config[key]]=(config[key],False)
    mounts[config['authHomeParent']]=(config['authHomeParent'],True)
    return mounts


def assemble(config):
    ledger=TrustLedger(config['stateDirectory']);clock=lambda:datetime.now(timezone.utc)
    probe=probe_for(config)
    identity=read_protected_json(Path(config['stateDirectory'])/'watchdog.json')
    root='/opt/tnyx-control'
    supervisor=DockerSupervisorProof(name='tnyx-preview-watchdog',container_id=identity['containerId'],
        image=config['controlImage'],control_sha=config['controlSha'],ledger=ledger,
        expected_mounts=watchdog_mounts(config),
        expected_entrypoint=['/usr/bin/python3'],expected_command=['-ISB',root+'/trusted_launcher.py',root,
          '/var/lib/tnyx-owner-authority','transport-watchdog'],
        expected_healthcheck=['CMD','/usr/bin/python3','-ISB',root+'/trusted_launcher.py',root,
          '/var/lib/tnyx-owner-authority','transport-health'])
    return TrustedController(TARGET[1],ledger,probe,SessionWorker(config),clock,
        lock_directory=ledger.directory,supervisor=supervisor)


def create_watchdog(config, run=local_docker):
    """Explicit protected preparation starts only the credential-free supervisor."""
    state=Path(config['stateDirectory']);require_existing_ledger(state)
    identity=state/'watchdog.json'
    root='/opt/tnyx-control';authority='/var/lib/tnyx-owner-authority'
    if identity.exists():
        record=read_protected_json(identity)
        require(record.get('installDigest')==config['installDigest'],'Watchdog release differs')
        result=run(['docker','inspect','--type','container',record['containerId']],capture_output=True,text=True,timeout=15,check=False)
        require(result.returncode==0,'Existing watchdog state unavailable; reconcile')
        items=json.loads(result.stdout)
        require(len(items)==1 and items[0]['Id']==record['containerId']
            and items[0]['Name']=='/tnyx-preview-watchdog'
            and items[0]['Config']['Labels'].get('dev.tnyx.watchdog.control')==config['controlSha'],
            'Existing watchdog identity changed')
        current=TrustLedger(state).session(TARGET[1])
        require(current is None or current[1]['state']=='STOPPED','Stop current generation before watchdog preparation')
        result=run(['docker','rm','--force',record['containerId']],capture_output=True,text=True,timeout=15,check=False)
        require(result.returncode==0,'Previous watchdog removal unverified')
        identity.unlink()
    require(not identity.is_symlink(),'Unsafe watchdog identity')
    image=config['controlImage']
    require(re.fullmatch(r'(?:sha256:[a-f0-9]{64}|[^\s]+@sha256:[a-f0-9]{64})',image),'Pinned watchdog image required')
    args=['docker','create','--pull=never','--name','tnyx-preview-watchdog','--restart=always',
        '--network=none','--user=0:0','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
        '--pids-limit=64','--memory=256m','--memory-swap=256m','--cpus=0.5','--log-driver=none',
        '--label','dev.tnyx.watchdog.control='+config['controlSha'],
        ]
    for destination,(source,writable) in watchdog_mounts(config).items():
        args+=['--mount',f'type=bind,src={source},dst={destination}'+('' if writable else ',readonly')]
    args+=['--entrypoint','/usr/bin/python3',image,'-ISB',root+'/trusted_launcher.py',root,authority,'transport-watchdog']
    result=run(args,capture_output=True,text=True,timeout=20,check=False)
    cid=result.stdout.strip()
    require(result.returncode==0 and re.fullmatch('[a-f0-9]{64}',cid),'Watchdog creation unverified; reconcile before retry')
    record=dict(containerId=cid,installDigest=config['installDigest'])
    fd=os.open(identity,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:json.dump(record,stream);stream.flush();os.fsync(stream.fileno())
    result=run(['docker','start',cid],capture_output=True,text=True,timeout=20,check=False)
    require(result.returncode==0,'Watchdog start unverified')
    return record


def consume_operation(config,request):
    directory=Path(config['stateDirectory'])/'operation-receipts'
    try:directory.mkdir(mode=0o700)
    except FileExistsError:pass
    info=directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o700,
        'Protected operation history unavailable')
    binding=f'{request["operation"]}:{request["runId"]}:{request["requestArtifactId"]}:{request["requestArtifactDigest"]}'
    path=directory/(hashlib.sha256(binding.encode()).hexdigest()+'.json')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump({'operation':request['operation'],'runId':request['runId'],'expiresAt':request['expiresAt']},stream)
        stream.flush();os.fsync(stream.fileno())


def operation_ids(request):
    binding=f'{request["runId"]}:{request["requestArtifactId"]}:{request["requestArtifactDigest"]}'
    return (hashlib.sha256(('grant:'+binding).encode()).hexdigest()[:32],
            hashlib.sha256(('decision:'+binding).encode()).hexdigest()[:32])


def dispatch(root, operation, request=None):
    config=load_runtime(root)
    if operation in ('watchdog','health'):
        config['_watchdogMode']=True
        controller=assemble(config)
        if operation=='health':
            beat=controller.ledger.read_watchdog_heartbeat()
            identity=read_protected_json(Path(config['stateDirectory'])/'watchdog.json')
            require(beat.get('containerId')==identity['containerId']
                    and re.fullmatch('[a-f0-9]{32}',beat.get('boot','')) is not None
                    and 0<=(datetime.now(timezone.utc)-datetime.fromisoformat(beat['at'])).total_seconds()<60,
                    'Watchdog heartbeat stale')
            return {'status':'HEALTHY'}
        identity=read_protected_json(Path(config['stateDirectory'])/'watchdog.json')
        controller.recover()  # A watchdog restart must contain the prior generation.
        service=WatchdogService(tick=controller.watchdog_once,
            heartbeat=lambda boot:controller.ledger.watchdog_heartbeat(boot,datetime.now(timezone.utc),identity['containerId']),
            contain=lambda:controller.stop()['state']=='STOPPED')
        try:run_monitored(lambda:service,max_silence_seconds=75)
        finally:
            require(service._bounded(lambda:controller.stop()['state']=='STOPPED',20,require_true=True),
                    'Watchdog parent containment unverified')
        return {'status':'STOPPED'}
    authenticate(request,config)
    require(operation==request['operation'],'Operation mismatch')
    if operation in ('stop','emergencyStop'):
        ledger=TrustLedger(config['stateDirectory'])
        controller=TrustedController(TARGET[1],ledger,lambda:None,DockerWorkerStop(),
            lambda:datetime.now(timezone.utc),lock_directory=ledger.directory)
        expected=request.get('expectedGeneration')
        controller.backend=SessionWorker(config)
        if expected is not None:
            require(isinstance(expected,str) and re.fullmatch('[a-f0-9]{32}',expected),'Exact Stop generation required')
            with controller._exclusive():
                revision,current=controller._state()
                if current['state']=='STOPPED' and current.get('stoppedGeneration')==expected:record=current
                else:
                    require(current.get('generation')==expected,'Stale Stop generation')
                    record=controller._terminate(revision,current,revoke=True)
        else:record=controller.stop()
        return {'operation':operation,'status':record['state'],'generation':record.get('stoppedGeneration')}
    if operation=='proof':
        from live_proof import prove
        consume_operation(config,request)
        return dict(operation=operation,**prove(config,deadline=datetime.fromisoformat(request['expiresAt'].replace('Z','+00:00'))))
    if operation=='prepare':
        from live_deployment import prepare_source
        current=TrustLedger(config['stateDirectory']).session(TARGET[1])
        require(current is None or current[1]['state']=='STOPPED','Stop current generation before source preparation')
        consume_operation(config,request)
        config=prepare_source(root,config,request)
        create_watchdog(config)
        end=time.monotonic()+40
        while True:
            try:assemble(config).supervisor.require_ready();break
            except Exception:
                require(time.monotonic()<end,'Prepared watchdog did not become healthy')
                time.sleep(1)
    probe=probe_for(config);actual=probe()
    require(actual['head']==request['head'] and actual['pr']==request['pr'],'Prepared source differs')
    if operation=='prepare':
        return {'operation':operation,'status':'PREPARED','inputsSha256':reviewed_inputs_digest(actual),'head':actual['head']}
    require(config['liveEnabled'] and config['hostedAcceptance'],'Protected Live activation is disabled')
    require(operation in ('live','refresh'),'Supported Live operation required')
    approval=request['approval']
    require(approval['inputsSha256']==reviewed_inputs_digest(actual),'Owner reviewed package changed')
    controller=assemble(config)
    if operation=='refresh':
        current=controller.ledger.session(TARGET[1])
        require(current and current[1]['state']=='RUNNING' and current[1]['generation']==request['expectedGeneration'],
                'Refresh requires exact running generation')
        record=controller.live(current[1]['selected'],current[1]['grantId'],
            expected_generation=request['expectedGeneration'],observer=True)
    else:
        now=datetime.now(timezone.utc);end=datetime.fromisoformat(request['expiresAt'].replace('Z','+00:00'))
        advisory=reviewed_inputs_digest(approval['advisoryReviews'])
        # One immutable trusted request artifact is one grant. Atomic ledger
        # uniqueness rejects concurrent/replayed envelopes, including after Stop.
        grant_id,decision_id=operation_ids(request)
        grant=dict(version=2,grantId=grant_id,operation='codespaces_live',issuer='authenticated-owner',
            reviewer='advisory-only',reviewEvidence='advisory-sha256:'+advisory,
            reviewConclusion=dict(ownerReviewed=True,blockingFindings=0,
                residualCredentialExposureAccepted=approval['residualCredentialExposureAccepted'],
                advisoryReviews=approval['advisoryReviews']),issuedAt=now.isoformat(),expiresAt=end.isoformat(),
            sessionExpiresAt=end.isoformat(),revocationEpoch=controller.ledger.epoch,status='ACTIVE',inputs=actual)
        decision=dict(decisionId=decision_id,runId=request['runId'],runAttempt=1,grantId=grant['grantId'],
            approvedInputsSha256=reviewed_inputs_digest(actual),approvedGrantSha256=reviewed_grant_digest(grant),
            advisorySha256=advisory,approvedOperation='codespaces_live')
        def authenticated_run(*_):
            authenticate(request,config)
            return dict(repositoryId=REPOSITORY_ID,workflowId=config['workflowId'],headSha=config['controlSha'],
                event='workflow_dispatch',actorId=TARGET[2],triggeringActorId=TARGET[2],ref='refs/heads/main',
                runId=request['runId'],attempt=1,status='in_progress',**{k:decision[k] for k in
                  ('grantId','approvedInputsSha256','approvedGrantSha256','advisorySha256','approvedOperation')})
        owner=SoloOwnerAuthorizationAdapter(owner_id=TARGET[2],trusted_workflow_id=config['workflowId'],
            control_sha=config['controlSha'],authenticated_run=authenticated_run)
        controller.ledger.issue(grant,decision,owner)
        selected={k:actual[k] for k in ('repositoryId','pr','head','base','archiveSha256','lockSha256')}
        current=controller.ledger.session(TARGET[1])
        if current and current[1]['state']=='RUNNING' and current[1]['selected']==selected:
            require(request.get('expectedGeneration') in (None,current[1]['generation']),'Stale Live generation')
            # Consume this request exactly once, but reuse only the existing
            # grant/generation and its original expiry. Live cannot extend TTL.
            record=controller.live(selected,current[1]['grantId'],
                expected_generation=current[1]['generation'],observer=True)
        else:record=controller.live(selected,grant['grantId'],expected_generation=request.get('expectedGeneration'))
    return {'operation':operation,'status':record['state'],'generation':record['generation'],'head':actual['head'],
            'previewUrl':config.get('_healthyPreviewUrl')}
