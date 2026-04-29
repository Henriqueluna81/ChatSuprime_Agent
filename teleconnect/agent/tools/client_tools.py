"""
Tool: get_client_info
Consulta informações do cliente com JOIN em clients + contracts + plans.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from core.database import get_supabase_client


def _interpret_signal(signal_dbm: float | None) -> str:
    """Interpreta a qualidade do sinal óptico."""
    if signal_dbm is None:
        return "indisponível"
    if signal_dbm > -20:
        return "ótimo"
    if signal_dbm >= -25:
        return "bom"
    if signal_dbm >= -27:
        return "regular"
    return "ruim"


async def get_client_info(client_id: str, provider_id: str) -> dict[str, Any]:
    """
    Busca informações completas do cliente.
    Retorna: nome, plano, velocidades, status, endereço, dia de vencimento,
    sinal óptico com interpretação.
    """
    supabase = get_supabase_client()

    try:
        # Buscar cliente
        client_result = (
            supabase.table("clients")
            .select("*")
            .eq("id", client_id)
            .eq("provider_id", provider_id)
            .limit(1)
            .execute()
        )

        if not client_result.data:
            return {"error": "Cliente não encontrado"}

        client = client_result.data[0]

        # Buscar contrato ativo
        contract_result = (
            supabase.table("contracts")
            .select("*, plans(*)")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )

        contract_info: dict[str, Any] = {}
        plan_info: dict[str, Any] = {}

        if contract_result.data:
            contract = contract_result.data[0]
            contract_info = {
                "contract_id": contract.get("id"),
                "status": contract.get("status"),
                "due_day": contract.get("due_day"),
                "start_date": contract.get("start_date"),
            }
            plan = contract.get("plans", {})
            if plan:
                plan_info = {
                    "plan_name": plan.get("name"),
                    "plan_id": plan.get("id"),
                    "speed_download": plan.get("speed_download"),
                    "speed_upload": plan.get("speed_upload"),
                    "price": plan.get("price"),
                }

        signal_dbm = client.get("signal_dbm")

        result = {
            "client_id": client.get("id"),
            "full_name": client.get("full_name"),
            "phone": client.get("phone"),
            "email": client.get("email"),
            "address": client.get("address"),
            "city": client.get("city"),
            "state": client.get("state"),
            "status": client.get("status"),
            "signal_dbm": signal_dbm,
            "signal_quality": _interpret_signal(signal_dbm),
            **contract_info,
            **plan_info,
        }

        logger.info(f"📋 Informações do cliente {client_id} consultadas")
        return result

    except Exception as exc:
        logger.error(f"Erro ao buscar informações do cliente {client_id}: {exc}")
        return {"error": f"Erro ao consultar dados: {str(exc)}"}
