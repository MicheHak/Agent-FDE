import pytest

from app import config, storage, tools


@pytest.fixture
def session():
    return storage.new_session()


@pytest.fixture
def out(session):
    return storage.out_dir(session["id"])


def run(session, name, **kwargs):
    return tools.execute(session, name, kwargs)


def write(session, path, content, **kwargs):
    return run(session, "write_file", path=path, content=content, **kwargs)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("docs/a.md", "docs/a.md"),
        ("./docs/a.md", "docs/a.md"),
        ("././a.md", "a.md"),
        (".env.example", ".env.example"),
        (".github/workflows/ci.yml", ".github/workflows/ci.yml"),
        ("a\\b.md", "a/b.md"),
        ("a" * 200, "a" * 200),
    ],
)
def test_safe_rel_path_accepts(path, expected, out):
    assert tools.safe_rel_path(path, out) == expected


@pytest.mark.parametrize(
    "path",
    [
        "",
        "   ",
        "/etc/passwd",
        "C:/x",
        "../x",
        "a/../b",
        "a//b",
        "a/./b",
        ".env",
        "config/.env",
        ".env.local",
        "a" * 201,
        "a\x00b",
        "a\x7fb",
        None,
        12,
    ],
)
def test_safe_rel_path_rejects(path, out):
    with pytest.raises(ValueError):
        tools.safe_rel_path(path, out)


def test_symlink_outside_output_is_rejected(session, out, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    out.mkdir(parents=True)
    (out / "link").symlink_to(outside)
    with pytest.raises(ValueError):
        tools.safe_rel_path("link/secret.txt", out)
    for name in ("read_file", "delete_file"):
        text, is_error, _ = run(session, name, path="link/secret.txt")
        assert is_error and "secret\n" not in text
    assert write(session, "link/new.txt", "x")[1]
    assert sorted(p.name for p in outside.iterdir()) == ["secret.txt"]


def test_write_then_read(session, out):
    assert write(session, "./docs/a.md", "é\r\nb\n") == (
        "OK — docs/a.md (5 octets)",
        False,
        False,
    )
    assert (out / "docs/a.md").read_bytes() == "é\nb\n".encode()
    assert run(session, "read_file", path="docs/a.md") == ("é\nb\n", False, False)


def test_append_and_events(session):
    write(session, "a.md", "x" * 512)
    write(session, "a.md", "y" * 3686, append=True)
    assert run(session, "read_file", path="a.md")[0] == "x" * 512 + "y" * 3686
    assert [(e["type"], e["text"]) for e in session["events"]] == [
        ("file", "Écrit a.md (512 o)"),
        ("file", "Complété a.md (4,1 Ko)"),
    ]


def test_files_sorted_with_exact_sizes(session):
    write(session, "b.md", "é")
    write(session, "a/z.md", "abc")
    write(session, "b.md", "éé")
    assert session["files"] == [{"path": "a/z.md", "bytes": 3}, {"path": "b.md", "bytes": 4}]
    assert run(session, "list_files") == ("a/z.md  3\nb.md  4", False, False)


def test_list_files_empty(session):
    assert run(session, "list_files") == ("(aucun fichier)", False, False)


def test_max_files(session, out, monkeypatch):
    monkeypatch.setattr(config, "MAX_FILES", 2)
    write(session, "a", "1")
    write(session, "b", "1")
    assert write(session, "c", "1") == ("Nombre maximal de fichiers atteint (2).", True, False)
    assert not (out / "c").exists()
    assert not write(session, "a", "22")[1]  # réécrire un fichier existant reste permis


def test_max_file_bytes(session, out, monkeypatch):
    monkeypatch.setattr(config, "MAX_FILE_BYTES", 10)
    text, is_error, _ = write(session, "a", "é" * 6)
    assert is_error
    assert text == "Fichier trop gros (12 octets, maximum 10) : découpe-le en modules."
    assert not (out / "a").exists()
    assert not write(session, "a", "123456")[1]
    assert write(session, "a", "123456", append=True)[1]
    assert (out / "a").read_text() == "123456"
    assert session["files"] == [{"path": "a", "bytes": 6}]
    assert not write(session, "a", "7890", append=True)[1]


@pytest.mark.parametrize("path", ["docs/brief-valide.json", "./docs\\brief-valide.json"])
def test_brief_is_server_managed(session, out, path):
    brief = out / "docs/brief-valide.json"
    brief.parent.mkdir(parents=True)
    brief.write_text("{}")
    expected = ("Ce fichier est géré par le serveur.", True, False)
    assert write(session, path, "x") == expected
    assert run(session, "delete_file", path=path) == expected
    assert brief.read_text() == "{}"


def test_read_file_truncated(session):
    write(session, "a", "x" * 60_000)
    assert run(session, "read_file", path="a")[0] == "x" * 60_000
    write(session, "a", "y", append=True)
    text = run(session, "read_file", path="a")[0]
    assert text == "x" * 60_000 + "\n[… tronqué, 60001 caractères au total]"


def test_delete_file(session, out):
    write(session, "a", "1")
    write(session, "b", "1")
    assert not run(session, "delete_file", path="./a")[1]
    assert not (out / "a").exists()
    assert session["files"] == [{"path": "b", "bytes": 1}]


@pytest.mark.parametrize("name", ["read_file", "delete_file"])
def test_missing_file(session, name):
    assert run(session, name, path="x.md") == ("Fichier introuvable : x.md", True, False)


def test_unknown_tool(session):
    assert run(session, "rm_rf") == ("Outil inconnu : rm_rf", True, False)


@pytest.mark.parametrize(
    "tool_input",
    [{}, {"path": "a"}, {"path": "a", "content": 3}, {"path": "../a", "content": ""}, None],
)
def test_execute_never_raises(session, tool_input):
    text, is_error, done = tools.execute(session, "write_file", tool_input)
    assert text and is_error and not done


def test_os_error_does_not_leak_server_path(session, data_dir):
    write(session, "a", "1")
    text, is_error, _ = write(session, "a/b", "1")
    assert is_error and str(data_dir) not in text
