import copy
import json
from pathlib import Path

import pytest

from app import discovery

EXAMPLES = Path(__file__).parents[1] / "specs" / "examples"
LEVELS = ["poc", "equipe", "production"]


def example(level):
    return json.loads((EXAMPLES / f"brief-{level}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("level", LEVELS)
def test_examples_are_valid(level):
    assert discovery.validate_brief(example(level)) == []


@pytest.mark.parametrize("name", ["project_name", "titre", "resume", "probleme"])
def test_b1_blank_field(name):
    brief = {**example("poc"), name: "  \n "}
    assert discovery.validate_brief(brief) == [f"Le champ {name} est vide."]


@pytest.mark.parametrize(("level", "count", "minimum"), [("equipe", 2, 3), ("production", 2, 3)])
def test_b2_not_enough_cases(level, count, minimum):
    brief = example(level)
    brief["cas_exemples"] = brief["cas_exemples"][:count]
    assert discovery.validate_brief(brief) == [
        f"Il faut au moins {minimum} cas_exemples pour le niveau {level} (reçu : {count})."
    ]


def test_b2_poc_reported_with_schema_error():
    brief = example("poc")
    brief["cas_exemples"] = brief["cas_exemples"][:1]
    errors = discovery.validate_brief(brief)
    assert "Il faut au moins 2 cas_exemples pour le niveau poc (reçu : 1)." in errors
    assert errors[0].startswith("cas_exemples : ")


@pytest.mark.parametrize("name", ["conformite", "exploitation"])
def test_b3_production_fields(name):
    brief = {**example("production"), name: " "}
    assert discovery.validate_brief(brief) == [
        "Le niveau production exige les champs conformite et exploitation."
    ]


def test_b4_irreversible_without_validation():
    brief = copy.deepcopy(example("poc"))
    brief["actions_et_autonomie"] = [
        {"action": "Supprimer", "type": "irreversible", "validation_humaine": False}
    ]
    assert discovery.validate_brief(brief) == [
        "L'action « Supprimer » est irréversible : passe validation_humaine à true et indique le valideur."
    ]


def test_schema_errors_are_limited_to_ten():
    brief = {**example("poc"), "hypotheses": list(range(15))}
    errors = discovery.validate_brief(brief)
    assert len(errors) == 10
    assert all(e.startswith("hypotheses.") and " : " in e for e in errors)


def test_wrong_types_do_not_crash():
    brief = {"titre": 3, "cas_exemples": "x", "actions_et_autonomie": ["x"]}
    assert discovery.validate_brief(brief)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Tri des Réclamations !", "tri-des-reclamations"),
        ("___", "agent-ia"),
        ("a" * 50, "a" * 40),
        ("a" * 39 + " bcd", "a" * 39),
    ],
)
def test_normalize_project_name(raw, expected):
    assert discovery.normalize_project_name(raw) == expected
