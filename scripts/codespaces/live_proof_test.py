"""Pure contracts for fixed credential-free Docker proof; no actual Docker here."""
import importlib
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import live_proof as proof


class ProofTests(unittest.TestCase):
    def test_fixture_inputs_never_include_real_source_or_credentials(self):
        actual=proof.fixed_inputs()
        self.assertEqual(actual['workspace'],'synthetic-space')
        self.assertEqual(actual['identity'],{'fixture':'no-credentials'})
        self.assertEqual(actual['workerProfile'],{'fixture':'no-source-no-network'})

    def test_fixture_worker_has_no_host_mount_or_network_or_secret(self):
        calls=[]
        with patch.object(proof,'docker',side_effect=lambda *a,**k:calls.append(a) or 'fixture'):
            proof.FixtureWorker('sha256:'+'a'*64).start('b'*32,{'head':'c'*40})
        command=calls[0]
        self.assertIn('--network=none',command)
        self.assertIn('--read-only',command)
        self.assertNotIn('--mount',command)
        self.assertNotIn('--env',command)
        self.assertIn('--user=1000:1000',command)
        self.assertIn('--pull=never',command)

    def test_nonroot_and_unpinned_image_fail_before_docker(self):
        with patch.object(proof.os,'geteuid',return_value=1000,create=True),patch.object(proof,'docker') as docker:
            with self.assertRaises(ValueError):proof.prove({'controlImage':'latest'})
            docker.assert_not_called()


if __name__=='__main__':unittest.main()
