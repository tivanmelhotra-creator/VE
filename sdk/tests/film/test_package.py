"""The Windows ZIP (needs Pillow):  python -m unittest test_package"""
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import fixtures as F

sys.path.insert(0, str(F.BLENDER_DIR))
try:
    import PIL  # noqa: F401
    import package_windows
except ImportError:
    package_windows = None


@unittest.skipUnless(package_windows, 'SKIPPED: Pillow is not installed')
class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        project = F.make_project(cls.tmp.name)
        cls.plain = package_windows.build(project, Path(cls.tmp.name) / f've_{F.FILM_ID}.zip')
        cls.voiced = package_windows.build(project, Path(cls.tmp.name) / 'voiced.zip', with_narration=True)
        cls.zip = zipfile.ZipFile(cls.plain)
        cls.top = f've_{F.FILM_ID}/'

    @classmethod
    def tearDownClass(cls):
        cls.zip.close()
        cls.tmp.cleanup()

    def test_launcher_is_ascii_crlf(self):
        for name in ('run_render.bat', 'render.ps1', 'README.txt'):
            data = self.zip.read(self.top + name)
            data.decode('ascii')
            self.assertEqual(data.count(b'\n'), data.count(b'\r\n'), name)

    def test_bat_never_closes_silently(self):
        text = self.zip.read(self.top + 'run_render.bat').decode('ascii')
        self.assertIn('-NoProfile -ExecutionPolicy Bypass', text)
        self.assertEqual(text.count('pause'), text.count('exit /b'))
        self.assertNotIn('(', text)

    def test_contents(self):
        names = set(self.zip.namelist())
        for wanted in ('project/film.json', 'project/scene.py', 'project/assets/plates/plates.json',
                       'project/assets/plates/plates.ffconcat', 'mograph/blender/pipeline.py',
                       'mograph/blender/compat.py', 'mograph/blender/encode.py', 'mograph/blender/speed.py',
                       'VERSION.txt'):
            self.assertIn(self.top + wanted, names)
        self.assertIn(F.FILM_ID, self.zip.read(self.top + 'VERSION.txt').decode())

    def test_no_narration_unless_requested(self):
        audio = ('.mp3', '.wav', '.m4a', '.ogg')
        self.assertFalse([n for n in self.zip.namelist() if n.endswith(audio)])
        with zipfile.ZipFile(self.voiced) as z:
            self.assertEqual([Path(n).name for n in z.namelist() if n.endswith(audio)], ['narration.wav'])

    def test_no_absolute_paths(self):
        for name in self.zip.namelist():
            self.assertFalse(name.startswith('/') or ':' in name or '..' in name, name)
            if name.endswith(('.json', '.ffconcat', '.txt')):
                text = self.zip.read(name).decode('utf-8')
                self.assertNotRegex(text, re.escape(self.tmp.name) + r'|[A-Za-z]:\\|/home/', name)

    def test_launcher_has_no_film_specific_names(self):
        for name in ('run_render.bat', 'render.ps1', 'README.txt'):
            self.assertNotIn('corner_column', self.zip.read(self.top + name).decode('ascii'))



    def test_extracted_zip_plates_are_current(self):
        """Prebuilt plates in the Windows ZIP must stay current after extraction (no Pillow needed on PC)."""
        import tempfile, zipfile
        from mograph.film import compiler
        tpl = Path(__file__).resolve().parents[3] / 'projects' / '_template'
        with tempfile.TemporaryDirectory() as tmp:
            zpath = package_windows.build(tpl, Path(tmp) / 'tpl.zip')
            ex = Path(tmp) / 'extracted'
            with zipfile.ZipFile(zpath) as zf:
                zf.extractall(ex)
            top = next(ex.iterdir())
            self.assertTrue(compiler.plates_current(top / 'project'),
                            'source_key mismatch inside extracted ZIP would force Pillow rebuild on Windows')

if __name__ == '__main__':
    unittest.main(verbosity=2)
