"""EDT-07: Engine lifecycle registry (active / legacy / experimental) and legacy deprecation warnings."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parent / "ENGINES.json"


def load_engines() -> dict:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def warn_if_legacy(engine_name: str, stderr: bool = False) -> str | None:
    """Emit a DeprecationWarning when a legacy engine is invoked; return the warning message or None."""
    info = load_engines().get("engines", {}).get(engine_name)
    if not info or info.get("status") != "legacy":
        return None
    repl = info.get("replacement")
    msg = (
        f"[VE] engine '{engine_name}' is marked legacy"
        + (f"; prefer '{repl}' instead." if repl else ".")
    )
    warnings.warn(msg, DeprecationWarning, stacklevel=2)
    if stderr:
        print(msg, file=sys.stderr)
    return msg
