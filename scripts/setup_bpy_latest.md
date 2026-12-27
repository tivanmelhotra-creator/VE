# Latest Blender (`bpy` 5.x) Headless Bootstrap via `uv` + Python 3.13

No cloning or compiling from source is required. Blender is distributed directly on PyPI as the official `bpy` Python wheel (including Cycles, AgX color management, Principled BSDF v2, and OpenImageDenoise / OIDN).

## 1. Install `uv`

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**macOS / Linux:**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart your shell (or add `~/.local/bin` to `PATH`) after installing `uv`.

## 2. Create Python 3.13 Environment & Install Latest `bpy`

Works identically on Windows, macOS, and Linux:

```bash
uv venv -p 3.13 bl_env
uv pip install -p bl_env bpy
```

*(Pin a specific release such as `bpy==5.3.1` if deterministic reproduction is required.)*

## 3. Verify Installation

Create `test_bpy.py`:
```python
import bpy

print("Blender bpy version:", bpy.app.version_string)
bpy.ops.wm.save_as_mainfile(filepath="test.blend")
```

Run it:
- **Linux / macOS:** `bl_env/bin/python test_bpy.py`
- **Windows:** `bl_env\Scripts\python.exe test_bpy.py`

> **Note for End-Users:** If you only want to open, inspect, or GPU-render delivered `.blend` files on your own PC via `RUN_RENDER.bat`, you do not need `uv` or `bpy` — just install the standard GUI Blender 5.x release from blender.org.
