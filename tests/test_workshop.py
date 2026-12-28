"""Atelier (évolution hors specs) : le fichier en cours d'écriture, diffusé en direct."""

import asyncio
import json

from api_helpers import BRIEF, api, build_script, script

from app import build, llm, storage
from app.fake_llm import FakeClient, msg, text, tool
from app.main import create_app

LONG = "# Titre\n\n" + "Une ligne de démonstration assez longue.\n" * 300


async def test_stream_message_reports_tool_input_as_it_is_written():
    llm.set_client(
        FakeClient([msg(text("Je commence."), tool("write_file", {"path": "a.md", "content": LONG}))])
    )
    texts, steps = [], []
    await llm.stream_message(
        model="m",
        max_tokens=10,
        system=[],
        messages=[],
        tools=[],
        on_text=texts.append,
        on_tool_input=lambda step, name, partial: steps.append((step, name, dict(partial))),
    )
    assert "".join(texts) == "Je commence."
    assert steps[0] == ("start", "write_file", {}) and steps[-1] == ("stop", "write_file", {})
    contents = [p.get("content", "") for s, _, p in steps if s == "delta"]
    assert len(contents) > 10 and contents[-1] == LONG
    assert all(len(a) <= len(b) for a, b in zip(contents, contents[1:], strict=False))
    assert all(p.get("path") == "a.md" for s, _, p in steps if s == "delta")


def _feed(sid: str, path: str, content: str, done: bool = False) -> None:
    build._track_writing(sid, "start", "write_file", {})
    build._track_writing(sid, "delta", "write_file", {"path": path, "content": content})
    if done:
        build._track_writing(sid, "stop", "write_file", {})


def test_live_frames_send_only_new_text_then_done():
    sid = "s-live"
    try:
        _feed(sid, "docs/x.md", "Bonjour")
        sent: dict = {}
        first = build.live_frame(sid, sent)
        assert first == {
            "type": "writing",
            "id": first["id"],
            "path": "docs/x.md",
            "start": 0,
            "text": "Bonjour",
            "append": False,
            "done": False,
        }
        assert build.live_frame(sid, sent) is None  # rien de neuf
        build._track_writing(sid, "delta", "write_file", {"path": "docs/x.md", "content": "Bonjour à tous"})
        assert build.live_frame(sid, sent)["text"] == " à tous"
        build._track_writing(sid, "stop", "write_file", {})
        last = build.live_frame(sid, sent)
        assert last["text"] == "" and last["done"] is True
        assert build.live_frame(sid, sent) is None
        # Une nouvelle connexion repart du début du fichier.
        again = build.live_frame(sid, {})
        assert again["start"] == 0 and again["text"] == "Bonjour à tous" and again["done"] is True
    finally:
        build.live.pop(sid, None)


def test_live_frames_split_long_text_and_follow_next_file():
    sid = "s-long"
    try:
        _feed(sid, "a.md", "x" * (build.MAX_LIVE_CHARS * 2 + 10), done=True)
        sent: dict = {}
        frames = []
        while frame := build.live_frame(sid, sent):
            frames.append(frame)
        assert [len(f["text"]) for f in frames] == [build.MAX_LIVE_CHARS, build.MAX_LIVE_CHARS, 10]
        assert [f["done"] for f in frames] == [False, False, True]
        _feed(sid, "b.py", "print()")
        nxt = build.live_frame(sid, sent)
        assert nxt["path"] == "b.py" and nxt["start"] == 0 and nxt["id"] != frames[0]["id"]
    finally:
        build.live.pop(sid, None)


def test_live_ignores_other_tools_and_unknown_path():
    sid = "s-other"
    build._track_writing(sid, "start", "read_file", {})
    assert sid not in build.live
    build._track_writing(sid, "start", "write_file", {})
    build._track_writing(sid, "delta", "write_file", {"content": "sans chemin encore"})
    assert build.live_frame(sid, {}) is None  # le chemin arrive avant d'afficher
    build._track_writing(sid, "delta", "write_file", {"path": "a.md", "content": "x", "append": True})
    assert build.live_frame(sid, {})["append"] is True
    build.live.pop(sid, None)


async def test_build_tracks_the_file_being_written():
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc")
    storage.save(session)
    writes, finalize, review = build_script()
    writes.content.insert(0, tool("write_file", {"path": "docs/long.md", "content": LONG}))
    seen = []

    def spy(step: str, name: str, partial: dict) -> None:
        seen.append((step, partial.get("path")))
        original(session["id"], step, name, partial)

    original = build._track_writing
    script(writes, finalize, review)
    try:
        build._track_writing = lambda sid, step, name, partial: spy(step, name, partial)
        await build.run_build(session["id"])
    finally:
        build._track_writing = original
        entry = build.live.pop(session["id"], None)
    assert ("start", None) in seen and ("delta", "docs/long.md") in seen
    assert entry is not None and entry["done"] is True  # dernier fichier écrit, terminé
    assert storage.load(session["id"])["phase"] == "done"


async def test_build_events_stream_the_file_being_written():
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc", phase="building")
    build.init_progress(session)
    storage.save(session)
    sid = session["id"]
    app = create_app(ping_seconds=0.05)

    async def write() -> None:
        build._track_writing(sid, "start", "write_file", {})
        for end in range(0, len(LONG) + 500, 500):
            build._track_writing(sid, "delta", "write_file", {"path": "docs/long.md", "content": LONG[:end]})
            await asyncio.sleep(0.02)
        build._track_writing(sid, "stop", "write_file", {})
        await asyncio.sleep(0.4)
        storage.save({**storage.load(sid), "phase": "done"})

    writer = asyncio.create_task(write())
    try:
        async with api(app) as client:
            res = await asyncio.wait_for(client.get(f"/api/sessions/{sid}/build/events"), 10)
        await writer
    finally:
        build.live.pop(sid, None)
    frames = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
    writing = [f for f in frames if f["type"] == "writing"]
    assert len(writing) >= 2
    rebuilt = ""
    for frame in writing:
        assert frame["start"] == len(rebuilt) and frame["path"] == "docs/long.md"
        rebuilt += frame["text"]
    assert rebuilt == LONG and writing[-1]["done"] is True
    assert frames[0]["type"] == "progress" and frames[-1]["state"] == "ready"


def test_write_lost_to_max_tokens_is_dropped_from_the_workshop():
    sid = "s-drop"
    session = {"id": sid, "build_messages": [], "events": []}
    try:
        _feed(sid, "docs/long.md", "Début du fichier")
        before = build.live[sid]["id"]
        sent: dict = {}
        assert build.live_frame(sid, sent)["text"] == "Début du fichier"
        cut = tool("write_file", {"path": "docs/long.md", "content": "Début"})
        tool_uses, note = build._store_reply(session, msg(cut, stop_reason="max_tokens"), before - 1)
        assert tool_uses == [] and note == build.TRUNCATED_NOTE
        frame = build.live_frame(sid, sent)
        assert frame == {"type": "writing", "id": before, "path": "docs/long.md", "dropped": True}
        assert build.live_frame(sid, sent) is None
        assert build.live_frame(sid, {}) is None  # une nouvelle connexion ne le voit jamais
        _feed(sid, "docs/long.md", "# Partie 1", done=False)
        nxt = build.live_frame(sid, sent)
        assert nxt["id"] != before and nxt["text"] == "# Partie 1" and "dropped" not in nxt
    finally:
        build.live.pop(sid, None)
        build._dropped.pop(sid, None)


def test_write_finished_earlier_in_the_reply_is_kept():
    sid = "s-keep"
    session = {"id": sid, "build_messages": [], "events": []}
    try:
        _feed(sid, "docs/ok.md", "Complet")
        before = build.live[sid]["id"] - 1
        done = tool("write_file", {"path": "docs/ok.md", "content": "Complet"})
        cut = tool("finalize", {"summary": "x"})
        tool_uses, note = build._store_reply(session, msg(done, cut, stop_reason="max_tokens"), before)
        assert [t["name"] for t in tool_uses] == ["write_file"] and note == build.TRUNCATED_NOTE
        assert "dropped" not in build.live_frame(sid, {})
    finally:
        build.live.pop(sid, None)
        build._dropped.pop(sid, None)
