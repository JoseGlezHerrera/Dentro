from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session

from .settings import get_settings


@lru_cache
def get_engine() -> Engine:
    # Providers hand out postgres:// addresses, often behind a pooler that cannot keep prepared statements.
    url = make_url(get_settings().database_url).set(drivername="postgresql+psycopg")
    return create_engine(
        url, pool_size=5, pool_pre_ping=True, pool_recycle=300,
        connect_args={"prepare_threshold": None, "connect_timeout": 10},
    )  # fmt: skip


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
