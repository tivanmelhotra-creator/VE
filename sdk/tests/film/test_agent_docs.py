"""P5 tests: AGENTS.md, SKILLS/*.md line limits & required sections, old guide banners, and _template."""
import unittest
from pathlib import Path

from mograph.film import blocks, doctor

ROOT = Path(__file__).resolve().parents[3]
SKILL_FILES = (
    '01-story.md', '02-blocks.md', '03-shots.md', '04-motion.md',
    '05-review.md', '06-render.md', '07-engine.md', '08-sculta.md',
)
REQUIRED_SECTIONS = ('## When', '## Inputs', '## Steps', '## One good example', '## One bad example', '## Check command')


class AgentDocs(unittest.TestCase):
    def test_agents_md_exists_and_under_120_lines(self):
        p = ROOT / 'AGENTS.md'
        self.assertTrue(p.is_file())
        lines = p.read_text(encoding='utf-8').splitlines()
        self.assertLessEqual(len(lines), 120)
        txt = '\n'.join(lines)
        self.assertIn('Step 0', txt)
        self.assertIn('meta.engine', txt)
        self.assertIn('mograph.film new', txt)

    def test_all_8_skills_under_80_lines_with_required_sections(self):
        for fname in SKILL_FILES:
            p = ROOT / 'SKILLS' / fname
            self.assertTrue(p.is_file(), f'missing SKILLS/{fname}')
            txt = p.read_text(encoding='utf-8')
            self.assertLessEqual(len(txt.splitlines()), 80, f'SKILLS/{fname} exceeds 80 lines')
            for sec in REQUIRED_SECTIONS:
                self.assertIn(sec, txt, f'SKILLS/{fname} missing {sec}')
        # 02-blocks.md includes generated block table
        btxt = (ROOT / 'SKILLS' / '02-blocks.md').read_text(encoding='utf-8')
        for bname in blocks.REGISTRY:
            self.assertIn(f'`{bname}`', btxt)

    def test_building_blocks_document_every_option(self):
        txt = (ROOT / 'SKILLS' / '02-blocks.md').read_text(encoding='utf-8')
        for kind in ('rc_building', 'penthouse', 'acrylic_pool', 'plinth'):
            for name in blocks.REGISTRY[kind].params:
                self.assertIn(f'`{name}`', txt, f'{kind}.{name} is not documented')

    def test_old_guides_have_banner_and_no_webapp_path(self):
        for rel in ('AGENT_INDEX.md', 'CONTINUE_HERE.md', 'sdk/00_START_HERE_AGENT_BOOTLOADER.md'):
            txt = (ROOT / rel).read_text(encoding='utf-8')
            self.assertIn('AGENTS.md', txt, f'{rel} missing AGENTS.md banner')
            self.assertNotIn('/home/user/webapp', txt, f'{rel} still mentions /home/user/webapp')

    def test_template_project_passes_l1(self):
        rep = doctor.run(ROOT / 'projects' / '_template', level=1)
        self.assertEqual(rep['summary']['errors'], 0, rep)


    def test_doc01_no_direct_contradictions_and_limits_match_code(self):
        # 1. doctor.LIMITS exists and matches SKILLS/03-shots.md
        self.assertTrue(hasattr(doctor, 'LIMITS'), 'doctor.LIMITS dict must exist as single source of truth')
        lim = doctor.LIMITS
        s03 = (ROOT / 'SKILLS/03-shots.md').read_text(encoding='utf-8')
        self.assertIn(f"{lim['shot_min_s']} s", s03)
        self.assertIn(f"{lim['shot_max_s']} s", s03)
        self.assertIn(f"{lim['shot_avg_max_s']} s", s03)
        self.assertNotIn('1.8 s', s03)
        self.assertNotIn('7.5 s', s03)
        self.assertNotIn('82° (`C08`)', s03)
        self.assertIn('17%', s03)
        # 2. README.md directs agents to AGENTS.md first
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('Agents: read [`AGENTS.md`](AGENTS.md) first', readme)
        # 3. USER_TASTE_GUIDE.md carves out render target / engine / preview approval
        utg = (ROOT / 'sdk/USER_TASTE_GUIDE.md').read_text(encoding='utf-8')
        self.assertIn('AGENTS.md', utg)
        # 4. SKILL_DEV_LOOP.md forbids sdk/** edits during video production
        sdl = (ROOT / 'sdk/SKILL_DEV_LOOP.md').read_text(encoding='utf-8')
        self.assertIn('BACKLOG.md', sdl)
        # 5. USER_TASTE_AND_DNA_LAWS.md scopes Zero-Box to talking-head / 2D footage (not film plates)
        dna = (ROOT / 'sdk/USER_TASTE_AND_DNA_LAWS.md').read_text(encoding='utf-8')
        self.assertIn('film', dna)
        self.assertIn('plates', dna)

if __name__ == '__main__':
    unittest.main()
