import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('installer', Path(__file__).resolve().parents[1] / 'deploy/linux/install_srid_snapshot.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.content = self.root / 'live'
        self.content.mkdir()
        for name in ('covers', 'originals'):
            (self.content / name).mkdir()
            (self.content / name / 'old-file').write_bytes(b'old')
        (self.content / 'contributions.json').write_text('{"items":{"old-mock":{"id":"old-mock"}}}')
        (self.content / 'contributions.json.bak').write_bytes(b'old stale fallback')
        (self.content / 'internal_notifications.json').write_bytes(b'preserve notifications exactly')
        (self.content / 'extra-data').write_bytes(b'preserve unrelated data')
        self.archive = self.root / 'snapshot.zip'

    def packet(self, missing=False):
        data = {'version':1, 'items':{installer.PDF_STORY:{'id':installer.PDF_STORY,
            'status':'published','source_document':{'file':'source.pdf'},'cover':{'file':'new.webp'}}}}
        with zipfile.ZipFile(self.archive, 'w') as z:
            z.writestr('contributions.json', json.dumps(data))
            z.writestr('covers/new.webp', b'new image')
            if not missing:
                z.writestr('originals/source.pdf', b'%PDF-1.7\nfixture')
        return installer.digest(self.archive)

    def tree(self):
        return {p.relative_to(self.content).as_posix():p.read_bytes()
                for p in self.content.rglob('*') if p.is_file()}

    def test_exact_replacement_and_private_state_preserved(self):
        expected = self.packet()
        incoming = self.root/'incoming'
        self.assertEqual(installer.prepare(self.archive, expected, incoming), 1)
        source = {p.relative_to(incoming).as_posix():p.read_bytes() for p in incoming.rglob('*') if p.is_file()}
        before = self.tree()
        installer.move_content(self.content, incoming, self.root/'previous')
        after = self.tree()
        for name, data in source.items():
            self.assertEqual(after[name],data)
        self.assertNotIn('covers/old-file',after)
        self.assertNotIn('originals/old-file',after)
        self.assertNotIn('old-mock', json.loads(after['contributions.json'])['items'])
        self.assertEqual(after['internal_notifications.json'],before['internal_notifications.json'])
        self.assertEqual(after['extra-data'],before['extra-data'])
        self.assertEqual(after['contributions.json.bak'],after['contributions.json'])

    def test_complete_rollback_restores_original(self):
        expected=self.packet()
        incoming=self.root/'incoming'
        installer.prepare(self.archive,expected,incoming)
        before=self.tree()
        names={name for name in installer.COMPONENTS if (self.content/name).exists()}
        installer.move_content(self.content,incoming,self.root/'previous')
        installer.restore_content(self.content,self.root/'previous',self.root/'failed',names)
        self.assertEqual(self.tree(),before)

    def test_partial_move_rollback_restores_original(self):
        expected=self.packet()
        incoming=self.root/'incoming'
        installer.prepare(self.archive,expected,incoming)
        before=self.tree()
        names={name for name in installer.COMPONENTS if (self.content/name).exists()}
        rename=Path.rename
        def fail_originals(path,dest):
            if path == incoming/'originals':
                raise OSError('simulated interruption')
            return rename(path,dest)
        with patch.object(Path,'rename',fail_originals):
            with self.assertRaises(OSError):
                installer.move_content(self.content,incoming,self.root/'previous')
        installer.restore_content(self.content,self.root/'previous',self.root/'failed',names)
        self.assertEqual(self.tree(),before)

    def test_bad_hash_or_missing_selected_pdf_changes_no_live_files(self):
        expected=self.packet(missing=True)
        before=self.tree()
        with self.assertRaisesRegex(RuntimeError,'SHA256'):
            installer.prepare(self.archive,'0'*64,self.root/'bad-hash')
        with self.assertRaisesRegex(RuntimeError,'PDF is missing'):
            installer.prepare(self.archive,expected,self.root/'missing-pdf')
        self.assertEqual(self.tree(),before)

    def test_unsafe_zip_is_rejected(self):
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr('../escape',b'bad')
        with self.assertRaisesRegex(RuntimeError,'unsafe'):
            installer.prepare(self.archive,installer.digest(self.archive),self.root/'incoming')
        self.assertFalse((self.root/'escape').exists())


if __name__ == '__main__':
    unittest.main()
