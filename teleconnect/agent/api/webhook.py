"""
Endpoint POST /webhook/messages
Recebe payload da Evolution API, valida e delega ao pipeline.
NENHUMA lógica de negócio aqui — somente recebe e repassa.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request
from loguru import logger

from pipeline.message_processor import process_message

router = APIRouter(prefix="/webhook", tags=["webhook"])


@router.post("/messages")
async def receive_message(request: Request, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Recebe mensagens da Evolution API e processa de forma assíncrona."""
    try:
        payload: dict[str, Any] = await request.json()
        logger.info(f"Payload recebido: {payload}") #linha adicionada para debug
    except Exception as exc:
        logger.error(f"Erro ao parsear payload do webhook: {exc}")
        return {"status": "error", "detail": "invalid payload"}

    # ── REGRA 1: Ignorar mensagens do próprio bot ────────────────
    key = payload.get("data", {}).get("key", {})
    if key.get("fromMe") is True:
        return {"status": "ignored", "reason": "own_message"}

    # ── REGRA 2: Ignorar mensagens de grupos ─────────────────────
    remote_jid: str = key.get("remoteJid", "")
    if remote_jid.endswith("@g.us"):
        return {"status": "ignored", "reason": "group_message"}

    # Processar somente @s.whatsapp.net
    if not remote_jid.endswith("@s.whatsapp.net"):
        return {"status": "ignored", "reason": "unsupported_jid"}

    # ── REGRA 3: Extrair número limpo ────────────────────────────
    phone: str = remote_jid.replace("@s.whatsapp.net", "")

    # ── REGRA 4: Extrair texto da mensagem ───────────────────────
    message_data: dict[str, Any] = payload.get("data", {}).get("message", {})
    message_text: str | None = (
        message_data.get("conversation")
        or message_data.get("extendedTextMessage", {}).get("text")
        or None
    )

    # ── REGRA 6: Identificar provedor pelo instanceName ──────────
    instance_name: str = payload.get("instance", "")
    if not instance_name:
        logger.warning("Payload sem instance name — ignorando")
        return {"status": "ignored", "reason": "no_instance"}

    # ── REGRA 7: Retornar 200 imediatamente, processar em background
    logger.info(
        f"📩 Mensagem recebida | phone={phone} | instance={instance_name} | "
        f"has_text={message_text is not None}"
    )

    background_tasks.add_task(
        process_message,
        phone=phone,
        message_text=message_text,
        instance_name=instance_name,
    )

    return {"status": "processing"}
