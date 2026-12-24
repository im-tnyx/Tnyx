import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location('verify_apk', Path(__file__).with_name('verify-apk.py'))
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


def elf(machine=183, alignment=16384, address=0):
    data = bytearray(120)
    data[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', data, 18, machine)
    struct.pack_into('<Q', data, 32, 64)
    struct.pack_into('<HH', data, 54, 56, 1)
    struct.pack_into('<IIQQQQQQ', data, 64, 1, 5, 0, address, 0, 120, 120, alignment)
    return data


class ArchiveTests(unittest.TestCase):
    def test_modern_and_legacy_signer_reports(self):
        cert = 'a' * 64
        base = 'Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\n'
        for prefix in ('Signer #1', 'V3.0 Signer:'):
            report = base + prefix + ' certificate SHA-256 digest: ' + cert + '\n'
            self.assertEqual(verifier.signing_certificate(report), cert)
            with self.assertRaises(ValueError):
                verifier.signing_certificate(report.replace('Number of signers: 1', 'Number of signers: 2'))
        with self.assertRaises(ValueError):
            verifier.signing_certificate(base + 'V3.0 Signer: certificate SHA-256 digest: ' + cert + '\nV2.0 Signer: certificate SHA-256 digest: ' + 'b' * 64 + '\n')

    def test_elf_alignment_and_corruption(self):
        self.assertEqual(verifier.elf_loads(elf()), [16384])
        for data in [elf(alignment=4096), elf(alignment=20000), b'bad', elf()[:80]]:
            with self.assertRaises(ValueError):
                verifier.elf_loads(data)

    def test_elf_load_offset_congruence(self):
        self.assertEqual(verifier.elf_loads(elf(address=16384)), [16384])
        with self.assertRaisesRegex(ValueError, 'ELF LOAD alignment'):
            verifier.elf_loads(elf(address=4096))

    def inspect(self, bundle=b'var __DEV__=true;', abis=('arm64-v8a', 'x86_64'), alignment=16384, extra=None):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'fixture.apk'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('assets/index.android.bundle', bundle)
                archive.writestr('classes.dex', b'dex\n039\x00')
                for abi in abis:
                    archive.writestr(f'lib/{abi}/libreactnative.so', elf(183 if abi == 'arm64-v8a' else 62, alignment))
                if extra:
                    archive.writestr(*extra)
            return verifier.inspect_archive(path)

    def test_dual_abi_bundle(self):
        result = self.inspect()
        self.assertEqual(result['nativeLibraries'], 2)
        self.assertEqual(result['dexFiles'], ['classes.dex'])
        self.assertEqual(result['nativeLibraryPaths'], [
            'lib/arm64-v8a/libreactnative.so', 'lib/x86_64/libreactnative.so',
        ])

    def test_rejects_release_and_missing_abis(self):
        for args in [{'bundle': b'var __DEV__=false;'}, {'abis': ('arm64-v8a',)}, {'alignment': 4096}, {'extra': ('../escape', b'bad')}]:
            with self.assertRaises(ValueError):
                self.inspect(**args)

    def test_rejects_executable_outside_inventory(self):
        with self.assertRaisesRegex(ValueError, 'outside the QA APK inventory'):
            self.inspect(extra=('assets/unexpected.bin', elf()))


if __name__ == '__main__':
    unittest.main()
