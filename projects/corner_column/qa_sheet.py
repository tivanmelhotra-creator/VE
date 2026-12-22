"""Labelled contact sheet of the key beats, overlays composited.

    BLENDER_BIN=/path/blender python3 projects/corner_column/qa_sheet.py --out /tmp/qa
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="/tmp/qa")
    ap.add_argument("--mode", default="preview")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    source = (PROJECT / "scene.py").read_text(encoding="utf-8")
    frames = re.findall(r'\("([^"]+)", ([0-9.]+)\)', source[source.index("QA_FRAMES"):source.index("ITEMS =")])
    if not args.no_render:
        subprocess.run([os.environ.get("BLENDER_BIN", "blender"), "-b", "--factory-startup", "--python-exit-code", "1",
                        "-P", str(ROOT / "sdk/mograph/blender/pipeline.py"), "--", "--project", str(PROJECT),
                        "--out", str(out), "--mode", args.mode, "--stills", "qa"], check=True,
                       stdout=subprocess.DEVNULL)
    index = PROJECT / "assets/overlays/overlays.json"
    overlays = json.loads(index.read_text(encoding="utf-8")) if index.exists() else []
    w, h, pad, head = 360, 640, 8, 34
    sheet = Image.new("RGB", (4 * (w + pad) + pad, ((len(frames) + 3) // 4) * (h + head + pad) + pad), "#171a1f")
    font = ImageFont.truetype(str(ROOT / "sdk/fonts/Vazirmatn-Bold.ttf"), 19)
    for i, (label, t) in enumerate(frames):
        t = float(t)
        im = Image.open(out / f"still_{t:06.2f}.png").convert("RGBA")
        for o in overlays:
            if o["start"] <= t < o["end"]:
                layer = Image.open(PROJECT / "assets/overlays" / o["file"]).convert("RGBA")
                im.alpha_composite(layer.resize(im.size, Image.LANCZOS))
        x, y = pad + (i % 4) * (w + pad), pad + (i // 4) * (h + head + pad)
        ImageDraw.Draw(sheet).text((x + 4, y + 4), f"{label}   t={t}s", font=font, fill="#ffd66b")
        sheet.paste(im.convert("RGB").resize((w, h), Image.LANCZOS), (x, y + head))
    sheet.save(out / "contact_sheet.jpg", quality=92)
    print(out / "contact_sheet.jpg")


if __name__ == "__main__":
    main()
