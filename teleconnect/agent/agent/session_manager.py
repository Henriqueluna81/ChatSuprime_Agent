"""
Gerencia session_state nas tabelas whatsapp_conversations e whatsapp_messages.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client

SESSION_TIMEOUT_MINUTES = 30

SESSION_EXPIRED_MESSAGE = (
    "⏱️ Sua sessão expirou por inatividade. Para sua segurança, "
    "preciso que informe seu PIN novamente."
)


async def get_session(phone: str, provider_id: str) -> dict[str, Any]:
    """
    Busca sessão ativa ou cria uma nova.
    Retorna dict da whatsapp_conversations.
    """
    supabase = get_supabase_client()

    try:
        result = (
            supabase.table("whatsapp_conversations")
            .select("*")
            .eq("whatsapp_number", phone)
            .eq("provider_id", provider_id)
            .eq("status", "active")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if result.data:
            return result.data[0]

        # Criar nova conversa
        new_convo = {
            "whatsapp_number": phone,
            "provider_id": provider_id,
            "status": "active",
            "session_state": {},
            "last_message_at": datetime.now(timezone.utc).isoformat(),
        }
        insert_result = (
            supabase.table("whatsapp_conversations")
            .insert(new_convo)
            .execute()
        )
        logger.info(f"📝 Nova conversa criada para {phone} | provider={provider_id}")
        return insert_result.data[0]

    except Exception as exc:
        logger.error(f"Erro ao buscar/criar sessão: {exc}")
        # Retornar sessão mínima para não quebrar o fluxo
        return {
            "id": None,
            "whatsapp_number": phone,
            "provider_id": provider_id,
            "status": "active",
            "session_state": {},
            "last_message_at": datetime.now(timezone.utc).isoformat(),
        }


async def update_session(
    conversation_id: str,
    session_state: dict[str, Any],
    provider_id: str,
) -> None:
    """Atualiza session_state e last_message_at da conversa."""
    if not conversation_id:
        return

    supabase = get_supabase_client()

    try:
        supabase.table("whatsapp_conversations").update({
            "session_state": session_state,
            "last_message_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", conversation_id).eq("provider_id", provider_id).execute()
    except Exception as exc:
        logger.error(f"Erro ao atualizar sessão {conversation_id}: {exc}")


async def save_message(
    conversation_id: str,
    provider_id: str,
    direction: str,
    content: str,
) -> None:
    """Salva mensagem no histórico (tabela whatsapp_messages)."""
    if not conversation_id:
        return

    supabase = get_supabase_client()

    try:
        supabase.table("whatsapp_messages").insert({
            "conversation_id": conversation_id,
            "provider_id": provider_id,
            "direction": direction,
            "content": content,
        }).execute()
    except Exception as exc:
        logger.error(f"Erro ao salvar mensagem: {exc}")


async def check_timeout(
    phone: str,
    provider_id: str,
    conversation: dict[str, Any],
) -> dict[str, Any]:
    """
    Verifica se a sessão expirou por timeout.
    Retorna dict com:
    - timed_out: bool
    - message: mensagem de aviso (se expirou)
    - session_state: session_state atualizado
    """
    last_message_at = conversation.get("last_message_at")
    if not last_message_at:
        return {
            "timed_out": False,
            "message": None,
            "session_state": conversation.get("session_state", {}),
        }

    try:
        last_time = datetime.fromisoformat(last_message_at)
    except (ValueError, TypeError):
        return {
            "timed_out": False,
            "message": None,
            "session_state": conversation.get("session_state", {}),
        }

    elapsed = datetime.now(timezone.utc) - last_time

    if elapsed > timedelta(minutes=SESSION_TIMEOUT_MINUTES):
        logger.info(
            f"⏱️ Sessão expirada para {phone} | provider={provider_id} | "
            f"inativo por {elapsed.seconds // 60} min"
        )
        # Resetar sessão
        new_state: dict[str, Any] = {}
        conversation_id = conversation.get("id")
        if conversation_id:
            await update_session(conversation_id, new_state, provider_id)

        return {
            "timed_out": True,
            "message": SESSION_EXPIRED_MESSAGE,
            "session_state": new_state,
        }

    return {
        "timed_out": False,
        "message": None,
        "session_state": conversation.get("session_state", {}),
    }


async def end_session(
    conversation_id: str,
    provider_id: str,
) -> None:
    """Encerra uma sessão de conversa."""
    if not conversation_id:
        return

    supabase = get_supabase_client()

    try:
        supabase.table("whatsapp_conversations").update({
            "status": "closed",
            "session_state": {},
        }).eq("id", conversation_id).eq("provider_id", provider_id).execute()
        logger.info(f"🔚 Sessão {conversation_id} encerrada")
    except Exception as exc:
        logger.error(f"Erro ao encerrar sessão {conversation_id}: {exc}")
