"""Versioned, additive baseline migration; never silently adopts local data into a customer."""
from sqlalchemy import inspect, text
from sqlmodel import SQLModel

from .database import TENANT_MODELS

REVISION = 1


def upgrade(engine) -> None:
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(839210157)"))
        connection.execute(text("CREATE TABLE IF NOT EXISTS vigilai_revision (id INTEGER PRIMARY KEY, version INTEGER NOT NULL)"))
        current = connection.execute(text("SELECT version FROM vigilai_revision WHERE id = 1")).scalar()
        if current is not None and current > REVISION:
            raise RuntimeError("Database revision is newer than this application; use a compatible image")
        inspector = inspect(connection)
        for model in TENANT_MODELS:
            table = model.__tablename__
            if not inspector.has_table(table):
                continue
            columns = {c["name"] for c in inspector.get_columns(table)}
            if "tenant_id" not in columns:
                # Existing evaluation records remain quarantined in the local tenant.
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN tenant_id VARCHAR(100) NOT NULL DEFAULT 'local'"))
                connection.execute(text(f"CREATE INDEX ix_{table}_tenant_id ON {table} (tenant_id)"))
            if table == "pentestrequest" and "lease_token" not in columns:
                connection.execute(text("ALTER TABLE pentestrequest ADD COLUMN lease_token VARCHAR(100)"))
        SQLModel.metadata.create_all(connection)
        if current is None:
            connection.execute(text("INSERT INTO vigilai_revision (id, version) VALUES (1, :version)"), {"version": REVISION})


def check_revision(engine) -> None:
    try:
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version FROM vigilai_revision WHERE id = 1")).scalar()
        if revision != REVISION:
            raise RuntimeError("Wrong database revision")
    except Exception as exc:
        raise RuntimeError("Run python -m app.manage migrate before starting production") from exc


def provision_postgres_role(engine, password_file: str) -> None:
    """Operator connection only: runtime cannot bypass row policies or change schema."""
    from pathlib import Path
    from psycopg import sql
    password = Path(password_file).read_text().strip()
    if len(password) < 32:
        raise RuntimeError("Application database password must contain at least 32 characters")
    with engine.begin() as connection:
        cursor = connection.connection.driver_connection.cursor()
        if not connection.execute(text("SELECT 1 FROM pg_roles WHERE rolname='vigilai_app'")).scalar():
            cursor.execute(sql.SQL("CREATE ROLE vigilai_app LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS").format(sql.Literal(password)))
        else:
            cursor.execute(sql.SQL("ALTER ROLE vigilai_app PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS").format(sql.Literal(password)))
        cursor.close()
        connection.execute(text("GRANT CONNECT ON DATABASE vigilai TO vigilai_app"))
        connection.execute(text("GRANT USAGE ON SCHEMA public TO vigilai_app"))
        connection.execute(text("GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO vigilai_app"))
        connection.execute(text("GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO vigilai_app"))
        for model in TENANT_MODELS:
            table = model.__tablename__
            connection.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            connection.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
            exists = connection.execute(text("SELECT 1 FROM pg_policies WHERE tablename=:table AND policyname='tenant_isolation'"), {"table": table}).scalar()
            if not exists:
                connection.execute(text(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = current_setting('vigilai.tenant', true)) WITH CHECK (tenant_id = current_setting('vigilai.tenant', true))"))
