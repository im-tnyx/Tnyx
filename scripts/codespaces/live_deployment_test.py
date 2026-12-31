"""Root installation fixtures and mocked Docker commands; no credentials or Live."""
import json
import os
from pathlib import Path
import tempfile
import unittest
import hashlib
from unittest.mock import patch

from live_deployment import (InstallError, MODULES, NODE_IMAGE, build_control_image, build_worker_image, cleanup_home,
                             control_image_pin, image_pin, install_control, install_runtime_config,
                             prepare_dependencies, prepare_source, session_home, validate_runtime_config)


class ImageTests(unittest.TestCase):
    def test_only_immutable_configured_images(self):
        self.assertEqual(image_pin(NODE_IMAGE), NODE_IMAGE)
        self.assertEqual(control_image_pin('sha256:'+'e'*64),'sha256:'+'e'*64)
        for image in ('python:latest','-x@sha256:'+'a'*64,'python@sha256:xx','python image@sha256:'+'a'*64):
            with self.assertRaises(InstallError):
                image_pin(image)

    def test_image_build_context_excludes_source_and_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            calls=[]
            def run(args, **kwargs):
                calls.append(args)
                stage=Path(args[-1])
                self.assertEqual({p.name for p in stage.iterdir()}, {'Dockerfile'})
                Path(args[args.index('--iidfile')+1]).write_text('sha256:'+'c'*64)
                return b''
            with patch('live_deployment.installed_recipe',return_value=b'# synthetic Dockerfile'):
                receipt=build_control_image(Path(directory),python_image='python@sha256:'+'a'*64,
                                           docker_cli_image='docker@sha256:'+'b'*64,run=run)
            self.assertEqual(receipt['imageId'],'sha256:'+'c'*64)
            self.assertEqual(receipt['releaseMount'],'/var/lib/tnyx-control')
            self.assertFalse(receipt['liveEnabled'])

    def test_worker_image_prepares_pnpm_at_build_time(self):
        with tempfile.TemporaryDirectory() as directory:
            calls=[]
            def run(args, **kwargs):
                calls.append(args)
                Path(args[args.index('--iidfile')+1]).write_text('sha256:'+'c'*64)
            with patch('live_deployment.installed_recipe',return_value=b'# synthetic Dockerfile'):
                result=build_worker_image(Path(directory),run=run)
            self.assertIn('worker',calls[0])
            self.assertFalse(result['runtimeDownloads'])


@unittest.skipUnless(os.name=='posix' and os.geteuid()==0, 'Root POSIX deployment fixture')
class RootDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.root.chmod(0o700)
        self.install=self.root/'control';self.install.mkdir(mode=0o700)
        self.state=self.root/'state';self.state.mkdir(mode=0o700)
        self.source=self.root/'source';self.source.mkdir(mode=0o700)
        (self.source/'.git').mkdir(mode=0o700)
        self.trust=self.root/'allowed-signers';self.trust.write_text('synthetic fixture');self.trust.chmod(0o600)
        self.config=dict(repositoryId=1496080772,codespaceId=55382543,
            workspace='orange-guide-69j74gg74vjpf5r9v',stateDirectory=str(self.state),liveEnabled=False)
        self.calls=[]

    def git(self, args, **kwargs):
        self.calls.append(args)
        if 'rev-parse' in args:
            return (('b'*40 if args[-1].endswith('^{tree}') else 'a'*40)+'\n').encode()
        if 'show' in args:
            return ('# exact signed Git blob '+args[-1]+'\n').encode()
        if 'cat-file' in args:
            return b'tree fixture\ngpgsig -----BEGIN SSH SIGNATURE-----\n fixture\n\nfixture commit'
        return b''

    def install_fixture(self, **overrides):
        values=dict(main_sha='a'*40,expected_tree='b'*40,
                    modules=sorted(MODULES),config=self.config,run=self.git,
                    signature_format='ssh',trust_file=self.trust)
        values.update(overrides)
        return install_control(self.source,self.install,**values)

    def test_installs_signed_blobs_with_disabled_configuration(self):
        result=self.install_fixture()
        self.assertFalse(result['liveEnabled'])
        self.assertFalse(result['ledgerInitialized'])
        self.assertTrue(any('verify-commit' in args for args in self.calls))
        self.assertTrue((self.install/'current').is_symlink())
        config=json.loads((self.install/'control.json').read_text())
        self.assertEqual(config['installDigest'],result['releaseDigest'])
        self.assertFalse((self.state/'live-trust.sqlite3').exists())
        self.assertEqual((self.install/'trusted_launcher.py').stat().st_mode&0o777,0o500)

    def test_source_tree_or_main_drift_fails_before_install(self):
        for override in ({'main_sha':'c'*40},{'expected_tree':'c'*40}):
            with self.assertRaises(InstallError):self.install_fixture(**override)
            self.assertFalse((self.install/'current').exists())

    def test_live_enabled_config_and_existing_deployment_rejected(self):
        with self.assertRaises(InstallError):
            self.install_fixture(config=dict(self.config,liveEnabled=True))
        self.assertFalse((self.install/'current').exists())
        self.install_fixture()
        with self.assertRaises(InstallError):self.install_fixture()

    def test_signature_failure_does_not_publish(self):
        def reject(args, **kwargs):
            if 'verify-commit' in args:raise InstallError('Signature rejected')
            return self.git(args,**kwargs)
        with self.assertRaises(InstallError):self.install_fixture(run=reject)
        self.assertFalse((self.install/'current').exists())

    def test_rejects_replaceable_install_ancestors(self):
        parent = self.root / 'parent'
        parent.mkdir(mode=0o755)
        self.install = parent / 'tnyx-control'
        self.install.mkdir(mode=0o700)
        for uid, mode in ((0, 0o775), (1000, 0o755), (1000, 0o2775)):
            with self.subTest(uid=uid, mode=oct(mode)):
                os.chown(parent, uid, 0)
                parent.chmod(mode)
                with self.assertRaisesRegex(InstallError, 'Replaceable protected path'):
                    self.install_fixture()
                self.assertEqual(list(self.install.iterdir()), [])
        os.chown(parent, 0, 0)
        parent.chmod(0o755)
        self.assertFalse(self.install_fixture()['liveEnabled'])

    def test_incomplete_release_and_unsafe_git_authority_rejected(self):
        with self.assertRaises(InstallError):self.install_fixture(modules=['protected_install.py'])
        self.source.chmod(0o777)
        with self.assertRaises(InstallError):self.install_fixture()

    def test_fixed_verifier_overrides_repository_program_and_key_configuration(self):
        self.install_fixture()
        command=next(args for args in self.calls if 'verify-commit' in args)
        self.assertIn('gpg.ssh.program=/usr/bin/ssh-keygen',command)
        self.assertIn('gpg.ssh.allowedSignersFile='+str(self.trust),command)
        self.assertIn('--no-replace-objects',command)

    def test_session_home_not_reused_and_cleanup_requires_stop(self):
        parent=self.root/'homes';parent.mkdir(mode=0o700)
        home=session_home(parent,'c'*32)
        self.assertEqual(home.stat().st_uid,1000)
        with self.assertRaises(FileExistsError):session_home(parent,'c'*32)
        outside=self.root/'keep';outside.write_text('unrelated')
        (home/'link').symlink_to(outside)
        with self.assertRaises(InstallError):cleanup_home(parent,'c'*32,stopped=False)
        cleanup_home(parent,'c'*32,stopped=True)
        cleanup_home(parent,'c'*32,stopped=True)
        self.assertEqual(outside.read_text(),'unrelated')
        self.assertFalse(home.exists())

    def test_invalid_generation_or_root_symlink_rejected(self):
        with self.assertRaises(InstallError):session_home(self.root,'../outside')
        (self.root/('c'*32)).symlink_to(self.source,target_is_directory=True)
        with self.assertRaises(InstallError):cleanup_home(self.root,'c'*32,stopped=True)

    def test_capability_free_watchdog_cleanup_uses_only_exact_home(self):
        parent=self.root/'homes';parent.mkdir(mode=0o700)
        home=session_home(parent,'c'*32)
        (home/'worker-state').write_text('synthetic')
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            if 'create' in args:return ('c'*64+'\n').encode()
            if 'start' in args:(home/'worker-state').unlink()
            return b''
        cleanup_home(parent,'c'*32,stopped=True,image='sha256:'+'e'*64,run=run)
        self.assertFalse(home.exists())
        create=next(args for args in calls if 'create' in args)
        self.assertIn('--network=none',create)
        self.assertIn('--user=1000:1000',create)
        self.assertEqual([a for a in create if a.startswith('type=bind')],
                         ['type=bind,src='+str(home)+',dst=/session-home'])

    def dependency_fixture(self, fail=False, escaped=False):
        (self.source/'.git').rmdir()
        (self.source/'pnpm-lock.yaml').write_text('fixture frozen lock')
        (self.source/'package.json').write_text('{"packageManager":"pnpm@10.34.10"}')
        destination=self.root/'prepared'
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            if 'create' in args:return ('e'*64+'\n').encode()
            if 'start' in args:
                if fail:raise InstallError('Mocked install failed')
                modules=destination/'node_modules';modules.mkdir()
                if escaped:(modules/'escape').symlink_to('/etc/passwd')
            return b''
        return destination,calls,run

    def test_frozen_dependencies_run_only_in_no_secret_bounded_container(self):
        destination,calls,run=self.dependency_fixture()
        receipt=prepare_dependencies(self.source,destination,head='a'*40,run=run)
        creation=next(args for args in calls if 'create' in args)
        self.assertIn('--frozen-lockfile',creation)
        self.assertIn('--ignore-scripts',creation)
        self.assertIn('--ignore-pnpmfile',creation)
        self.assertNotIn('/var/run/docker.sock',creation)
        self.assertTrue(any('rm' in args for args in calls))
        self.assertEqual(destination.stat().st_uid,0)
        self.assertEqual(destination.stat().st_mode&0o777,0o755)
        self.assertFalse(receipt['credentialsProvided'])

    def test_dependency_failure_cleans_container_and_copy(self):
        destination,calls,run=self.dependency_fixture(fail=True)
        with self.assertRaises(InstallError):prepare_dependencies(self.source,destination,head='a'*40,run=run)
        self.assertTrue(any('rm' in args for args in calls))
        self.assertFalse(destination.exists())

    def test_escaped_dependency_symlink_rejected(self):
        destination,calls,run=self.dependency_fixture(escaped=True)
        with self.assertRaises(InstallError):prepare_dependencies(self.source,destination,head='a'*40,run=run)
        self.assertFalse(destination.exists())

    def test_unverified_container_cleanup_retains_source(self):
        destination,calls,run=self.dependency_fixture()
        def failed_remove(args, **kwargs):
            if 'rm' in args:raise InstallError('Removal unverified')
            return run(args,**kwargs)
        with self.assertRaises(InstallError):prepare_dependencies(self.source,destination,head='a'*40,run=failed_remove)
        self.assertTrue(destination.exists())

    def test_git_preparation_does_not_copy_repository_credentials(self):
        destination,calls,run=self.dependency_fixture()
        (self.source/'.git').mkdir()
        (self.source/'.git/config').write_text('synthetic local auth configuration')
        def git_run(args, **kwargs):
            if 'rev-parse' in args:return ('a'*40+'\n').encode()
            if 'status' in args:return b''
            return run(args,**kwargs)
        prepare_dependencies(self.source,destination,head='a'*40,run=git_run)
        self.assertFalse((destination/'.git').exists())

    def test_runtime_configuration_cannot_enable_live_or_acceptance(self):
        config=self.runtime_fixture()
        for name in ('liveEnabled','hostedAcceptance'):
            with self.assertRaises(InstallError):
                install_runtime_config(self.install,dict(config,**{name:True}),main_sha='a'*40)
        result=install_runtime_config(self.install,config,main_sha='a'*40)
        self.assertFalse(result['liveEnabled'])
        self.assertEqual((self.install/'runtime.json').stat().st_mode&0o777,0o600)

    def runtime_fixture(self):
        installed=self.install_fixture()
        config=dict(controlSha='a'*40,workflowId=456,liveEnabled=False,hostedAcceptance=False,
            repositoryId=1496080772,codespaceId=55382543,workspace='orange-guide-69j74gg74vjpf5r9v',
            pr=3,head='b'*40,base='a'*40,archiveSha256='f'*64,toolchain={'node':'fixture'},
            identity={'owner':'fixture-owner','slug':'fixture','projectId':'00000000-0000-0000-0000-000000000000'},
            installDigest=installed['releaseDigest'],
            workerImage=NODE_IMAGE,controlImage='control@sha256:'+'e'*64,
            source=str(self.source),dependencies=str(self.root/'dependencies'),archive=str(self.root/'source.tar'),
            authHomeParent=str(self.root/'homes'),stateDirectory=str(self.state),
            expoAuthTemplate=str(self.root/'account.json'),network='tnyx-preview',
            dependencyMounts={'/workspace/node_modules':str(self.root/'dependencies/node_modules')})
        config['workerProfile']=dict(image=config['workerImage'],network=config['network'],source=config['source'],
            dependencies=config['dependencies'],authHomeParent=config['authHomeParent'],mounts=config['dependencyMounts'])
        return config

    def test_preparation_materializes_new_exact_package_without_credentials(self):
        config=self.runtime_fixture()
        request=dict(operation='prepare',pr=3,head='c'*40,controlSha='a'*40)
        calls=[]
        def run(args, **kwargs):
            calls.append(args)
            if 'init' in args:
                source=Path(args[-1]);source.mkdir();(source/'.git').mkdir()
                (source/'pnpm-lock.yaml').write_text('synthetic lock')
                (source/'apps/mobile').mkdir(parents=True)
            if 'ls-tree' in args:return b'100644 blob '+b'd'*40+b'\tpnpm-lock.yaml\0'
            if 'rev-parse' in args:return ('c'*40+'\n').encode()
            if 'archive' in args:return b'synthetic archive'
            return b''
        def deps(source,destination,**kwargs):
            (destination/'node_modules').mkdir(parents=True)
            (destination/'apps/mobile/node_modules').mkdir(parents=True)
            return {'credentialsProvided':False}
        with patch('live_deployment.prepare_dependencies',side_effect=deps):
            result=prepare_source(self.install,config,request,run=run)
        self.assertEqual(result['head'],'c'*40)
        self.assertEqual(result['archiveSha256'],hashlib.sha256(b'synthetic archive').hexdigest())
        self.assertTrue((Path(result['source'])/'apps/mobile/.expo').is_dir())
        self.assertEqual(Path(result['source']).stat().st_mode&0o777,0o755)
        self.assertFalse(result['liveEnabled'])
        self.assertTrue(any('credential.helper=' in args for args in calls))
        self.assertTrue((self.install/'runtime.json').is_file())

    def test_existing_activation_flags_survive_credential_free_source_preparation(self):
        config=self.runtime_fixture()
        config.update(liveEnabled=True,hostedAcceptance=True)
        validate_runtime_config(config,main_sha='a'*40,initial=False)
        with self.assertRaises(InstallError):validate_runtime_config(config,main_sha='a'*40)

    def test_runtime_cannot_bind_another_installation_digest(self):
        config=self.runtime_fixture()
        config['installDigest']='0'*64
        with self.assertRaises(InstallError):install_runtime_config(self.install,config,main_sha='a'*40)


if __name__=='__main__':unittest.main()
