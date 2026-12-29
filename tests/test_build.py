import asyncio
import json
from dataclasses import replace
from pathlib import Path

import anthropic
import pytest

from app import blueprints, build, config, discovery, llm, prompts, review, storage, tools
from app.fake_llm import FakeClient, FakeUsage, demo_dossier_files, msg, text, tool

BRIEF = json.loads((Path(__file__).parents[1] / "specs/examples/brief-poc.json").read_text(encoding="utf-8"))
SUMMARY = {
    "resume": "Agent de veille.",
    "a_completer_par_le_client": ["La clé API"],
    "commandes_deploiement": ["docker compose up -d"],
}


def new_building_session():
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc", phase="building")
    target = storage.out_dir(session["id"]) / tools.SERVER_MANAGED
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(BRIEF), encoding="utf-8")
    tools.set_file(session, tools.SERVER_MANAGED, target.stat().st_size)
    storage.save(session)
    return session


def writes():
    return [
        tool("write_file", {"path": path, "content": content})
        for path, content in demo_dossier_files("poc").items()
        if path != tools.SERVER_MANAGED
    ]


CLEAN_REVIEW = msg(tool("report_review", {"findings": []}))


def finalize():
    return tool("finalize", SUMMARY)


def full_script():
    blocks = writes()
    return [msg(*blocks[:3]), msg(*blocks[3:6]), msg(*blocks[6:]), msg(finalize()), CLEAN_REVIEW]


async def run(script, session=None, instruction=None):
    session = session or new_building_session()
    client = FakeClient(script)
    llm.set_client(client)
    await build.run_build(session["id"], instruction)
    return client, storage.load(session["id"])


def event_texts(session, kind):
    return [e["text"] for e in session["events"] if e["type"] == kind]


def assert_alternates(messages):
    roles = [m["role"] for m in messages]
    assert all(a != b for a, b in zip(roles, roles[1:], strict=False))


async def test_full_build():
    client, s = await run(full_script())
    assert (s["phase"], s["error"], s["build_count"]) == ("done", None, 1)
    assert s["summary"] == SUMMARY
    assert s["chat_log"][-1] == {"role": "assistant", "text": build.end_message(SUMMARY)}
    assert event_texts(s, "done") == ["Dossier validé"]
    assert s["build_tokens"] == 5 * 150  # 4 tours et la revue
    assert s["prompt_versions"]["build"] == prompts.version("build-system")
    assert_alternates(s["build_messages"])
    call = client.calls[0]
    assert [c["model"] for c in client.calls] == [config.MODEL_BUILD] * 4 + [config.MODEL_REVIEW]
    assert call["max_tokens"] == config.BUILD_MAX_TOKENS
    assert call["system"][0]["text"] == prompts.load("build-system") + "\n\n" + blueprints.render("poc")
    assert call["tools"] == prompts.tools("build")
    assert call["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in json.dumps(s["build_messages"])
    first = call["messages"][0]["content"][0]["text"]
    assert first.startswith("# Brief validé\n\n```json\n")
    assert "Construis maintenant le dossier complet" in first
    assert "Un dossier existe déjà" not in first


def test_end_message():
    assert build.end_message(SUMMARY) == (
        "**Dossier prêt.**\n\nAgent de veille.\n\n**À compléter par vous :**\n- La clé API\n\n"
        "**Pour déployer :**\n```bash\ndocker compose up -d\n```"
    )
    empty = {"resume": "R", "a_completer_par_le_client": [], "commandes_deploiement": []}
    assert build.end_message(empty) == "**Dossier prêt.**\n\nR"


async def test_finalize_too_early():
    _, s = await run([msg(finalize()), msg(*writes()), msg(finalize()), CLEAN_REVIEW])
    result = s["build_messages"][2]["content"][0]
    assert result["is_error"] is True and "README.md" in result["content"]
    assert event_texts(s, "note")[0].startswith("Validation refusée")
    assert s["phase"] == "done"


async def test_empty_reply_cut_by_max_tokens_says_why():
    """Cas vu en direct : 16 000 tokens, aucun bloc rendu ; « Continue » ne suffisait pas."""
    client, s = await run([msg(stop_reason="max_tokens"), msg(*writes(), finalize()), CLEAN_REVIEW])
    assert client.calls[1]["messages"][-1]["content"][0]["text"] == build.TRUNCATED_NOTE
    assert s["phase"] == "done"


async def test_message_without_tool():
    client, s = await run([msg(text("Je\nréfléchis")), msg(*writes(), finalize()), CLEAN_REVIEW])
    assert client.calls[1]["messages"][-1]["content"][0]["text"] == build.CONTINUE_NOTE
    assert event_texts(s, "note") == ["Je réfléchis"]
    assert s["phase"] == "done"


async def test_truncated_write():
    cut = tool("write_file", {"path": "coupe.md", "content": "x"}, id="cut")
    kept = tool("list_files", {}, id="kept")
    script = [
        msg(kept, cut, stop_reason="max_tokens"),
        msg(tool("write_file", {"path": "seul.md"}), stop_reason="max_tokens"),
        msg(*writes(), finalize()),
        CLEAN_REVIEW,
    ]
    client, s = await run(script)
    after_results = s["build_messages"][2]["content"]
    assert [b["type"] for b in after_results] == ["tool_result", "text"]
    assert after_results[0]["tool_use_id"] == "kept"
    assert after_results[1]["text"] == build.TRUNCATED_NOTE
    assert s["build_messages"][3]["content"] == [{"type": "text", "text": build.EMPTY_REPLY}]
    assert s["build_messages"][4]["content"] == [{"type": "text", "text": build.TRUNCATED_NOTE}]
    assert "coupe.md" not in [f["path"] for f in s["files"]]
    assert s["phase"] == "done"


async def test_max_turns(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TURNS", 2)
    client, s = await run([msg(text("a")), msg(text("b")), msg(text("c"))])
    assert len(client.calls) == 2
    assert (s["phase"], s["error"]) == (
        "error",
        "Nombre maximal de tours atteint. Cliquez sur « Reprendre » pour continuer.",
    )


async def test_token_budget(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 200)
    client, s = await run([msg(text("a")), msg(text("b")), msg(text("c"))])
    assert len(client.calls) == 2
    assert (s["phase"], s["error"]) == (
        "error",
        "Budget de tokens de la construction atteint. "
        "Cliquez sur « Reprendre » pour continuer, ou augmentez MAX_BUILD_TOKENS_TOTAL.",
    )


async def test_client_exception():
    exc = anthropic.APIConnectionError(request=None)
    _, s = await run([exc])
    assert (s["phase"], s["error"]) == ("error", llm.user_message(exc, "MODEL_BUILD et MODEL_REVIEW"))
    assert event_texts(s, "error") == [s["error"]]


async def test_resume_after_cut():
    session = new_building_session()
    session.update(phase="error", error="x", build_tokens=999_999)
    session["build_messages"] = [
        {"role": "user", "content": [{"type": "text", "text": "lancement"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "orphan", "name": "x", "input": {}}]},
    ]
    storage.save(session)
    client, s = await run([msg(*writes(), finalize()), CLEAN_REVIEW], session)
    assert [m["role"] for m in client.calls[0]["messages"]] == ["user"]
    assert "orphan" not in json.dumps(s["build_messages"])
    assert (s["phase"], s["error"], s["build_tokens"]) == ("done", None, 2 * 150)


async def test_modification():
    _, done = await run(full_script())
    size = len(done["build_messages"])
    client, s = await run([msg(finalize()), CLEAN_REVIEW], done, "Ajoute un canal")
    sent = client.calls[0]["messages"]
    assert len(sent) == size
    assert sent[-1]["content"][0]["type"] == "tool_result"
    assert sent[-1]["content"][-1]["text"].startswith(
        "Demande de modification du client : Ajoute un canal\nMets à jour les fichiers concernés"
    )
    assert {"role": "user", "text": "Ajoute un canal"} in s["chat_log"]
    assert "Modification demandée" in event_texts(s, "build")
    assert (s["phase"], s["build_count"]) == ("done", 2)


def test_compact(monkeypatch):
    monkeypatch.setattr(config, "COMPACT_CHARS", 100)
    messages = [{"role": "user", "content": [{"type": "text", "text": "L" * 5000}]}]
    for n in range(8):
        args = {"path": f"f{n}.md", "content": "c" * 500}
        use = {"type": "tool_use", "id": str(n), "name": "write_file", "input": args}
        result = {"type": "tool_result", "tool_use_id": str(n), "content": "r" * 3000}
        messages.append({"role": "assistant", "content": [use]})
        messages.append({"role": "user", "content": [result]})
    before = json.loads(json.dumps(messages))
    assert build.compact(messages) is True
    assert messages[0] == before[0] and messages[-8:] == before[-8:]
    assert messages[1]["content"][0]["input"]["content"] == (
        "[compacté] 500 caractères écrits dans f0.md — utilise read_file pour relire."
    )
    assert messages[2]["content"][0]["content"] == build.COMPACTED_RESULT
    once = json.loads(json.dumps(messages))
    assert build.compact(messages) is False and messages == once
    monkeypatch.setattr(config, "COMPACT_CHARS", 10**9)
    assert build.compact(before) is False


async def test_relaunch_with_existing_files():
    session = new_building_session()
    tools.execute(session, "write_file", {"path": "ancien.md", "content": "abc"})
    storage.save(session)
    client, _ = await run([msg(*writes(), finalize()), CLEAN_REVIEW], session)
    first = client.calls[0]["messages"][0]["content"][0]["text"]
    assert "Un dossier existe déjà" in first and "ancien.md  3" in first
    assert "Construis maintenant" not in first


class BlockingClient(FakeClient):
    """Faux client dont les appels attendent l'ouverture de la barrière."""

    def __init__(self, script):
        super().__init__(script)
        self.gate = asyncio.Event()
        self.entered = asyncio.Event()
        stream = self.messages.stream

        def gated(**kwargs):
            class Gate:
                async def __aenter__(_):
                    self.entered.set()
                    await self.gate.wait()
                    self.context = stream(**kwargs)
                    return await self.context.__aenter__()

                async def __aexit__(_, *exc):
                    return await self.context.__aexit__(*exc)

            return Gate()

        self.messages.stream = gated


async def test_queue(monkeypatch):
    monkeypatch.setattr(config, "MAX_CONCURRENT_BUILDS", 1)
    first, second = new_building_session(), new_building_session()
    client = BlockingClient([msg(*writes(), finalize()), CLEAN_REVIEW] * 2)
    llm.set_client(client)
    build.start(first["id"])
    build.start(second["id"])
    pending = list(build.tasks.values())
    await client.entered.wait()
    await asyncio.sleep(0)
    waiting = storage.load(second["id"])
    assert event_texts(waiting, "build") == ["En file d'attente (constructions simultanées : 1)"]
    assert waiting["build_count"] == 0
    client.gate.set()
    await asyncio.gather(*pending)
    assert [storage.load(s["id"])["phase"] for s in (first, second)] == ["done", "done"]
    assert build.tasks == {}


async def test_cancel_and_conflict():
    session = new_building_session()
    client = BlockingClient([])
    llm.set_client(client)
    build.start(session["id"])
    task = build.tasks[session["id"]]
    with pytest.raises(build.BuildConflict):
        build.start(session["id"])
    await client.entered.wait()
    before = storage.load(session["id"])
    await build.cancel(session["id"])
    assert task.cancelled()
    assert storage.load(session["id"]) == before
    assert before["phase"] == "building"
    await asyncio.sleep(0)
    assert build.tasks == {}
    await build.cancel(session["id"])  # sans tâche : sans effet


async def test_progress_tracks_turns_and_last_file(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TURNS", 12)
    _, session = await run(full_script())
    progress = build.progress_view(session)
    assert progress["state"] == "ready"
    assert progress["turn"] == 4
    assert progress["max_turns"] == 12
    assert progress["files_written"] == len(session["files"])
    assert progress["files_expected"] == blueprints.expected_files("poc") >= 25
    assert progress["last_file"] == list(demo_dossier_files("poc"))[-1]
    assert progress["last_activity_at"] >= progress["started_at"]
    assert not {"messages", "build_messages", "brief"} & set(progress)


async def test_progress_state_error_when_turns_exhausted(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TURNS", 1)
    _, session = await run(full_script())
    assert build.progress_view(session)["state"] == "error"
    assert build.progress_view(storage.new_session()) is None


async def test_fake_client_fixes_unhardened_compose():
    session = new_building_session()
    session["level"] = "equipe"
    storage.save(session)
    files = {p: c for p, c in demo_dossier_files("equipe").items() if p != tools.SERVER_MANAGED}
    soft = dict(files, **{"docker-compose.yml": "services:\n  app:\n    build: .\n"})
    first = [tool("write_file", {"path": p, "content": c}) for p, c in soft.items()]
    fix = tool("write_file", {"path": "docker-compose.yml", "content": files["docker-compose.yml"]})
    _, s = await run([msg(*first, finalize()), msg(fix, finalize()), CLEAN_REVIEW], session)
    blocks = s["build_messages"][2]["content"]
    result = next(b for b in blocks if b["type"] == "tool_result" and b["is_error"])
    assert "durcissement manquant" in result["content"]
    assert s["phase"] == "done"


BLOCKER = {
    "severity": "blocking",
    "perspective": "attaquant",
    "point": 3,
    "file": "app/runner.py",
    "description": "Le jeton du modèle est lisible par le bac à sable.",
    "fix": "Utiliser un relais d'authentification.",
}


async def equipe_session():
    session = new_building_session()
    session["level"] = "equipe"
    storage.save(session)
    files = {p: c for p, c in demo_dossier_files("equipe").items() if p != tools.SERVER_MANAGED}
    return session, [tool("write_file", {"path": p, "content": c}) for p, c in files.items()]


async def test_review_blocking_finding_then_fix_then_done():
    session, writes_ = await equipe_session()
    fix = tool("write_file", {"path": "app/fix.py", "content": '"""Relais."""\n'})
    script = [
        msg(*writes_, finalize()),
        msg(tool("report_review", {"findings": [BLOCKER]})),
        msg(fix, finalize()),
        CLEAN_REVIEW,
    ]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 4
    assert client.calls[1]["tools"][0]["name"] == "report_review"
    assert_alternates(s["build_messages"])
    feedback = s["build_messages"][2]["content"]
    assert feedback[0]["type"] == "tool_result" and "la revue a refusé" in feedback[-1]["text"].lower()
    assert "relais d'authentification" in feedback[-1]["text"]
    assert "Relecture critique…" in event_texts(s, "build")
    assert "docs/revue-adverse.md" in [f["path"] for f in s["files"]]
    report = (storage.out_dir(s["id"]) / "docs/revue-adverse.md").read_text(encoding="utf-8")
    assert "Tour 1" in report and "Tour 2" in report and "bloquants subsistent" not in report
    assert s["build_progress"]["review"] is None
    assert s["build_tokens"] > 0


async def test_review_disabled_keeps_behaviour(monkeypatch):
    monkeypatch.setattr(config, "ADVERSARIAL_REVIEW", "off")
    session, writes_ = await equipe_session()
    client, s = await run([msg(*writes_, finalize())], session)
    assert s["phase"] == "done" and len(client.calls) == 1
    assert "docs/revue-adverse.md" not in [f["path"] for f in s["files"]]


@pytest.mark.parametrize("level", discovery.LEVELS)
async def test_review_reads_brief_and_dossier_at_every_level(level):
    session = new_building_session()
    session["level"] = level
    storage.save(session)
    files = {p: c for p, c in demo_dossier_files(level).items() if p != tools.SERVER_MANAGED}
    writes_ = [tool("write_file", {"path": p, "content": c}) for p, c in files.items()]
    client, s = await run([msg(*writes_, finalize()), CLEAN_REVIEW], session)
    assert s["phase"] == "done" and len(client.calls) == 2
    sent = client.calls[1]["messages"][0]["content"][0]["text"]
    assert sent.startswith(f"Niveau : {level}\n")
    assert BRIEF["cas_exemples"][0]["comportement_attendu"] in sent
    assert "=== app/agent.py ===" in sent and "Aucun constat" in review_report(s)


async def test_review_business_finding_is_sent_back_and_reported():
    missed = dict(
        BLOCKER,
        perspective="metier",
        point=12,
        file="app/guardrails.py",
        description="Une nouveauté détectée peut être passée sous silence.",
        fix="Refuser « rien de nouveau » quand le code a détecté une nouveauté.",
    )
    blocked = msg(tool("report_review", {"findings": [missed]}))
    client, s = await run([msg(*writes(), finalize()), blocked, msg(finalize()), CLEAN_REVIEW])
    assert s["phase"] == "done" and len(client.calls) == 4
    assert "(point 12, metier) [app/guardrails.py]" in s["build_messages"][2]["content"][-1]["text"]
    assert "**blocking** · metier · point 12" in review_report(s)


def test_review_grid_matches_tool_and_prompt():
    [schema] = prompts.tools("review")
    fields = schema["input_schema"]["properties"]["findings"]["items"]["properties"]
    assert tuple(fields["perspective"]["enum"]) == review.PERSPECTIVES
    assert fields["point"]["maximum"] == review.MAX_POINT
    prompt = prompts.load("review-adversarial")
    grid = prompt[prompt.index("## Grille") : prompt.index("## Règles")]
    points = [int(line.split(".")[0]) for line in grid.splitlines() if line[:1].isdigit()]
    assert points == list(range(1, review.MAX_POINT + 1))
    assert all(f"`{name}`" in prompt for name in review.PERSPECTIVES)


async def test_review_rounds_are_capped(monkeypatch):
    monkeypatch.setattr(config, "REVIEW_MAX_ROUNDS", 1)
    session, writes_ = await equipe_session()
    blocked = msg(tool("report_review", {"findings": [BLOCKER]}))
    script = [msg(*writes_, finalize()), blocked, msg(finalize()), blocked]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 4
    report = (storage.out_dir(s["id"]) / "docs/revue-adverse.md").read_text(encoding="utf-8")
    assert "bloquants subsistent" in report


@pytest.mark.parametrize(("level", "corrections"), [("poc", 1), ("equipe", 2), ("production", 2)])
async def test_review_corrections_by_level(level, corrections):
    session = new_building_session()
    session["level"] = level
    storage.save(session)
    files = {p: c for p, c in demo_dossier_files(level).items() if p != tools.SERVER_MANAGED}
    writes_ = [tool("write_file", {"path": p, "content": c}) for p, c in files.items()]
    blocked = msg(tool("report_review", {"findings": [BLOCKER]}))
    script = [msg(*writes_, finalize()), blocked, *[msg(finalize()), blocked] * corrections]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 2 + 2 * corrections
    assert "bloquants subsistent" in review_report(s)
    left = "Livré avec 1 point(s) bloquant(s) à traiter : voir docs/revue-adverse.md"
    assert event_texts(s, "note").count(left) == 1


def test_review_zero_corrections_applies_to_poc(monkeypatch):
    monkeypatch.setattr(config, "REVIEW_MAX_ROUNDS", 0)
    assert review.max_corrections("poc") == 0


async def test_review_warning_only_does_not_block():
    session, writes_ = await equipe_session()
    warn = dict(BLOCKER, severity="warning")
    client, s = await run(
        [msg(*writes_, finalize()), msg(tool("report_review", {"findings": [warn]}))], session
    )
    assert s["phase"] == "done" and len(client.calls) == 2


def review_report(session):
    return (storage.out_dir(session["id"]) / "docs/revue-adverse.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "reply",
    [
        msg(text("Le dossier me paraît correct.")),
        msg(tool("report_review", {})),
        msg(tool("report_review", {"findings": "aucun"})),
        msg(tool("report_review", {"findings": [{"severity": "blocking"}]})),
        msg(tool("report_review", {"findings": []}), stop_reason="max_tokens"),
    ],
    ids=["texte", "input-vide", "pas-une-liste", "constats-illisibles", "coupee"],
)
async def test_review_unusable_reply_is_retried_then_reported(reply):
    session, writes_ = await equipe_session()
    client, s = await run([msg(*writes_, finalize()), reply, reply], session)
    assert s["phase"] == "done" and len(client.calls) == 3
    report = review_report(s)
    assert "n'a pas abouti" in report and "Aucun constat" not in report
    assert any("n'a pas abouti" in t for t in event_texts(s, "note"))


async def test_review_retry_succeeds():
    session, writes_ = await equipe_session()
    script = [msg(*writes_, finalize()), msg(tool("report_review", {})), CLEAN_REVIEW]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 3
    assert "Aucun constat" in review_report(s) and "n'a pas abouti" not in review_report(s)


def costly(message, tokens):
    return replace(message, usage=FakeUsage(input_tokens=tokens))


async def test_review_skipped_for_budget_is_reported(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 10_000)
    session, writes_ = await equipe_session()
    client, s = await run([costly(msg(*writes_, finalize()), 20_000)], session)
    assert s["phase"] == "done" and len(client.calls) == 1
    assert "La revue n'a pas eu lieu faute de budget" in review_report(s)
    assert any("faute de budget" in t for t in event_texts(s, "note"))


async def test_review_fix_not_reread_for_budget_is_reported(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 10_000)
    session, writes_ = await equipe_session()
    script = [
        msg(*writes_, finalize()),
        msg(tool("report_review", {"findings": [BLOCKER]})),
        costly(msg(finalize()), 20_000),
    ]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 3
    report = review_report(s)
    assert "Tour 1" in report and "corrections n'ont pas été relues faute de budget" in report
    assert any("faute de budget" in t for t in event_texts(s, "note"))


async def test_review_blocking_over_budget_still_delivers(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 10_000)
    session, writes_ = await equipe_session()
    script = [
        msg(*writes_, finalize()),
        costly(msg(tool("report_review", {"findings": [BLOCKER]})), 20_000),
    ]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 2
    report = review_report(s)
    assert BLOCKER["description"] in report
    assert "constats bloquants subsistent faute de budget" in report
    assert any("subsistent faute de budget" in t for t in event_texts(s, "note"))


async def test_review_fix_out_of_budget_delivers_valid_dossier(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 10_000)
    session, writes_ = await equipe_session()
    fix = tool("write_file", {"path": "app/fix.py", "content": '"""Relais."""\n'})
    script = [
        msg(*writes_, finalize()),
        msg(tool("report_review", {"findings": [BLOCKER]})),
        costly(msg(fix), 20_000),
    ]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 3
    assert "corrections demandées par la revue n'ont pas été terminées" in review_report(s)
    assert any("n'ont pas été terminées" in t for t in event_texts(s, "note"))


async def test_review_fix_out_of_turns_delivers_valid_dossier(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TURNS", 2)
    session, writes_ = await equipe_session()
    fix = tool("write_file", {"path": "app/fix.py", "content": '"""Relais."""\n'})
    script = [msg(*writes_, finalize()), msg(tool("report_review", {"findings": [BLOCKER]})), msg(fix)]
    client, s = await run(script, session)
    assert s["phase"] == "done" and len(client.calls) == 3
    assert "bloquants subsistent" in review_report(s)


async def test_review_fix_breaking_dossier_out_of_budget_fails(monkeypatch):
    monkeypatch.setattr(config, "MAX_BUILD_TOKENS_TOTAL", 10_000)
    session, writes_ = await equipe_session()
    broken = tool("delete_file", {"path": "README.md"})
    script = [
        msg(*writes_, finalize()),
        msg(tool("report_review", {"findings": [BLOCKER]})),
        costly(msg(broken), 20_000),
    ]
    client, s = await run(script, session)
    assert s["phase"] == "error" and s["error"] == build.BUDGET_ERROR
