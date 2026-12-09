import pytest

from app import config, llm


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Chaque test travaille dans un dossier de données temporaire."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    yield tmp_path
    monkeypatch.undo()
    config.reload()  # efface l'effet des tests qui relisent l'environnement


@pytest.fixture(autouse=True)
def reset_llm_client():
    """Aucun client ne survit d'un test à l'autre."""
    yield
    llm.set_client(None)
