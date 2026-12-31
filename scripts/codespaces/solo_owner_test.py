"""Synthetic candidate policy tests. No real grant, API approval or human review."""
import copy
from datetime import timedelta
import unittest
import tempfile
from pathlib import Path
from expo_worker import ExpoDockerWorker, WorkerError, expo_command
from owner_authorization import SoloOwnerAuthorizationAdapter, reviewed_inputs_digest, reviewed_grant_digest
from trusted_admission import validate_grant
from trusted_admission_test import inputs, grant, NOW


class SoloOwnerTests(unittest.TestCase):
    def setUp(self):
        actual=inputs();actual['policyVersion']='solo-owner-v2'
        self.grant=grant(actual)
        self.grant.update(version=2,reviewer='advisory-only',issuedAt=NOW.isoformat(),
            expiresAt=(NOW+timedelta(minutes=10)).isoformat(),
            sessionExpiresAt=(NOW+timedelta(minutes=20)).isoformat())
        evidence=[dict(role=role,session='synthetic-'+role,head=actual['head'],
                       evidenceSha256='f'*64,blockingFindings=0,relationship='non-implementing') for role in ('Engineering','Security','DevOps')]
        self.grant['reviewConclusion']=dict(ownerReviewed=True,blockingFindings=0,
            residualCredentialExposureAccepted=True,advisoryReviews=evidence)
        digest=reviewed_inputs_digest(evidence)
        self.grant['reviewEvidence']='advisory-sha256:'+digest
        self.decision=dict(decisionId='d'*32,runId=123,runAttempt=1,grantId=self.grant['grantId'],
            approvedInputsSha256=reviewed_inputs_digest(actual),approvedGrantSha256=reviewed_grant_digest(self.grant),
            advisorySha256=digest,approvedOperation='codespaces_live')
        self.run=dict(repositoryId=1496080772,workflowId=456,headSha='b'*40,event='workflow_dispatch',
            ref='refs/heads/main',triggeringActorId=271889561,
            actorId=271889561,runId=123,attempt=1,status='in_progress',grantId=self.grant['grantId'],
            approvedOperation='codespaces_live',approvedInputsSha256=self.decision['approvedInputsSha256'],
            approvedGrantSha256=self.decision['approvedGrantSha256'],advisorySha256=digest)
        self.adapter=SoloOwnerAuthorizationAdapter(owner_id=271889561,trusted_workflow_id=456,
            control_sha='b'*40,authenticated_run=lambda *_:copy.deepcopy(self.run),clock=lambda:NOW)

    def test_explicit_owner_authority_and_advisory_evidence(self):
        self.assertTrue(self.adapter(self.grant,self.decision))
        result=validate_grant(self.grant,self.grant['inputs'],'a'*32,NOW,0)
        self.assertEqual(result['version'],2)
        self.assertNotIn('humanReviewed',result['reviewConclusion'])

    def test_wrong_authenticated_run_source_operation_actor_rejected(self):
        for key,value in [('repositoryId',7),('headSha','c'*40),('event','pull_request'),
                          ('actorId',8),('triggeringActorId',8),('ref','refs/heads/other'),
                          ('status','completed'),('attempt',True),('approvedOperation','shell')]:
            saved=self.run[key];self.run[key]=value
            with self.subTest(key=key):self.assertFalse(self.adapter(self.grant,self.decision))
            self.run[key]=saved

    def test_changed_source_advisory_or_owner_risk_acceptance_rejected(self):
        for field in ('head','lockSha256','tree'):
            changed=copy.deepcopy(self.grant);changed['inputs'][field]='f'*len(changed['inputs'][field])
            self.assertFalse(self.adapter(changed,self.decision))
        changed=copy.deepcopy(self.grant);changed['reviewConclusion']['ownerReviewed']=False
        self.assertFalse(self.adapter(changed,self.decision))
        changed=copy.deepcopy(self.grant);changed['reviewConclusion']['advisoryReviews'][0]['blockingFindings']=True
        with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)

    def test_expiry_revocation_epoch_and_twenty_minute_limit(self):
        with self.assertRaises(ValueError):validate_grant(self.grant,self.grant['inputs'],'a'*32,NOW,1)
        with self.assertRaises(ValueError):validate_grant(self.grant,self.grant['inputs'],'a'*32,NOW+timedelta(minutes=11),0)
        changed=copy.deepcopy(self.grant);changed['status']='REVOKED'
        with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)
        changed=copy.deepcopy(self.grant);changed['sessionExpiresAt']=(NOW+timedelta(minutes=21)).isoformat()
        with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)

    def test_no_implicit_legacy_migration_or_fake_human_identity(self):
        legacy=grant(inputs())
        self.assertFalse(self.adapter(legacy,self.decision))
        validate_grant(legacy,legacy['inputs'],'a'*32,NOW,0)
        changed=copy.deepcopy(self.grant);changed['reviewer']='github-user-id:271889561'
        with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)

    def test_no_fake_independence_or_advisory_digest(self):
        for key,value in [('relationship','implementing'),('session','synthetic-Security')]:
            changed=copy.deepcopy(self.grant)
            changed['reviewConclusion']['advisoryReviews'][0][key]=value
            with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)
        changed=copy.deepcopy(self.grant);changed['reviewEvidence']='advisory-sha256:'+'0'*64
        with self.assertRaises(ValueError):validate_grant(changed,changed['inputs'],'a'*32,NOW,0)

    def test_invalid_decision_identity(self):
        for key,value in [('decisionId','x'*32),('runId',True),('runAttempt',True),('advisorySha256','0'*64)]:
            self.assertFalse(self.adapter(self.grant,dict(self.decision,**{key:value})))


class WorkerBoundaryTests(unittest.TestCase):
    def test_project_identity_never_shadows_worker_identity_method(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('source','home','dependencies'):(root/name).mkdir()
            worker=ExpoDockerWorker(source=root/'source',dependency_mounts={'/workspace/node_modules':root/'dependencies'},
                preview_home=root/'home',image='sha256:'+'a'*64,network='tnyx-private',health_probe=lambda *_:True,
                identity=dict(owner='fixture',slug='fixture',projectId='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'))
            self.assertTrue(callable(worker.identity))
            worker._inspect=lambda *_:dict(Id='b'*64)
            self.assertEqual(worker.identity('c'*32,{'head':'d'*40}),'b'*64)
            calls=[]
            worker.exists=lambda *_:False
            def docker(*args):
                calls.append(args)
                return 'b'*64 if args[0]=='create' else ''
            worker._run=docker
            worker.start('c'*32,{'head':'d'*40})
            self.assertEqual([args[0] for args in calls],['create','start'])
            self.assertIn('EXPO_OWNER=fixture',calls[0])
            self.assertEqual(calls[1],('start','b'*64))

    def test_worker_rejects_shared_namespace_devices_capabilities_and_environment(self):
        worker=ExpoDockerWorker.__new__(ExpoDockerWorker)
        worker.source,worker.home=Path('/sealed/source'),Path('/private/preview')
        worker.mounts={'/workspace/node_modules':Path('/sealed/deps')}
        worker.image,worker.network='fixture@sha256:'+'a'*64,'tnyx-private'
        worker.expo_identity=None
        info={'Config':{'Image':worker.image,'Cmd':expo_command(),'User':'1000:1000','Env':['HOME=/preview-home','EXPO_NO_TELEMETRY=1']},
              'HostConfig':{'ReadonlyRootfs':True,'Privileged':False,'NetworkMode':worker.network,
                  'PortBindings':{},'RestartPolicy':{'Name':'no'},'PidMode':'','IpcMode':'private',
                  'Memory':2*1024**3,'MemorySwap':2*1024**3,'NanoCpus':2*10**9,'PidsLimit':256,
                  'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges'],
                  'Tmpfs':{'/tmp':'rw,nosuid,nodev,size=268435456,uid=1000,gid=1000',
                    '/workspace/apps/mobile/.expo':'rw,nosuid,nodev,size=67108864,uid=1000,gid=1000'}},
              'RestartCount':0,'NetworkSettings':{'Networks':{worker.network:{}}},
              'Mounts':[{'Type':'bind','Source':str(path),'Destination':dest,'RW':write} for dest,path,write in
                  [('/workspace',worker.source,False),('/preview-home',worker.home,True),
                   ('/workspace/node_modules',worker.mounts['/workspace/node_modules'],False)]]}
        worker._owned=lambda *_:info
        self.assertIs(worker._inspect('a'*32,{'head':'b'*40}),info)
        for key,value in [('PidMode','container:other'),('IpcMode','container:other'),
                          ('CapAdd',['SYS_ADMIN']),('Devices',[{}]),('DeviceRequests',[{}]),('GroupAdd',['0'])]:
            old=info['HostConfig'].get(key);info['HostConfig'][key]=value
            with self.subTest(key=key),self.assertRaises(WorkerError):worker._inspect('a'*32,{'head':'b'*40})
            info['HostConfig'][key]=old
        info['Config']['Env'].append('NODE_OPTIONS=--require=/unreviewed')
        with self.assertRaises(WorkerError):worker._inspect('a'*32,{'head':'b'*40})
        info['Config']['Env'].pop()
        info['HostConfig']['SecurityOpt'].append('seccomp=unconfined')
        with self.assertRaises(WorkerError):worker._inspect('a'*32,{'head':'b'*40})
