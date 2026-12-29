"""Essai réel (specs 12, étape 10) : deux tours de découverte sur la vraie API.

Usage : python scripts/smoke_real.py
Appelle la vraie API Anthropic (coûteux) : à lancer à la main, jamais en CI.
Script d'essai, absent de l'image Docker.
"""

import asyncio
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evals"))

from run_interview_evals import PROGRESS_LINE_RE, count_questions  # noqa: E402

from app import build, config, discovery, llm, storage  # noqa: E402

REPORTS_DIR = ROOT / "evals" / "reports"
MAX_TOKENS_TOTAL = 300_000
USER_TURNS = (
    "Je veux un agent qui résume mes e-mails chaque matin",
    "C'est pour moi seul, je suis consultant indépendant. Je reçois environ 60 e-mails par jour "
    "sur Gmail et je voudrais à 8 h une synthèse classée par urgence. Il lit seulement, "
    "il n'envoie et ne supprime rien. C'est un premier essai.",
)
MAX_ASK_ROUNDS = 3
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _tokens(calls: list[dict]) -> int:
    return sum(sum(call.values()) for call in calls)


def answer_ask(questions: list[dict]) -> str:
    """Réponse type à des questions structurées : une ligne « question : réponse »."""

    def pick(q: dict) -> str:
        if q["type"] in ("single", "multi"):
            return q["options"][0]
        return str(q["min"]) if q["type"] == "scale" else "Oui"

    return "\n".join(f"{q['text']} : {pick(q)}" for q in questions)


async def _play(
    session: dict, calls: list[dict], tokens_file: Path, asked: list[int]
) -> tuple[list[int], list[str]]:
    """Joue les tours ; renvoie (morceaux de texte par tour, erreurs)."""
    original = llm.stream_message

    async def counted(**kwargs):
        if _tokens(calls) >= MAX_TOKENS_TOTAL:
            raise RuntimeError("plafond de tokens atteint")
        final = await original(**kwargs)
        calls.append({key: getattr(final.usage, key, None) or 0 for key in USAGE_KEYS})
        tokens_file.write_text(f"{_tokens(calls)}\n", encoding="utf-8")
        return final

    chunks, errors = [], []
    llm.stream_message = counted
    try:
        for user_text in USER_TURNS:
            events: list[dict] = []
            await discovery.discovery_turn(session, user_text, events.append)
            for _ in range(MAX_ASK_ROUNDS):  # le FDE peut poser des questions structurées
                if not session.get("pending_ask") or any(e["type"] == "error" for e in events):
                    break
                asked.append(len(session["pending_ask"]))
                await discovery.discovery_turn(session, answer_ask(session["pending_ask"]), events.append)
            chunks.append(sum(e["type"] == "text" for e in events))
            errors += [e["message"] for e in events if e["type"] == "error"]
            if errors:
                break
    finally:
        llm.stream_message = original
    return chunks, errors


def _asks_level(message: str) -> bool:
    """Une question sur le niveau, hors ligne d'avancement."""
    lines = [line.strip() for line in message.splitlines()]
    body = " ".join(line for line in lines if not PROGRESS_LINE_RE.match(line)).lower()
    return "?" in body and any(word in body for word in ("niveau", "poc", "production"))


def checks(session: dict, calls: list[dict], chunks: list[int], errors: list[str]) -> dict[str, bool]:
    replies = [e["text"] for e in session["chat_log"] if e["role"] == "assistant"]
    last_lines = [([x.strip() for x in r.splitlines() if x.strip()] or [""])[-1] for r in replies]
    complete = len(replies) >= len(USER_TURNS)
    return {
        "deux tours sans erreur": complete and not errors,
        "texte reçu par morceaux": len(chunks) == len(USER_TURNS) and min(chunks) > 1,
        "niveau fixé ou demandé au 2e tour": bool(session["level"]) or any(map(_asks_level, replies)),
        "ligne d'avancement en italique": complete
        and all(PROGRESS_LINE_RE.match(line) for line in last_lines),
        "au plus 2 questions par message": complete and all(count_questions(r) <= 2 for r in replies),
        "cache_read_input_tokens > 0 au 2e appel": len(calls) > 1 and calls[1]["cache_read_input_tokens"] > 0,
    }


async def run(reports_dir: Path) -> int:
    if not await llm.check_models():
        print(f"ÉCHEC check_models : {config.MODEL_DISCOVERY} / {config.MODEL_BUILD} / {config.MODEL_REVIEW}")
        return 2
    print(f"OK    check_models : {config.MODEL_DISCOVERY}, {config.MODEL_BUILD}, {config.MODEL_REVIEW}")
    reports_dir.mkdir(parents=True, exist_ok=True)
    tokens_file = reports_dir / f"smoke-{time.strftime('%Y%m%d-%H%M%S')}.tokens"
    calls: list[dict] = []
    data_dir, start = config.DATA_DIR, build.start
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR, build.start = Path(tmp), lambda *args, **kwargs: None
        try:
            session = storage.new_session()
            asked: list[int] = []
            chunks, errors = await _play(session, calls, tokens_file, asked)
        finally:
            config.DATA_DIR, build.start = data_dir, start
    for entry in session["chat_log"]:
        print(f"\n--- {entry['role']}\n{entry['text']}")
    print(f"\nQuestions structurées posées : {sum(asked)} (réponses automatiques : {len(asked)})")
    print(f"Niveau : {session['level']} · morceaux par tour : {chunks} · erreurs : {errors}")
    for number, call in enumerate(calls, 1):
        print(f"Appel {number} : {call}")
    print(f"Tokens consommés : {_tokens(calls)}\n")
    results = checks(session, calls, chunks, errors)
    for name, ok in results.items():
        print(f"{'OK   ' if ok else 'ÉCHEC'} {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(run(REPORTS_DIR)))
