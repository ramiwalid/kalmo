from collections.abc import Iterator

from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


# Hosted databases such as Neon suspend when idle and drop connections, so check before use and
# don't keep one past the usual five-minute suspend.
_url = make_url(get_settings().database_url)
engine = create_engine(
    _url,
    pool_pre_ping=True,
    pool_recycle=240,
    pool_size=10,
    # A transaction pooler hands each transaction a different connection, where statements
    # prepared earlier may not exist.
    connect_args={"prepare_threshold": None} if "-pooler" in (_url.host or "") else {},
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
