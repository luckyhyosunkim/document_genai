from supabase import AsyncClient, AsyncClientOptions, create_async_client

from app.config import settings


async def create_user_client(access_token: str) -> AsyncClient:
    """Create a request-scoped client that applies the user's RLS policies."""
    return await create_async_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=AsyncClientOptions(
            headers={"Authorization": f"Bearer {access_token}"},
            auto_refresh_token=False,
            persist_session=False,
        ),
    )


async def create_service_role_client() -> AsyncClient:
    """Create a backend client for privileged operations that bypass RLS."""
    return await create_async_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=AsyncClientOptions(auto_refresh_token=False, persist_session=False),
    )
