"""Outils de fichiers de l'agent de construction, confinés au dossier output/."""

import logging
import re
from pathlib import Path

from app import blueprints, config, storage
from app.logging_setup import log

logger = logging.getLogger(__name__)

SERVER_MANAGED = "docs/brief-valide.json"
MAX_PATH_CHARS = 200
MAX_READ_CHARS = 60_000
MAX_REPORTED_ERRORS = 30


class ToolError(Exception):
    """Refus d'un outil ; le message est renvoyé au modèle."""


def safe_rel_path(path: str, output_dir: Path) -> str:
    """Chemin relatif normalisé, garanti à l'intérieur de output_dir."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("Chemin vide ou invalide.")
    if len(path) > MAX_PATH_CHARS:
        raise ValueError(f"Chemin trop long ({MAX_PATH_CHARS} caractères maximum).")
    if any(ord(c) < 32 or c == "\x7f" for c in path):
        raise ValueError("Le chemin contient un caractère de contrôle.")
    rel = path.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if rel.startswith("/") or re.match(r"[A-Za-z]:", rel):
        raise ValueError("Le chemin doit être relatif.")
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Segment de chemin interdit (vide, « . » ou « .. »).")
    name = parts[-1]
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        raise ValueError("Aucun fichier de secrets dans le dossier (seul .env.example est permis).")
    if not (output_dir / rel).resolve().is_relative_to(output_dir.resolve()):
        raise ValueError("Le chemin sort du dossier du projet.")
    return rel


def _human_size(size: int) -> str:
    if size < 1024:
        return f"{size} o"
    return f"{size / 1024:.1f}".replace(".", ",") + " Ko"


def _resolve(session: dict, args: dict) -> tuple[str, Path]:
    output_dir = storage.out_dir(session["id"])
    rel = safe_rel_path(args.get("path"), output_dir)
    return rel, output_dir / rel


def _set_file(session: dict, rel: str, size: int | None) -> None:
    """Met à jour session.files ; size=None retire l'entrée."""
    files = [f for f in session["files"] if f["path"] != rel]
    if size is not None:
        files.append({"path": rel, "bytes": size})
    session["files"] = sorted(files, key=lambda f: f["path"])


def write_file(session: dict, args: dict) -> str:
    rel, target = _resolve(session, args)
    if rel == SERVER_MANAGED:
        raise ToolError("Ce fichier est géré par le serveur.")
    content, append = args.get("content"), args.get("append", False)
    if not isinstance(content, str) or not isinstance(append, bool):
        raise ToolError("Paramètres invalides : content (texte) et append (booléen).")
    is_new = all(f["path"] != rel for f in session["files"])
    if is_new and len(session["files"]) >= config.MAX_FILES:
        raise ToolError(f"Nombre maximal de fichiers atteint ({config.MAX_FILES}).")
    data = content.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    size = len(data) + (target.stat().st_size if append and target.is_file() else 0)
    if size > config.MAX_FILE_BYTES:
        raise ToolError(
            f"Fichier trop gros ({size} octets, maximum {config.MAX_FILE_BYTES}) : découpe-le en modules."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("ab" if append else "wb") as handle:
        handle.write(data)
    size = target.stat().st_size
    _set_file(session, rel, size)
    verb = "Complété" if append else "Écrit"
    storage.add_event(session, "file", f"{verb} {rel} ({_human_size(size)})")
    return f"OK — {rel} ({size} octets)"


def read_file(session: dict, args: dict) -> str:
    rel, target = _resolve(session, args)
    if not target.is_file():
        raise ToolError(f"Fichier introuvable : {rel}")
    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) <= MAX_READ_CHARS:
        return text
    return f"{text[:MAX_READ_CHARS]}\n[… tronqué, {len(text)} caractères au total]"


def list_files(session: dict, args: dict) -> str:
    lines = [f"{f['path']}  {f['bytes']}" for f in session["files"]]
    return "\n".join(lines) or "(aucun fichier)"


def delete_file(session: dict, args: dict) -> str:
    rel, target = _resolve(session, args)
    if rel == SERVER_MANAGED:
        raise ToolError("Ce fichier est géré par le serveur.")
    if not target.is_file():
        raise ToolError(f"Fichier introuvable : {rel}")
    target.unlink()
    _set_file(session, rel, None)
    return f"OK — {rel} supprimé"


def finalize(session: dict, args: dict) -> str:
    errors = blueprints.validate(storage.out_dir(session["id"]), session["level"])
    if not errors:
        return "Dossier validé."
    storage.add_event(session, "note", f"Validation refusée : {len(errors)} points à corriger")
    log(logger, "build.finalize_rejected", session_id=session["id"], errors=len(errors))
    lines = ["Le dossier n'est pas encore conforme :", *errors[:MAX_REPORTED_ERRORS]]
    if len(errors) > MAX_REPORTED_ERRORS:
        lines.append(f"… et {len(errors) - MAX_REPORTED_ERRORS} autres")
    raise ToolError("\n".join(lines))


_TOOLS = {
    "write_file": write_file,
    "read_file": read_file,
    "list_files": list_files,
    "delete_file": delete_file,
    "finalize": finalize,
}


def execute(session: dict, name: str, input: dict) -> tuple[str, bool, bool]:
    """Exécute un outil et renvoie (texte, is_error, termine). Ne lève jamais."""
    tool = _TOOLS.get(name)
    if tool is None:
        return f"Outil inconnu : {name}", True, False
    try:
        # Seul un finalize accepté termine la construction.
        return tool(session, input), False, name == "finalize"
    except (ToolError, ValueError) as exc:
        return str(exc), True, False
    except Exception as exc:
        # Ni contenu ni chemin serveur dans le résultat et les logs.
        log(logger, "tools.error", level=logging.ERROR, tool=name, error=type(exc).__name__)
        return f"Erreur de l'outil {name} ({type(exc).__name__}).", True, False
