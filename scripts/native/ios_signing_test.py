"""Synthetic bytes and mocked Apple tools only; these are not Apple-issued credentials."""
import base64
import hashlib
import copy
import io
import json
from pathlib import Path
import plistlib
import tempfile
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ios_signing as signer


class SigningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.cert = b'synthetic certificate fixture, not Apple material'
        self.pins = dict(teamId='ABCDEFGHIJ', certificateSha256=hashlib.sha256(self.cert).hexdigest(),
                         profileUuid='12345678-1234-1234-1234-123456789abc', enabled=True)
        self.env = dict(IOS_SIGNING_ENABLED='true', IOS_TEAM_ID='ABCDEFGHIJ',
                        IOS_CERTIFICATE_SHA256=self.pins['certificateSha256'],
                        IOS_PROFILE_UUID=self.pins['profileUuid'], IOS_BUNDLE_ID='dev.tnyx.preview',
                        IOS_DEVICE_UDID='1'*24, IOS_CERTIFICATE_PASSWORD='fixture-only')
        self.ent = {'application-identifier':'ABCDEFGHIJ.dev.tnyx.preview',
                    'com.apple.developer.team-identifier':'ABCDEFGHIJ','get-task-allow':False}
        self.app = self.work / 'Payload/TNYX.app'
        (self.app / 'Frameworks/Test.framework').mkdir(parents=True)
        (self.app / 'Frameworks/libfixture.dylib').write_bytes(b'fixture')
        (self.work / 'identity.p12').write_bytes(b'not a real PKCS12')
        (self.work / 'distribution.cer').write_bytes(self.cert)
        (self.work / 'profile.mobileprovision').write_bytes(b'not a real CMS')
        self.calls = []

    def run_command(self, args):
        self.calls.append(args)
        if args[1:3] == ['list-keychains','-d'] and '-s' not in args:
            return b'"/fixture/login.keychain-db"\n'
        if args[1:3] == ['default-keychain','-d'] and '-s' not in args:
            return b'"/fixture/login.keychain-db"\n'
        if args[1] == 'create-keychain':
            Path(args[-1]).touch()
        if args[1] == 'delete-keychain':
            Path(args[-1]).unlink(missing_ok=True)
        if args[1] == 'find-identity':
            return ('  1) ' + hashlib.sha1(self.cert).hexdigest().upper() + ' "fixture"\n').encode()
        if args[1] == 'find-certificate':
            return b'-----BEGIN CERTIFICATE-----\n'+base64.b64encode(self.cert)+b'\n-----END CERTIFICATE-----\n'
        if '--extract-certificates' in args:
            Path(args[-2]+'0').write_bytes(self.cert)
        if '--entitlements' in args and '-d' in args:
            return plistlib.dumps(self.ent)
        return b''

    def test_protected_config_disabled_missing_wrong_bundle(self):
        signer.configuration(self.env)
        for key, value in [('IOS_SIGNING_ENABLED','false'),('IOS_TEAM_ID',''),
                           ('IOS_CERTIFICATE_SHA256','bad'),('IOS_DEVICE_UDID',''),
                           ('IOS_PROFILE_UUID','bad'),('IOS_BUNDLE_ID','com.tnyx')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                signer.configuration(dict(self.env, **{key:value}))

    def test_nested_signing_order_and_success_cleanup(self):
        signer.sign_app(self.work,self.ent,self.env,self.pins,self.run_command)
        signs = [c[-1] for c in self.calls if '--sign' in c]
        self.assertEqual(signs[-1], str(self.app))
        self.assertEqual(len(signs),3)
        self.assertTrue(all('--deep' not in c for c in self.calls))
        self.assertFalse((self.work/'qa-signing.keychain-db').exists())
        self.assertTrue(any(c[1]=='default-keychain' and '-s' in c for c in self.calls))

    def test_every_signing_command_failure_cleans_keychain_and_restores_search(self):
        for operation in ('create-keychain','set-keychain-settings','unlock-keychain','import',
                          'set-key-partition-list','find-identity','find-certificate','--force','--verify'):
            with self.subTest(operation=operation):
                self.calls=[]
                def failing(args):
                    result=self.run_command(args)
                    if args[1] == operation:
                        raise ValueError('synthetic tool failure')
                    return result
                with self.assertRaises(ValueError):
                    signer.sign_app(self.work,self.ent,self.env,self.pins,failing)
                self.assertFalse((self.work/'qa-signing.keychain-db').exists())
                self.assertTrue(any(c[1]=='list-keychains' and '-s' in c for c in self.calls))

    def test_wrong_final_certificate_or_entitlements_rejected(self):
        for field in ('certificate','entitlements'):
            def invalid(args):
                result=self.run_command(args)
                if field=='certificate' and '--extract-certificates' in args:
                    Path(args[-2]+'0').write_bytes(b'wrong')
                if field=='entitlements' and '-d' in args and '--entitlements' in args:
                    return plistlib.dumps({'get-task-allow':True})
                return result
            with self.subTest(field=field), self.assertRaises(ValueError):
                signer.sign_app(self.work,self.ent,self.env,self.pins,invalid)
            self.assertFalse((self.work/'qa-signing.keychain-db').exists())

    def test_cleanup_failure_blocks_success(self):
        def fail(args):
            if args[1]=='delete-keychain':
                raise ValueError('fixture cleanup failure')
            return self.run_command(args)
        with self.assertRaises(ValueError):
            signer.sign_app(self.work,self.ent,self.env,self.pins,fail)

    def test_pr_candidate_never_reaches_artifact_api(self):
        admission=dict(platform='ios',target='device',source='pr',prNumber='3',head='a'*40,
                       base='b'*40,trustedWorkflowRevision='a'*40,signing='none',
                       runId='123',runAttempt=1,executionMode='reviewed-pr-ci')
        with self.assertRaises(ValueError):
            signer.trusted_context({},admission,{},lambda _: self.fail('PR reached artifact API'))

    def test_exact_artifact_run_source_digest_and_producer_binding(self):
        from ios_contract_test import admission
        selected=admission(True)
        env=dict(GITHUB_REPOSITORY='im-tnyx/Tnyx',GITHUB_REPOSITORY_ID='1496080772',
            GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REF='refs/heads/main',GITHUB_SHA='a'*40,
            GITHUB_WORKFLOW_SHA='a'*40,GITHUB_WORKFLOW_REF='im-tnyx/Tnyx/.github/workflows/mobile-qa-build.yml@refs/heads/main',
            GITHUB_ACTOR='im-tnyx',GITHUB_TRIGGERING_ACTOR='im-tnyx',GITHUB_RUN_ID='123',GITHUB_RUN_ATTEMPT='1')
        run=dict(id=123,repository={'id':1496080772},head_sha='a'*40,head_branch='main',path=signer.WORKFLOW,
                 event='workflow_dispatch',run_attempt=1,actor={'id':271889561},triggering_actor={'id':271889561})
        meta=dict(id=1,expired=False,name='TNYX-iOS-device-unsigned-123-1',digest='sha256:'+'b'*64,size_in_bytes=20,
                  workflow_run=dict(id=123,head_sha='a'*40,head_branch='main',repository_id=1496080772,head_repository_id=1496080772))
        values={'git/ref/heads/main':{'object':{'sha':'a'*40}},'actions/runs/123':run,
                'actions/runs/123/jobs?per_page=100':{'jobs':[{'name':'ios-compile','conclusion':'success'}]},
                'actions/artifacts/1':meta}
        service=dict(id=1,digest=meta['digest'],receiptSha256='c'*64)
        self.assertEqual(signer.trusted_context(env,selected,service,values.__getitem__),meta)
        self.assertEqual(signer.trusted_context(env,selected,dict(service,digest='b'*64),values.__getitem__),meta)
        for invalid in ('d'*64, 'b'*63, 'sha1:' + 'b'*64):
            with self.subTest(digest=invalid), self.assertRaises(ValueError):
                signer.trusted_context(env,selected,dict(service,digest=invalid),values.__getitem__)
        for record,key,value in [('actions/runs/123','event','pull_request'),
                                 ('actions/runs/123','head_sha','d'*40),
                                 ('actions/artifacts/1','expired',True),
                                 ('actions/artifacts/1','digest','sha256:'+'d'*64),
                                 ('actions/artifacts/1','name','PR3-candidate')]:
            wrong=copy.deepcopy(values);wrong[record][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                signer.trusted_context(env,selected,service,wrong.__getitem__)

    def test_download_digest_failure_and_storage_token_separation(self):
        payload=b'outer archive fixture'
        requests=[]
        class Opener:
            def open(inner,request,timeout):
                requests.append(request)
                if not isinstance(request,str):
                    raise signer.urllib.error.HTTPError('https://api.github.com',302,'redirect',
                        {'Location':'https://fixture.blob.core.windows.net/artifact'},None)
                return io.BytesIO(payload)
        with patch.object(signer.urllib.request,'build_opener',return_value=Opener()), \
             patch.dict(signer.os.environ,{'GH_TOKEN':'fixture-not-a-token'}):
            with self.assertRaises(ValueError):
                signer.download(dict(id=1,size_in_bytes=len(payload),digest='sha256:'+'a'*64),self.work/'download')
        self.assertIsInstance(requests[1],str)
        self.assertNotIn('fixture-not-a-token',requests[1])

    def test_unsafe_app_archive_rejected_before_extraction(self):
        import zipfile
        archive=self.work/'unsafe.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('../escape',b'fixture')
        with self.assertRaises(ValueError):signer.extract_app(archive,self.work)
        self.assertFalse((self.work.parent/'escape').exists())

    def test_artifact_inventory_duplicate_and_unexpected_rejected(self):
        import zipfile
        archive=self.work/'outer.zip'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('extra',b'fixture')
        with self.assertRaises(ValueError):signer.unpack_bundle(archive,self.work,{},'a'*64)

    def test_material_validation_and_rejections(self):
        profile = dict(UUID=self.pins['profileUuid'], TeamIdentifier=['ABCDEFGHIJ'],
            ProvisionedDevices=['1'*24], DeveloperCertificates=[self.cert],
            ExpirationDate=datetime(2099,1,1), Entitlements=self.ent)
        env=dict(self.env, IOS_CERTIFICATE_P12_BASE64=base64.b64encode(b'fixture').decode(),
                 IOS_PROFILE_BASE64=base64.b64encode(b'fixture').decode())
        changes=[None, 'cms','signer','expired-profile','expired-certificate','team','bundle',
                 'entitlement','device','certificate','uuid']
        for change in changes:
            with self.subTest(change=change):
                value=dict(profile, Entitlements=dict(self.ent))
                if change=='expired-profile':value['ExpirationDate']=datetime(2000,1,1)
                if change=='team':value['TeamIdentifier']=['OTHERTEAM1']
                if change=='bundle':value['Entitlements']['application-identifier']='ABCDEFGHIJ.com.tnyx'
                if change=='entitlement':value['Entitlements']['unreviewed']=True
                if change=='device':value['ProvisionedDevices']=['2'*24]
                if change=='certificate':value['DeveloperCertificates']=[b'wrong']
                if change=='uuid':value['UUID']='ffffffff-ffff-ffff-ffff-ffffffffffff'
                def tool(args):
                    if args[1]=='find-certificate':return b'-----BEGIN CERTIFICATE-----\nfixture\n'
                    if args[1]=='smime':
                        if change=='cms':raise ValueError('synthetic invalid CMS')
                        (self.work/'profile-signer.pem').write_bytes(b'-----BEGIN CERTIFICATE-----\nfixture\n')
                        (self.work/'profile.plist').write_bytes(plistlib.dumps(value))
                    if '-subject' in args and '-issuer' in args:
                        return b'subject=CN=wrong\n' if change=='signer' else \
                            b'subject=CN=Apple iPhone OS Provisioning Profile Signing\nissuer=CN=Apple iPhone Certification Authority\n'
                    if '-enddate' in args:
                        date='Jan  1 00:00:00 2000 GMT' if change=='expired-certificate' else 'Jan  1 00:00:00 2099 GMT'
                        return ('subject=CN=fixture,OU=ABCDEFGHIJ\nnotAfter='+date+'\n').encode()
                    return b''
                if change:
                    with self.assertRaises(ValueError):signer.verify_material(self.work,env,self.pins,tool)
                else:self.assertEqual(signer.verify_material(self.work,env,self.pins,tool),self.ent)

    def test_execute_packages_ipa_and_removes_private_work(self):
        from ios_contract_test import binary
        env=dict(self.env, RUNNER_TEMP=str(self.work), GITHUB_OUTPUT=str(self.work/'output'),
            IOS_ADMISSION=json.dumps({'base':'a'*40,'head':'a'*40,'runId':'123'}),
            IOS_ARTIFACT_ID='1',IOS_ARTIFACT_DIGEST='sha256:'+'b'*64,IOS_RECEIPT_SHA256='c'*64)
        def unpack(archive,work,*args):
            app=work/'Payload/TNYX.app';app.mkdir(parents=True)
            (app/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='dev.tnyx.preview',
                CFBundleExecutable='TNYX',CFBundlePackageType='APPL',EXUpdatesEnabled=False)))
            (app/'main.jsbundle').write_bytes(b'fixture JS')
            (app/'TNYX').write_bytes(binary(2))
            (work/'identity.p12').write_bytes(b'private fixture')
            return {'appArchiveSha256':'d'*64}
        with patch.object(signer.os,'uname',return_value=SimpleNamespace(sysname='Darwin'),create=True), \
             patch.object(signer,'trusted_context',return_value={'id':1,'digest':'sha256:'+'b'*64}), \
             patch.object(signer,'download'),patch.object(signer,'unpack_bundle',side_effect=unpack), \
             patch.object(signer,'verify_material',return_value=self.ent),patch.object(signer,'sign_app'), \
             patch.object(signer,'command',return_value=('a'*40).encode()):
            signer.execute(env)
        import zipfile
        output=self.work/'tnyx-ios-signed'
        with zipfile.ZipFile(output/'TNYX-QA.ipa') as z:
            self.assertTrue(all(p.startswith('Payload/TNYX.app/') for p in z.namelist()))
        self.assertEqual(set(p.name for p in output.iterdir()),{'TNYX-QA.ipa','SHA256SUMS','signing-receipt.json'})
        self.assertFalse(list(self.work.glob('tnyx-ios-sign-*')))


if __name__=='__main__':unittest.main()
