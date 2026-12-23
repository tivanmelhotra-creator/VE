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
        cls.silent = package_windows.build(project, Path(cls.tmp.name) / 'silent.zip', with_narration=False)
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

    def test_narration_included_by_default_and_excluded_when_disabled(self):
        audio = ('.mp3', '.wav', '.m4a', '.ogg')
        self.assertEqual([Path(n).name for n in self.zip.namelist() if n.endswith(audio)], ['narration.wav'])
        with zipfile.ZipFile(self.silent) as z:
            self.assertFalse([n for n in z.namelist() if n.endswith(audio)])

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

    def test_ps1_all_custom_functions_defined(self):
        """Every custom Verb-Noun helper called in render.ps1 must be defined (catches e.g. Invoke-Probe)."""
        ps1 = self.zip.read(self.top + 'render.ps1').decode('ascii')
        defined = set(re.findall(r'(?m)^\s*function\s+([A-Za-z0-9_-]+)', ps1))
        builtins = {
            'ConvertFrom-Json', 'ConvertTo-Json', 'Expand-Archive', 'Compress-Archive', 'Copy-Item', 'ConvertTo-Json', 'Resolve-Path', 'ForEach-Object', 'Get-ChildItem', 'Get-CimInstance',
            'Get-Command', 'Get-Content', 'Get-Date', 'Get-FileHash', 'Get-Item', 'Get-ItemProperty',
            'Get-Location', 'Get-PSDrive', 'Invoke-Item', 'Invoke-WebRequest', 'Join-Path', 'New-Item', 'New-ItemProperty',
            'New-Object', 'Out-Null', 'Read-Host', 'Remove-Item', 'Select-Object', 'Select-String',
            'Set-Content', 'Set-Location', 'Sort-Object', 'Split-Path', 'Start-Process', 'Start-Sleep',
            'Test-Path', 'Where-Object', 'Write-Host', 'Write-Output', 'Write-Warning',
        }
        # Strip single-quoted and double-quoted strings and comments before scanning for command invocations
        code = re.sub(r'#.*', '', ps1)
        code = re.sub(r"'[^']*'", "''", code)
        calls = set(re.findall(r'\b[A-Z][a-z]+(?:[A-Z][a-z]+)*-[A-Z][A-Za-z0-9]+\b', code))
        unknown = sorted(calls - defined - builtins)
        self.assertEqual(unknown, [], f'Undefined PowerShell commands in render.ps1: {unknown}')

    def test_win03_shared_localappdata_blender_cache(self):
        src = (F.BLENDER_DIR / 'windows/render.ps1').read_text(encoding='ascii')
        self.assertIn('LOCALAPPDATA', src, r'render.ps1 must cache Blender in %LOCALAPPDATA%\VE\blender')
        self.assertIn('Get-BlenderCacheDir', src, 'render.ps1 must define Get-BlenderCacheDir with _runtime fallback')


    def test_win04_eevee_hd_mode_and_staged_menu(self):
        lib_src = (F.BLENDER_DIR / 'lib.py').read_text(encoding='utf-8')
        pipe_src = (F.BLENDER_DIR / 'pipeline.py').read_text(encoding='utf-8')
        ps1_src = (F.BLENDER_DIR / 'windows/render.ps1').read_text(encoding='ascii')
        self.assertIn("'eevee_hd'", lib_src, 'lib.py MODES must define eevee_hd (1080x1920 EEVEE)')
        self.assertIn("'eevee_hd'", pipe_src, 'pipeline.py estimates() must include eevee_hd')
        self.assertIn("'eevee_hd'", ps1_src, 'render.ps1 must support eevee_hd mode')
        self.assertIn('B) Back', ps1_src, 'render.ps1 staged menu must offer B) Back')


    def test_win05_corrupt_partial_download_retries_from_scratch(self):
        ps1 = (F.BLENDER_DIR / 'windows/render.ps1').read_text(encoding='ascii')
        fn = ps1.split('function Get-VerifiedDownload', 1)[1].split('\nfunction ', 1)[0]
        self.assertIn('33', fn, 'Get-VerifiedDownload must handle curl resume/range errors (22, 33, 36)')
        self.assertIn('36', fn, 'Get-VerifiedDownload must handle curl exit 36')


    def test_win06_prerequisites_check_and_tar_extract(self):
        ps1 = (F.BLENDER_DIR / 'windows/render.ps1').read_text(encoding='ascii')
        self.assertIn('function Test-Prerequisites', ps1)
        self.assertIn('tar.exe', ps1, 'Install-Blender should prefer tar.exe over Expand-Archive for long paths')


    def test_win08_package_gates_on_doctor_level1_and_bundles_report(self):
        import io, contextlib, json
        from mograph.film.__main__ import main as film_main
        with tempfile.TemporaryDirectory() as tmp:
            # Scaffold a broken project (has TODO placeholders -> K02 error)
            out_zip = Path(tmp) / 'broken.zip'
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc_new = film_main(['new', 'win08_demo', '--dir', tmp, '--engine', 'blender'])
            self.assertEqual(rc_new, 0)
            proj = Path(tmp) / 'win08_demo'
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc_pkg = film_main(['package', str(proj), '--out', str(out_zip)])
            self.assertNotEqual(rc_pkg, 0, 'WIN-08: package must fail when doctor level 1 has errors')
            self.assertFalse(out_zip.exists(), 'WIN-08: must not create ZIP when doctor fails')

            # With --force, builds ZIP with warning and includes doctor_report.json
            err2 = io.StringIO()
            out2 = io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                rc_force = film_main(['package', str(proj), '--out', str(out_zip), '--force'])
            self.assertEqual(rc_force, 0, f'--force should allow packaging: {err2.getvalue()}')
            self.assertIn('WARNING', err2.getvalue().upper())
            self.assertTrue(out_zip.exists())
            with zipfile.ZipFile(out_zip) as z:
                self.assertTrue(any(n.endswith('doctor_report.json') for n in z.namelist()),
                                'WIN-08: ZIP must include doctor_report.json')


    def test_win09_feedback_bundle_helper_and_username_redaction(self):
        ps1 = (F.BLENDER_DIR / 'windows/render.ps1').read_text(encoding='ascii')
        self.assertIn('function New-FeedbackBundle', ps1)
        self.assertIn('feedback_for_agent.zip', ps1)
        self.assertIn('<USER>', ps1, 'WIN-09 must redact Windows username in log paths')


    def test_win10_persian_readme_utf8_bom_bundled(self):
        name = self.top + 'README-FA.txt'
        self.assertIn(name, self.zip.namelist(), 'WIN-10: README-FA.txt must be bundled in Windows ZIP')
        raw = self.zip.read(name)
        self.assertTrue(raw.startswith(b'\xef\xbb\xbf'), 'WIN-10: README-FA.txt must start with UTF-8 BOM for Windows Notepad')
        text = raw.decode('utf-8-sig')
        self.assertIn('run_render.bat', text)
        self.assertIn('feedback_for_agent.zip', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
