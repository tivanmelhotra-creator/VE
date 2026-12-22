"""Build Sculta parts to GLB and gate them: lint, watertight check and clearance contracts.

    cd sdk && python3 -m mograph.sculta.build --out ../projects/corner_column/assets/parts
"""
import argparse, json, os, re, shutil, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = "0.4.7"


def command():
    if os.environ.get("SCULTA_BIN"):
        return [os.environ["SCULTA_BIN"]]
    if shutil.which("sculta"):
        return [shutil.which("sculta")]
    return [shutil.which("npx") or "npx", "-y", f"sculta-3d@{VERSION}"]


def available():
    try:
        return run("--version").returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run(*args):
    return subprocess.run(command() + [str(a) for a in args], capture_output=True, text=True, timeout=180)


def _check(result, what):
    if result.returncode != 0:
        raise RuntimeError(f"{what} failed: {(result.stdout + result.stderr).strip()[:600]}")
    return result.stdout


def lint(script):
    return _check(run("lint", "--strict", "--json", script), f"lint {script}")


def lint_assembly(script):
    """npm 0.4.7 has no `assert`, so the contract is read from comments and checked against clearance()."""
    wanted = re.findall(r"^# expect (\w+) (\w+) ([0-9.]+)", Path(script).read_text(), re.M)
    if not wanted:
        raise RuntimeError(f"{script}: no '# expect' directives")
    out = _check(run("eval", "--strict", script), f"eval {script}")
    gaps = {}
    for a, b, gap in wanted:
        m = re.search(rf"clearance\({a}, {b}\): CLEAR min_dist=([0-9.]+)", out)
        if not m or float(m.group(1)) < float(gap):
            raise RuntimeError(f"{script}: clearance({a}, {b}) below {gap} m or interfering")
        gaps[f"{a}/{b}"] = float(m.group(1))
    return gaps


def build(script, out_dir):
    script, glb = Path(script), Path(out_dir) / (Path(script).stem + ".glb")
    glb.parent.mkdir(parents=True, exist_ok=True)
    lint(script)
    out = _check(run("eval", "--strict", "--scene", "--out", glb, script), f"eval {script}")
    if "WT=ok" not in out or "NM=0" not in out or re.search(r"NM=[1-9]", out):
        raise RuntimeError(f"{script.name}: mesh is not watertight: {out[:400]}")
    if glb.read_bytes()[:4] != b"glTF":
        raise RuntimeError(f"{glb.name}: not a binary glTF")
    return {"part": script.stem, "glb": glb.name, "bytes": glb.stat().st_size, "watertight": True}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    checks = {p.stem: lint_assembly(p) for p in sorted((HERE / "assemblies").glob("*.sculta"))}
    parts = [build(p, args.out) for p in sorted((HERE / "parts").glob("*.sculta"))]
    manifest = {"sculta": VERSION, "parts": parts, "clearances_m": checks}
    Path(args.out, "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
