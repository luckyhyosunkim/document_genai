from re import fullmatch
from typing import Annotated

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import AuthApiError, AuthRetryableError, AuthSessionMissingError
from supabase_auth.types import User

from app.database.supabase import create_user_client

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="A valid Supabase access token is required",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or not fullmatch(
        r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", credentials.credentials
    ):
        raise unauthorized

    token = credentials.credentials
    client = await create_user_client(token)
    try:
        async with client.auth as auth:
            response = await auth.get_user(token)
    except AuthSessionMissingError as exc:
        raise unauthorized from exc
    except AuthApiError as exc:
        if exc.status in (400, 401, 403) or exc.code in ("user_not_found", "session_not_found"):
            raise unauthorized from exc
        raise
    except AuthRetryableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is temporarily unavailable",
        ) from exc

    if response is None:
        raise unauthorized
    return response.user
