"""
Tool: get_invoices
Consulta as últimas faturas do cliente.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from core.database import get_supabase_client


async def get_invoices(client_id: str, provider_id: str) -> list[dict[str, Any]]:
    """
    Busca as 6 últimas faturas do cliente.
    Retorna lista com: reference_month, amount, due_date, status, pix_code.
    """
    supabase = get_supabase_client()

    try:
        result = (
            supabase.table("invoices")
            .select("id, reference_month, amount, due_date, status, pix_code")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .order("due_date", desc=True)
            .limit(6)
            .execute()
        )

        invoices = result.data if result.data else []

        logger.info(
            f"💰 {len(invoices)} fatura(s) encontrada(s) para cliente {client_id}"
        )
        return invoices

    except Exception as exc:
        logger.error(f"Erro ao buscar faturas do cliente {client_id}: {exc}")
        return [{"error": f"Erro ao consultar faturas: {str(exc)}"}]
