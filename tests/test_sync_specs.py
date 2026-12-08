import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_sync_specs_copies_every_source(tmp_path):
    # Copie isolée : le dépôt réel n'est pas touché (les prompts y seront réglés plus tard).
    shutil.copytree(ROOT / "specs", tmp_path / "specs")
    (tmp_path / "scripts").mkdir()
    script = shutil.copy(ROOT / "scripts" / "sync_specs.sh", tmp_path / "scripts")

    subprocess.run(["bash", script], check=True, cwd="/")

    specs = tmp_path / "specs"
    expected = {
        "backend/app/prompts": list(specs.glob("prompts/*.md")),
        "backend/app/resources": [*specs.glob("schemas/*.json"), specs / "examples/brief-poc.json"],
        "evals": [specs / "evals/personas.jsonl"],
        "evals/briefs": list(specs.glob("examples/brief-*.json")),
    }
    for target, sources in expected.items():
        assert sources
        for source in sources:
            assert (tmp_path / target / source.name).read_bytes() == source.read_bytes()
    for resource in (tmp_path / "backend/app/resources").glob("*.json"):
        json.loads(resource.read_text(encoding="utf-8"))
