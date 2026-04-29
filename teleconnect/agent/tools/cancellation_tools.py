"""
Tool: request_cancellation
Registra solicitação de cancelamento com ticket de alta prioridade.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client


async def _generate_cancel_ticket_number(provider_id: str) -> str:
    """Gera número de ticket: CAN-{YEAR}-{SEQUENCIAL:04d}."""
    supabase = get_supabase_client()
    year = datetime.now(timezone.utc).year

    try:
        result = (
            supabase.table("service_tickets")
            .select("ticket_number")
            .eq("provider_id", provider_id)
            .like("ticket_number", f"CAN-{year}-%")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if result.data and result.data[0].get("ticket_number"):
            last_number = result.data[0]["ticket_number"]
            seq = int(last_number.split("-")[-1]) + 1
        else:
            seq = 1

        return f"CAN-{year}-{seq:04d}"

    except Exception as exc:
        logger.error(f"Erro ao gerar ticket_number de cancelamento: {exc}")
        ts = int(datetime.now(timezone.utc).timestamp())
        return f"CAN-{year}-{ts % 10000:04d}"


async def request_cancellation(
    client_id: str,
    provider_id: str,
    contract_id: str,
    reason_category: str,
    reason_detail: str,
) -> dict[str, Any]:
    """
    Registra solicitação de cancelamento.
    Cria registro em cancellation_requests e service_ticket com prioridade alta.
    Retorna: número do protocolo (ticket_number).
    """
    supabase = get_supabase_client()

    try:
        # Registrar solicitação de cancelamento
        cancel_data = {
            "client_id": client_id,
            "provider_id": provider_id,
            "contract_id": contract_id,
            "reason_category": reason_category,
            "reason_detail": reason_detail,
            "status": "pending",
        }

        supabase.table("cancellation_requests").insert(cancel_data).execute()

        # Criar ticket de alta prioridade
        ticket_number = await _generate_cancel_ticket_number(provider_id)
        sla_deadline = (
            datetime.now(timezone.utc) + timedelta(hours=4)
        ).isoformat()

        ticket_data = {
            "ticket_number": ticket_number,
            "client_id": client_id,
            "provider_id": provider_id,
            "contract_id": contract_id,
            "type": "cancellation",
            "status": "open",
            "priority": "high",
            "description": (
                f"Solicitação de cancelamento.\n"
                f"Categoria: {reason_category}\n"
                f"Detalhe: {reason_detail}"
            ),
            "sla_deadline": sla_deadline,
            "opened_via": "whatsapp",
        }

        supabase.table("service_tickets").insert(ticket_data).execute()

        logger.info(
            f"📛 Cancelamento solicitado: {ticket_number} | "
            f"cliente={client_id} | motivo={reason_category}"
        )

        return {
            "success": True,
            "ticket_number": ticket_number,
            "message": (
                f"Sua solicitação de cancelamento foi registrada sob o protocolo "
                f"{ticket_number}. Nossa equipe de retenção entrará em contato "
                f"em até 4 horas úteis para conversar sobre sua decisão."
            ),
        }

    except Exception as exc:
        logger.error(f"Erro ao solicitar cancelamento: {exc}")
        return {
            "success": False,
            "error": f"Erro ao registrar cancelamento: {str(exc)}",
        }
