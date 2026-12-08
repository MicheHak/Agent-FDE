import json
import time
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from app import config, storage

RESOURCES = Path(config.__file__).parent / "resources"
INTERRUPTED = "Construction interrompue (redémarrage du serveur). Cliquez sur « Reprendre »."


def _saved(**fields):
    session = storage.new_session()
    session.update(fields)
    storage.save(session)
    return session


def _age(session, days):
    """Vieillit la session sur disque (save() rafraîchit updated_at)."""
    path = config.DATA_DIR / "sessions" / session["id"] / "session.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["updated_at"] = time.time() - days * 86400
    path.write_text(json.dumps(data), encoding="utf-8")


def test_roundtrip():
    session = _saved(title="Été")
    assert storage.load(session["id"]) == session
    assert storage.out_dir(session["id"]) == config.DATA_DIR / "sessions" / session["id"] / "output"


def test_new_session_matches_schema():
    schemas = [json.loads((RESOURCES / n).read_text()) for n in ("session.schema.json", "brief.schema.json")]
    registry = Registry().with_resources(
        (n, Resource.from_contents(s))
        for n, s in zip(("session.schema.json", "brief.schema.json"), schemas, strict=True)
    )
    session = storage.new_session()
    Draft202012Validator(schemas[0], registry=registry).validate(session)
    assert (session["title"], session["phase"]) == ("Nouveau projet", "discovery")


def test_save_leaves_no_tmp_and_refreshes_updated_at():
    session = storage.new_session()
    session["updated_at"] = 0
    storage.save(session)
    assert session["updated_at"] > 0
    assert list(config.DATA_DIR.rglob("*.tmp")) == []


def test_load_completes_missing_fields():
    session = _saved()
    path = config.DATA_DIR / "sessions" / session["id"] / "session.json"
    path.write_text(json.dumps({"id": session["id"], "usage": {"input_tokens": 5}}))
    loaded = storage.load(session["id"])
    assert loaded["phase"] == "discovery"
    assert loaded["events"] == []
    assert loaded["usage"]["input_tokens"] == 5
    assert loaded["usage"]["output_tokens"] == 0


@pytest.mark.parametrize("bad", ["../x", "ABC", "", "abcdefabcdef\n", "ABCDEFABCDEF"])
def test_invalid_ids(bad):
    assert storage.load(bad) is None
    assert storage.delete(bad) is False
    with pytest.raises(ValueError):
        storage.out_dir(bad)


def test_unknown_or_corrupt_session():
    assert storage.load("0" * 12) is None
    session = _saved()
    (config.DATA_DIR / "sessions" / session["id"] / "session.json").write_text("{")
    assert storage.load(session["id"]) is None
    assert storage.list_sessions() == []


def test_delete():
    session = _saved()
    assert storage.delete(session["id"]) is True
    assert storage.load(session["id"]) is None
    assert storage.delete(session["id"]) is False


def test_list_sessions_sorted_by_update():
    assert storage.list_sessions() == []
    old, recent, middle = _saved(), _saved(), _saved()
    _age(old, 3)
    _age(middle, 2)
    assert [s["id"] for s in storage.list_sessions()] == [recent["id"], middle["id"], old["id"]]


def test_add_event_keeps_last_300():
    session = storage.new_session()
    for i in range(305):
        storage.add_event(session, "note", str(i))
    assert len(session["events"]) == 300
    assert session["events"][0]["text"] == "5"
    assert session["events"][-1]["type"] == "note"


def test_recover_interrupted():
    building, done = _saved(phase="building"), _saved(phase="done")
    assert storage.recover_interrupted() == 1
    loaded = storage.load(building["id"])
    assert (loaded["phase"], loaded["error"]) == ("error", INTERRUPTED)
    assert loaded["events"][-1]["type"] == "error"
    assert storage.load(done["id"])["phase"] == "done"


def test_purge_older_than():
    old, recent, building = _saved(), _saved(), _saved(phase="building")
    _age(old, 10)
    _age(building, 10)
    assert storage.purge_older_than(0) == 0
    assert storage.purge_older_than(7) == 1
    assert {s["id"] for s in storage.list_sessions()} == {recent["id"], building["id"]}
