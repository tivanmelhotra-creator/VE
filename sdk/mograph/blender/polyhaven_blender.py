"""Poly Haven CC0 Asset API + World-Box Triplanar PBR Material & HDRI Controls for Blender 5.2+.

Inspired by Poly-Haven/polyhavenassets (GPL-3.0) using Poly Haven's 100% free CC0 public REST API
(https://api.polyhaven.com). Zero generative models, zero external pip dependencies (uses stdlib
urllib/json + bpy when inside Blender).

Capabilities:
- Search & cache CC0 textures, HDRIs, and photogrammetry 3D models from Poly Haven
- Build World-Box Triplanar PBR shaders (zero UV stretching, real-world meter scale, img.pack())
- Configure studio/outdoor HDRI worlds with rotation, strength, saturation & Is-Camera-Ray split
"""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://api.polyhaven.com"
USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def _get_json(url: str, timeout: float = 20.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, timeout: float = 45.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 256:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        tmp.write_bytes(resp.read())
    tmp.replace(dest)
    return dest


def search_polyhaven(
    query: str = "",
    asset_type: str = "textures",
    categories: list[str] | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Search Poly Haven's CC0 catalog ('textures', 'hdris', or 'models') by keyword & category."""
    params = {"t": asset_type}
    if categories:
        params["c"] = ",".join(categories)
    url = f"{API_BASE}/assets?{urllib.parse.urlencode(params)}"
    catalog = _get_json(url)
    tokens = [t.lower() for t in query.split() if t.strip()]

    scored = []
    for asset_id, info in catalog.items():
        hay = " ".join([
            asset_id,
            str(info.get("name", "")),
            " ".join(info.get("tags", [])),
            " ".join(info.get("categories", [])),
        ]).lower()
        if tokens and not all(tok in hay for tok in tokens):
            continue
        score = int(info.get("download_count", 0))
        if tokens and any(tok in asset_id.lower() for tok in tokens):
            score += 500_000
        scored.append((score, {
            "id": asset_id,
            "name": info.get("name", asset_id),
            "type": asset_type,
            "categories": info.get("categories", []),
            "tags": info.get("tags", [])[:8],
            "downloads": info.get("download_count", 0),
        }))
    scored.sort(key=lambda x: -x[0])
    return [item for _, item in scored[: max(1, int(limit))]]


def _pick_url(map_entry: dict, res: str, preferred_exts: tuple[str, ...] = ("png", "jpg", "exr", "hdr")) -> tuple[str, str] | None:
    res_block = map_entry.get(res) or map_entry.get("2k") or map_entry.get("1k")
    if not isinstance(res_block, dict):
        return None
    for ext in preferred_exts:
        if ext in res_block and isinstance(res_block[ext], dict) and "url" in res_block[ext]:
            return res_block[ext]["url"], ext
    for ext, val in res_block.items():
        if isinstance(val, dict) and "url" in val:
            return val["url"], ext
    return None


def fetch_polyhaven_texture(asset_id: str, out_dir: str | Path, res: str = "2k") -> dict[str, Path]:
    """Download CC0 PBR texture maps (albedo, normal, roughness, height/disp) from Poly Haven."""
    files_meta = _get_json(f"{API_BASE}/files/{urllib.parse.quote(asset_id)}")
    dest_dir = Path(out_dir) / asset_id
    dest_dir.mkdir(parents=True, exist_ok=True)

    channel_candidates = {
        "albedo": ("Diffuse", "diff", "col"),
        "normal": ("nor_gl", "Normal"),
        "roughness": ("Rough", "rough"),
        "height": ("Displacement", "disp", "bump"),
        "ao": ("AO", "ao"),
    }
    downloaded: dict[str, Path] = {}
    for canonical, keys in channel_candidates.items():
        for k in keys:
            if k in files_meta and isinstance(files_meta[k], dict):
                picked = _pick_url(files_meta[k], res, ("png", "jpg"))
                if picked:
                    url, ext = picked
                    fp = _download_file(url, dest_dir / f"{asset_id}_{canonical}.{ext}")
                    downloaded[canonical] = fp
                    break
    return downloaded


def fetch_polyhaven_hdri(asset_id: str, out_dir: str | Path, res: str = "2k") -> Path:
    """Download a CC0 HDRI (.hdr or .exr) from Poly Haven."""
    files_meta = _get_json(f"{API_BASE}/files/{urllib.parse.quote(asset_id)}")
    hdri_block = files_meta.get("hdri") or {}
    picked = _pick_url(hdri_block, res, ("hdr", "exr"))
    if not picked:
        raise ValueError(f"No HDRI file found for Poly Haven asset '{asset_id}' at res '{res}'")
    url, ext = picked
    return _download_file(url, Path(out_dir) / f"{asset_id}_{res}.{ext}")


def fetch_polyhaven_model(asset_id: str, out_dir: str | Path, res: str = "2k") -> Path:
    """Download a CC0 photogrammetry 3D model (.gltf + companion files) from Poly Haven."""
    files_meta = _get_json(f"{API_BASE}/files/{urllib.parse.quote(asset_id)}")
    gltf_block = files_meta.get("gltf") or {}
    res_block = gltf_block.get(res) or gltf_block.get("2k") or gltf_block.get("1k") or {}
    entry = res_block.get("gltf")
    if not isinstance(entry, dict) or "url" not in entry:
        raise ValueError(f"No glTF model found for Poly Haven asset '{asset_id}' at res '{res}'")

    dest_dir = Path(out_dir) / asset_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    main_path = _download_file(entry["url"], dest_dir / f"{asset_id}.gltf")
    for rel_path, inc_meta in (entry.get("include") or {}).items():
        if isinstance(inc_meta, dict) and "url" in inc_meta:
            _download_file(inc_meta["url"], dest_dir / rel_path)
    return main_path


# ---------------------------------------------------------------------------
# Blender 5.2+ World-Box Triplanar PBR Material & HDRI Controls
# ---------------------------------------------------------------------------

def build_world_box_material(
    name: str,
    map_paths: dict[str, str | Path],
    real_world_scale_m: float = 1.0,
    box_blend: float = 0.25,
    normal_strength: float = 0.85,
    bump_strength: float = 0.22,
    roughness_min: float | None = None,
    roughness_max: float | None = None,
    tint_rgba: tuple[float, float, float, float] | None = None,
    tint_fac: float = 0.0,
    ao_fac: float = 0.35,
    metallic: float = 0.0,
):
    """Create a World-Box Triplanar PBR Blender shader (zero UV stretching, real-world meter scale)."""
    import bpy

    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = float(metallic)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    inv_scale = 1.0 / max(1e-4, float(real_world_scale_m))
    mp.inputs["Scale"].default_value = (inv_scale, inv_scale, inv_scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def _box_tex(key: str, colorspace: str):
        fp = map_paths.get(key)
        if not fp or not Path(fp).is_file():
            return None
        img = bpy.data.images.load(str(fp), check_existing=True)
        try:
            img.colorspace_settings.name = colorspace
            img.pack()
        except Exception:
            pass
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.projection = "BOX"
        node.projection_blend = float(box_blend)
        nt.links.new(mp.outputs["Vector"], node.inputs["Vector"])
        return node

    tex_a = _box_tex("albedo", "sRGB")
    if tex_a is not None:
        col_sock = tex_a.outputs["Color"]
        if tint_rgba is not None and tint_fac > 0.0:
            mix = nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs["Fac"].default_value = float(tint_fac)
            mix.inputs["Color2"].default_value = tint_rgba
            nt.links.new(col_sock, mix.inputs["Color1"])
            col_sock = mix.outputs["Color"]
        if ao_fac > 0.0:
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples = 8
            ao.inputs["Distance"].default_value = 0.65
            nt.links.new(col_sock, ao.inputs["Color"])
            aomix = nt.nodes.new("ShaderNodeMixRGB")
            aomix.blend_type = "MULTIPLY"
            aomix.inputs["Fac"].default_value = float(ao_fac)
            nt.links.new(col_sock, aomix.inputs["Color1"])
            nt.links.new(ao.outputs["AO"], aomix.inputs["Color2"])
            col_sock = aomix.outputs["Color"]
        nt.links.new(col_sock, bsdf.inputs["Base Color"])

    tex_r = _box_tex("roughness", "Non-Color")
    if tex_r is not None:
        if roughness_min is not None and roughness_max is not None:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["To Min"].default_value = float(roughness_min)
            mr.inputs["To Max"].default_value = float(roughness_max)
            nt.links.new(tex_r.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    norm_sock = None
    tex_n = _box_tex("normal", "Non-Color")
    if tex_n is not None and normal_strength > 0.0:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(normal_strength)
        nt.links.new(tex_n.outputs["Color"], nm.inputs["Color"])
        norm_sock = nm.outputs["Normal"]

    tex_h = _box_tex("height", "Non-Color")
    if tex_h is not None and bump_strength > 0.0:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = float(bump_strength)
        bmp.inputs["Distance"].default_value = 0.02
        nt.links.new(tex_h.outputs["Color"], bmp.inputs["Height"])
        if norm_sock is not None:
            nt.links.new(norm_sock, bmp.inputs["Normal"])
        norm_sock = bmp.outputs["Normal"]

    if norm_sock is not None:
        nt.links.new(norm_sock, bsdf.inputs["Normal"])

    return mat


def setup_polyhaven_hdri_world(
    hdri_path: str | Path,
    rotation_deg: float = 0.0,
    strength: float = 1.0,
    saturation: float = 1.0,
    value: float = 1.0,
    camera_backdrop_rgb: tuple[float, float, float] | None = None,
):
    """Wire a Poly Haven HDRI into Blender's World with rotation, strength, saturation & optional clean backdrop."""
    import bpy

    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("PolyHavenHDRIWorld")
    w = scene.world
    if hasattr(w, "use_nodes") and not w.use_nodes:
        w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(rotation_deg)))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

    env = nt.nodes.new("ShaderNodeTexEnvironment")
    img = bpy.data.images.load(str(hdri_path), check_existing=True)
    try:
        img.pack()
    except Exception:
        pass
    env.image = img
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = float(saturation)
    hsv.inputs["Value"].default_value = float(value)
    nt.links.new(env.outputs["Color"], hsv.inputs["Color"])

    bg_hdri = nt.nodes.new("ShaderNodeBackground")
    bg_hdri.inputs["Strength"].default_value = float(strength)
    nt.links.new(hsv.outputs["Color"], bg_hdri.inputs["Color"])

    if camera_backdrop_rgb is not None:
        lp = nt.nodes.new("ShaderNodeLightPath")
        bg_cam = nt.nodes.new("ShaderNodeBackground")
        bg_cam.inputs["Color"].default_value = (*camera_backdrop_rgb, 1.0)
        bg_cam.inputs["Strength"].default_value = 1.0
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
        nt.links.new(bg_hdri.outputs["Background"], mix.inputs[1])
        nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(bg_hdri.outputs["Background"], out.inputs["Surface"])

    return w
