"""Deterministic multi-view orthographic skeleton pipeline (NumPy + OpenCV only, no learned models).

Modules, in pipeline order:
  panels     sheet -> named view panels (divider lines / gutters / separate blobs)
  segment    background model -> opacity, foreground, material classes
  elevation  FRONT/RIGHT/BACK/LEFT: ground, masses, floor grid, setbacks, roof, spans, supports
  facade     per-face, per-floor, per-bay windows / balconies / doors / louvers / mullions
  plan       TOP view: footprints, rooftop boxes, span and cradle depth
  fuse       shared-axis registration (front X/Z, side Y/Z, top X/Y) -> 3D elements
  export     skeleton_3d.obj, skeleton_blueprint.json, Blender REF_SKELETON loader
  overlay    skeleton_overlay.png and reprojection support scores
"""
