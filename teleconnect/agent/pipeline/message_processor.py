"""
Orquestrador das 5 camadas de segurança + agente IA.
Cada mensagem passa por: rate_limiter → registration_check → guardrails →
session_timeout → authenticator → telecom_agent.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from agent import session_manager
from agent import telecom_agent
from core.database import get_supabase_client
from core.evolution_client import get_evolution_client
from security import authenticator, guardrails, rate_limiter, registration_check

# Mensagem para mensagens não-texto (áudio, imagem, etc.)
NON_TEXT_MESSAGE = (
    "Olá! No momento só consigo processar mensagens de texto. "
    "Por favor, descreva sua solicitação em texto 😊"
)


async def _resolve_provider(instance_name: str) -> dict[str, Any] | None:
    """Busca provedor pelo slug (instanceName da Evolution API)."""
    supabase = get_supabase_client()

    try:
        result = (
            supabase.table("providers")
            .select("*")
            .eq("slug", instance_name)
            .limit(1)
            .execute()
        )

        if result.data:
            return result.data[0]

        logger.warning(f"Provedor não encontrado para slug: {instance_name}")
        return None

    except Exception as exc:
        logger.error(f"Erro ao buscar provedor: {exc}")
        return None


async def _send_response(
    instance_name: str,
    phone: str,
    text: str,
    conversation_id: str | None,
    provider_id: str,
) -> None:
    """Envia resposta via Evolution API e salva no histórico."""
    evolution = get_evolution_client()
    sent = await evolution.send_text(instance_name, phone, text)

    if not sent:
        logger.error(f"❌ Falha ao enviar resposta para {phone}")

    # Salvar mensagem de saída no histórico
    if conversation_id:
        await session_manager.save_message(
            conversation_id=conversation_id,
            provider_id=provider_id,
            direction="outbound",
            content=text,
        )


async def _get_chat_history(
    conversation_id: str,
    provider_id: str,
) -> list[dict[str, str]]:
    """Busca histórico de mensagens da conversa."""
    supabase = get_supabase_client()

    try:
        result = (
            supabase.table("whatsapp_messages")
            .select("direction, content")
            .eq("conversation_id", conversation_id)
            .eq("provider_id", provider_id)
            .order("created_at", desc=False)
            .limit(20)
            .execute()
        )
        return result.data if result.data else []
    except Exception as exc:
        logger.error(f"Erro ao buscar histórico de mensagens: {exc}")
        return []


async def process_message(
    phone: str,
    message_text: str | None,
    instance_name: str,
) -> None:
    """
    Pipeline principal de processamento de mensagens.
    Executa as 5 camadas na ordem exata e depois delega ao agente IA.
    """
    logger.info(f"🔄 Iniciando pipeline | phone={phone} | instance={instance_name}")

    # ── Resolver provedor ────────────────────────────────────────
    provider = await _resolve_provider(instance_name)
    if not provider:
        logger.error(f"Provedor não encontrado para instance: {instance_name}")
        return

    provider_id: str = provider["id"]

    # ── REGRA 5: Mensagem não-texto ──────────────────────────────
    if message_text is None:
        evolution = get_evolution_client()
        await evolution.send_text(instance_name, phone, NON_TEXT_MESSAGE)
        logger.info(f"📎 Mensagem não-texto ignorada | phone={phone}")
        return

    # ════════════════════════════════════════════════════════════════
    # CAMADA 1 — Rate Limiter
    # ════════════════════════════════════════════════════════════════
    rate_result = await rate_limiter.check(phone, provider_id)

    if rate_result["result"] == rate_limiter.RESULT_BLOCKED:
        logger.info(f"🚫 Mensagem bloqueada por rate limit | phone={phone}")
        return  # Silêncio total

    if rate_result["result"] == rate_limiter.RESULT_WARN:
        # Envia aviso mas continua processando
        evolution = get_evolution_client()
        await evolution.send_text(instance_name, phone, rate_result["message"])
        # Não retorna — continua pelas camadas

    # ════════════════════════════════════════════════════════════════
    # CAMADA 2 — Verificação de Cadastro
    # ════════════════════════════════════════════════════════════════
    reg_result = await registration_check.check(phone, provider_id)

    if not reg_result["registered"] or reg_result["message"]:
        if reg_result["message"]:
            evolution = get_evolution_client()
            await evolution.send_text(instance_name, phone, reg_result["message"])
        if not reg_result["registered"]:
            return

    client: dict[str, Any] = reg_result["client"]
    client_id: str = client["id"]

    # ════════════════════════════════════════════════════════════════
    # Obter/criar sessão
    # ════════════════════════════════════════════════════════════════
    conversation = await session_manager.get_session(phone, provider_id)
    conversation_id: str | None = conversation.get("id")
    session_state: dict[str, Any] = conversation.get("session_state", {})

    # Salvar mensagem de entrada no histórico
    if conversation_id:
        await session_manager.save_message(
            conversation_id=conversation_id,
            provider_id=provider_id,
            direction="inbound",
            content=message_text,
        )

    # ════════════════════════════════════════════════════════════════
    # CAMADA 3 — Guardrails
    # ════════════════════════════════════════════════════════════════
    guard_result = await guardrails.check(
        message_text=message_text,
        session_state=session_state,
        phone=phone,
        provider_id=provider_id,
    )

    # Atualizar session_state com dados dos guardrails
    if guard_result.get("updated_session"):
        session_state.update(guard_result["updated_session"])

    if not guard_result["passed"]:
        if guard_result.get("end_session") and conversation_id:
            await session_manager.end_session(conversation_id, provider_id)

        if guard_result["message"]:
            await _send_response(
                instance_name, phone, guard_result["message"],
                conversation_id, provider_id,
            )

        # Salvar session_state atualizado
        if conversation_id and guard_result.get("updated_session"):
            await session_manager.update_session(
                conversation_id, session_state, provider_id,
            )
        return

    # ════════════════════════════════════════════════════════════════
    # CAMADA 4 — Timeout de Sessão
    # ════════════════════════════════════════════════════════════════
    timeout_result = await session_manager.check_timeout(
        phone, provider_id, conversation,
    )

    if timeout_result["timed_out"]:
        session_state = timeout_result["session_state"]  # Resetado

        if timeout_result["message"]:
            await _send_response(
                instance_name, phone, timeout_result["message"],
                conversation_id, provider_id,
            )
        # Continua para pedir PIN novamente (camada 5)

    # ════════════════════════════════════════════════════════════════
    # CAMADA 5 — Autenticação PIN
    # ════════════════════════════════════════════════════════════════
    auth_result = await authenticator.check(
        client_id=client_id,
        client=client,
        session_state=session_state,
        message_text=message_text,
        provider_id=provider_id,
    )

    # Atualizar session_state com dados de autenticação
    if auth_result.get("updated_session"):
        session_state.update(auth_result["updated_session"])

    if not auth_result["authenticated"]:
        if auth_result["message"]:
            await _send_response(
                instance_name, phone, auth_result["message"],
                conversation_id, provider_id,
            )

        # Salvar session_state atualizado
        if conversation_id:
            await session_manager.update_session(
                conversation_id, session_state, provider_id,
            )
        return

    # Se acabou de autenticar e tem mensagem de boas-vindas, enviar
    if auth_result["message"] and auth_result.get("updated_session", {}).get("authenticated_at"):
        await _send_response(
            instance_name, phone, auth_result["message"],
            conversation_id, provider_id,
        )

        # Salvar session_state atualizado
        if conversation_id:
            await session_manager.update_session(
                conversation_id, session_state, provider_id,
            )

        # Se a mensagem era um PIN, não processar pelo agente
        auth_step = session_state.get("auth_step")
        if auth_step == "done" and message_text.strip().isdigit():
            return

    # ════════════════════════════════════════════════════════════════
    # AGENTE IA — Clara processa a mensagem
    # ════════════════════════════════════════════════════════════════

    # Buscar contract_id do cliente
    contract_id: str = ""
    try:
        supabase = get_supabase_client()
        contract_result = (
            supabase.table("contracts")
            .select("id")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )
        if contract_result.data:
            contract_id = contract_result.data[0]["id"]
    except Exception as exc:
        logger.error(f"Erro ao buscar contract_id: {exc}")

    # Buscar histórico de chat
    chat_history: list[dict[str, str]] = []
    if conversation_id:
        chat_history = await _get_chat_history(conversation_id, provider_id)

    # Processar com o agente
    response = await telecom_agent.process(
        message_text=message_text,
        client_id=client_id,
        provider_id=provider_id,
        client_name=client.get("full_name", "cliente"),
        contract_id=contract_id,
        chat_history=chat_history,
    )

    # Enviar resposta
    await _send_response(
        instance_name, phone, response, conversation_id, provider_id,
    )

    # Atualizar sessão
    if conversation_id:
        await session_manager.update_session(
            conversation_id, session_state, provider_id,
        )

    logger.info(f"✅ Pipeline concluído | phone={phone} | instance={instance_name}")
