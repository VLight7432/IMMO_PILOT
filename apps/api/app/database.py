from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from urllib.parse import quote
from .config import settings

use_remote_database = settings.use_remote_database or settings.app_env.lower() in {"production", "prod"}
database_url = settings.supabase_db_url if use_remote_database and settings.supabase_db_url else settings.database_url
if settings.supabase_db_password and database_url.startswith(("postgresql://", "postgresql+psycopg://")):
    scheme, remainder = database_url.split("://", 1)
    authority, separator, path = remainder.partition("/")
    hostport = authority.rsplit("@", 1)[-1]
    username = quote(authority.split("@", 1)[0].split(":", 1)[0], safe="")
    if hostport:
        password = quote(settings.supabase_db_password, safe="")
        database_url = f"{scheme}://{username}:{password}@{hostport}"
        if separator:
            database_url += f"/{path}"
if database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
if ".pooler.supabase.com" in database_url and ":5432/" in database_url:
    database_url = database_url.replace(":5432/", ":6543/", 1)
connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
if not database_url.startswith("sqlite") and ".pooler.supabase.com" in database_url:
    connect_args["prepare_threshold"] = None
engine_options = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
}
if not database_url.startswith("sqlite"):
    # Vercel can create several concurrent instances; keep each instance
    # below Supavisor's connection limit.
    engine_options.update(
        pool_size=1,
        max_overflow=0,
        pool_timeout=10,
        pool_recycle=300,
    )
engine = create_engine(database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_legacy_columns(target_engine=None) -> None:
    """Add fields introduced after the starter database was created."""
    additions = {
        "properties": {
            "organization_id": "INTEGER",
            "postal_code": "VARCHAR(20) NOT NULL DEFAULT ''",
            "surface_unit": "VARCHAR(10) NOT NULL DEFAULT 'm2'",
            "ownership_mode": "VARCHAR(40) NOT NULL DEFAULT 'owned'",
            "acquisition_date": "DATE",
            "estimated_value": "FLOAT",
            "construction_year": "INTEGER",
            "occupant_count": "INTEGER",
            "notes": "TEXT NOT NULL DEFAULT ''",
            "archived": "BOOLEAN NOT NULL DEFAULT false",
            "site_id": "INTEGER",
        },
        "expenses": {
            "organization_id": "INTEGER",
            "supplier": "VARCHAR(160) NOT NULL DEFAULT ''",
            "amount_excl_tax": "FLOAT",
            "status": "VARCHAR(30) NOT NULL DEFAULT 'paid'",
            "recurring": "BOOLEAN NOT NULL DEFAULT false",
            "payment_date": "DATE",
            "period_start": "DATE",
            "period_end": "DATE",
            "estimated": "BOOLEAN NOT NULL DEFAULT false",
            "capital_component": "FLOAT",
            "interest_component": "FLOAT",
        },
        "contracts": {"organization_id": "INTEGER"},
        "recommendations": {"organization_id": "INTEGER"},
        "users": {
            "external_provider": "VARCHAR(40)",
            "external_subject": "VARCHAR(255)",
        },
        "loans": {"created_at": "DATETIME"},
        "memberships": {
            "site_id": "INTEGER",
            "permissions": "TEXT NOT NULL DEFAULT '[]'",
        },
        "access_tokens": {
            "expires_at": "DATETIME",
        },
    }
    target_engine = target_engine or engine
    inspector = inspect(target_engine)
    with target_engine.begin() as connection:
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
