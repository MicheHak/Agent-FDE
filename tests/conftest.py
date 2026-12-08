import pytest

from app import config


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Chaque test travaille dans un dossier de données temporaire."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    yield tmp_path
    monkeypatch.undo()
    config.reload()  # efface l'effet des tests qui relisent l'environnement
