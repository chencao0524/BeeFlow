"""Runtime path contract for the project-level Qinghe legacy engine.

The engine is stored in BeeFlow. A batch provides only runtime data and
agent-authored topic modules through QINGHE_RUNTIME/QINGHE_SOURCE.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("BEEFLOW_ROOT", ENGINE.parents[2])).resolve()
RUNTIME = Path(os.environ.get("QINGHE_RUNTIME", Path.cwd())).resolve()
SOURCE = Path(os.environ.get("QINGHE_SOURCE", RUNTIME / "source")).resolve()
STORY_FILE = Path(os.environ.get("QINGHE_STORY_FILE", SOURCE / "scripts.json")).resolve()
PORTRAIT_DIR = Path(os.environ.get("QINGHE_PORTRAIT_DIR", SOURCE)).resolve()
AUDIO_LIBRARY = Path(os.environ["QINGHE_AUDIO_LIBRARY"]).resolve() if os.environ.get("QINGHE_AUDIO_LIBRARY") else None


def runtime_path(*parts: str) -> Path:
    return RUNTIME.joinpath(*parts)


def source_path(*parts: str) -> Path:
    return SOURCE.joinpath(*parts)


def load_json(path: Path, default=None):
    if not path.is_file():
        if default is not None:
            return default
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def load_story():
    return load_json(STORY_FILE)


def relative_to_root(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())
