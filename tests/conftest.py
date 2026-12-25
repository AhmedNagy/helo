import pytest

from helo.reading.hardware import Machine

from database import admin_url, clean, database_name, db  # noqa: F401 - fixtures for the tests that need PostgreSQL


@pytest.fixture(autouse=True)
def no_embedding_model(monkeypatch):
    """Tests behave the same whether or not this computer has the model for search by meaning. test_meaning brings its own."""
    monkeypatch.setattr("helo.reading.meaning.installed", lambda: False)


@pytest.fixture(autouse=True)
def no_strata(monkeypatch, tmp_path_factory):
    """The same for Strata's engine: the usual model is then the one from the Unsloth app. test_strata brings its own."""
    monkeypatch.delenv("HELO_READER", raising=False)
    monkeypatch.setattr("helo.reading.strata.FOLDER", tmp_path_factory.getbasetemp() / "no-strata")


@pytest.fixture(autouse=True)
def on_a_mac(monkeypatch):
    """And whichever graphics processor it has. test_hardware and test_strata bring others."""
    monkeypatch.setattr("helo.reading.hardware._found", Machine("metal", "Mac for tests"))
