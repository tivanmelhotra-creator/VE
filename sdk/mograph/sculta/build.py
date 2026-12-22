"""Sculta part library: build parts to GLB and gate every one with `sculta lint`.

Sculta (GPL-3.0) is an *external* tool: it is called as a CLI, never vendored.
    npm i -g sculta-3d@0.4.7     (or set SCULTA_BIN)
    python3 -m mograph.sculta.build --out ../projects/corner_column/assets/parts
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

VERSION = '0.4.7'
PARTS = Path(__file__).resolve().parent / 'parts'


def command():
    exe = os.environ.get('SCULTA_BIN') or shutil.which('sculta')
    return [exe] if exe else ['npx', '-y', f'sculta-3d@{VERSION}']


def available():
    try:
        return subprocess.run(command() + ['--version'], capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def lint(script):
    """Return the lint report; raise if the part is not clean."""
    run = subprocess.run(command() + ['lint', '--strict', '--json', str(script)], capture_output=True, text=True)
    try:
        report = json.loads(run.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f'{script}: sculta lint produced no report: {run.stdout}{run.stderr}') from exc
    if run.returncode or not report.get('clean') or report.get('boolean_approximate'):
        raise RuntimeError(f'{script}: lint failed: {report.get("error") or report.get("text")}')
    return report


def lint_assembly(script):
    """Interference gate: every `# expect a b gap` directive must be met by the measured 3D clearance."""
    expected = re.findall(r'^# expect (\w+) (\w+) ([0-9.]+)', Path(script).read_text(encoding='utf-8'), re.M)
    run = subprocess.run(command() + ['eval', '--strict', str(script)], capture_output=True, text=True)
    if run.returncode or not expected:
        raise RuntimeError(f'{script}: assembly check failed: {run.stdout}{run.stderr}')
    for a, b, gap in expected:
        found = re.search(rf'clearance\({a}, {b}\): CLEAR min_dist=([0-9.]+)', run.stdout)
        if not found or float(found.group(1)) < float(gap):
            line = next((l for l in run.stdout.splitlines() if f'clearance({a}, {b})' in l), 'not measured')
            raise RuntimeError(f'{script}: {a} and {b} need a {gap} m gap: {line}')


def build(script, out_dir):
    script, out_dir = Path(script), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lint(script)
    out = out_dir / f'{script.stem}.glb'
    run = subprocess.run(command() + ['eval', '--strict', '--scene', '--out', str(out), str(script)],
                         capture_output=True, text=True)
    if run.returncode or not out.exists() or 'WT=ok' not in run.stdout or 'NM=0' not in run.stdout:
        raise RuntimeError(f'{script}: build failed (rc={run.returncode}): {run.stdout}{run.stderr}')
    if struct.unpack('<4sI', out.read_bytes()[:8]) != (b'glTF', 2):
        raise RuntimeError(f'{out}: not a glTF 2 binary')
    return {'part': script.stem, 'glb': out.name, 'bytes': out.stat().st_size}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    for assembly in sorted((PARTS.parent / 'assemblies').glob('*.sculta')):
        lint_assembly(assembly)
        print(f'clearance OK   {assembly.stem}')
    rows = [build(p, args.out) for p in sorted(PARTS.glob('*.sculta'))]
    (Path(args.out) / 'manifest.json').write_text(json.dumps({'sculta': VERSION, 'parts': rows}, indent=1))
    for r in rows:
        print(f"lint+build OK  {r['part']:14s} {r['bytes']:6d} B")


if __name__ == '__main__':
    main()
