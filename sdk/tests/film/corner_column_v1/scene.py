"""The pre-P4 corner_column geometry, unchanged (scene_v1.py is the original file), for the regression gate."""
import importlib.util
from pathlib import Path


def build_world(ctx):
    spec = importlib.util.spec_from_file_location('ve_scene_v1', Path(__file__).with_name('scene_v1.py'))
    v1 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v1)
    field = v1.sag_field
    v1.sag_field = lambda amount: (lambda x, y, z, f=field(amount): f(x, y))     # sag_box now passes z too
    M = v1.materials()

    def add(obj, tag, storey=0):
        return ctx.add(obj, f'{tag}.{storey}')

    levels = [v1.L.empty(f'storey_{k}', (v1.CORE[0], v1.CORE[1], 0)) for k in range(v1.N)]
    v1.columns(M, add, levels)
    v1.slabs_and_beams(M, add, levels)
    v1.facade(M, add, levels)
    v1.corner_glass(M, add, levels)
