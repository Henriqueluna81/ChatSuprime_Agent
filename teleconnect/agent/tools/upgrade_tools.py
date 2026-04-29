"""
Tool: request_speed_upgrade
Solicita upgrade de velocidade do plano.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from loguru import logger

from core.database import get_supabase_client


async def _generate_upgrade_ticket_number(provider_id: str) -> str:
    """Gera número de ticket: UPG-{YEAR}-{SEQUENCIAL:04d}."""
    supabase = get_supabase_client()
    year = datetime.now(timezone.utc).year

    try:
        result = (
            supabase.table("service_tickets")
            .select("ticket_number")
            .eq("provider_id", provider_id)
            .like("ticket_number", f"UPG-{year}-%")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if result.data and result.data[0].get("ticket_number"):
            last_number = result.data[0]["ticket_number"]
            seq = int(last_number.split("-")[-1]) + 1
        else:
            seq = 1

        return f"UPG-{year}-{seq:04d}"

    except Exception as exc:
        logger.error(f"Erro ao gerar ticket_number de upgrade: {exc}")
        ts = int(datetime.now(timezone.utc).timestamp())
        return f"UPG-{year}-{ts % 10000:04d}"


async def request_speed_upgrade(
    client_id: str,
    provider_id: str,
    contract_id: str,
    current_plan_id: str,
    client_message: str,
) -> dict[str, Any]:
    """
    Registra solicitação de upgrade de velocidade.
    Cria registro em speed_upgrade_requests e service_ticket vinculado.
    """
    supabase = get_supabase_client()

    try:
        # Registrar solicitação
        upgrade_data = {
            "client_id": client_id,
            "provider_id": provider_id,
            "contract_id": contract_id,
            "current_plan_id": current_plan_id,
            "client_message": client_message,
            "status": "pending",
        }

        upgrade_result = (
            supabase.table("speed_upgrade_requests")
            .insert(upgrade_data)
            .execute()
        )

        # Criar ticket vinculado
        ticket_number = await _generate_upgrade_ticket_number(provider_id)
        sla_deadline = (
            datetime.now(timezone.utc) + timedelta(hours=24)
        ).isoformat()

        ticket_data = {
            "ticket_number": ticket_number,
            "client_id": client_id,
            "provider_id": provider_id,
            "contract_id": contract_id,
            "type": "speed_upgrade",
            "status": "open",
            "priority": "medium",
            "description": f"Solicitação de upgrade de velocidade. Mensagem do cliente: {client_message}",
            "sla_deadline": sla_deadline,
            "opened_via": "whatsapp",
        }

        supabase.table("service_tickets").insert(ticket_data).execute()

        logger.info(
            f"📶 Upgrade solicitado: {ticket_number} | cliente={client_id}"
        )

        return {
            "success": True,
            "ticket_number": ticket_number,
            "message": (
                f"Sua solicitação de upgrade de velocidade foi registrada sob o "
                f"protocolo {ticket_number}. Nossa equipe comercial entrará "
                f"em contato em breve para apresentar as opções disponíveis."
            ),
        }

    except Exception as exc:
        logger.error(f"Erro ao solicitar upgrade de velocidade: {exc}")
        return {
            "success": False,
            "error": f"Erro ao registrar solicitação: {str(exc)}",
        }
