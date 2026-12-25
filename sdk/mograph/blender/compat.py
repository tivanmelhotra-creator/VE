"""Single place where Blender versions differ (3.4 - 5.x). Nothing else may branch on bpy.app.version."""
import bpy


def try_enum(owner, attr, *values):
    """Assign the first enum value this Blender accepts; return it."""
    for value in values:
        try:
            setattr(owner, attr, value)
            return value
        except TypeError:
            continue
    raise RuntimeError(f'{type(owner).__name__}.{attr}: none of {values} is supported by {bpy.app.version_string}')


def output_format(render, kind):
    """kind: 'PNG' or 'MP4'. In 5.0+ media_type must be switched first, in both directions."""
    im = render.image_settings
    if 'media_type' in im.bl_rna.properties:
        im.media_type = 'VIDEO' if kind == 'MP4' else 'IMAGE'
    im.file_format = 'FFMPEG' if kind == 'MP4' else 'PNG'
    if kind == 'PNG':
        im.color_mode, im.color_depth, im.compression = 'RGB', '8', 15


def engine(scene, family):
    names = {'EEVEE': ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'), 'WORKBENCH': ('BLENDER_WORKBENCH',),
             'CYCLES': ('CYCLES',)}[family]
    return try_enum(scene.render, 'engine', *names)


def node_tree(owner):
    """Material/World node tree; use_nodes is deprecated (always on) in 5.x."""
    if owner.node_tree is None or bpy.app.version < (5, 0, 0):
        owner.use_nodes = True
    return owner.node_tree


def emission_color(bsdf):
    return bsdf.inputs['Emission Color'] if 'Emission Color' in bsdf.inputs else bsdf.inputs['Emission']


def strips(editor):
    return editor.strips if hasattr(editor, 'strips') else editor.sequences


def strip_length(strip, frames):
    if 'duration' in strip.bl_rna.properties and not strip.bl_rna.properties['duration'].is_readonly:
        strip.duration = frames
    else:
        strip.frame_final_duration = frames


def fcurves(owner):
    """All F-Curves of an ID. 5.0 removed Action.fcurves in favour of layers/strips/channelbags."""
    anim = owner.animation_data
    action = anim.action if anim else None
    if action is None:
        return []
    if hasattr(action, 'fcurves'):
        return list(action.fcurves)
    return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]


def set_if(owner, **values):
    """Set optional properties; return the names this Blender does not have."""
    missing = []
    for name, value in values.items():
        if name in owner.bl_rna.properties:
            setattr(owner, name, value)
        else:
            missing.append(name)
    return missing


def gpu_name():
    try:
        import gpu
        if bpy.app.background and hasattr(gpu, 'init'):
            gpu.init()
        return gpu.platform.renderer_get()
    except Exception as exc:                      # < 5.x has no GPU context in background until the first render
        return f'unknown ({type(exc).__name__})'

def version():
    """(full version string, 'major.minor') for job files and keys."""
    return bpy.app.version_string, '%d.%d' % bpy.app.version[:2]


def get_compositor_node_tree(scene):
    """Cross-version Blender 3.x/4.x/5.x compositor node tree (5.0+ replaced scene.node_tree with compositing_node_group)."""
    if hasattr(scene, 'compositing_node_group'):
        if hasattr(scene, 'use_nodes'):
            try:
                scene.use_nodes = True
            except Exception:
                pass
        if scene.compositing_node_group is None:
            scene.compositing_node_group = bpy.data.node_groups.new('VE_Compositor', 'CompositorNodeTree')
        return scene.compositing_node_group
    if hasattr(scene, 'use_nodes'):
        scene.use_nodes = True
    return scene.node_tree
