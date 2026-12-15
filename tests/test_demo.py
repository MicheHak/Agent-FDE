"""Mode démonstration : parcours complet par l'API, sans clé ni script."""

import time

import pytest
from fastapi.testclient import TestClient

from app import config, fake_llm
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "FDE_FAKE_LLM", "1")
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "")
    monkeypatch.setattr(fake_llm, "_BUILD_DELAY", 0)
    monkeypatch.setattr(fake_llm, "_CHAT_DELAY", 0)
    monkeypatch.setattr(fake_llm, "_WRITE_DELAY", 0)
    with TestClient(create_app()) as test_client:
        yield test_client


def _wait_done(client, session_id: str) -> dict:
    for _ in range(200):
        view = client.get(f"/api/sessions/{session_id}").json()
        if view["phase"] != "building":
            return view
        time.sleep(0.02)
    raise AssertionError("construction jamais terminée")


def test_demo_interview_build_and_modification(client):
    session_id = client.post("/api/sessions").json()["id"]
    url = f"/api/sessions/{session_id}/messages"

    first = client.post(url, json={"text": "Je veux une veille"}).text
    assert '"level": "poc"' in first and "build_started" not in first
    second = client.post(url, json={"text": "Une personne, le web"}).text
    assert "build_started" not in second
    assert "build_started" in client.post(url, json={"text": "Je valide"}).text

    view = _wait_done(client, session_id)
    assert view["phase"] == "done", view["error"]
    assert view["level_reason"] == "Démonstration"
    ending = view["chat"][-1]["text"]
    assert ending.startswith("**Dossier prêt.**")
    assert "**À compléter par vous :**" in ending and "docker compose up -d --build" in ending
    paths = {f["path"] for f in view["files"]}
    assert set(fake_llm.demo_dossier_files("poc")) <= paths
    assert "CHANGELOG.md" not in paths

    assert client.post(url, json={"text": "Ajoute un canal"}).status_code == 202
    view = _wait_done(client, session_id)
    assert view["phase"] == "done", view["error"]
    assert "CHANGELOG.md" in {f["path"] for f in view["files"]}


def test_demo_emits_ask_and_session_exposes_it(client):
    session_id = client.post("/api/sessions").json()["id"]
    url = f"/api/sessions/{session_id}/messages"
    first = client.post(url, json={"text": "Je veux une veille"}).text
    assert '"type": "ask"' in first
    view = client.get(f"/api/sessions/{session_id}").json()
    assert [q["type"] for q in view["ask"]] == ["single", "scale"]
    client.post(url, json={"text": "Chaque jour, 5"})
    assert client.get(f"/api/sessions/{session_id}").json()["ask"] is None
