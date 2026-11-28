import io
import tempfile
import unittest
from pathlib import Path

import sgix


class RemovalRecordTests(unittest.TestCase):
    def test_removal_does_not_change_file_offsets_or_delete_output(self):
        # Synthetic IDB and archive: a removal between two regular files must
        # neither consume payload bytes nor remove a previously extracted file.
        idb = (b'f 0644 root sys one src example.sw.base size(1) sum(65)\n'
               b'X 0000 root sys one src example.sw.base\n'
               b'f 0644 root sys two src example.sw.base size(1) sum(66)\n')
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / 'example.idb'
            index.write_bytes(idb)
            entries = sgix.read_idb(str(index), sgix.FORMATS[6])
            self.assertEqual([e.ty for e in entries], ['f', 'X', 'f'])
            self.assertEqual([entries[0].offset, entries[2].offset], [13, 19])

            archive = io.BytesIO(b'\0' * 13 + b'\0\0oneA' + b'\0\0twoB')
            out = Path(tmp) / 'out'
            out.mkdir()
            for entry in entries:
                sgix._extract_entry(entry, archive, str(out), sgix.FORMATS[6],
                                    'sw', False)
            self.assertEqual((out / 'one').read_bytes(), b'A')
            self.assertEqual((out / 'two').read_bytes(), b'B')
            self.assertEqual(entries[1].status, 'removal')

    def test_unrecognised_uppercase_type_is_still_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invalid type'):
            sgix._parse_entry(b'Y 0000 root sys path src', False)


if __name__ == '__main__':
    unittest.main()
