from alembic import context
from sqlalchemy import create_engine, pool
from backend.app.models.entities import Base
from backend.app.core.config import options

url = context.config.attributes.get("test_url") or options.postgres_url
if not url:
    raise RuntimeError(
        "Set VESTIS_DATABASE_URL. The pilot database is never migrated automatically."
    )
if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
