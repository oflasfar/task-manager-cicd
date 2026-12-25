from alembic import command


def test_models_and_migrations_are_in_sync(alembic_config):
    """Fails if a model changed without a matching migration."""
    command.check(alembic_config)
