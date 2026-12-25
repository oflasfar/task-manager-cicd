import os

# Tests never touch DATABASE_URL: they use their own throwaway database
# (the `db-test` compose service locally, a service container in CI).
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://test:test@localhost:5433/test"
)

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import engine, get_session  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def alembic_config():
    """Build the schema with the real migrations, so they are tested too."""
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    return config


@pytest.fixture
def client(alembic_config):
    """Run each test in a transaction that is rolled back, so tests stay independent."""
    with engine.connect() as connection:
        transaction = connection.begin()

        def override():
            with Session(connection, join_transaction_mode="create_savepoint") as session:
                yield session

        app.dependency_overrides[get_session] = override
        with TestClient(app) as test_client:
            yield test_client
        app.dependency_overrides.clear()
        transaction.rollback()
