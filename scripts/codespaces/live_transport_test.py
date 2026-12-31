"""Mocked external transport only; no API, SSH, Codespace or Expo execution."""
import copy
from datetime import datetime, timedelta, timezone
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import live_transport as transport


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=transport.REPOSITORY, GITHUB_REPOSITORY_ID='1496080772',
            GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/main', GITHUB_ACTOR='im-tnyx',
            GITHUB_TRIGGERING_ACTOR='im-tnyx', GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a'*40,
            GITHUB_WORKFLOW_SHA='a'*40, GITHUB_WORKFLOW_REF=f'{transport.REPOSITORY}/{transport.WORKFLOW}@refs/heads/main',
            GITHUB_RUN_ID='123', GH_TOKEN='fixture-read-only', CODESPACES_TOKEN='fixture-operator',
            CODESPACES_LIVE_ENABLED='true',EXPO_OWNER='fixture-owner',EXPO_SLUG='fixture-slug',
            EAS_PROJECT_ID='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee')
        self.request = dict(pr=3, head='b'*40, expectedGeneration=None,
            expiresAt=(self.now+timedelta(minutes=20)).isoformat(), approval=dict(inputsSha256='c'*64,
            advisoryReviews=[], residualCredentialExposureAccepted=True))
        self.run = dict(id=123, run_attempt=1, repository={'id':1496080772}, head_sha='a'*40,
            head_branch='main', event='workflow_dispatch', path=transport.WORKFLOW,
            actor={'id':271889561}, triggering_actor={'id':271889561}, status='in_progress', workflow_id=5)
        self.space = dict(id=transport.SPACE_ID, name=transport.SPACE, repository=dict(id=1496080772,
            full_name=transport.REPOSITORY), owner={'id':271889561}, state='Available')
        self.pr = dict(number=3, state='open', draft=True, user={'id':271889561},
            head=dict(repo={'id':1496080772}, sha='b'*40),
            base=dict(repo={'id':1496080772}, sha='a'*40, ref='main'))

    def get(self, path):
        if path.endswith('git/ref/heads/main'): return {'object':{'sha':'a'*40}}
        if '/actions/runs/' in path: return self.run
        if '/pulls/' in path: return self.pr
        if path.startswith('user/codespaces/'): return self.space
        self.fail('Unexpected API endpoint')

    def build(self, operation='live', request=None, env=None):
        return transport.build_request(operation, self.request if request is None else request,
            self.env if env is None else env, self.get, self.now)

    def test_exact_owner_draft_and_ready_source_and_bounded_request(self):
        for draft in (True, False):
            self.pr['draft'] = draft
            value = self.build()
            self.assertEqual(value['controlSha'],'a'*40)
            self.assertEqual(value['token'],'fixture-read-only')
            self.assertNotIn('CODESPACES_TOKEN',value)
            self.assertEqual(value['codespaceId'],transport.SPACE_ID)

    def test_wrong_run_owner_ref_main_source_or_target_rejected(self):
        for key, value in [('GITHUB_REF','refs/heads/pr'), ('GITHUB_TRIGGERING_ACTOR','other'),
                           ('GITHUB_RUN_ATTEMPT','2'), ('CODESPACES_LIVE_ENABLED','false')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.build(env=dict(self.env, **{key:value}))
        for record, key, value in [(self.run,'head_sha','d'*40), (self.run,'status','completed'),
                                   (self.space,'id',7), (self.space,'state','Shutdown')]:
            old=record[key]; record[key]=value
            with self.subTest(key=key), self.assertRaises(ValueError): self.build()
            record[key]=old
        self.pr['head']['sha']='d'*40
        with self.assertRaises(ValueError): self.build()

    def test_post_merge_source_is_only_the_exact_current_landed_main(self):
        self.pr.update(state='closed', merged=True, merge_commit_sha='a'*40)
        landed = dict(self.request, head='a'*40)
        self.assertEqual(self.build(request=landed)['head'], 'a'*40)
        with self.assertRaises(ValueError):self.build()
        self.pr['merge_commit_sha']='d'*40
        with self.assertRaises(ValueError):self.build(request=landed)

    def test_expiry_risk_and_refresh_generation_fail_closed(self):
        for minutes in (0,21):
            with self.assertRaises(ValueError):
                self.build(request=dict(self.request,expiresAt=(self.now+timedelta(minutes=minutes)).isoformat()))
        with self.assertRaises(ValueError): self.build('refresh')
        value=self.build('refresh',dict(self.request,expectedGeneration='d'*32))
        self.assertEqual(value['operation'],'refresh')
        bad=copy.deepcopy(self.request);bad['approval']['residualCredentialExposureAccepted']=False
        with self.assertRaises(ValueError):self.build(request=bad)

    def test_prepare_has_no_implicit_live_approval_and_stop_has_no_source(self):
        self.build('prepare',dict(self.request,approval=None),dict(self.env,CODESPACES_LIVE_ENABLED='false'))
        stop=dict(self.request,pr=None,head=None,approval=None,expectedGeneration='d'*32)
        self.build('stop',stop)
        self.build('emergencyStop',stop)
        with self.assertRaises(ValueError):self.build('stop',dict(stop,expectedGeneration=None))
        with self.assertRaises(ValueError): self.build('stop')
        with self.assertRaises(ValueError): self.build('shell')

    def test_fixed_remote_command_credential_separation_and_safe_response(self):
        payload=transport.bind_artifact(self.build(),{'REQUEST_ARTIFACT_ID':'7','REQUEST_ARTIFACT_DIGEST':'sha256:'+'d'*64})
        calls=[]
        def runner(args,**kwargs):
            calls.append((args,kwargs))
            return SimpleNamespace(returncode=0,stdout=json.dumps(dict(operation='live',status='RUNNING',
                token='never display',generation='d'*32)).encode())
        with patch.dict(os.environ,self.env):
            result=transport.transmit(payload,runner)
        args, options=calls[0]
        self.assertEqual(args[5:], [
            '--', '/usr/bin/sudo', '-n', '/usr/bin/python3', '-I', '-S', '-B',
            '/var/lib/tnyx-control/trusted_launcher.py', '/var/lib/tnyx-control',
            '/var/lib/tnyx-owner-authority', 'transport-live',
        ])
        self.assertNotIn(payload['token'],' '.join(args))
        self.assertEqual(options['env']['GH_TOKEN'],'fixture-operator')
        self.assertNotIn('EXPO_TOKEN',options['env'])
        self.assertEqual(json.loads(options['input'])['token'],'fixture-read-only')
        self.assertNotIn('token',result)
        self.assertEqual(options['timeout'],1200)

    def test_public_package_never_contains_tokens_and_binding_is_required(self):
        package=transport.package_payload(self.build())
        self.assertNotIn('token',package)
        self.assertNotIn('fixture-read-only',json.dumps(package))
        self.assertNotIn('fixture-operator',json.dumps(package))
        with self.assertRaises(ValueError):transport.bind_artifact(self.build(),{})
        with self.assertRaises(ValueError):transport.transmit(self.build())

    def test_command_failure_unbounded_output_and_wrong_response_rejected(self):
        for result in (SimpleNamespace(returncode=1,stdout=b'private'),
                       SimpleNamespace(returncode=0,stdout=b'x'*65537),
                       SimpleNamespace(returncode=0,stdout=b'{"operation":"stop","status":"STOPPED"}')):
            with patch.dict(os.environ,self.env),self.assertRaises(ValueError):
                transport.transmit(transport.bind_artifact(self.build(),{'REQUEST_ARTIFACT_ID':'7','REQUEST_ARTIFACT_DIGEST':'d'*64}),lambda *a,**k:result)


if __name__ == '__main__': unittest.main()
