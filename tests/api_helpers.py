"""Outils communs aux tests de l'API."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from app import build, llm
from app.fake_llm import FakeClient, demo_dossier_files, msg, text, tool
from app.main import create_app

BRIEF = json.loads((Path(__file__).parents[1] / "specs/examples/brief-poc.json").read_text(encoding="utf-8"))


@asynccontextmanager
async def api(app=None):
    transport = httpx.ASGITransport(app=app or create_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def script(*items) -> FakeClient:
    fake = FakeClient(list(items))
    llm.set_client(fake)
    return fake


def build_script() -> list:
    writes = [
        tool("write_file", {"path": path, "content": content})
        for path, content in demo_dossier_files("poc").items()
        if path != "docs/brief-valide.json"
    ]
    summary = {"resume": "Prêt.", "a_completer_par_le_client": [], "commandes_deploiement": []}
    return [msg(*writes), msg(tool("finalize", summary)), msg(tool("report_review", {"findings": []}))]


def interview_script() -> list:
    return [msg(text("Quel besoin ?")), msg(tool("start_build", BRIEF)), *build_script()]


async def wait_build(session_id: str) -> None:
    if task := build.tasks.get(session_id):
        await task


async def new_id(client) -> str:
    return (await client.post("/api/sessions")).json()["id"]


async def send(client, session_id: str, content: str = "Bonjour"):
    return await client.post(f"/api/sessions/{session_id}/messages", json={"text": content})
