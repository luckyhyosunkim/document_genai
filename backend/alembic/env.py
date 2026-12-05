from sqlalchemy import create_engine, make_url, pool

from alembic import context
from app.config import settings
from app.database.models import Base

database_url = make_url(settings.database_url)
if database_url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
    raise ValueError("DATABASE_URL must be a PostgreSQL URL for psycopg")
if (
    database_url.host
    and database_url.host.endswith(".pooler.supabase.com")
    and database_url.port == 6543
):
    raise ValueError("Alembic requires a direct or session-mode Supabase connection")
database_url = database_url.set(drivername="postgresql+psycopg")


def include_object(
    obj: object, name: str | None, type_: str, reflected: bool, compare_to: object
) -> bool:
    # These search indexes are managed by explicit migrations.
    return not (
        type_ == "index"
        and reflected
        and compare_to is None
        and name
        in {
            "ix_document_chunks_embedding_hnsw",
            "ix_document_chunks_search_vector_gin",
        }
    )


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema="public",
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_object=include_object,
            version_table_schema="public",
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
