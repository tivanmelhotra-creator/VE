"""Unit tests for VE visual realism + architectural/physical logic upgrade."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from mograph.film import blocks, doctor


REPO = Path(__file__).resolve().parents[3]


class TestVisualRealismAndArchLogic(unittest.TestCase):
    def test_new_blocks_registered_and_valid(self):
        for name in ("acrylic_pool", "bridge_bearing", "rc_building", "primitive"):
            self.assertIn(name, blocks.REGISTRY)
        spec_pool = blocks.REGISTRY["acrylic_pool"]
        self.assertIn("walls", spec_pool.tags)
        self.assertIn("bottom", spec_pool.tags)
        self.assertIn("water", spec_pool.tags)
        spec_brg = blocks.REGISTRY["bridge_bearing"]
        self.assertIn("pad", spec_brg.tags)
        self.assertIn("slider", spec_brg.tags)
        # Architectural edge anchors on rc_building
        rc_anchors = blocks.REGISTRY["rc_building"].anchors(blocks.resolve_params("rc_building", {}))
        for k in ("roof_edge_e", "roof_edge_w", "roof_edge_n", "roof_edge_s"):
            self.assertIn(k, rc_anchors)

    def test_sky_pool_blocks_validate_with_new_params(self):
        scene_blocks = [
            {"id": "p", "type": "plinth", "at": [0, 0, 0], "params": {"size": [16, 10], "height": 1.0}},
            {
                "id": "tL",
                "type": "rc_building",
                "at": [-4.5, 0, 0],
                "params": {
                    "storeys": 3,
                    "storey_h": 3.2,
                    "facade_style": "architectural",
                    "balconies": True,
                    "roof_deck": "wood",
                    "roof_railing": True,
                    "railing_open_sides": "e",
                },
            },
            {
                "id": "pool",
                "type": "acrylic_pool",
                "at": [0, 0, 8.2],
                "params": {"size": [7.0, 3.0, 1.8], "caustics_drop": 8.0},
            },
            {"id": "brg", "type": "bridge_bearing", "at": [-3.0, 0, 7.6], "params": {"size": [1.1, 1.1, 0.45]}},
            {
                "id": "rod",
                "type": "primitive",
                "at": [0, 0, 7.5],
                "params": {"shape": "cylinder", "size": [0.1, 0.1, 6.0], "material": "teal_steel"},
            },
        ]
        errs = blocks.validate_blocks({"world": {"blocks": scene_blocks}})
        self.assertEqual(errs, [], f"Unexpected block validation errors: {errs}")

    def test_doctor_arch_checks_catch_physics_and_code_violations(self):
        # Floating pool + unrealistic storey_h + floating bearing
        bad_film = {
            "world": {
                "blocks": [
                    {"id": "b1", "type": "rc_building", "at": [-8, 0, 0], "params": {"storeys": 3, "storey_h": 0.8}},
                    {"id": "pool_float", "type": "acrylic_pool", "at": [0, 0, 10.0], "params": {"size": [8.0, 3.0, 2.0]}},
                    {"id": "brg_float", "type": "bridge_bearing", "at": [12, 0, 5.0], "params": {"size": [1.0, 1.0, 0.5]}},
                ]
            }
        }
        rep = doctor.Report()
        doctor.check_architecture(rep, bad_film)
        ids = set(rep.ids("error"))
        self.assertIn("ARCH02", ids, "Should flag floating acrylic_pool")
        self.assertIn("ARCH03", ids, "Should flag unrealistic storey_h=0.8")
        self.assertIn("ARCH04", ids, "Should flag unsupported bridge_bearing")

    def test_doctor_arch_checks_pass_on_structurally_sound_sky_pool(self):
        # Two towers seated on plinth at z=0, realistic storey_h=3.2m (roof z=16.0),
        # bearings seated on tower edges at z=14.1, pool seated across both towers at z=14.6.
        good_film = {
            "world": {
                "blocks": [
                    {"id": "pl", "type": "plinth", "at": [0, 0, 0], "params": {"size": [22, 10], "height": 1.0}},
                    {"id": "tL", "type": "rc_building", "at": [-8.0, -3.0, 0], "params": {"storeys": 5, "storey_h": 3.2, "grid_x": [0, 4.0], "grid_y": [0, 6.0], "roof_railing": True}},
                    {"id": "tR", "type": "rc_building", "at": [4.0, -3.0, 0], "params": {"storeys": 5, "storey_h": 3.2, "grid_x": [0, 4.0], "grid_y": [0, 6.0], "roof_railing": True}},
                    {"id": "bL", "type": "bridge_bearing", "at": [-3.8, 0, 14.1], "params": {"size": [1.0, 1.2, 0.5]}},
                    {"id": "bR", "type": "bridge_bearing", "at": [3.8, 0, 14.1], "params": {"size": [1.0, 1.2, 0.5]}},
                    {"id": "pool", "type": "acrylic_pool", "at": [0, 0, 14.6], "params": {"size": [8.6, 3.0, 2.0], "bottom_thick": 0.30}},
                ]
            }
        }
        rep = doctor.Report()
        doctor.check_architecture(rep, good_film)
        self.assertEqual(rep.findings, [], f"Expected 0 ARCH issues on sound design, got {rep.findings}")

    def test_pbr_textures_module_loads_in_node_without_dom(self):
        three_candidates = [
            REPO / "sdk/mograph/three_scene/vendor/three.module.min.js",
            REPO / "sdk/mograph/three_scene/node_modules/three/build/three.module.js",
        ]
        three_js = next((p for p in three_candidates if p.exists()), None)
        if three_js is None:
            self.skipTest("Local three.module.js not found")
        script = f"""
        import * as T from {json.dumps(three_js.as_uri())};
        import * as pbr from {(REPO / 'sdk/mograph/three_scene/pbr_textures.mjs').as_uri()!r};
        const c = pbr.makeConcreteMaps(T, '#cfc6b5', {{ size: 32 }});
        const w = pbr.makeWoodDeckMaps(T, '#c99b6d', {{ size: 32 }});
        const m = pbr.makeBrushedMetalMaps(T, {{ size: 32 }});
        const r = pbr.makeWaterRippleMaps(T, {{ size: 32 }});
        const k = pbr.makeCausticsTexture(T, {{ size: 32 }});
        const g = pbr.makeStudioGridTexture(T, '#f2efe7', '#ded8cc', {{ size: 32 }});
        console.log(JSON.stringify({{
          concrete: Boolean(c.map && c.bumpMap && c.roughnessMap),
          wood: Boolean(w.map && w.bumpMap),
          metal: Boolean(m.bumpMap && m.roughnessMap),
          water: Boolean(r.map && r.bumpMap),
          caustics: Boolean(k && k.isDataTexture),
          grid: Boolean(g && g.isDataTexture),
        }}));
        """
        out = subprocess.check_output(
            ["node", "--input-type=module", "-e", script],
            cwd=str(REPO),
            text=True,
        )
        data = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(all(data.values()), f"Expected all PBR textures valid, got {data}")


    def test_doctor_arch05_flags_doorless_penthouse(self):
        bad_film = {
            "world": {
                "blocks": [
                    {"id": "ph1", "type": "penthouse", "at": [0, 0, 10], "params": {"size": [4, 3, 2.5], "door": False}},
                ]
            }
        }
        rep = doctor.Report()
        doctor.check_architecture(rep, bad_film)
        self.assertIn("ARCH05", set(rep.ids("error")), "Should flag rooftop penthouse without access door")

    def test_compare_scores_identical_higher_than_different(self):
        from PIL import Image, ImageDraw
        from mograph.film import ref_diff
        def scene(windows):
            im = Image.new("RGB", (180, 320), (242, 239, 231))
            d = ImageDraw.Draw(im)
            d.rectangle((40, 60, 140, 260), fill=(200, 188, 170))
            for y in range(75, 245, 30) if windows else ():
                d.rectangle((55, y, 125, y + 16), fill=(50, 60, 70))
            return im
        same = ref_diff.compare(scene(True), scene(True))
        plain = ref_diff.compare(scene(True), scene(False))
        self.assertEqual(same["score"], 100.0)
        self.assertLess(plain["score"], same["score"])
        self.assertIn("render_lacks_detail", {c["issue"] for c in plain["hotspots"]})

    def test_reference_is_not_stretched(self):
        from PIL import Image
        from mograph.film import ref_diff
        wide = Image.new("RGB", (400, 200), (10, 10, 10))
        wide.paste((250, 0, 0), (150, 50, 250, 150))  # a square
        box = ref_diff._bbox(ref_diff._mask(ref_diff._fit(wide, (540, 960))))
        self.assertAlmostEqual((box[2] - box[0]) / (box[3] - box[1]), 1.0, delta=0.05)

    def test_pairing_uses_whole_shot_ids(self):
        from mograph.film import ref_diff
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("s10.png", "s1.png", "s1.mask.png"):
                (Path(tmp) / name).write_bytes(b"x")
            pairs, unused = ref_diff._resolve_pairs([{"id": "S1"}, {"id": "S10"}], Path(tmp), {})
            self.assertEqual([(s["id"], p.name) for s, p in pairs], [("S1", "s1.png"), ("S10", "s10.png")])
            self.assertEqual(unused, [])
            with self.assertRaises(ValueError):
                ref_diff._resolve_pairs([{"id": "S1"}], Path(tmp), {"S9": Path(tmp) / "s1.png"})

    def test_audit_gate(self):
        from mograph.film import ref_diff
        feats = [{"name": f"f{i}", "status": "match", "render_sha": "abc"} for i in range(10)]
        self.assertEqual(ref_diff.audit({"features": feats}, "abc", 0.1)["fidelity"], 100.0)
        # a changed render expires every verdict
        self.assertEqual(ref_diff.audit({"features": feats}, "new", 0.1)["fidelity"], 0.0)
        feats[0].update(status="ref_error", note="stairs end in mid-air in the reference")
        ok = ref_diff.audit({"features": feats}, "abc", 0.1)
        self.assertEqual((ok["fidelity"], ok["problems"]), (100.0, []))
        feats[1].update(status="ref_error", note="second illogical part of reference")
        self.assertTrue(ref_diff.audit({"features": feats}, "abc", 0.1)["problems"])
        self.assertTrue(ref_diff.audit({"features": feats[:3]}, "abc", 0.5)["problems"])

    def test_stall_detection(self):
        from mograph.film import ref_diff
        run = lambda f: {"fidelity": f, "score": 70.0}
        self.assertFalse(ref_diff._verdict([run(10), run(20), run(30), run(40)]))
        self.assertTrue(ref_diff._verdict([run(50), run(50), run(40), run(50)]))

    def test_camera_search_finds_the_viewpoint(self):
        from mograph.film import ref_diff
        shot = {"az": [42, 36], "el": [12, 10], "lens": 80}
        fit = ref_diff.fit_camera(lambda s, az, el, lens: (az, el, lens), shot,
                                  lambda r: -abs(r[0] + 28) - abs(r[1] - 26) - abs(r[2] - 70) / 10)
        self.assertLessEqual(abs(fit["az"] + 28), 2)
        self.assertLessEqual(abs(fit["el"] - 26), 2)
        self.assertEqual(fit["lens"], 70)

    def test_arch_messages_and_no_false_clearance_hit(self):
        bearing = {"world": {"blocks": [{"id": "b", "type": "bridge_bearing", "at": [0, 0, 5]}]}}
        rep = doctor.Report()
        doctor.check_architecture(rep, bearing)
        self.assertTrue(all(f["where"] == "world.blocks.b" for f in rep.findings), rep.findings)
        tower = {"storeys": 5, "storey_h": 3.2, "grid_x": [0, 4.0], "grid_y": [0, 6.0], "roof_railing": True}
        film = {"world": {"blocks": [
            {"id": "tL", "type": "rc_building", "at": [-8, -3, 0], "params": tower},
            {"id": "tR", "type": "rc_building", "at": [4, -3, 0], "params": tower},
            {"id": "pool", "type": "acrylic_pool", "at": [0, 0, 16.5], "params": {"size": [9.6, 3.0, 2.0]}},
        ]}}
        rep = doctor.Report()
        doctor.check_architecture(rep, film)
        self.assertNotIn("ARCH01", rep.ids("error"), rep.findings)

    def test_recessed_windows_are_in_front_of_the_backing(self):
        three = REPO / "sdk/mograph/three_scene/node_modules/three/build/three.module.js"
        if not three.exists():
            self.skipTest("three.js is not installed")
        params = blocks.resolve_params("rc_building", {"grid_x": [0, 4], "grid_y": [0, 6]})
        script = f"""
        import * as T from {json.dumps(three.as_uri())};
        import {{buildBlocks}} from {json.dumps((REPO / 'sdk/mograph/three_scene/blocks_three.mjs').as_uri())};
        const got = {{}};
        const ctx = {{ add: (o) => {{ got[o.name] = new T.Box3().setFromObject(o); }} }};
        buildBlocks(T, ctx, [{{id: 't', type: 'rc_building', at: [0,0,0], params: {json.dumps(params)}}}]);
        console.log(JSON.stringify([got['t_win_s1_0'].min.y, got['t_back_s1'].min.y]));
        """
        out = subprocess.check_output(["node", "--input-type=module", "-e", script], text=True)
        window_y, backing_y = json.loads(out.strip().splitlines()[-1])
        self.assertLess(window_y, backing_y, "south window must sit outside the dark backing box")


class TestMatchRefsRobustness(unittest.TestCase):
    """Regressions found while testing match-refs on graded-backdrop references."""

    @staticmethod
    def _scene(pool=True, width=200):
        from PIL import Image, ImageDraw
        img = Image.new('RGB', (540, 960))
        d = ImageDraw.Draw(img)
        for y in range(960):                       # graded studio sky
            v = 200 + y * 45 // 960
            d.line([(0, y), (539, y)], fill=(v, v - 3, v - 11))
        for x in (60, 480 - width):
            d.rectangle([x, 350, x + width, 700], fill=(150, 142, 130))
        if pool:
            d.rectangle([230, 360, 310, 420], fill=(90, 190, 215))
        return img

    def test_graded_backdrop_is_not_part_of_the_subject(self):
        from mograph.film import ref_diff
        box = ref_diff._bbox(ref_diff._mask(self._scene()))
        self.assertLess(abs(box[0] - 60), 8)
        self.assertLess(abs(box[1] - 350), 8)
        self.assertLess(abs(box[3] - 700), 8)

    def test_missing_coloured_part_is_detected(self):
        from mograph.film import ref_diff
        ref = self._scene()
        self.assertGreater(ref_diff.compare(ref, ref)['accents']['cool'], 0.99)
        self.assertLess(ref_diff.compare(ref, self._scene(pool=False))['accents']['cool'], 0.5)

    def test_proportions_are_not_stretched_away(self):
        from mograph.film import ref_diff
        tall = self._scene().resize((540, 620))
        squashed = self._scene()
        squashed.paste(tall, (0, 170))
        self.assertLess(ref_diff.compare(self._scene(), squashed)['shape'], 0.85)

    def test_fit_can_find_a_low_angle_view(self):
        from mograph.film import ref_diff
        shot = {'az': [0, 0], 'el': [10, 10], 'lens': 80}
        fit = ref_diff.fit_camera(lambda s, az, el, lens: (az, el), shot, lambda row: -abs(row[1] + 28))
        self.assertLess(abs(fit['el'] + 28), 3)

    def test_inventory_cannot_be_trimmed_to_pass(self):
        from mograph.film import ref_diff
        features = [{'name': f'f{i}', 'weight': 2, 'critical': i == 0} for i in range(8)]
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / 'inventory.lock.json'
            self.assertEqual(ref_diff.lock_inventory(lock, {'shots': {'S1': {'features': features}}}), {})
            cut = [dict(features[0], critical=False)] + features[1:7]
            problems = ref_diff.lock_inventory(lock, {'shots': {'S1': {'features': cut}}})['S1']
            self.assertEqual(len(problems), 2)


class TestFaceStyles(unittest.TestCase):
    @staticmethod
    def _problems(**params):
        return blocks.validate_blocks({'world': {'blocks': [
            {'id': 't', 'type': 'rc_building', 'params': params}]}})

    def test_valid_face_lists(self):
        self.assertEqual(self._problems(face_styles='e:narrow, n:wall', balcony_faces='s,w'), [])
        self.assertEqual(self._problems(face_styles=''), [])

    def test_typos_are_reported_not_ignored(self):
        for params in ({'face_styles': 'east:wall'}, {'face_styles': 'e:narow'}, {'face_styles': 'e'},
                       {'face_styles': 'e:wall,e:narrow'}, {'balcony_faces': 'south'}, {'balcony_faces': 5}):
            self.assertEqual(len(self._problems(**params)), 1, params)



class TestPhotorealMoodAndInteriorMapping(unittest.TestCase):
    def test_schema_accepts_mood_and_grade_and_rejects_bad_values(self):
        from mograph.film import schema
        base = {
            'schema': 1,
            'meta': {'id': 'demo_ok', 'engine': 'three', 'fps': 24, 'duration': 6},
            'style': {'mood': 'twilight', 'grade': 'filmic'},
            'world': {'blocks': [{'id': 'b1', 'type': 'rc_building', 'at': [0, 0, 0], 'params': {'interior_rooms': 'warm'}}]},
            'targets': {'all': {'nodes': ['b1']}},
            'beats': [{'id': 'b1', 't0': 0, 't1': 6, 'title': 't', 'tone': 'ink', 'claim': 'c'}],
            'shots': [{'id': 'S01', 't0': 0, 't1': 6, 'grammar': 'low_hero', 'target': 'all'}],
        }
        errs = schema.validate(base)
        self.assertEqual(errs, [], f'Unexpected schema errors: {errs}')
        bad = dict(base, style={'mood': 'mars_sunset', 'grade': 'hdr9000'})
        bad_errs = schema.validate(bad)
        wheres = {e['where'] for e in bad_errs}
        self.assertIn('style.mood', wheres)
        self.assertIn('style.grade', wheres)

    def test_interior_glass_shader_loads_in_node(self):
        three = REPO / 'sdk/mograph/three_scene/node_modules/three/build/three.module.js'
        if not three.exists():
            self.skipTest('three.js is not installed')
        script = f"""
        import * as T from {json.dumps(three.as_uri())};
        import {{makeInteriorGlassMaterial, makeCausticsTexture}} from {json.dumps((REPO / 'sdk/mograph/three_scene/pbr_textures.mjs').as_uri())};
        const m = makeInteriorGlassMaterial(T, {{ interiorGlow: 0.95, skyTop: '#1c263d', skyBottom: '#5e5669' }});
        const c = makeCausticsTexture(T, {{ size: 32 }});
        console.log(JSON.stringify({{
          shader: Boolean(m && m.isShaderMaterial && m.uniforms.uInteriorGlow.value === 0.95),
          caustics: Boolean(c && c.isDataTexture),
        }}));
        """
        out = subprocess.check_output(['node', '--input-type=module', '-e', script], text=True)
        data = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(all(data.values()), data)




    def test_force_arrow_flat_extruded_default_and_blender_draft_material_colors(self):
        from mograph.film.blocks import REGISTRY
        blk = REGISTRY['force_arrow']
        self.assertEqual(blk.params['form'].default, 'flat')
        self.assertIn('double_headed', blk.params)
        self.assertIs(blk.params['double_headed'].default, False)

        repo = Path(__file__).resolve().parents[3]
        three_src = (repo / 'sdk/mograph/three_scene/blocks_three.mjs').read_text()
        self.assertIn("new T.ExtrudeGeometry(shape", three_src)
        self.assertIn("p.double_headed", three_src)

        lib_src = (repo / 'sdk/mograph/blender/lib.py').read_text()
        self.assertIn("shading.light, shading.color_type = 'STUDIO', 'MATERIAL'", lib_src)
        self.assertIn("def flat_arrow(name, start, end, width, thick, mat, parent=None, double_headed=False, face='auto'):", lib_src)
        self.assertIn("Matrix((u, side, normal)).transposed().to_euler()", lib_src)




    def test_railing_ignores_force_arrows_and_resume_png_mp4_validation(self):
        from mograph.film.blocks import REGISTRY
        blk = REGISTRY['force_arrow']
        self.assertIn('face', blk.params)
        self.assertEqual(blk.params['face'].default, 'auto')

        repo = Path(__file__).resolve().parents[3]
        bpy_src = (repo / 'sdk/mograph/blender/blocks_bpy.py').read_text()
        three_src = (repo / 'sdk/mograph/three_scene/blocks_three.mjs').read_text()
        self.assertIn("'force_arrow', 'moment_ring', 'arc_ribbon'", bpy_src)
        self.assertIn("'force_arrow', 'moment_ring', 'arc_ribbon'", three_src)

        enc_ff = (repo / 'sdk/mograph/film/encode_ff.py').read_text()
        self.assertIn("'-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.1'", enc_ff)
        enc_bpy = (repo / 'sdk/mograph/blender/encode.py').read_text()
        self.assertIn("b'moov' not in raw_head_tail", enc_bpy)
        pipe_src = (repo / 'sdk/mograph/blender/pipeline.py').read_text()
        self.assertIn("head[12:16] != b'IHDR'", pipe_src)


if __name__ == '__main__':
    unittest.main()


class TestOrthoSheetAndBearingRecess(unittest.TestCase):
    def test_ortho_sheet_and_bearing_recess(self):
        import json, tempfile
        from PIL import Image
        from mograph.film import compiler, ortho_sheet

        film = {
            "schema": 1,
            "meta": {"id": "ortho_smoke", "title": "Ortho Smoke", "engine": "three", "fps": 24, "duration": 1.0, "size": [1080, 1920]},
            "style": {"mood": "twilight", "grade": "filmic"},
            "world": {
                "blocks": [
                    {"id": "tower", "type": "rc_building", "at": [0, 0, 0], "params": {"grid_x": [-3.0, 0.0, 3.0], "grid_y": [-2.5, 2.5], "storeys": 4, "storey_h": 2.8}},
                    {"id": "bearing", "type": "bridge_bearing", "at": [0, -3.5, 0.2], "params": {"size": [1.0, 1.0, 0.6], "recess": True}},
                ]
            },
            "targets": {"hero": {"boxes": [[[-4, -4, 0], [4, 4, 12]]]}},
            "shots": [{"id": "S01", "t0": 0.0, "t1": 1.0, "target": "hero", "grammar": "low_hero", "az": [-35, -35], "el": [22, 22], "lens": 50}],
            "beats": [],
            "subs": [],
            "chips": [],
            "cues": [],
        }
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            (proj / "film.json").write_text(json.dumps(film), encoding="utf-8")
            compiled = compiler.compile_project(proj, with_plates=False)
            self.assertEqual(len(compiled["render"]["blocks"]), 2)
            out_jpg = proj / "ortho.jpg"
            res = ortho_sheet.make_ortho_sheet(proj, out_path=out_jpg, tile_size=192, samples=1)
            self.assertTrue(out_jpg.is_file())
            self.assertEqual(len(res["views"]), 5)
            im = Image.open(out_jpg)
            self.assertGreaterEqual(im.width, 5 * 192)
            self.assertGreaterEqual(im.height, 192)
