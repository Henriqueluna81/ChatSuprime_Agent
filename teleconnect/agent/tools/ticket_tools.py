"""
Tools: create_repair_ticket, get_ticket_status
Gerencia chamados de reparo no Supabase.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client

# SLA por prioridade (em horas)
SLA_HOURS = {
    "high": 4,
    "medium": 24,
    "low": 72,
}


async def _generate_ticket_number(provider_id: str) -> str:
    """Gera número de ticket sequencial: REP-{YEAR}-{SEQUENCIAL:04d}."""
    supabase = get_supabase_client()
    year = datetime.now(timezone.utc).year

    try:
        result = (
            supabase.table("service_tickets")
            .select("ticket_number")
            .eq("provider_id", provider_id)
            .like("ticket_number", f"REP-{year}-%")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if result.data and result.data[0].get("ticket_number"):
            last_number = result.data[0]["ticket_number"]
            seq = int(last_number.split("-")[-1]) + 1
        else:
            seq = 1

        return f"REP-{year}-{seq:04d}"

    except Exception as exc:
        logger.error(f"Erro ao gerar ticket_number: {exc}")
        # Fallback com timestamp
        ts = int(datetime.now(timezone.utc).timestamp())
        return f"REP-{year}-{ts % 10000:04d}"


async def create_repair_ticket(
    client_id: str,
    provider_id: str,
    contract_id: str,
    description: str,
    client_report: str,
    priority: str = "medium",
) -> dict[str, Any]:
    """
    Cria um chamado de reparo.
    Gera ticket_number sequencial e calcula SLA deadline.
    Retorna: ticket_number gerado.
    """
    supabase = get_supabase_client()

    try:
        ticket_number = await _generate_ticket_number(provider_id)
        sla_hours = SLA_HOURS.get(priority, 24)
        sla_deadline = (
            datetime.now(timezone.utc) + timedelta(hours=sla_hours)
        ).isoformat()

        ticket_data = {
            "ticket_number": ticket_number,
            "client_id": client_id,
            "provider_id": provider_id,
            "contract_id": contract_id,
            "type": "repair",
            "status": "open",
            "priority": priority,
            "description": description,
            "client_report": client_report,
            "sla_deadline": sla_deadline,
            "opened_via": "whatsapp",
        }

        result = (
            supabase.table("service_tickets")
            .insert(ticket_data)
            .execute()
        )

        logger.info(
            f"🔧 Chamado criado: {ticket_number} | cliente={client_id} | "
            f"prioridade={priority} | SLA={sla_hours}h"
        )

        return {
            "success": True,
            "ticket_number": ticket_number,
            "priority": priority,
            "sla_deadline": sla_deadline,
            "message": f"Chamado {ticket_number} criado com sucesso.",
        }

    except Exception as exc:
        logger.error(f"Erro ao criar chamado de reparo: {exc}")
        return {
            "success": False,
            "error": f"Erro ao criar chamado: {str(exc)}",
        }


async def get_ticket_status(client_id: str, provider_id: str) -> dict[str, Any]:
    """
    Busca o ticket mais recente em aberto do cliente.
    Retorna: ticket_number, status, scheduled_at, type.
    """
    supabase = get_supabase_client()

    try:
        result = (
            supabase.table("service_tickets")
            .select("ticket_number, status, scheduled_at, type, priority, description, created_at, sla_deadline")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .in_("status", ["open", "in_progress", "scheduled"])
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if not result.data:
            logger.info(f"📋 Nenhum chamado aberto para cliente {client_id}")
            return {
                "found": False,
                "message": "Você não possui chamados abertos no momento.",
            }

        ticket = result.data[0]
        logger.info(
            f"📋 Chamado encontrado: {ticket['ticket_number']} | "
            f"status={ticket['status']}"
        )

        return {
            "found": True,
            **ticket,
        }

    except Exception as exc:
        logger.error(f"Erro ao buscar status de chamado: {exc}")
        return {
            "found": False,
            "error": f"Erro ao consultar chamado: {str(exc)}",
        }
