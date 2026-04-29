"""
Verifica se o número está cadastrado no provedor.
Normaliza o telefone antes da busca.
"""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

from core.database import get_supabase_client

NOT_REGISTERED_MESSAGE = (
    "Olá! 👋 Não encontrei seu número em nossa base de clientes. "
    "Se você é cliente e acredita que há um erro, entre em contato "
    "com nossa equipe. Caso queira contratar nosso serviço, "
    "podemos te ajudar! 😊"
)

BLOCKED_MESSAGE = (
    "⚠️ Seu acesso ao atendimento via WhatsApp está temporariamente bloqueado. "
    "Por favor, entre em contato com nossa central de atendimento."
)


def _normalize_phone(phone: str) -> str:
    """Remove caracteres especiais do número de telefone."""
    return re.sub(r"[^\d]", "", phone)


async def check(
    phone: str,
    provider_id: str,
) -> dict[str, Any]:
    """
    Verifica cadastro do número no provedor.
    Retorna dict com:
    - registered: bool
    - client: dados do cliente (se encontrado)
    - message: mensagem para enviar (se não registrado ou bloqueado)
    """
    supabase = get_supabase_client()
    normalized_phone = _normalize_phone(phone)

    try:
        result = (
            supabase.table("clients")
            .select("*")
            .eq("phone", normalized_phone)
            .eq("provider_id", provider_id)
            .limit(1)
            .execute()
        )

        if not result.data:
            logger.info(f"❌ Número {normalized_phone} não cadastrado no provedor {provider_id}")
            return {
                "registered": False,
                "client": None,
                "message": NOT_REGISTERED_MESSAGE,
            }

        client = result.data[0]

        # Verificar se está bloqueado via WhatsApp
        if client.get("whatsapp_blocked") is True:
            logger.info(
                f"🚫 Cliente {client['id']} está bloqueado no WhatsApp | "
                f"provider={provider_id}"
            )
            return {
                "registered": True,
                "client": client,
                "message": BLOCKED_MESSAGE,
            }

        logger.info(
            f"✅ Cliente encontrado: {client.get('full_name', 'N/A')} | "
            f"id={client['id']} | provider={provider_id}"
        )
        return {
            "registered": True,
            "client": client,
            "message": None,
        }

    except Exception as exc:
        logger.error(f"Erro ao verificar cadastro: {exc}")
        return {
            "registered": False,
            "client": None,
            "message": "Desculpe, estamos com uma instabilidade no momento. Tente novamente em alguns minutos. 🙏",
        }
