"""Prompts et schémas d'outils, lus sur disque (jamais en dur dans le code)."""

import hashlib
import json
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"
RESOURCES_DIR = Path(__file__).parent / "resources"

_cache: dict[Path, tuple[int, str]] = {}


def load(name: str) -> str:
    """Contenu de `prompts/<name>.md`, relu quand sa date de modification change."""
    path = PROMPTS_DIR / f"{name}.md"
    mtime = path.stat().st_mtime_ns
    cached = _cache.get(path)
    if cached is None or cached[0] != mtime:
        cached = _cache[path] = (mtime, path.read_text(encoding="utf-8"))
    return cached[1]


def version(name: str) -> str:
    """Empreinte courte du prompt, enregistrée dans la session."""
    return hashlib.sha256(load(name).encode("utf-8")).hexdigest()[:8]


def tools(name: str) -> list[dict]:
    """Schémas d'outils de `resources/tools-<name>.json`."""
    return json.loads((RESOURCES_DIR / f"tools-{name}.json").read_text(encoding="utf-8"))
