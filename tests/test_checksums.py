import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sgix


class ChecksumTests(unittest.TestCase):
    def test_bsd_sum_known_vectors_and_exact_length(self):
        # Values agree with the BSD-compatible `sum -r` utility.
        self.assertEqual(sgix._bsd_sum(io.BytesIO(b'')), (0, 0))
        self.assertEqual(sgix._bsd_sum(io.BytesIO(b'abc')), (16556, 3))
        source = io.BytesIO(b'abcNEXT')
        self.assertEqual(sgix._bsd_sum(source, 3), (16556, 3))
        self.assertEqual(source.read(), b'NEXT')
        with self.assertRaises(EOFError):
            sgix._bsd_sum(io.BytesIO(b'a'), 2)

    def run_index(self, fields, payload=b'abc', *, include_archive=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = root / 'example.idb'
            index.write_bytes(b'f 0644 root sys file src example.sw.base ' + fields + b'\n')
            if include_archive:
                (root / 'example.sw').write_bytes(b'\0' * 13 + b'\0\0file' + payload)
            command = [sys.executable, str(Path(sgix.__file__)), '--irix', '6',
                       '--verify-checksums', str(index)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(sorted(p.name for p in root.iterdir()),
                             ['example.idb', 'example.sw'] if include_archive else ['example.idb'])
            return result

    def test_uncompressed_success_and_corruption(self):
        result = self.run_index(b'size(3) sum(16556)')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('1/1 files checksum-verified', result.stdout)
        result = self.run_index(b'size(3) sum(16556)', b'abd')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('checksum mismatch', result.stderr)

    def test_zero_checksum_and_empty_file(self):
        result = self.run_index(b'size(0) sum(0)', b'')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_metadata_and_archive_fail(self):
        for fields, detail in [(b'size(3)', 'no IDB checksum'),
                               (b'sum(16556)', 'no IDB size')]:
            with self.subTest(fields=fields):
                result = self.run_index(fields)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(detail, result.stderr)
        result = self.run_index(b'size(3) sum(16556)', include_archive=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no data archives', result.stderr)

    def test_truncated_uncompressed_payload_fails(self):
        result = self.run_index(b'size(3) sum(16556)', b'ab')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('short read', result.stderr)

    def test_sync_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'example.idb').write_bytes(
                b'f 0644 root sys file src example.sw.base size(3) sum(16556)\n')
            (root / 'example.sw').write_bytes(b'\0' * 13 + b'\0\0nopeabc')
            result = subprocess.run([sys.executable, str(Path(sgix.__file__)),
                                     '--irix', '6', '--verify-checksums',
                                     str(root / 'example.idb')],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('sync mismatch', result.stderr)

    @unittest.skipUnless(shutil.which('gzip'), 'gzip needed to decode the .Z fixture')
    def test_compressed_payload_checked_after_decoding(self):
        # Synthetic Unix compress stream containing 'abc' (9-bit literal codes).
        compressed = b'\x1f\x9d\x90\x61\xc4\x8c\x01'
        result = self.run_index(b'size(3) cmpsize(7) sum(16556)', compressed)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_index(b'size(4) cmpsize(7) sum(16556)', compressed)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('size mismatch', result.stderr)

    def test_output_directory_and_recursive_mode_are_rejected(self):
        with self.assertRaises(SystemExit):
            with mock.patch.object(sys, 'stderr', io.StringIO()):
                sgix.main(['--verify-checksums', '--out', 'out', 'example.idb'])
        with self.assertRaises(SystemExit):
            with mock.patch.object(sys, 'stderr', io.StringIO()):
                sgix.main(['--verify-checksums', '-r', 'media'])


if __name__ == '__main__':
    unittest.main()
