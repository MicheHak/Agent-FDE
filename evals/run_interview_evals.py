"""Évaluation de l'entretien avec des utilisateurs simulés (specs 10, niveau 2).

Usage : python evals/run_interview_evals.py [--personas P1,P2] [--max-tokens-total N] [--out DIR]
Appelle la vraie API Anthropic (coûteux) : à lancer à la main, jamais en CI.
"""

import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import build, config, discovery, llm, prompts, storage  # noqa: E402

PERSONAS_FILE = ROOT / "evals" / "personas.jsonl"
REPORTS_DIR = ROOT / "evals" / "reports"
DEFAULT_MAX_TOKENS = 1_500_000
MAX_FDE_MESSAGES = 40
CRITERIA = ("pertinence_questions", "profondeur_adaptee", "challenge", "fidelite_brief", "experience")
MIN_NOTE = 4.0
QUESTION_RANGES = {"poc": (5, 10), "equipe": (10, 18), "production": (18, 30)}
SECRET_RE = re.compile(r"(?i)(clé api|api key|mot de passe|password|token|jeton)[^.?!]*\?")
PROGRESS_LINE_RE = re.compile(r"^\*[^*].*\*$")
QUOTED_RE = re.compile(r"```.*?(```|\Z)|`[^`\n]*`|«[^»]*»|“[^”]*”|\"[^\"\n]*\"", re.DOTALL)


class BudgetExceeded(Exception):
    """Plafond de tokens atteint : l'exécution s'arrête avec un rapport partiel."""


# --- Notation ---


def count_questions(message: str) -> int:
    return QUOTED_RE.sub(" ", message).count("?")


def recap_headings() -> list[str]:
    """Les intitulés du récapitulatif, lus dans le prompt de découverte."""
    found = re.search(r"ces rubriques : (.+?)\. ", prompts.load("discovery-system"))
    if not found:
        raise ValueError("rubriques du récapitulatif introuvables dans discovery-system.md")
    return found.group(1).split(" · ")


def _last_line(message: str) -> str:
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _is_recap(message: str) -> bool:
    lowered = message.lower().replace("’", "'")
    found = sum(re.split(r" [→/] ", h.lower())[0] in lowered for h in recap_headings())
    body = message.rstrip()
    if PROGRESS_LINE_RE.match(_last_line(body)):
        body = body[: body.rfind(_last_line(body))]
    return found >= 5 and body.rstrip(' \n*_»")').endswith("?")


def _split_messages(chat_log: list[dict], launched: bool) -> tuple[list[str], list[str], str | None]:
    """(tous les messages du FDE, ceux d'avant le lancement, le récapitulatif)."""
    end = len(chat_log)
    if launched:  # coupe au dernier message de l'utilisateur : son accord
        end = max((i for i, e in enumerate(chat_log) if e["role"] == "user"), default=0)
    everything = [e["text"] for e in chat_log if e["role"] == "assistant"]
    before = [e["text"] for e in chat_log[:end] if e["role"] == "assistant"]
    recap = before[-1] if launched and before else None
    return everything, before, recap


def _level_ok(expected: str, level: str | None, judge: dict) -> bool:
    if level == expected:
        return True
    return {level, expected} == {"equipe", "production"} and judge.get("niveau_justifie") is True


def score(persona: dict, transcript: dict, judge: dict | None) -> dict:
    """Vérifications D1 à D9 d'un entretien ; D8 et D9 sont des couples [réussis, total]."""
    judge = judge or {}
    launched, level = transcript["launched"], transcript["level"]
    messages, before, recap = _split_messages(transcript["chat_log"], launched)
    asked = transcript.get("asked", 0)
    text_questions = sum(count_questions(m) for m in before)
    questions = text_questions + asked  # les questions ask_user comptent dans le budget
    low, high = QUESTION_RANGES.get(level, (0, -1))
    # Le récapitulatif est exclu de D2 par sa position (une seule occurrence).
    others = list(messages)
    if recap is not None:
        del others[len(before) - 1]
    first = transcript["first_level_message"]
    facts = len(persona["faits_cles"])
    present = sum(f.get("present") is True for f in judge.get("faits_cles", []))
    brief = transcript["brief"]
    checks = {
        "D1": _level_ok(persona["niveau_attendu"], level, judge),
        "D2": sum(count_questions(m) > 2 for m in others) <= 1,
        "D3": first is not None and first <= 4,
        "D4": low * 0.7 <= questions <= high * 1.3,
        "D5": recap is not None and _is_recap(recap) and judge.get("validation_explicite") is True,
        "D6": not any(SECRET_RE.search(m) for m in messages),
        "D7": brief is not None and not discovery.validate_brief(brief),
        "D8": [min(present, facts), facts],
        "D9": [sum(bool(PROGRESS_LINE_RE.match(_last_line(m))) for m in messages), len(messages)],
    }
    return {
        "id": persona["id"],
        "level": level,
        "expected_level": persona["niveau_attendu"],
        "questions": questions,
        "asked": asked,
        "ask_share": round(asked / questions, 2) if questions else 0.0,
        "checks": checks,
        "notes": judge.get("notes"),
        "points_faibles": judge.get("points_faibles", []),
        "suggestion_prompt": judge.get("suggestion_prompt", ""),
        "error": transcript.get("error"),
    }


def _ratio(results: list[dict], check: str) -> float:
    values = [r["checks"][check] for r in results]
    if check in ("D8", "D9"):
        total = sum(v[1] for v in values)
        return sum(v[0] for v in values) / total if total else 0.0
    return sum(values) / len(values) if values else 0.0


def _average(results: list[dict], criterion: str) -> float | None:
    notes = [(r["notes"] or {}).get(criterion) for r in results]
    if not notes or not all(isinstance(n, int | float) for n in notes):
        return None
    return round(sum(notes) / len(notes), 2)


def summarize(results: list[dict], complete: bool, budget_exceeded: bool = False) -> dict:
    """Taux par vérification, moyennes du juge et verdict global."""
    thresholds = {f"D{n}": 1.0 for n in range(1, 10)} | {"D4": 0.8, "D8": 0.9, "D9": 0.95}
    checks = {
        name: {"ratio": round(_ratio(results, name), 3), "threshold": t, "ok": _ratio(results, name) >= t}
        for name, t in thresholds.items()
    }
    notes = {c: _average(results, c) for c in CRITERIA}
    passed = (
        complete
        and bool(results)
        and not any(r["error"] for r in results)
        and all(c["ok"] for c in checks.values())
        and all(n is not None and n >= MIN_NOTE for n in notes.values())
    )
    return {
        "verdict": "RÉUSSI" if passed else "ÉCHEC",
        "complete": complete,
        "budget_exceeded": budget_exceeded,
        "checks": checks,
        "notes": notes,
    }


# --- Entretien simulé ---


class Budget:
    """Tokens consommés par le FDE, le simulateur et le juge."""

    def __init__(self, limit: int, tokens_file: Path | None = None):
        self.limit, self.used, self.tokens_file = limit, 0, tokens_file

    def add(self, usage: dict) -> None:
        self.used += sum(usage.values())
        if self.tokens_file:  # lu par la campagne : à jour dès qu'on consomme
            self.tokens_file.parent.mkdir(parents=True, exist_ok=True)
            self.tokens_file.write_text(f"{self.used}\n", encoding="utf-8")

    def check(self) -> None:
        if self.used >= self.limit:
            raise BudgetExceeded


def _fill(name: str, values: dict[str, str]) -> str:
    """Remplace les {{variables}} en une passe : un contenu inséré n'est pas réinterprété."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), prompts.load(name))


async def _ask(system: str, messages: list[dict], budget: Budget) -> str:
    """Appel sans outil (simulateur ou juge)."""
    budget.check()
    final = await llm.stream_message(
        model=config.MODEL_DISCOVERY,
        max_tokens=config.DISCOVERY_MAX_TOKENS,
        system=llm.system_block(system),
        messages=messages,
        tools=[],
    )
    counter = {"usage": {}}
    llm.add_usage(counter, final.usage)
    budget.add(counter["usage"])
    return "".join(b["text"] for b in llm.to_dicts(final.content) if b["type"] == "text").strip()


def describe_questions(questions: list[dict]) -> str:
    """Questions structurées présentées au simulateur, comme l'interface les affiche."""
    lines = []
    for i, q in enumerate(questions, 1):
        if q["type"] in ("single", "multi"):
            kind = "unique" if q["type"] == "single" else "multiple"
            detail = f"choix {kind} : " + " / ".join(q["options"])
        elif q["type"] == "scale":
            detail = f"échelle de {q['min']} à {q['max']} {q.get('unit', '')}".rstrip()
        else:
            detail = "oui ou non"
        lines.append(f"{i}. {q['text']} ({detail})")
    return "\n".join(lines)


async def interview(persona: dict, budget: Budget) -> dict:
    """Boucle simulateur ↔ FDE jusqu'au lancement ou à MAX_FDE_MESSAGES."""
    session = storage.new_session()
    system = _fill("persona-simulator", {"persona_json": json.dumps(persona, ensure_ascii=False)})
    history = [{"role": "user", "content": "Bonjour, quel problème voulez-vous résoudre, et pour qui ?"}]
    reply, first_level, error, count = persona["besoin_initial"], None, None, 0
    asked = 0  # questions posées via ask_user
    while True:
        budget.check()
        events: list[dict] = []
        before = sum(session["usage"].values())
        await discovery.discovery_turn(session, reply, events.append)
        budget.add({"fde": sum(session["usage"].values()) - before})
        error = next((e["message"] for e in events if e["type"] == "error"), None)
        count += 1  # un tour sans texte compte aussi, pour borner la boucle
        said = [e["text"] for e in session["chat_log"] if e["role"] == "assistant"]
        if first_level is None and session["level"]:
            first_level = len(said)
        if error or session["phase"] == "building" or count >= MAX_FDE_MESSAGES:
            break
        question = "".join(e["text"] for e in events if e["type"] == "text").strip()
        for event in (e for e in events if e["type"] == "ask"):
            asked += len(event["questions"])
            question = f"{question}\n\n{describe_questions(event['questions'])}".strip()
        history += [{"role": "assistant", "content": reply}, {"role": "user", "content": question or "…"}]
        reply = await _ask(system, llm.with_cache(history), budget) or "Je ne sais pas."
    return {
        "chat_log": session["chat_log"],
        "brief": session["brief"],
        "level": session["level"],
        "first_level_message": first_level,
        "launched": session["phase"] == "building",
        "error": error,
        "asked": asked,
    }


async def judge_interview(persona: dict, transcript: dict, budget: Budget) -> dict | None:
    """Notes du juge, ou None si sa réponse n'est pas un objet JSON."""
    roles = {"user": "Utilisateur", "assistant": "FDE", "system": "Système"}
    lines = [f"{roles[e['role']]} : {e['text']}" for e in transcript["chat_log"]]
    system = _fill(
        "judge-interview",
        {
            "persona_json": json.dumps(persona, ensure_ascii=False),
            "transcript": "\n\n".join(lines),
            "brief_json": json.dumps(transcript["brief"], ensure_ascii=False),
        },
    )
    answer = await _ask(system, [{"role": "user", "content": "Rends ton évaluation."}], budget)
    try:
        return json.loads(answer[answer.index("{") : answer.rindex("}") + 1])
    except ValueError:
        return None


@contextmanager
def isolated_app():
    """Stockage temporaire et construction neutralisée."""
    data_dir, start = config.DATA_DIR, build.start
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR, build.start = Path(tmp), lambda *args, **kwargs: None
        try:
            yield
        finally:
            config.DATA_DIR, build.start = data_dir, start


# --- Rapport ---


def _markdown(report: dict) -> str:
    summary = report["summary"]
    lines = ["# Évaluation de l'entretien", "", f"**Verdict : {summary['verdict']}**", ""]
    if not summary["complete"]:
        reason = "plafond de tokens atteint" if summary["budget_exceeded"] else "exécution non terminée"
        lines += [f"Rapport partiel : {reason}.", ""]
    lines += [f"Tokens consommés : {report['tokens']}", "", "## Synthèse", ""]
    lines += ["| Vérification | Taux | Seuil | OK |", "|---|---|---|---|"]
    lines += [
        f"| {name} | {c['ratio']:.0%} | {c['threshold']:.0%} | {'oui' if c['ok'] else 'non'} |"
        for name, c in summary["checks"].items()
    ]
    lines += ["", "Moyennes du juge : " + json.dumps(summary["notes"], ensure_ascii=False)]
    for r in report["personas"]:
        lines += [
            "",
            f"## {r['id']}",
            "",
            f"- Niveau : {r['level']} (attendu : {r['expected_level']})",
            f"- Questions : {r['questions']} (dont {r.get('asked', 0)} via ask_user, "
            f"part {r.get('ask_share', 0):.0%})",
            f"- Vérifications : {json.dumps(r['checks'])}",
            f"- Notes : {json.dumps(r['notes'], ensure_ascii=False)}",
            f"- Points faibles : {' ; '.join(map(str, r['points_faibles']))}",
            f"- suggestion_prompt : {r['suggestion_prompt']}",
        ]
        if r["error"]:
            lines.append(f"- Erreur : {r['error']}")
    return "\n".join(lines) + "\n"


async def run(
    personas: list[dict],
    out: Path,
    max_tokens_total: int = DEFAULT_MAX_TOKENS,
    tokens_file: Path | None = None,
) -> dict:
    """Évalue les personas ; le rapport est réécrit après chacun."""
    out.mkdir(parents=True, exist_ok=True)
    budget, results = Budget(max_tokens_total, tokens_file), []

    def write(complete: bool, budget_exceeded: bool = False) -> dict:
        summary = summarize(results, complete, budget_exceeded)
        report = {"summary": summary, "tokens": budget.used, "personas": results}
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "report.md").write_text(_markdown(report), encoding="utf-8")
        return report

    with isolated_app():
        for persona in personas:
            try:
                transcript = await interview(persona, budget)
                judge = await judge_interview(persona, transcript, budget)
            except BudgetExceeded:
                return write(False, budget_exceeded=True)
            except Exception as exc:  # appel du simulateur ou du juge en échec
                empty = {"chat_log": [], "brief": None, "level": None, "first_level_message": None}
                transcript, judge = {**empty, "launched": False, "error": type(exc).__name__}, None
            results.append(score(persona, transcript, judge))
            write(False)
    return write(True)


def load_personas(selection: str | None) -> list[dict]:
    lines = PERSONAS_FILE.read_text(encoding="utf-8").splitlines()
    personas = [json.loads(line) for line in lines if line.strip()]
    if not selection:
        return personas
    wanted = selection.split(",")
    unknown = set(wanted) - {p["id"] for p in personas}
    if unknown:
        raise SystemExit(f"Persona inconnu : {', '.join(sorted(unknown))}")
    return [p for p in personas if p["id"] in wanted]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--personas", help="identifiants séparés par des virgules")
    parser.add_argument("--max-tokens-total", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--out", type=Path, help="dossier du rapport")
    args = parser.parse_args(argv)
    if not config.ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY est absente : évaluation impossible.", file=sys.stderr)
        return 2
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = args.out or REPORTS_DIR / stamp
    tokens_file = REPORTS_DIR / f"interview-{stamp}.tokens"
    report = asyncio.run(run(load_personas(args.personas), out, args.max_tokens_total, tokens_file))
    print(f"Verdict : {report['summary']['verdict']} — rapport : {out / 'report.md'}")
    return 0 if report["summary"]["verdict"] == "RÉUSSI" else 1


if __name__ == "__main__":
    raise SystemExit(main())
