"""Pure fixtures for protected runtime; no GitHub, Expo, SSH or Docker executes."""
import copy
from datetime import datetime,timedelta,timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import subprocess
from types import SimpleNamespace
import unittest
from contextlib import nullcontext
from unittest.mock import patch
import zipfile

import live_runtime as runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        now=datetime.now(timezone.utc)
        self.config=dict(controlSha='a'*40,workflowId=5)
        self.request=dict(repositoryId=1496080772,codespaceId=runtime.TARGET[0],workspace=runtime.TARGET[1],
            controlSha='a'*40,workflowId=5,runId=7,runAttempt=1,issuedAt=now.isoformat(),
            expiresAt=(now+timedelta(minutes=10)).isoformat(),operation='proof',pr=None,head=None,
            expectedGeneration=None,approval=None,identity=None,token='fixture-readonly')
        self.run=dict(id=7,workflow_id=5,repository={'id':1496080772},head_sha='a'*40,head_branch='main',
            event='workflow_dispatch',path='.github/workflows/expo-pr-preview.yml',run_attempt=1,
            actor={'id':271889561},triggering_actor={'id':271889561},status='in_progress')
        self.meta=dict(id=9,name='TNYX-Live-request-7-1',workflow_run=dict(id=7,head_sha='a'*40,
            head_branch='main',repository_id=1496080772,head_repository_id=1496080772),expired=False)
        self.archive=self.package(self.request)

    def package(self,request):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as archive:
            archive.writestr('request.json',json.dumps({k:v for k,v in request.items() if k not in
                ('token','requestArtifactId','requestArtifactDigest')}))
        raw=data.getvalue();digest=hashlib.sha256(raw).hexdigest()
        request.update(requestArtifactId=9,requestArtifactDigest=digest)
        self.meta.update(size_in_bytes=len(raw),digest='sha256:'+digest)
        return raw

    def api(self,token,path):
        self.assertEqual(token,'fixture-readonly')
        if 'actions/runs/' in path:return self.run
        if 'actions/artifacts/' in path:return self.meta
        if 'git/ref/heads/main' in path:return {'object':{'sha':'a'*40}}
        if 'pulls/' in path:return self.pr
        self.fail('Unexpected API')

    def test_authenticated_artifact_and_run_are_exact(self):
        self.assertEqual(runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive),self.run)
        for field,value in [('id',8),('workflow_id',6),('head_sha','b'*40),('event','pull_request')]:
            old=self.run[field];self.run[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)
            self.run[field]=old

    def test_artifact_repo_digest_or_approved_body_mismatch_rejected(self):
        old=self.meta['workflow_run']['repository_id'];self.meta['workflow_run']['repository_id']=8
        with self.assertRaises(ValueError):runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)
        self.meta['workflow_run']['repository_id']=old
        changed=copy.deepcopy(self.request);changed['operation']='stop'
        with self.assertRaises(ValueError):runtime.authenticate(changed,self.config,self.api,lambda *_:self.archive)
        self.request['requestArtifactDigest']='0'*64
        with self.assertRaises(ValueError):runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)

    def test_emergency_stop_survives_main_advance_but_is_owner_bound(self):
        self.request.update(operation='emergencyStop',controlSha='b'*40)
        self.run['head_sha']='b'*40;self.meta['workflow_run']['head_sha']='b'*40
        self.archive=self.package(self.request)
        runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)
        self.run['actor']['id']=8
        with self.assertRaises(ValueError):runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)

    def test_postmerge_pr3_acceptance_uses_exact_landed_main_only(self):
        identity={'owner':'fixture','slug':'preview','projectId':'fixture-project'}
        self.config['identity']=identity
        self.request.update(operation='prepare',pr=3,head='a'*40,identity=identity)
        self.pr=dict(number=3,state='closed',merged=True,merge_commit_sha='a'*40,user={'id':271889561},
            head={'repo':{'id':1496080772},'sha':'b'*40},
            base={'repo':{'id':1496080772},'sha':'old-base','ref':'main'})
        self.archive=self.package(self.request)
        runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)
        self.pr['merge_commit_sha']='c'*40
        with self.assertRaises(ValueError):runtime.authenticate(self.request,self.config,self.api,lambda *_:self.archive)

    def test_artifact_redirect_does_not_forward_authorization(self):
        raw=b'fixture';requests=[]
        class Opener:
            def open(inner,request,timeout):
                requests.append(request)
                if not isinstance(request,str):
                    raise runtime.urllib.error.HTTPError('https://api.github.com',302,'redirect',
                        {'Location':'https://fixture.blob.core.windows.net/artifact'},None)
                return io.BytesIO(raw)
        meta=dict(id=9,size_in_bytes=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest())
        with patch.object(runtime.urllib.request,'build_opener',return_value=Opener()):
            self.assertEqual(runtime.artifact_bytes('fixture-readonly',meta),raw)
        self.assertIsInstance(requests[1],str)
        self.assertNotIn('fixture-readonly',requests[1])

    def test_public_health_fetches_bundle_and_assets_and_rejects_bad_hosts(self):
        config={'identity':{'slug':'preview','owner':'fixture-owner','projectId':'fixture-project'}};calls=[]
        data=dict(id='manifest',platform='android',slug='preview',owner='fixture-owner',projectId='fixture-project',url='https://fixture.exp.direct/main.bundle',
                  assets=['https://fixture.exp.direct/asset'])
        self.assertEqual(runtime.public_manifest(config,data,lambda url,limit:calls.append(url) or b'bytes'),
                         'exp://fixture.exp.direct')
        self.assertEqual(len(calls),2)
        for url in ('http://fixture.exp.direct/bundle','https://attacker.test/bundle','https://u:p@fixture.exp.direct/bundle'):
            with self.assertRaises(ValueError):runtime.public_manifest(config,dict(data,url=url),lambda *_:b'fixture')
        with self.assertRaises(OSError):runtime.public_manifest(config,data,lambda *_:(_ for _ in ()).throw(OSError()))

    def test_worker_profile_must_bind_actual_config(self):
        config=dict(source='/sealed/source',dependencies='/sealed/deps',workerImage='fixture@sha256:'+'a'*64,
                    network='tnyx-private',authHomeParent='/private/home',dependencyMounts={'/workspace/node_modules':'/sealed/deps/node_modules'})
        profile=dict(image=config['workerImage'],network=config['network'],source='/sealed/source',dependencies='/sealed/deps',
                     authHomeParent='/private/home',mounts=config['dependencyMounts'])
        config['workerProfile']=profile;worker=runtime.SessionWorker(config)
        probe=SimpleNamespace(source=Path('/sealed/source'),dependencies=Path('/sealed/deps'))
        self.assertTrue(worker.matches_probe(probe,{'workerProfile':profile}))
        self.assertFalse(worker.matches_probe(probe,{'workerProfile':dict(profile,image='other')}))
        config['network']='changed'
        self.assertFalse(worker.matches_probe(probe,{'workerProfile':profile}))

    def test_cleanup_home_idempotence(self):
        with tempfile.TemporaryDirectory() as folder:
            worker=runtime.SessionWorker({'authHomeParent':folder,'controlImage':'sha256:'+'a'*64})
            with patch.object(runtime,'cleanup_home') as cleanup:
                worker.clean_home('a'*32);cleanup.assert_not_called()
                (Path(folder)/('a'*32)).mkdir();worker.clean_home('a'*32);cleanup.assert_called_once()
            with self.assertRaises(ValueError):worker.clean_home('../escape')

    def test_stale_stop_rejected_without_terminating_new_generation(self):
        config=dict(self.config,stateDirectory='/fixture/state',liveEnabled=False,hostedAcceptance=False)
        ledger=SimpleNamespace(directory=Path('/fixture/state'))
        request=dict(self.request,operation='stop',expectedGeneration='b'*32)
        with patch.object(runtime,'load_runtime',return_value=config),patch.object(runtime,'authenticate'), \
             patch.object(runtime,'TrustLedger',return_value=ledger),patch.object(runtime,'TrustedController') as controller:
            controller.return_value._exclusive.return_value=nullcontext()
            controller.return_value._state.return_value=(1,{'generation':'a'*32,'state':'RUNNING'})
            with self.assertRaises(ValueError):runtime.dispatch('/fixture','stop',request)
            controller.return_value.stop.assert_not_called()

    def test_envelope_idempotence_and_atomic_proof_consumption(self):
        first=runtime.operation_ids(self.request)
        self.assertEqual(first,runtime.operation_ids(dict(self.request)))
        self.assertNotEqual(first,runtime.operation_ids(dict(self.request,requestArtifactId=99)))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder).chmod(0o700)
            with patch.object(runtime.os,'geteuid',return_value=0,create=True):
                # This test is executed in the Linux root suite; no token is persisted.
                if hasattr(runtime.os,'getuid') and runtime.os.getuid()==0:
                    runtime.consume_operation({'stateDirectory':folder},self.request)
                    with self.assertRaises(FileExistsError):runtime.consume_operation({'stateDirectory':folder},self.request)
                    self.assertNotIn('fixture-readonly',next((Path(folder)/'operation-receipts').iterdir()).read_text())

    def test_watchdog_mounts_source_readonly_and_authority_cleanup_writable(self):
        config=dict(stateDirectory='/protected/state',source='/sealed/source',dependencies='/sealed/deps',
                    archive='/sealed/archive.tar',authHomeParent='/private/preview')
        mounts=runtime.watchdog_mounts(config)
        self.assertEqual(mounts['/var/lib/tnyx-control'],('/var/lib/tnyx-control',False))
        self.assertEqual(mounts['/sealed/source'],('/sealed/source',False))
        self.assertEqual(mounts['/sealed/deps'],('/sealed/deps',False))
        self.assertEqual(mounts['/sealed/archive.tar'],('/sealed/archive.tar',False))
        self.assertEqual(mounts['/private/preview'],('/private/preview',True))
        self.assertEqual(mounts['/trusted-state'],('/protected/state',True))

    def test_ambiguous_health_helper_creation_still_verifies_cleanup(self):
        calls=[]
        def docker(args,**kwargs):
            calls.append(args)
            if args[1]=='create':raise subprocess.TimeoutExpired('fixture',1)
            if args[1]=='inspect':return SimpleNamespace(returncode=1,stdout='',stderr='Error response from daemon: No such container: '+args[-1])
            return SimpleNamespace(returncode=0,stdout='',stderr='')
        with patch.object(runtime,'local_docker',side_effect=docker):
            with self.assertRaises(subprocess.TimeoutExpired):
                runtime.public_fetch({'network':'tnyx-private','controlImage':'sha256:'+'a'*64},
                    'https://fixture.exp.direct/bundle',1024)
        self.assertEqual([call[1] for call in calls],['create','rm','inspect'])

    def test_local_manifest_process_and_body_are_bounded(self):
        with patch.object(runtime,'local_docker',return_value=SimpleNamespace(returncode=1,stdout='',stderr='')) as docker:
            self.assertFalse(runtime.metro_health({'_watchdogMode':True},'a'*32,{}, {'Id':'b'*64}))
        script=docker.call_args.args[0][-1]
        self.assertIn('setTimeout(()=>process.exit(2),1800)',script)
        self.assertIn('AbortSignal.timeout(1500)',script)
        self.assertIn('size>65536',script)

    @unittest.skipUnless(hasattr(__import__('os'),'geteuid') and __import__('os').geteuid()==0,'Root POSIX ledger')
    def test_prepare_dispatch_consumes_envelope_before_any_materialization(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder).chmod(0o700)
            config=dict(self.config,stateDirectory=folder)
            request=dict(self.request,operation='prepare')
            with patch.object(runtime,'load_runtime',return_value=config),patch.object(runtime,'authenticate'), \
                 patch('live_deployment.prepare_source',side_effect=ValueError('fixture preparation aborted')) as prepare:
                with self.assertRaisesRegex(ValueError,'fixture preparation aborted'):
                    runtime.dispatch('/fixture','prepare',request)
                with self.assertRaises(FileExistsError):runtime.dispatch('/fixture','prepare',request)
                self.assertEqual(prepare.call_count,1)


if __name__=='__main__':unittest.main()
