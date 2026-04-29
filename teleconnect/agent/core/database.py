"""
Singleton do cliente Supabase usando service_role key.
Bypassa RLS — correto para uso server-side.
"""

from __future__ import annotations

from functools import lru_cache

from loguru import logger
from supabase import Client, create_client

from config import get_settings


@lru_cache()
def get_supabase_client() -> Client:
    """Retorna instância cacheada do cliente Supabase."""
    settings = get_settings()
    client: Client = create_client(
        settings.supabase_url,
        settings.supabase_service_key,
    )
    logger.info("✅ Cliente Supabase criado com service_role key")
    return client
