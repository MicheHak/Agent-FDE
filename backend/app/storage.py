"""Stockage des sessions : DATA_DIR/sessions/<id>/ (session.json + output/)."""

import json
import logging
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from app import config
from app.logging_setup import log

logger = logging.getLogger(__name__)

MAX_EVENTS = 300
INTERRUPTED_ERROR = "Construction interrompue (redémarrage du serveur). Cliquez sur « Reprendre »."
_ID_RE = re.compile(r"[a-f0-9]{12}")


def _defaults() -> dict:
    """Valeurs initiales (objets neufs à chaque appel)."""
    return {
        "title": "Nouveau projet",
        "phase": "discovery",
        "level": None,
        "level_reason": None,
        "brief": None,
        "messages": [],
        "build_messages": [],
        "chat_log": [],
        "pending_ask": None,
        "files": [],
        "events": [],
        "summary": None,
        "usage": {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
        },
        "prompt_versions": {},
        "build_tokens": 0,
        "build_progress": None,
        "build_count": 0,
        "error": None,
    }


def _sessions_dir() -> Path:
    return Path(config.DATA_DIR) / "sessions"


def _session_dir(session_id: str) -> Path:
    if not _ID_RE.fullmatch(session_id):
        raise ValueError("identifiant de session invalide")
    return _sessions_dir() / session_id


def new_session() -> dict:
    """Session neuve, non enregistrée."""
    now = time.time()
    return {"id": uuid.uuid4().hex[:12], "created_at": now, "updated_at": now, **_defaults()}


def save(s: dict) -> None:
    folder = _session_dir(s["id"])
    folder.mkdir(parents=True, exist_ok=True)
    s["updated_at"] = time.time()
    tmp = folder / "session.json.tmp"
    tmp.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, folder / "session.json")


def load(session_id: str) -> dict | None:
    if not _ID_RE.fullmatch(session_id):
        return None
    path = _sessions_dir() / session_id / "session.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        log(logger, "storage.unreadable", level=logging.ERROR, session_id=session_id)
        return None
    defaults = _defaults()
    usage = {**defaults["usage"], **data.get("usage", {})}
    return {**defaults, **data, "usage": usage}


def delete(session_id: str) -> bool:
    if not _ID_RE.fullmatch(session_id) or not _session_dir(session_id).is_dir():
        return False
    shutil.rmtree(_session_dir(session_id))
    return True


def list_sessions() -> list[dict]:
    """Sessions lisibles, la plus récemment mise à jour d'abord."""
    if not _sessions_dir().is_dir():
        return []
    sessions = [s for p in _sessions_dir().iterdir() if (s := load(p.name)) is not None]
    return sorted(sessions, key=lambda s: s["updated_at"], reverse=True)


def out_dir(session_id: str) -> Path:
    return _session_dir(session_id) / "output"


def add_event(s: dict, type: str, text: str) -> None:
    s["events"].append({"t": time.time(), "type": type, "text": text})
    del s["events"][:-MAX_EVENTS]


def recover_interrupted() -> int:
    """Passe en erreur les constructions coupées par un redémarrage."""
    interrupted = [s for s in list_sessions() if s["phase"] == "building"]
    for s in interrupted:
        s["phase"] = "error"
        s["error"] = INTERRUPTED_ERROR
        add_event(s, "error", INTERRUPTED_ERROR)
        save(s)
    return len(interrupted)


def purge_older_than(days: int) -> int:
    """Supprime les sessions inactives, sauf celles en construction. 0 = jamais."""
    if days <= 0:
        return 0
    limit = time.time() - days * 86400
    old = [s for s in list_sessions() if s["updated_at"] < limit and s["phase"] != "building"]
    return sum(delete(s["id"]) for s in old)
