"""Hybrid 3D pipeline tests. Blender/Sculta tests skip when the tool is missing (set BLENDER_BIN / SCULTA_BIN)."""
import os, shutil, subprocess, sys, zipfile
from pathlib import Path

import pytest

SDK = Path(__file__).resolve().parents[1]
ROOT = SDK.parent
sys.path.insert(0, str(SDK))
from mograph.blender import package_windows  # noqa: E402
from mograph.sculta import build as sculta  # noqa: E402

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
PROJECT = ROOT / "sdk/tests/fixtures/corner_column_fixture"
WINDOWS = SDK / "mograph/blender/windows"


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    out = tmp_path_factory.mktemp("zip") / "pkg.zip"
    package_windows.build(PROJECT, out)
    with zipfile.ZipFile(out) as z:
        yield z


@pytest.mark.parametrize("name", ["run_render.bat", "render.ps1"])
def test_launcher_is_ascii_crlf(package, name):
    data = package.read("pkg/" + name)
    data.decode("ascii")
    assert data.count(b"\n") == data.count(b"\r\n") > 10


def test_bat_never_closes_silently():
    text = (WINDOWS / "run_render.bat").read_text(encoding="ascii")
    assert "-NoProfile -ExecutionPolicy Bypass" in text
    assert text.count("pause") == text.count("exit /b") == 3
    assert "(" not in text          # no parenthesised blocks: paths like "x (1)" cannot break cmd


def test_package_contents(package):
    names = set(package.namelist())
    for wanted in ("mograph/__init__.py", "mograph/blender/pipeline.py", "mograph/blender/lib.py",
                   "project/scene.py", "project/build/film.compiled.json", "project/build/plates/plates.json",
                   "project/assets/parts/l_angle.glb"):
        assert "pkg/" + wanted in names


@pytest.mark.skipif(not (os.environ.get("SCULTA_BIN") or shutil.which("sculta")), reason="sculta not installed")
def test_sculta_parts_and_clearance_gate(tmp_path):
    sculta.main(["--out", str(tmp_path)])
    assert len(list(tmp_path.glob("*.glb"))) == 7
    source = (SDK / "mograph/sculta/assemblies/slip_joint_clearance.sculta").read_text()
    bad = tmp_path / "bad.sculta"
    bad.write_text(source.replace("box(2.28, 0.17,", "box(2.28, 0.25,"))
    with pytest.raises(RuntimeError):
        sculta.lint_assembly(bad)


@pytest.mark.skipif(not BLENDER, reason="Blender not installed")
def test_blender_geometry_qa_and_exports(tmp_path):
    base = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P"]
    subprocess.run(base + [str(SDK / "mograph/blender/doctor_bpy.py"), "--", str(PROJECT), str(tmp_path / "l2.json")],
                   check=True)
    subprocess.run(base + [str(SDK / "mograph/blender/pipeline.py"), "--", "--project", str(PROJECT),
                           "--out", str(tmp_path), "--mode", "smoke", "--frames", "1-4"], check=True)
    subprocess.run(base + [str(SDK / "mograph/blender/pipeline.py"), "--", "--project", str(PROJECT),
                           "--out", str(tmp_path), "--mode", "smoke", "--stage", "export"], check=True)
    studio = tmp_path / "corner_column/studio"
    assert (studio / "corner_column.blend").stat().st_size > 100_000
    assert (studio / "corner_column.fbx").read_bytes().startswith(b"Kaydara FBX Binary")
    assert (tmp_path / "corner_column/corner_column_smoke.mp4").stat().st_size > 1000
