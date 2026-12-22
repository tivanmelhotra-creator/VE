"""P6 Parity Gate: Blender pure-Python camera.project() vs Three.js film.mjs projectPoint().

Verifies that for every block anchor / target point at start, mid, and end of every shot
on BOTH `projects/_template` and `projects/corner_column`, screen positions differ by <= 2 px at 1080x1920.
"""
import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from mograph.film import camera, compiler, timing

ROOT = Path(__file__).resolve().parents[3]
FILM_MJS = ROOT / 'sdk' / 'mograph' / 'three_scene' / 'film.mjs'


def _check_project_parity(project_dir: Path):
    film = compiler.read(project_dir)
    solved = compiler.Film(film, timing.load_words(project_dir))
    data = solved.data()
    render = data['render']

    # Collect world-space Z-up anchor/target points to verify
    test_points = []
    for blk in render.get('blocks', []):
        for aname, pt in blk.get('anchors', {}).items():
            test_points.append((f"{blk['id']}.{aname}", pt))
    for tname, tdef in solved.film.get('targets', {}).items():
        for i, pt in enumerate(tdef.get('points', [])):
            test_points.append((f"target.{tname}[{i}]", pt))
        for i, box in enumerate(tdef.get('boxes', [])):
            lo, hi = box
            mid = [(lo[k] + hi[k]) / 2 for k in range(3)]
            test_points.append((f"target.{tname}.mid[{i}]", mid))
    assert test_points, f'no points to verify in {project_dir}'

    # Build batch queries: start, mid, end frame of every shot
    queries = []
    for shot in render['shots']:
        f0, f1 = shot['f0'], max(shot['f0'], shot['f1'] - 1)
        fmid = (f0 + f1) // 2
        for f in (f0, fmid, f1):
            pose_z = solved.poses[f]
            pose_y = render['camera_yup'][f]
            lens = pose_y[7]
            for label, pt in test_points:
                bx, by, bdepth = camera.project(pose_z, pt)
                if bdepth <= 0.1 or not (-540 <= bx <= 1620 and -960 <= by <= 2880):
                    continue
                queries.append({
                    'shot': shot['id'], 'frame': f, 'label': label,
                    'pose_yup': pose_y, 'lens': lens, 'pt': pt,
                    'blender': [bx, by, bdepth],
                })

    node_script = f"""
import {{ projectPoint }} from {json.dumps(FILM_MJS.as_uri())};
const payload = JSON.parse(await new Promise(r => {{
  let d = ''; process.stdin.on('data', c => d += c); process.stdin.on('end', () => r(d));
}}));
const shiftY = payload.shift_y;
const out = payload.queries.map(q => {{
  const res = projectPoint(q.pose_yup, q.lens, shiftY, 1080, 1920, q.pt);
  const dx = res.x - q.blender[0];
  const dy = res.y - q.blender[1];
  return {{ err: Math.hypot(dx, dy), shot: q.shot, frame: q.frame, label: q.label }};
}});
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ['node', '--input-type=module', '-e', node_script],
        input=json.dumps({'shift_y': render['shift_y'], 'queries': queries}),
        text=True, capture_output=True, check=True,
    )
    results = json.loads(proc.stdout)
    worst = max(results, key=lambda r: r['err'])
    return len(results), worst


@unittest.skipUnless(shutil.which('node'), 'needs node')
class ThreeParity(unittest.TestCase):
    def test_template_parity_under_2px(self):
        n, worst = _check_project_parity(ROOT / 'projects' / '_template')
        self.assertGreater(n, 50)
        self.assertLessEqual(worst['err'], 2.0, f'worst parity error {worst}')

    def test_corner_column_parity_under_2px(self):
        n, worst = _check_project_parity(ROOT / 'projects' / 'corner_column')
        self.assertGreater(n, 200)
        self.assertLessEqual(worst['err'], 2.0, f'worst parity error {worst}')

    def test_worker_b23_does_not_reject_hardware_gpu(self):
        worker_src = (ROOT / 'sdk' / 'mograph' / 'three_scene' / 'worker.mjs').read_text(encoding='utf-8')
        self.assertNotIn('expected SwiftShader software renderer', worker_src)
        self.assertIn('film.mjs', worker_src)


if __name__ == '__main__':
    unittest.main()
