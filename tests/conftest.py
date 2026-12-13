import pytest

from squads.spec.tools import CATALOGO


@pytest.fixture(autouse=True)
def faixas_sem_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "squads.spec.tools.carregar_faixas",
        lambda settings: list(CATALOGO),
    )
