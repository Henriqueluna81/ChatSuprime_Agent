"""
Cliente HTTP async para a Evolution API.
Envia mensagens de texto via WhatsApp com retry automático.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from loguru import logger

from config import get_settings


class EvolutionClient:
    """Cliente assíncrono para envio de mensagens via Evolution API."""

    MAX_RETRIES: int = 3
    RETRY_DELAY: float = 1.0
    TIMEOUT: float = 10.0

    def __init__(self) -> None:
        settings = get_settings()
        self._base_url: str = settings.evolution_api_url.rstrip("/")
        self._api_key: str = settings.evolution_api_key

    async def send_text(
        self,
        instance_name: str,
        phone: str,
        text: str,
    ) -> bool:
        """
        Envia mensagem de texto via Evolution API.
        Retry automático: 3 tentativas com 1s de espera entre elas.
        Timeout: 10 segundos por request.
        Retorna True se enviou, False se falhou após retries.
        """
        url = f"{self._base_url}/message/sendText/{instance_name}"
        headers = {"apikey": self._api_key, "Content-Type": "application/json"}
        body = {"number": phone, "text": text}

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(url, json=body, headers=headers)

                if response.status_code in (200, 201):
                    logger.info(
                        f"✅ Mensagem enviada | phone={phone} | "
                        f"instance={instance_name} | attempt={attempt}"
                    )
                    return True

                logger.warning(
                    f"⚠️ Evolution API retornou {response.status_code} | "
                    f"attempt={attempt} | body={response.text[:200]}"
                )

            except httpx.TimeoutException:
                logger.warning(
                    f"⏱️ Timeout ao enviar mensagem | attempt={attempt}/{self.MAX_RETRIES}"
                )
            except httpx.HTTPError as exc:
                logger.error(
                    f"❌ Erro HTTP ao enviar mensagem | attempt={attempt} | error={exc}"
                )
            except Exception as exc:
                logger.error(
                    f"❌ Erro inesperado ao enviar mensagem | attempt={attempt} | error={exc}"
                )

            if attempt < self.MAX_RETRIES:
                await asyncio.sleep(self.RETRY_DELAY)

        logger.error(
            f"❌ Falha ao enviar mensagem após {self.MAX_RETRIES} tentativas | "
            f"phone={phone} | instance={instance_name}"
        )
        return False


def get_evolution_client() -> EvolutionClient:
    """Retorna uma instância do cliente da Evolution API."""
    return EvolutionClient()
