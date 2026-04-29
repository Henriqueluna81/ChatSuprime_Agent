"""
Tool: request_trust_unlock
Solicita desbloqueio por confiança para clientes inadimplentes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client


async def request_trust_unlock(
    client_id: str,
    provider_id: str,
    invoice_id: str,
    payment_promise_date: str,
    client_message: str,
) -> dict[str, Any]:
    """
    Registra solicitação de desbloqueio por confiança.
    Verifica se já existe unlock aprovado ativo e conta solicitações do mês.
    """
    supabase = get_supabase_client()

    try:
        # Verificar se já existe unlock aprovado ativo
        active_result = (
            supabase.table("trust_unlock_requests")
            .select("id, status")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .eq("status", "approved")
            .limit(1)
            .execute()
        )

        if active_result.data:
            logger.info(
                f"⚠️ Cliente {client_id} já possui desbloqueio ativo"
            )
            return {
                "success": False,
                "message": "Você já possui um desbloqueio por confiança ativo. "
                           "Aguarde a regularização.",
            }

        # Contar solicitações do mês atual
        first_day_of_month = datetime.now(timezone.utc).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        ).isoformat()

        count_result = (
            supabase.table("trust_unlock_requests")
            .select("id", count="exact")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .gte("created_at", first_day_of_month)
            .execute()
        )
        times_this_month = count_result.count if count_result.count else 0

        # Registrar solicitação
        unlock_data = {
            "client_id": client_id,
            "provider_id": provider_id,
            "invoice_id": invoice_id,
            "payment_promise_date": payment_promise_date,
            "client_message": client_message,
            "status": "pending",
            "times_requested_this_month": times_this_month + 1,
        }

        supabase.table("trust_unlock_requests").insert(unlock_data).execute()

        logger.info(
            f"🔓 Solicitação de desbloqueio registrada para cliente {client_id} | "
            f"vez #{times_this_month + 1} este mês"
        )

        return {
            "success": True,
            "times_requested_this_month": times_this_month + 1,
            "message": (
                "Sua solicitação de desbloqueio por confiança foi registrada com sucesso. "
                "Nossa equipe irá analisar e você receberá uma resposta em breve."
            ),
        }

    except Exception as exc:
        logger.error(f"Erro ao solicitar desbloqueio de confiança: {exc}")
        return {
            "success": False,
            "error": f"Erro ao registrar solicitação: {str(exc)}",
        }
