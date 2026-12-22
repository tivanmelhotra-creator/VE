"""Build the double-click Windows ZIP for a VE Blender project.

    python3 sdk/mograph/blender/package_windows.py --project projects/corner_column --out out/ve_corner_column.zip
"""
import argparse, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = HERE / "windows"


def crlf(path):
    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    data.decode("ascii")                     # cmd.exe and PowerShell 5.1 need pure ASCII
    return data


def build(project, out):
    project, out = Path(project), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    top = out.stem + "/"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("run_render.bat", "render.ps1", "README.txt"):
            z.writestr(top + name, crlf(WINDOWS / name))
        z.writestr(top + "mograph/__init__.py", "")
        for name in ("__init__.py", "compat.py", "lib.py", "pipeline.py"):
            z.write(HERE / name, top + "mograph/blender/" + name)
        z.write(project / "scene.py", top + "project/scene.py")
        for f in sorted((project / "assets").rglob("*")):
            if f.is_file():
                z.write(f, top + "project/assets/" + f.relative_to(project / "assets").as_posix())
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(build(a.project, a.out))
