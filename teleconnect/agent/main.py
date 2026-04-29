"""
Ponto de entrada da aplicação FastAPI.
Registra rotas e executa tarefas de startup.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from loguru import logger

from api.webhook import router as webhook_router
from config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup e shutdown do aplicativo."""
    settings = get_settings()
    logger.info("🚀 TeleConnect Agent iniciando...")
    logger.info(f"   Ambiente: {settings.environment}")
    logger.info(f"   Supabase: {settings.supabase_url}")
    logger.info(f"   Evolution API: {settings.evolution_api_url}")
    logger.info(f"   Modelo IA: {settings.openai_model}")
    yield
    logger.info("🛑 TeleConnect Agent encerrando...")


app = FastAPI(
    title="TeleConnect Agent",
    description="Agente IA WhatsApp para provedores de internet",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(webhook_router)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "teleconnect-agent"}
