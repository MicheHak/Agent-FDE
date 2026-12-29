"""Configuration lue dans l'environnement.

Toujours lire `config.X` au moment de l'usage : les tests modifient ces variables.
"""

import math
import os
from pathlib import Path

_INT_DEFAULTS = {
    "DISCOVERY_MAX_TOKENS": 8000,
    "BUILD_MAX_TOKENS": 16000,
    "MAX_BUILD_TURNS": 90,
    "MAX_BUILD_TOKENS_TOTAL": 2_000_000,
    "MAX_CONCURRENT_BUILDS": 2,
    "MAX_FILES": 150,
    "MAX_FILE_BYTES": 250_000,
    "COMPACT_CHARS": 350_000,
    "RETENTION_DAYS": 0,
    "REVIEW_MAX_ROUNDS": 2,
}
_STR_DEFAULTS = {
    "ANTHROPIC_API_KEY": "",
    "ACCESS_PASSWORD": "",
    "MODEL_DISCOVERY": "claude-sonnet-5-5",
    "MODEL_BUILD": "claude-sonnet-5-6",
    "MODEL_REVIEW": "claude-opus-5-6",
    "LOG_LEVEL": "INFO",
    "FDE_FAKE_LLM": "",
    "ADVERSARIAL_REVIEW": "on",
}
_PATH_DEFAULTS = {"DATA_DIR": "/data", "FRONTEND_DIR": "/srv/frontend"}
_PRICE_VARS = {
    "input": "PRICE_INPUT_PER_MTOK",
    "output": "PRICE_OUTPUT_PER_MTOK",
    "cache_read": "PRICE_CACHE_READ_PER_MTOK",
    "cache_write": "PRICE_CACHE_WRITE_PER_MTOK",
}

# Variables entières illisibles, signalées en WARNING par setup_logging().
invalid_vars: list[str] = []


def _read_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        invalid_vars.append(name)
        return default


def _read_price(name: str) -> float | None:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def reload() -> None:
    """Relit l'environnement."""
    values = globals()
    invalid_vars.clear()
    for name, default in _INT_DEFAULTS.items():
        values[name] = _read_int(name, default)
    for name, default in _STR_DEFAULTS.items():
        values[name] = os.environ.get(name) or default
    for name, default in _PATH_DEFAULTS.items():
        values[name] = Path(os.environ.get(name) or default)
    for name in _PRICE_VARS.values():
        values[name] = _read_price(name)


def prices() -> dict | None:
    """Tarifs par million de tokens, ou None si l'un des quatre manque."""
    result = {key: globals()[name] for key, name in _PRICE_VARS.items()}
    return None if None in result.values() else result


reload()
