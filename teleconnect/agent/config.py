"""
Leitura centralizada de todas as variáveis de ambiente.
NUNCA usar os.environ diretamente nos outros módulos — sempre importar daqui.
"""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    """Configurações do agente lidas a partir de variáveis de ambiente."""

    # ── Supabase ─────────────────────────────────────────────────
    supabase_url: str = Field(..., description="URL do projeto Supabase")
    supabase_service_key: str = Field(..., description="Service-role key do Supabase")

    # ── OpenAI ───────────────────────────────────────────────────
    openai_api_key: str = Field(..., description="Chave da API OpenAI")
    openai_model: str = Field(default="gpt-4o-mini", description="Modelo da OpenAI a ser usado")

    # ── Evolution API ────────────────────────────────────────────
    evolution_api_url: str = Field(..., description="URL base da Evolution API")
    evolution_api_key: str = Field(..., description="API key da Evolution API")

    # ── App ──────────────────────────────────────────────────────
    port: int = Field(default=8000, description="Porta do servidor")
    environment: str = Field(default="development", description="Ambiente de execução")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Retorna instância cacheada das configurações."""
    return Settings()
