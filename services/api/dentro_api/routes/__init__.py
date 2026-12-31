"""For owners and for the worker, each with its own kind of key. Visitors have a door of their own: door.py."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..db import get_session
from ..problems import Problem
from ..security import Keyring
from ..settings import Settings, get_settings
from ..storage import Storage, get_storage


@lru_cache
def get_keys() -> Keyring:
    return Keyring(get_settings().secret.get_secret_value())


def get_key(given: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]) -> str:
    """Keys travel in a header: addresses end up in logs and histories."""
    if not given or not given.credentials or len(given.credentials) > 200:
        raise Problem(401, "no_key")
    return given.credentials


Config = Annotated[Settings, Depends(get_settings)]
Database = Annotated[Session, Depends(get_session)]
Files = Annotated[Storage, Depends(get_storage)]
Keys = Annotated[Keyring, Depends(get_keys)]
Key = Annotated[str, Depends(get_key)]
