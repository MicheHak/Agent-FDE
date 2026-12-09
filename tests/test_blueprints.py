import pytest

from app import blueprints


@pytest.mark.parametrize(("level", "count"), [("poc", 26), ("equipe", 33), ("production", 41)])
def test_required_files(level, count):
    files = blueprints.required_files(level)
    assert len(files) == len(set(files)) == count
    assert files[0] == "README.md"


def test_required_files_are_inherited_in_order():
    production = blueprints.required_files("production")
    assert production[:33] == blueprints.required_files("equipe")
    assert production[:26] == blueprints.required_files("poc")


def test_limits():
    assert blueprints.limits("poc") == {"min_eval_cases": 10, "min_redteam_cases": 0}
    assert blueprints.limits("production") == {"min_eval_cases": 30, "min_redteam_cases": 15}


def test_load_is_cached():
    assert blueprints.load() is blueprints.load()


def test_render_poc_exact_format():
    text = blueprints.render("poc")
    first = blueprints.load()["levels"]["poc"]["files"][0]["description"]
    assert text.startswith(f"### Fichiers obligatoires — niveau POC\n\n- `README.md` — {first}\n- `")
    assert text.endswith("\n\nMinimum de cas dans evals/dataset.jsonl : 10.")
    assert "redteam.jsonl : " not in text


def test_render_production():
    text = blueprints.render("production")
    titles = [line for line in text.splitlines() if line.startswith("### ")]
    assert titles == [f"### Fichiers obligatoires — niveau {n}" for n in ("POC", "Équipe", "Production")]
    assert "Minimum de cas dans evals/redteam.jsonl : 15." in text
    # Les minimums sont ceux du niveau demandé, jamais ceux des niveaux hérités.
    assert "dataset.jsonl : 10." not in text and "dataset.jsonl : 30." in text
    assert sum(line.startswith("- `") for line in text.splitlines()) == 41


def test_expected_files_per_level(monkeypatch):
    levels = blueprints.load()["levels"]
    assert [levels[n]["expected_files"] for n in ("poc", "equipe", "production")] == [25, 50, 70]
    assert blueprints.expected_files("equipe") == 50
    for level in ("poc", "equipe", "production"):
        assert blueprints.expected_files(level) >= len(blueprints.required_files(level))
    monkeypatch.setitem(blueprints.load()["levels"]["poc"], "expected_files", 1)
    assert blueprints.expected_files("poc") == len(blueprints.required_files("poc"))
