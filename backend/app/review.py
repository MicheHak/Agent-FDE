"""Revue adverse du dossier : un second appel modèle relit le dossier avant livraison."""

import json
import logging
from typing import Any

from app import config, llm, prompts, storage, tools
from app.logging_setup import log

logger = logging.getLogger(__name__)

REPORT_PATH = "docs/revue-adverse.md"
PERSPECTIVES = ("attaquant", "utilisateur", "metier")
MAX_POINT = 14
MAX_FILE_CHARS = 20_000
MAX_TOTAL_CHARS = 400_000
MAX_FINDINGS = 12
MAX_FIELD_CHARS = 1_200
REVIEW_LABEL = "Relecture critique…"
REVIEW_ATTEMPTS = 2
NOT_CONCLUDED = "La revue n'a pas abouti (réponse inexploitable du modèle) : dossier non relu."
NO_BUDGET = "La revue n'a pas eu lieu faute de budget de tokens : dossier non relu."
FIX_NOT_REREAD = "Les corrections n'ont pas été relues faute de budget de tokens."
NOT_FIXED = "Des constats bloquants subsistent faute de budget de tokens : non corrigés."
FIX_UNFINISHED = (
    "Les corrections demandées par la revue n'ont pas été terminées (budget de tokens ou nombre de "
    "tours épuisé) : dossier livré tel quel, accepté par le validateur."
)
_OFF = {"0", "off", "false", "non", "no", "desactive"}


def enabled() -> bool:
    """Revue active ? (variable ADVERSARIAL_REVIEW, activée par défaut, à tous les niveaux)"""
    return config.ADVERSARIAL_REVIEW.strip().lower() not in _OFF


def max_corrections(level: str) -> int:
    """Corrections demandées au plus : une seule en poc, pour en contenir le coût."""
    return min(config.REVIEW_MAX_ROUNDS, 1) if level == "poc" else config.REVIEW_MAX_ROUNDS


def render_dossier(session: dict) -> str:
    """Contenu des fichiers du dossier, borné."""
    out_dir, parts, total = storage.out_dir(session["id"]), [], 0
    for item in session["files"]:
        path = item["path"]
        if path in (tools.SERVER_MANAGED, REPORT_PATH):
            continue
        text = (out_dir / path).read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_FILE_CHARS:
            text = text[:MAX_FILE_CHARS] + "\n[… tronqué]"
        if total + len(text) > MAX_TOTAL_CHARS:
            parts.append(f"=== {path} === [omis : volume maximal atteint]")
            continue
        total += len(text)
        parts.append(f"=== {path} ===\n{text}")
    return "\n\n".join(parts)


def request_message(session: dict) -> str:
    """Niveau, brief validé et fichiers du dossier."""
    brief = json.dumps(session["brief"], ensure_ascii=False, indent=2)
    return (
        f"Niveau : {session['level']}\n\n"
        f"=== Brief validé par le client ===\n{brief}\n\n"
        f"=== Dossier à relire ===\n{render_dossier(session)}"
    )


def _clean(value: Any, limit: int = MAX_FIELD_CHARS) -> str:
    return " ".join(str(value or "").split())[:limit]


def parse_findings(content: list[dict]) -> list[dict] | None:
    """Constats du premier appel `report_review` ; None si la réponse est inexploitable.

    Une liste vide veut dire « rien à signaler » ; les entrées mal formées sont ignorées.
    """
    for block in content:
        if block.get("type") == "tool_use" and block.get("name") == "report_review":
            raw = block["input"].get("findings") if isinstance(block["input"], dict) else None
            break
    else:
        return None
    if not isinstance(raw, list):
        return None
    findings = []
    for item in raw[:MAX_FINDINGS]:
        if not isinstance(item, dict) or not item.get("description"):
            continue
        point, perspective = item.get("point"), item.get("perspective")
        findings.append(
            {
                "severity": "blocking" if item.get("severity") == "blocking" else "warning",
                "perspective": perspective if perspective in PERSPECTIVES else "attaquant",
                "point": point if isinstance(point, int) and 1 <= point <= MAX_POINT else 0,
                "file": _clean(item.get("file"), 200),
                "description": _clean(item.get("description")),
                "fix": _clean(item.get("fix")),
            }
        )
    return None if raw and not findings else findings


def blocking(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f["severity"] == "blocking"]


def render_report(rounds: list[list[dict] | None], remaining: bool, note: str = "") -> str:
    lines = [
        "# Revue adverse",
        "",
        "Relecture automatique du dossier (attaquant, utilisateur et métier), "
        f"grille des points 1 à {MAX_POINT}.",
    ]
    for number, findings in enumerate(rounds, start=1):
        lines += ["", f"## Tour {number}", ""]
        if findings is None:
            lines.append(f"> {NOT_CONCLUDED}")
        elif not findings:
            lines.append("Aucun constat.")
        for f in findings or []:
            where = f" (`{f['file']}`)" if f["file"] else ""
            lines += [
                f"- **{f['severity']}** · {f['perspective']} · point {f['point']}{where}"
                f" : {f['description']}",
                f"  - Correction : {f['fix']}",
            ]
    if remaining:
        lines += [
            "",
            "> Des constats bloquants subsistent après le dernier tour de revue : "
            "à traiter avant production.",
        ]
    if note:
        lines += ["", f"> {note}"]
    return "\n".join(lines) + "\n"


def write_report(
    session: dict, rounds: list[list[dict] | None], remaining: bool = False, note: str = ""
) -> None:
    target = storage.out_dir(session["id"]) / REPORT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_report(rounds, remaining, note), encoding="utf-8")
    tools.set_file(session, REPORT_PATH, target.stat().st_size)


async def _ask(session: dict) -> list[dict] | None:
    """Un appel de revue ; les tokens comptent dans le budget de la construction."""
    final = await llm.stream_message(
        model=config.MODEL_REVIEW,
        max_tokens=config.BUILD_MAX_TOKENS,
        system=llm.system_block(prompts.load("review-adversarial")),
        messages=[{"role": "user", "content": [{"type": "text", "text": request_message(session)}]}],
        tools=prompts.tools("review"),
    )
    usage = final.usage
    llm.add_usage(session, usage)
    session["build_tokens"] += sum(
        getattr(usage, key, None) or 0
        for key in ("input_tokens", "cache_creation_input_tokens", "output_tokens")
    )
    findings = parse_findings(llm.to_dicts(final.content))
    if final.stop_reason == "max_tokens" and not blocking(findings or []):
        findings = None  # sortie coupée : un constat bloquant a pu être perdu
    log(
        logger,
        "build.review",
        session_id=session["id"],
        concluded=findings is not None,
        findings=len(findings or []),
        blocking=len(blocking(findings or [])),
        stop_reason=final.stop_reason,
    )
    return findings


async def review(session: dict) -> list[dict] | None:
    """Revue avec relances bornées ; None si aucune réponse n'est exploitable."""
    for _ in range(REVIEW_ATTEMPTS):
        findings = await _ask(session)
        if findings is not None or session["build_tokens"] > config.MAX_BUILD_TOKENS_TOTAL:
            return findings
    return None


def feedback(findings: list[dict]) -> str:
    """Message renvoyé à l'agent de construction : constats bloquants à corriger."""
    lines = [
        "La revue a refusé la livraison. Corrige ces points bloquants, puis rappelle finalize :",
    ]
    for f in blocking(findings):
        where = f" [{f['file']}]" if f["file"] else ""
        lines.append(f"- (point {f['point']}, {f['perspective']}){where} {f['description']} → {f['fix']}")
    return "\n".join(lines)
