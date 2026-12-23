"""EDT-08: 2D motion engine sharing the film.json beats/shots/cues grammar with 2D blocks."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

BLOCKS_2D = ("text2d", "shape2d", "icon2d", "chart2d")


def _load_font(size: int):
    from . import doctor
    cand = doctor.SDK / "fonts" / "Vazirmatn-Medium.ttf"
    if cand.is_file():
        return ImageFont.truetype(str(cand), size)
    return ImageFont.load_default()


def render_frame_2d(compiled: dict, frame: int, size: tuple[int, int] = (1080, 1920)) -> Image.Image:
    """Render one 2D motion frame from a compiled film spec using normalized [0..1] block coordinates."""
    w, h = size
    world = compiled.get("world", {})
    bg = tuple(int(c) for c in world.get("bg", [18, 22, 30]))
    img = Image.new("RGBA", (w, h), (*bg[:3], 255))
    draw = ImageDraw.Draw(img)

    for blk in world.get("blocks", []):
        kind = blk.get("type", "")
        at = blk.get("at", [0.5, 0.5])
        cx, cy = int(float(at[0]) * w), int(float(at[1]) * h)
        params = blk.get("params") or {}
        color = tuple(int(c) for c in params.get("color", [235, 195, 110]))

        if kind == "text2d":
            text = str(params.get("text", blk.get("id", "")))
            fsize = int(params.get("size", max(20, w // 18)))
            font = _load_font(fsize)
            draw.text((cx, cy), text, font=font, fill=(*color[:3], 255), anchor="mm")
        elif kind == "shape2d":
            bw = int(float(params.get("w", 0.25)) * w)
            bh = int(float(params.get("h", 0.12)) * h)
            shape = params.get("shape", "rect")
            box = [cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2]
            if shape == "circle":
                draw.ellipse(box, fill=(*color[:3], 220), outline=(255, 255, 255, 200), width=3)
            else:
                draw.rounded_rectangle(box, radius=14, fill=(*color[:3], 220), outline=(255, 255, 255, 200), width=3)
        elif kind == "icon2d":
            r = int(float(params.get("radius", 0.06)) * min(w, h))
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(45, 165, 130, 240))
            icon = params.get("icon", "check")
            if icon == "check":
                draw.line(
                    [(cx - r // 2, cy), (cx - r // 6, cy + r // 3), (cx + r // 2, cy - r // 3)],
                    fill=(255, 255, 255, 255),
                    width=max(3, r // 6),
                )
            else:
                draw.line([(cx - r // 2, cy), (cx + r // 2, cy)], fill=(255, 255, 255, 255), width=max(3, r // 6))
        elif kind == "chart2d":
            vals = [float(v) for v in params.get("values", [25, 55, 85])]
            vmax = max(vals) or 1.0
            cw = int(float(params.get("w", 0.4)) * w)
            ch = int(float(params.get("h", 0.2)) * h)
            x0, y0 = cx - cw // 2, cy + ch // 2
            bar_w = max(8, cw // max(1, len(vals) * 2))
            for i, v in enumerate(vals):
                bh = int((v / vmax) * ch)
                bx = x0 + i * (bar_w * 2)
                draw.rectangle([bx, y0 - bh, bx + bar_w, y0], fill=(*color[:3], 235))

    return img.convert("RGB")
