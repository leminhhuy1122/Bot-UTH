import logging
import os
import time
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.app.core.config import DATABASE_URL, DATABASE_URL_UNPOOLED

logger = logging.getLogger(__name__)


def postgres_url(primary, direct, *, production):
    """Direct is only an alternative configuration, never switch DBs after a failure."""
    raw = primary.strip() or direct.strip()
    if not production and (not raw or raw.startswith("sqlite:")):
        return None
    try:
        url = make_url(raw)
        if url.drivername in {"postgres", "postgresql", "postgresql+psycopg2"} and url.host and url.database:
            return url.set(drivername="postgresql+psycopg2")
    except (ValueError, TypeError, ArgumentError):
        pass
    raise RuntimeError("Configure DATABASE_URL with a valid PostgreSQL URL. Local SQLite is disabled in production.")


def connect_with_retry(dialect, conn_rec, args, kwargs):
    """Retry opening a socket, never replay a query or transaction."""
    from psycopg2 import OperationalError
    for attempt in range(3):
        try:
            return dialect.connect(*args, **kwargs)
        except OperationalError as exc:
            if attempt == 2 or (exc.pgcode or "").startswith("28"):
                raise
            logger.warning("PostgreSQL connection failed. Retrying (%d/3).", attempt + 2)
            time.sleep(2 ** attempt)


production = bool(os.getenv("RENDER_SERVICE_ID")) or os.getenv("RENDER", "").lower() == "true" or os.getenv("APP_ENV", "").lower() in {"prod", "production"}
db_url = postgres_url(DATABASE_URL, DATABASE_URL_UNPOOLED, production=production)
is_postgres = db_url is not None
if is_postgres:
    if not DATABASE_URL:
        logger.warning("Using DATABASE_URL_UNPOOLED. Configure DATABASE_URL for pooling.")
    options = {"connect_timeout": 12}
    if "sslmode" not in db_url.query:
        options["sslmode"] = "require"
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
        pool_timeout=10,
        connect_args=options,
        hide_parameters=True,
    )
    event.listen(engine, "do_connect", connect_with_retry)
    db_engine_type = "Neon.tech PostgreSQL"
else:
    db_engine_type = "SQLite (Local Dev)"
    # Thư mục lưu file SQLite DB cục bộ
    db_dir = Path(__file__).resolve().parent.parent.parent / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_file = db_dir / "uth_portal.db"
    sqlite_url = f"sqlite:///{db_file}"

    engine = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False}
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    """Dependency cung cấp DB session cho FastAPI routes."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
