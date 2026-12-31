import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('ios_ci',Path(__file__).with_name('ios-ci.py'))
ci=importlib.util.module_from_spec(spec);spec.loader.exec_module(ci)
from ios_contract import build_plan


class CITests(unittest.TestCase):
    def setUp(self):
        self.env=dict(GITHUB_REPOSITORY='im-tnyx/Tnyx',GITHUB_REPOSITORY_ID='1496080772',
            GITHUB_EVENT_NAME='pull_request',GITHUB_RUN_ATTEMPT='1',GITHUB_ACTOR='im-tnyx',GITHUB_RUN_ID='123')
        self.pr=dict(number=3,state='open',user={'id':271889561},
            head={'repo':{'id':1496080772},'ref':ci.BRANCH,'sha':'a'*40},
            base={'repo':{'id':1496080772},'ref':'main','sha':ci.BASE})
        self.event={'pull_request':copy.deepcopy(self.pr)}

    def test_exact_pr_ci_uses_head_and_cannot_authorize_device(self):
        selected=ci.admission(self.env,self.event,self.pr,ci.BASE)
        self.assertEqual(selected['trustedWorkflowRevision'],'a'*40)
        self.assertEqual(selected['target'],'simulator')
        build_plan(selected)
        with self.assertRaises(ValueError):build_plan(dict(selected,target='device'))

    def test_device_candidate_never_signing_input(self):
        selected=ci.admission(self.env,self.event,self.pr,ci.BASE,'device')
        self.assertEqual(selected['signing'],'none')
        self.assertEqual(build_plan(selected)['artifactKind'],'ios-device-unsigned-candidate')
        with self.assertRaises(ValueError):build_plan(dict(selected,signing='persistent-test'))

    def test_fork_wrong_pr_branch_base_and_source_drift_rejected(self):
        for key,value in [('number',4),('state','closed')]:
            wrong=copy.deepcopy(self.pr);wrong[key]=value
            with self.assertRaises(ValueError):ci.admission(self.env,self.event,wrong,ci.BASE)
        for section,key,value in [('head','ref','other'),('head','sha','b'*40),('base','sha','c'*40)]:
            wrong=copy.deepcopy(self.pr);wrong[section][key]=value
            with self.assertRaises(ValueError):ci.admission(self.env,self.event,wrong,ci.BASE)
        wrong=copy.deepcopy(self.pr);wrong['head']['repo']['id']=1
        with self.assertRaises(ValueError):ci.admission(self.env,self.event,wrong,ci.BASE)

    def test_non_ci_rerun_actor_or_moved_main_rejected(self):
        for key,value in [('GITHUB_EVENT_NAME','pull_request_target'),('GITHUB_RUN_ATTEMPT','2'),
                           ('GITHUB_ACTOR','other'),('GITHUB_RUN_ID','')]:
            with self.assertRaises(ValueError):ci.admission(dict(self.env,**{key:value}),self.event,self.pr,ci.BASE)
        with self.assertRaises(ValueError):ci.admission(self.env,self.event,self.pr,'b'*40)
