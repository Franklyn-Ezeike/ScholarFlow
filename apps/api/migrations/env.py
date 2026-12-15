from alembic import context
from sqlalchemy import create_engine, pool

from scholarflow.core.config import get_settings
from scholarflow.db.models import Base

config = context.config
target_metadata = Base.metadata


def run() -> None:
    url = config.attributes.get("url") or get_settings().database_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run()
