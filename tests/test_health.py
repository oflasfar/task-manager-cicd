from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import get_session
from app.main import app


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_503_when_database_is_down(client):
    dead_engine = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")

    def dead_session():
        with Session(dead_engine) as session:
            yield session

    app.dependency_overrides[get_session] = dead_session
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_get_session_reaches_the_real_database(client):
    app.dependency_overrides.clear()
    assert client.get("/health").status_code == 200
