"""Blender API differences (4.5 LTS vs 5.x). Detected by capability, not by version number."""
import bpy


def set_video_output(render):
    """Switch a render to FFmpeg movie output. Blender 5 needs media_type set first."""
    settings = render.image_settings
    if 'media_type' in settings.bl_rna.properties:
        settings.media_type = 'VIDEO'
    settings.file_format = 'FFMPEG'


def strips(editor):
    return editor.strips if hasattr(editor, 'strips') else editor.sequences


def set_strip_length(strip, frames):
    if 'duration' in strip.bl_rna.properties:
        strip.duration = frames
    else:
        strip.frame_final_duration = frames
