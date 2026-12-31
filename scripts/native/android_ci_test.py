import importlib.util
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('android_ci',Path(__file__).with_name('android-ci.py'))
ci=importlib.util.module_from_spec(spec);spec.loader.exec_module(ci)


class AndroidCITests(unittest.TestCase):
    def setUp(self):
        self.env=dict(GITHUB_REPOSITORY='im-tnyx/Tnyx',GITHUB_REPOSITORY_ID='1496080772',
            GITHUB_EVENT_NAME='pull_request',GITHUB_RUN_ATTEMPT='1',GITHUB_ACTOR='im-tnyx',
            GITHUB_TRIGGERING_ACTOR='im-tnyx',GITHUB_RUN_ID='123')
        self.pr=dict(number=3,state='open',user={'id':271889561},
            head={'repo':{'id':1496080772},'ref':ci.identity.BRANCH,'sha':'a'*40},
            base={'repo':{'id':1496080772},'ref':'main','sha':ci.identity.BASE})
        self.event={'action':'synchronize','before':ci.PREVIOUS_HEAD,'pull_request':copy.deepcopy(self.pr)}

    def test_exact_ordinary_candidate_is_ephemeral_and_not_signing_input(self):
        result=ci.admission(self.env,self.event,self.pr,ci.identity.BASE)
        self.assertEqual(result['platform'],'android')
        self.assertEqual(result['target'],'apk')
        self.assertEqual(result['signing'],'ephemeral')
        self.assertFalse(result['persistentSigningEligible'])
        self.assertEqual(result['artifactKind'],'ordinary-ephemeral-qa-candidate')

    def test_changed_source_base_fork_actor_and_rerun_rejected(self):
        for record,key,value in [('head','sha','b'*40),('base','sha','b'*40),('head','ref','other')]:
            pr=copy.deepcopy(self.pr);pr[record][key]=value
            with self.assertRaises(ValueError):ci.admission(self.env,self.event,pr,ci.identity.BASE)
        for key,value in [('GITHUB_RUN_ATTEMPT','2'),('GITHUB_TRIGGERING_ACTOR','other'),('GITHUB_EVENT_NAME','pull_request_target')]:
            with self.assertRaises(ValueError):ci.admission(dict(self.env,**{key:value}),self.event,self.pr,ci.identity.BASE)
        pr=copy.deepcopy(self.pr);pr['head']['repo']['id']=1
        with self.assertRaises(ValueError):ci.admission(self.env,self.event,pr,ci.identity.BASE)
        with self.assertRaises(ValueError):
            ci.admission(self.env,dict(self.event,before='b'*40),self.pr,ci.identity.BASE)

    def test_sdk_gate_precedes_privileged_cleanup(self):
        with patch.dict(ci.os.environ,{'RUNNER_ENVIRONMENT':'github-hosted','ANDROID_SDK_LICENSE_ACCEPTED':''}), \
             patch.object(ci.sys,'platform','linux'),patch.object(ci.hosted,'run') as run:
            with self.assertRaises(ValueError):ci.cleanup_host(Path('/fixture'))
            run.assert_not_called()

    def test_capacity_thresholds_unchanged(self):
        info={'OSType':'linux','Architecture':'amd64','NCPU':4,'CgroupVersion':'2','MemTotal':16*1024**3}
        ci.hosted.capacity(info,15*1024**3,20*1024**3,20*1024**3)
        for available,disk in ((13*1024**3,20*1024**3),(15*1024**3,19*1024**3)):
            with self.assertRaises(ValueError):ci.hosted.capacity(info,available,disk,disk)

    def test_failed_capacity_retains_before_and_after_measurements(self):
        with tempfile.TemporaryDirectory() as temporary:
            work=Path(temporary)
            info={'docker':{'OSType':'linux','Architecture':'amd64','NCPU':4,'CgroupVersion':'2','MemTotal':16*1024**3},
                  'availableMemoryBytes':13*1024**3,'workspaceFreeBytes':30*1024**3,'dockerFreeBytes':30*1024**3}
            with patch.dict(ci.os.environ,{'RUNNER_ENVIRONMENT':'github-hosted','ANDROID_SDK_LICENSE_ACCEPTED':'android-sdk-license'}), \
                 patch.object(ci.sys,'platform','linux'),patch.object(ci,'snapshot',return_value=info), \
                 patch.object(ci,'CLEANUP_ROOTS',()):
                with self.assertRaises(ValueError):ci.cleanup_host(work)
            record=json.loads((work/'runner-capacity.json').read_text())
            self.assertEqual(record['before'],record['after'])

    def test_timeout_signals_lifecycle_before_termination(self):
        with patch.object(ci.subprocess,'Popen') as start:
            proc=start.return_value.__enter__.return_value
            proc.wait.side_effect=[subprocess.TimeoutExpired('fixture',1),0]
            with self.assertRaises(subprocess.TimeoutExpired):
                ci.run_compiler(['fixture'],{},None,1)
            proc.send_signal.assert_called_once_with(ci.signal.SIGINT)
            proc.kill.assert_not_called()

    def test_build_strips_tokens_and_rejects_bad_capture_before_export(self):
        from native_contract_test import native_receipt
        for wrong in (False,True):
            with self.subTest(wrong=wrong),tempfile.TemporaryDirectory() as temporary:
                work=Path(temporary);(work/'runner-capacity.json').write_text('{}')
                admitted=ci.admission(self.env,self.event,self.pr,ci.identity.BASE)
                calls=[]
                def compiler(args,env,log,timeout):
                    calls.append((args,env,timeout))
                    output=work/'native-output/fixture';output.mkdir(parents=True)
                    apk=output/'TNYX-debug.apk';apk.write_bytes(b'fixture APK')
                    receipt=native_receipt(apk);receipt['sourceSha']='a'*40;receipt['inspection']['sourceSha']='a'*40
                    receipt['executionId']='fixture'
                    native=work/'native-work/fixture';native.mkdir(parents=True)
                    (native/'source.tar').write_bytes(b'fixture archive')
                    (native/'TNYX-unsigned.apk').write_bytes(b'unsigned')
                    receipt['sourceArchiveSha256']=hashlib.sha256(b'fixture archive').hexdigest()
                    receipt['unsignedApkSha256']=hashlib.sha256(b'unsigned').hexdigest()
                    receipt['lockSha256']=hashlib.sha256(b'lock').hexdigest() if not wrong else '0'*64
                    (output/'provenance.json').write_text(json.dumps(receipt))
                hashes={'scripts/native/isolated-qa.py':'e'*64,'scripts/native/docker_lifecycle.py':'f'*64}
                with patch.object(ci.hosted,'prepare',return_value=work/'cache'), \
                     patch.object(ci.hosted,'fetch_source',return_value=work/'source.git'), \
                     patch.object(ci.hosted,'executor_hashes',return_value=hashes.copy()), \
                     patch.object(ci.hosted,'run',return_value=b'lock'),patch.object(ci,'snapshot',return_value={
                         'docker':{'OSType':'linux','Architecture':'amd64','NCPU':4,'CgroupVersion':'2','MemTotal':16*1024**3},
                         'availableMemoryBytes':15*1024**3,'workspaceFreeBytes':30*1024**3,'dockerFreeBytes':30*1024**3}),patch.object(ci,'run_compiler',side_effect=compiler), \
                     patch.object(ci.hosted,'job_output') as export, \
                     patch.dict(ci.os.environ,{'GH_TOKEN':'fixture-secret','GITHUB_OUTPUT':'fixture-command-file'}):
                    if wrong:
                        with self.assertRaises(ValueError):ci.build(work,admitted)
                        export.assert_not_called()
                    else:
                        ci.build(work,admitted);export.assert_called_once()
                        receipt=json.loads((work/'artifact/candidate-receipt.json').read_text())
                        self.assertFalse(receipt['persistentSigningEligible'])
                args,env,timeout=calls[0]
                self.assertNotIn('GH_TOKEN',env);self.assertNotIn('GITHUB_OUTPUT',env)
                self.assertLessEqual(int(args[args.index('--timeout')+1]),timeout-3000)
