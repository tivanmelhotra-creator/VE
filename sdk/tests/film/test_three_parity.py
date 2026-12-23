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
        n, worst = _check_project_parity(ROOT / 'sdk' / 'tests' / 'fixtures' / 'corner_column_fixture')
        self.assertGreater(n, 200)
        self.assertLessEqual(worst['err'], 2.0, f'worst parity error {worst}')

    def test_worker_b23_does_not_reject_hardware_gpu(self):
        worker_src = (ROOT / 'sdk' / 'mograph' / 'three_scene' / 'worker.mjs').read_text(encoding='utf-8')
        self.assertNotIn('expected SwiftShader software renderer', worker_src)
        self.assertIn('film.mjs', worker_src)


    def test_rendered_anchor_spheres_pixel_parity_under_2px(self):
        """T3-17: Render colored spheres at real anchors in Three.js at 1080x1920 and verify centroid <= 2px."""
        import io
        from PIL import Image
        from mograph.film import three_film

        proj = ROOT / 'projects' / '_template'
        film = compiler.read(proj)
        solved = compiler.Film(film, timing.load_words(proj))
        compiled = solved.data()
        # Pick 3 distinct visible anchor points at frame 0
        pose_z = solved.poses[0]
        anchors = []
        for blk in compiled['render'].get('blocks', []):
            for aname, pt in blk.get('anchors', {}).items():
                bx, by, depth = camera.project(pose_z, pt)
                if depth > 1.0 and 120 < bx < 960 and 160 < by < 1760:
                    anchors.append((f"{blk['id']}.{aname}", pt, (bx, by)))
        # Keep 3 well-separated points
        picked = []
        for item in anchors:
            if all(math.hypot(item[2][0] - p[2][0], item[2][1] - p[2][1]) > 140 for p in picked):
                picked.append(item)
            if len(picked) == 3:
                break
        self.assertEqual(len(picked), 3, f'need 3 separated visible anchors, got {picked}')

        colors = [('#ff0000', (255, 0, 0)), ('#00ff00', (0, 255, 0)), ('#0000ff', (0, 0, 255))]
        spheres = [
            {'pos': pt, 'color': colors[i][0], 'radius': 0.14}
            for i, (_, pt, _) in enumerate(picked)
        ]
        # Render at full 1080x1920 with paritySpheres
        with three_film.ThreeFilmWorker(
            compiled, size=(1080, 1920),
            options={'fastPreview': True, 'paritySpheres': spheres},
        ) as worker:
            png_bytes = worker.render_frame_png(0)

        img = Image.open(io.BytesIO(png_bytes)).convert('RGB')
        self.assertEqual(img.size, (1080, 1920))
        px = img.load()
        for i, (label, _pt, (bx, by)) in enumerate(picked):
            tr, tg, tb = colors[i][1]
            sx = sy = cnt = 0
            # Search window around expected position (and verify actual pixels exist)
            x0, x1 = max(0, int(bx) - 40), min(1080, int(bx) + 41)
            y0, y1 = max(0, int(by) - 40), min(1920, int(by) + 41)
            for y in range(y0, y1):
                for x in range(x0, x1):
                    r, g, b = px[x, y]
                    if (tr and r > 200 and g < 60 and b < 60) or                        (tg and g > 200 and r < 60 and b < 60) or                        (tb and b > 200 and r < 60 and g < 60):
                        sx += x
                        sy += y
                        cnt += 1
            self.assertGreater(cnt, 5, f'anchor sphere {label} not rendered near ({bx:.1f}, {by:.1f})')
            cx, cy = sx / cnt, sy / cnt
            err = math.hypot(cx - bx, cy - by)
            self.assertLessEqual(err, 2.0, f'{label}: rendered ({cx:.2f},{cy:.2f}) vs Blender ({bx:.2f},{by:.2f}), err={err:.2f}px')

if __name__ == '__main__':
    unittest.main()
