"""Guarded sessions for the unified DB; never fall back to the legacy DB."""
from contextlib import contextmanager
from functools import lru_cache
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings

# 003/004 only add constraints and new tables, so code runs before and after they are applied.
SUPPORTED_REVISIONS = {("001", "002"), ("001", "002", "003"), ("001", "002", "003", "004"), ("001", "002", "003", "004", "005"), ("001", "002", "003", "004", "005", "006")}
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 8)))
# 008 only adds the world cup tables; deploy this code before applying it.
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 9)))
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 10)))
# 010 only adds quiz_title_answers; title answers fall back to the resource file until it is applied.
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 11)))
# 011 only adds source_item_links and concert_announcement_extractions. Deploy this code
# before applying it: code that lacks this line rejects every connection once 011 exists.
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 12)))
SUPPORTED_REVISIONS.add(tuple(f'{n:03}' for n in range(1, 13)))


class CatalogIdentityError(RuntimeError):
    """The connection does not point at the expected managed unified database."""


def catalog_url() -> str:
    return settings.database_url or ""


@lru_cache(maxsize=4)
def catalog_engine(url: str):
    normalized = url.replace("postgresql://", "postgresql+psycopg://", 1).replace(
        "postgres://", "postgresql+psycopg://", 1
    )
    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=15,
        pool_recycle=300,
        connect_args={"connect_timeout": 10},
        hide_parameters=True,
    )


def verify_catalog_identity(session: Session) -> str:
    try:
        revisions = tuple(session.execute(text(
            "SELECT version FROM public.catalog_schema_migrations ORDER BY version"
        )).scalars())
        identity = session.execute(text(
            "SELECT id::text,schema_version FROM public.catalog_instance"
        )).one()
    except SQLAlchemyError as exc:
        raise CatalogIdentityError("Unified DB schema identity is unavailable") from exc
    if revisions not in SUPPORTED_REVISIONS:
        raise CatalogIdentityError("Unified DB migration revision mismatch")
    if identity.schema_version != settings.catalog_schema_version:
        raise CatalogIdentityError("Unified DB schema version mismatch")
    expected_id = settings.new_database_instance_id
    if expected_id:
        try:
            if UUID(identity.id) != UUID(expected_id):
                raise CatalogIdentityError("Unified DB instance identity mismatch")
        except ValueError as exc:
            raise CatalogIdentityError("Invalid configured unified DB instance identity") from exc
    return identity.id


def get_catalog_session():
    url = catalog_url()
    if not url:
        raise HTTPException(503, "신규 통합 DB 연결이 설정되지 않았습니다.")
    try:
        with Session(catalog_engine(url), autoflush=False) as session:
            session.execute(text("SET TRANSACTION READ ONLY"))
            session.execute(text("SET LOCAL statement_timeout='20s'"))
            verify_catalog_identity(session)
            try:
                yield session
            finally:
                session.rollback()
    except (SQLAlchemyError, CatalogIdentityError):
        raise HTTPException(503, "신규 통합 DB의 연결 또는 schema identity를 확인하세요.") from None


@contextmanager
def catalog_runtime_session():
    """Yield a writable, identity-checked session for workers and delivery jobs."""
    url = catalog_url()
    if not url:
        raise CatalogIdentityError("DATABASE_URL is not configured")
    with Session(catalog_engine(url), autoflush=False, expire_on_commit=False) as session:
        session.execute(text("SET LOCAL statement_timeout='30s'"))
        verify_catalog_identity(session)
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
