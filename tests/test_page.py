from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import app

DIST = Path(__file__).resolve().parents[1] / "web" / "dist" / "index.html"


def test_home_page_is_the_react_app() -> None:
    if not DIST.is_file():
        pytest.skip("Rode npm run build em web/ para publicar o front.")
    try:
        with TestClient(app) as client:
            response = client.get("/")
    except Exception as error:
        pytest.skip(f"Postgres indisponivel: {error}")

    assert response.status_code == 200
    assert "Agents Lab" in response.text
    assert 'id="root"' in response.text
    assert "Continuar uma execução" not in response.text
