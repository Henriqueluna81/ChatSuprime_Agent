"""
Controle de flood por janelas de tempo.
Registra eventos na tabela security_events e rate_limit_log.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client

# ── Resultado do rate limiter ────────────────────────────────────
RESULT_OK = "ok"
RESULT_WARN = "warn"
RESULT_BLOCKED = "blocked"

# ── Mensagem de aviso (8+ msgs/min) ─────────────────────────────
WARNING_MESSAGE = (
    "⚠️ Percebi que você está enviando muitas mensagens rapidinho. "
    "Vou conseguir te ajudar melhor se você me contar tudo de uma vez! 😊 "
    "Qual é o problema que está enfrentando?"
)


async def _count_recent_messages(
    phone: str,
    provider_id: str,
    minutes: int,
) -> int:
    """Conta mensagens recentes na tabela rate_limit_log."""
    supabase = get_supabase_client()
    since = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()

    try:
        result = (
            supabase.table("rate_limit_log")
            .select("id", count="exact")
            .eq("phone", phone)
            .eq("provider_id", provider_id)
            .gte("created_at", since)
            .execute()
        )
        return result.count if result.count is not None else 0
    except Exception as exc:
        logger.error(f"Erro ao contar mensagens rate_limit_log: {exc}")
        return 0


async def _check_active_block(phone: str, provider_id: str) -> dict[str, Any] | None:
    """Verifica se existe um bloqueio ativo para este número."""
    supabase = get_supabase_client()
    now = datetime.now(timezone.utc).isoformat()

    try:
        result = (
            supabase.table("security_events")
            .select("*")
            .eq("phone", phone)
            .eq("provider_id", provider_id)
            .eq("event_type", "rate_limit_block")
            .gte("blocked_until", now)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if result.data:
            return result.data[0]
        return None
    except Exception as exc:
        logger.error(f"Erro ao verificar bloqueio ativo: {exc}")
        return None


async def _register_message(phone: str, provider_id: str) -> None:
    """Registra mensagem na tabela rate_limit_log."""
    supabase = get_supabase_client()
    try:
        supabase.table("rate_limit_log").insert({
            "phone": phone,
            "provider_id": provider_id,
        }).execute()
    except Exception as exc:
        logger.error(f"Erro ao registrar mensagem no rate_limit_log: {exc}")


async def _register_security_event(
    phone: str,
    provider_id: str,
    event_type: str,
    block_minutes: int,
    details: str,
) -> None:
    """Registra evento de segurança."""
    supabase = get_supabase_client()
    blocked_until = (
        datetime.now(timezone.utc) + timedelta(minutes=block_minutes)
    ).isoformat()

    try:
        supabase.table("security_events").insert({
            "phone": phone,
            "provider_id": provider_id,
            "event_type": event_type,
            "blocked_until": blocked_until,
            "details": details,
        }).execute()
    except Exception as exc:
        logger.error(f"Erro ao registrar security_event: {exc}")


async def check(
    phone: str,
    provider_id: str,
) -> dict[str, Any]:
    """
    Verifica rate limit do número.
    Retorna dict com:
    - result: "ok" | "warn" | "blocked"
    - message: mensagem de aviso (se houver)
    """
    # Verificar bloqueio ativo primeiro
    active_block = await _check_active_block(phone, provider_id)
    if active_block:
        logger.info(f"🚫 Número {phone} está bloqueado por rate limit")
        return {"result": RESULT_BLOCKED, "message": None}

    # Registrar esta mensagem
    await _register_message(phone, provider_id)

    # ── Janela de 1 hora (80+ msgs) → bloquear 24h ──────────────
    count_1h = await _count_recent_messages(phone, provider_id, 60)
    if count_1h > 80:
        logger.warning(f"🚫 Rate limit 24h ativado para {phone} ({count_1h} msgs/1h)")
        await _register_security_event(
            phone, provider_id, "rate_limit_block", 1440,
            f"Excedeu 80 msgs em 1h ({count_1h} msgs)"
        )
        return {"result": RESULT_BLOCKED, "message": None}

    # ── Janela de 5 minutos (25+ msgs) → bloquear 30min ─────────
    count_5m = await _count_recent_messages(phone, provider_id, 5)
    if count_5m > 25:
        logger.warning(f"🚫 Rate limit 30min ativado para {phone} ({count_5m} msgs/5min)")
        await _register_security_event(
            phone, provider_id, "rate_limit_block", 30,
            f"Excedeu 25 msgs em 5min ({count_5m} msgs)"
        )
        return {"result": RESULT_BLOCKED, "message": None}

    # ── Janela de 1 minuto ───────────────────────────────────────
    count_1m = await _count_recent_messages(phone, provider_id, 1)

    # > 12 msgs em 1 min → silencia por 5 minutos
    if count_1m > 12:
        logger.warning(f"🔇 Silêncio 5min ativado para {phone} ({count_1m} msgs/1min)")
        await _register_security_event(
            phone, provider_id, "rate_limit_block", 5,
            f"Excedeu 12 msgs em 1min ({count_1m} msgs)"
        )
        return {"result": RESULT_BLOCKED, "message": None}

    # > 8 msgs em 1 min → aviso amigável
    if count_1m > 8:
        logger.info(f"⚠️ Aviso de rate limit para {phone} ({count_1m} msgs/1min)")
        return {"result": RESULT_WARN, "message": WARNING_MESSAGE}

    return {"result": RESULT_OK, "message": None}
