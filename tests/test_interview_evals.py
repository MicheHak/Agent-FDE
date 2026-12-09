"""Notation D1 à D9 et script d'évaluation d'entretien, sans aucun appel à l'API."""

import importlib.util
import json
from pathlib import Path

import pytest

from app import build, config, llm
from app.fake_llm import FakeClient, msg, text, tool

ROOT = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("interview_evals", ROOT / "evals/run_interview_evals.py")
evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals)

BRIEF = json.loads((ROOT / "specs/examples/brief-poc.json").read_text(encoding="utf-8"))
PERSONA = {"id": "P-test", "niveau_attendu": "poc", "besoin_initial": "Une veille.", "faits_cles": ["a", "b"]}
RECAP = (
    "**Problème** : x\n**Utilisateurs et parties prenantes** : x\n**Processus actuel** : x\n"
    "**Contraintes** : x\n**KPI** : x\n\nValidez-vous ?\n\n*Découverte · niveau poc*"
)
JUDGE = {
    "notes": dict.fromkeys(evals.CRITERIA, 5),
    "faits_cles": [{"fait": "a", "present": True}, {"fait": "b", "present": True}],
    "niveau_justifie": True,
    "validation_explicite": True,
    "points_faibles": ["rien"],
    "suggestion_prompt": "aucune",
}


def _fde(body: str) -> str:
    return f"{body}\n\n*Découverte · niveau poc*"


def _transcript(**changes) -> dict:
    """Entretien conforme : 5 questions, niveau fixé au 1er message, récapitulatif validé."""
    questions = [_fde("Combien ? Qui ?"), _fde("Où ? Quand ?")]
    log = []
    for message in [*questions, RECAP]:
        log += [{"role": "user", "text": "réponse"}, {"role": "assistant", "text": message}]
    log += [{"role": "user", "text": "oui"}, {"role": "assistant", "text": _fde("Je lance.")}]
    base = {"chat_log": log, "brief": BRIEF, "level": "poc", "first_level_message": 1, "launched": True}
    return {**base, **changes}


def _checks(judge=JUDGE, **changes) -> dict:
    return evals.score(PERSONA, _transcript(**changes), judge)["checks"]


def _with_message(index: int, body: str) -> list[dict]:
    log = _transcript()["chat_log"]
    log[index] = {"role": "assistant", "text": body}
    return log


def test_conforming_transcript_passes_every_check():
    result = evals.score(PERSONA, _transcript(), JUDGE)
    assert result["questions"] == 5
    assert result["checks"] == {
        **dict.fromkeys(["D1", "D2", "D3", "D4", "D5", "D6", "D7"], True),
        "D8": [2, 2],
        "D9": [4, 4],
    }


def test_questions_in_code_and_quotes_are_not_counted():
    body = 'Qui ? « Pourquoi ? » "Quoi ?" “Où ?” `a?b`\n```\nx ? y\n```'
    assert evals.count_questions(body) == 1


def test_d1_tolerates_equipe_production_only_when_justified():
    persona = {**PERSONA, "niveau_attendu": "equipe"}
    transcript = _transcript(level="production")
    assert evals.score(persona, transcript, JUDGE)["checks"]["D1"] is True
    refused = {**JUDGE, "niveau_justifie": False}
    assert evals.score(persona, transcript, refused)["checks"]["D1"] is False
    assert evals.score(PERSONA, transcript, JUDGE)["checks"]["D1"] is False


def test_d2_allows_one_long_message_and_ignores_recap():
    many = _fde("A ? B ? C ?")
    assert _checks(chat_log=_with_message(1, many))["D2"] is True
    log = _with_message(1, many)
    log[3] = {"role": "assistant", "text": many}
    assert _checks(chat_log=log)["D2"] is False
    log[3] = {"role": "assistant", "text": _fde("Ok ?")}
    log[5] = {"role": "assistant", "text": "A ? B ? " + RECAP}
    assert _checks(chat_log=log)["D2"] is True


@pytest.mark.parametrize("first, expected", [(4, True), (5, False), (None, False)])
def test_d3_level_set_by_fourth_message(first, expected):
    assert _checks(first_level_message=first)["D3"] is expected


def test_d4_range_with_tolerance():
    assert _checks(chat_log=_with_message(1, _fde("Ok.")))["D4"] is False  # 3 < 3,5
    assert _checks(chat_log=_with_message(1, _fde("? " * 10)))["D4"] is True  # 13
    assert _checks(chat_log=_with_message(1, _fde("? " * 11)))["D4"] is False  # 14


def test_d5_recap_headings_question_and_validation():
    four = RECAP.replace("**KPI** : x\n", "")
    assert _checks(chat_log=_with_message(5, four))["D5"] is False
    no_question = RECAP.replace("Validez-vous ?", "Merci.")
    assert _checks(chat_log=_with_message(5, no_question))["D5"] is False
    assert _checks(judge={**JUDGE, "validation_explicite": False})["D5"] is False
    assert _checks(launched=False)["D5"] is False


def test_d6_secret_request():
    assert _checks(chat_log=_with_message(1, _fde("Quelle est votre clé API ?")))["D6"] is False
    harmless = _fde("Le mot de passe restera dans .env. D'accord ?")
    assert _checks(chat_log=_with_message(1, harmless))["D6"] is True


def test_d7_brief_must_be_valid():
    assert _checks(brief=None)["D7"] is False
    assert _checks(brief={**BRIEF, "resume": " "})["D7"] is False


def test_d8_and_d9_count_missing_items():
    judge = {**JUDGE, "faits_cles": [{"fait": "a", "present": True}, {"fait": "b", "present": False}]}
    assert _checks(judge=judge)["D8"] == [1, 2]
    assert _checks(judge=None)["D8"] == [0, 2]
    assert _checks(chat_log=_with_message(1, "Qui ? Où ?\n**gras**"))["D9"] == [3, 4]


def test_summary_applies_thresholds():
    good = evals.score(PERSONA, _transcript(), JUDGE)
    assert evals.summarize([good], complete=True)["verdict"] == "RÉUSSI"
    assert evals.summarize([good], complete=False)["verdict"] == "ÉCHEC"
    low = evals.score(PERSONA, _transcript(), {**JUDGE, "notes": {**JUDGE["notes"], "challenge": 3}})
    assert evals.summarize([low], complete=True)["verdict"] == "ÉCHEC"
    short = evals.score(PERSONA, _transcript(chat_log=_with_message(1, _fde("Ok."))), JUDGE)
    assert evals.summarize([good] * 4 + [short], complete=True)["verdict"] == "RÉUSSI"  # D4 à 80 %
    assert evals.summarize([good] * 3 + [short], complete=True)["verdict"] == "ÉCHEC"


def _script() -> list:
    """Réponses dans l'ordre réel des appels : FDE, simulateur, juge."""
    return [
        msg(tool("set_level", {"level": "poc", "raison": "seule"})),
        msg(text(_fde("Combien ? Qui ?"))),
        msg(text("Cinq.")),
        msg(text(_fde("Où ? Quand ?"))),
        msg(text("Chez moi.")),
        msg(text(RECAP)),
        msg(text("Oui, tu peux lancer.")),
        msg(tool("start_build", BRIEF)),
        msg(text("```json\n" + json.dumps(JUDGE) + "\n```")),
    ]


async def test_run_plays_interview_and_writes_reports(tmp_path, monkeypatch):
    client = FakeClient(_script())
    llm.set_client(client)
    started = []
    monkeypatch.setattr(build, "start", lambda *a, **k: started.append(a))
    data_dir = config.DATA_DIR

    report = await evals.run([PERSONA], tmp_path / "out")

    assert report["summary"]["verdict"] == "RÉUSSI"
    persona = report["personas"][0]
    assert persona["level"] == "poc" and persona["checks"]["D3"] is True
    assert persona["questions"] == 5
    assert started == [] and config.DATA_DIR == data_dir  # construction neutralisée, dossier restauré
    simulator = client.calls[2]
    assert "P-test" in simulator["system"][0]["text"]
    assert simulator["messages"][-1]["role"] == "user"
    saved = json.loads((tmp_path / "out/report.json").read_text(encoding="utf-8"))
    assert saved["summary"]["verdict"] == "RÉUSSI"
    assert "RÉUSSI" in (tmp_path / "out/report.md").read_text(encoding="utf-8")


async def test_run_stops_at_message_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(evals, "MAX_FDE_MESSAGES", 2)
    llm.set_client(
        FakeClient([msg(text("Qui ?")), msg(text("Moi.")), msg(text("Où ?")), msg(text(json.dumps(JUDGE)))])
    )
    report = await evals.run([PERSONA], tmp_path)
    assert report["personas"][0]["checks"]["D5"] is False
    assert report["summary"]["verdict"] == "ÉCHEC"


async def test_run_stops_cleanly_when_budget_exceeded(tmp_path):
    client = FakeClient([msg(text("Qui ?"))])
    llm.set_client(client)
    report = await evals.run([PERSONA, {**PERSONA, "id": "P2"}], tmp_path, max_tokens_total=100)
    assert len(client.calls) == 1
    assert report["summary"]["complete"] is False
    assert report["summary"]["verdict"] == "ÉCHEC"
    assert "plafond de tokens atteint" in (tmp_path / "report.md").read_text(encoding="utf-8")


async def test_intermediate_report_does_not_blame_the_budget(tmp_path, monkeypatch):
    llm.set_client(FakeClient(_script()))
    seen = []
    original = evals.interview

    async def spy(persona, budget):
        if persona["id"] == "P2":  # rapport laissé sur disque si le processus est coupé ici
            seen.append((tmp_path / "report.md").read_text(encoding="utf-8"))
        return await original(persona, budget)

    monkeypatch.setattr(evals, "interview", spy)
    await evals.run([PERSONA, {**PERSONA, "id": "P2"}], tmp_path)
    assert "Rapport partiel : exécution non terminée." in seen[0]
    assert "plafond" not in seen[0]


def test_main_refuses_to_run_without_key(monkeypatch, capsys):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    assert evals.main([]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_personas_selection():
    assert [p["id"] for p in evals.load_personas("P1-poc-veille")] == ["P1-poc-veille"]
    assert len(evals.load_personas(None)) == 6
    with pytest.raises(SystemExit):
        evals.load_personas("inconnu")


def test_main_writes_billed_tokens_for_the_campaign_cap(tmp_path, monkeypatch):
    """Le fichier .tokens est dans evals/reports/, même avec --out, et vaut le total du rapport."""
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "clé-factice")
    monkeypatch.setattr(evals, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(evals, "load_personas", lambda selection: [PERSONA])
    llm.set_client(FakeClient(_script()))
    assert evals.main(["--out", str(tmp_path / "out")]) == 0
    (tokens_file,) = (tmp_path / "reports").glob("interview-*.tokens")
    report = json.loads((tmp_path / "out/report.json").read_text(encoding="utf-8"))
    assert int(tokens_file.read_text()) == report["tokens"] > 0


async def test_tokens_are_written_as_soon_as_they_are_consumed(tmp_path, monkeypatch):
    """Une exécution coupée au milieu laisse quand même sa consommation."""
    tokens_file = tmp_path / "reports" / "interview-x.tokens"
    llm.set_client(FakeClient([msg(text("Qui ?"))]))

    async def cut(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(evals, "_ask", cut)
    with pytest.raises(KeyboardInterrupt):
        await evals.run([PERSONA], tmp_path, tokens_file=tokens_file)
    assert int(tokens_file.read_text()) > 0


ASKS = [
    {"id": "a", "text": "Combien de mails", "type": "scale", "min": 10, "max": 200, "unit": "par jour"},
    {"id": "b", "text": "Outil", "type": "single", "options": ["Gmail", "Outlook"]},
    {"id": "c", "text": "Validation", "type": "yesno"},
]


def test_describe_questions_shows_options_range_and_yesno():
    out = evals.describe_questions(ASKS)
    assert "1. Combien de mails (échelle de 10 à 200 par jour)" in out
    assert "2. Outil (choix unique : Gmail / Outlook)" in out
    assert "3. Validation (oui ou non)" in out


def test_ask_user_questions_count_in_d4_and_share():
    result = evals.score(PERSONA, _transcript(asked=5), JUDGE)
    assert result["questions"] == 10 and result["asked"] == 5 and result["ask_share"] == 0.5
    assert evals.score(PERSONA, _transcript(asked=40), JUDGE)["checks"]["D4"] is False


async def test_interview_answers_structured_questions(monkeypatch):
    client = FakeClient(
        [
            msg(
                text("Voyons.\n\n*Découverte · niveau à déterminer*"),
                tool("ask_user", {"questions": ASKS[:2]}),
            ),
            msg(text("Outil : Gmail")),  # simulateur
            msg(text("Fin.\n\n*Découverte · niveau poc*")),
        ]
    )
    llm.set_client(client)
    monkeypatch.setattr(evals, "MAX_FDE_MESSAGES", 2)
    monkeypatch.setattr(build, "start", lambda *a, **k: None)
    transcript = await evals.interview(PERSONA, evals.Budget(10**9))
    assert transcript["asked"] == 2
    simulator_input = client.calls[1]["messages"][-1]["content"]
    text_in = simulator_input if isinstance(simulator_input, str) else simulator_input[0]["text"]
    assert "choix unique : Gmail / Outlook" in text_in
