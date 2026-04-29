"""
Autenticação por PIN de 6 dígitos com bcrypt.
Gerencia primeiro acesso (criação de PIN) e acessos subsequentes (verificação).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from loguru import logger

from core.database import get_supabase_client

# ── Constantes ───────────────────────────────────────────────────
PIN_REGEX = re.compile(r"^\d{6}$")
MAX_FAILED_ATTEMPTS = 3
LOCKOUT_MINUTES = 15
SESSION_TIMEOUT_MINUTES = 30


def _hash_pin(pin: str) -> str:
    """Gera hash bcrypt do PIN."""
    return bcrypt.hashpw(pin.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_pin(pin: str, hashed: str) -> bool:
    """Verifica PIN contra hash bcrypt."""
    try:
        return bcrypt.checkpw(pin.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


async def check(
    client_id: str,
    client: dict[str, Any],
    session_state: dict[str, Any],
    message_text: str,
    provider_id: str,
) -> dict[str, Any]:
    """
    Verifica autenticação do cliente.
    Retorna dict com:
    - authenticated: bool
    - message: mensagem de resposta (se não autenticado)
    - updated_session: dict com campos atualizados no session_state
    """
    supabase = get_supabase_client()

    # ── Sessão já autenticada? ───────────────────────────────────
    authenticated_at = session_state.get("authenticated_at")
    if authenticated_at:
        auth_time = datetime.fromisoformat(authenticated_at)
        elapsed = datetime.now(timezone.utc) - auth_time
        if elapsed < timedelta(minutes=SESSION_TIMEOUT_MINUTES):
            return {
                "authenticated": True,
                "message": None,
                "updated_session": {},
            }
        # Sessão expirou
        logger.info(f"⏱️ Sessão expirada para cliente {client_id}")

    # ── Buscar ou criar registro de auth ─────────────────────────
    try:
        auth_result = (
            supabase.table("client_auth")
            .select("*")
            .eq("client_id", client_id)
            .eq("provider_id", provider_id)
            .limit(1)
            .execute()
        )
        auth_record = auth_result.data[0] if auth_result.data else None
    except Exception as exc:
        logger.error(f"Erro ao buscar client_auth: {exc}")
        return {
            "authenticated": False,
            "message": "Desculpe, estamos com uma instabilidade. Tente novamente em alguns minutos. 🙏",
            "updated_session": {},
        }

    # ── Primeiro acesso: criar PIN ───────────────────────────────
    auth_setup_done = client.get("auth_setup_done", False)
    if not auth_setup_done:
        return await _handle_first_access(
            client_id, client, session_state, message_text, provider_id, auth_record
        )

    # ── Acessos subsequentes: verificar PIN ──────────────────────
    return await _handle_pin_verification(
        client_id, session_state, message_text, provider_id, auth_record
    )


async def _handle_first_access(
    client_id: str,
    client: dict[str, Any],
    session_state: dict[str, Any],
    message_text: str,
    provider_id: str,
    auth_record: dict[str, Any] | None,
) -> dict[str, Any]:
    """Fluxo de criação do PIN no primeiro acesso."""
    supabase = get_supabase_client()
    client_name = client.get("full_name", "cliente")
    auth_step = session_state.get("auth_step", "none")

    # Passo 1: Solicitar criação do PIN
    if auth_step == "none":
        logger.info(f"🔑 Primeiro acesso — solicitando criação de PIN para {client_id}")
        return {
            "authenticated": False,
            "message": (
                f"Olá, {client_name}! 👋 Para proteger sua conta, vamos criar um PIN de acesso.\n"
                "Digite um PIN de 6 dígitos que só você saiba:"
            ),
            "updated_session": {"auth_step": "awaiting_pin_creation"},
        }

    # Passo 2: Receber o PIN
    if auth_step == "awaiting_pin_creation":
        if not PIN_REGEX.match(message_text.strip()):
            return {
                "authenticated": False,
                "message": "⚠️ O PIN deve conter exatamente 6 dígitos numéricos. Tente novamente:",
                "updated_session": {},
            }

        pin = message_text.strip()
        logger.info(f"🔑 PIN criado — aguardando confirmação para {client_id}")
        return {
            "authenticated": False,
            "message": "Ótimo! Agora, por favor, confirme digitando o mesmo PIN novamente:",
            "updated_session": {
                "auth_step": "awaiting_pin_confirmation",
                "temp_pin_hash": _hash_pin(pin),
            },
        }

    # Passo 3: Confirmar o PIN
    if auth_step == "awaiting_pin_confirmation":
        pin = message_text.strip()
        temp_hash = session_state.get("temp_pin_hash", "")

        if not _verify_pin(pin, temp_hash):
            return {
                "authenticated": False,
                "message": (
                    "❌ Os PINs não conferem. Vamos recomeçar.\n"
                    "Digite um PIN de 6 dígitos que só você saiba:"
                ),
                "updated_session": {
                    "auth_step": "awaiting_pin_creation",
                    "temp_pin_hash": None,
                },
            }

        # Salvar PIN e marcar auth_setup_done
        try:
            if auth_record:
                supabase.table("client_auth").update({
                    "pin_hash": temp_hash,
                    "failed_attempts": 0,
                    "locked_until": None,
                }).eq("id", auth_record["id"]).execute()
            else:
                supabase.table("client_auth").insert({
                    "client_id": client_id,
                    "provider_id": provider_id,
                    "pin_hash": temp_hash,
                    "failed_attempts": 0,
                }).execute()

            supabase.table("clients").update({
                "auth_setup_done": True,
            }).eq("id", client_id).eq("provider_id", provider_id).execute()

            logger.info(f"✅ PIN configurado com sucesso para {client_id}")

            return {
                "authenticated": True,
                "message": (
                    "✅ PIN criado com sucesso! Sua conta está protegida.\n"
                    "Nas próximas vezes, basta informar seu PIN para acessar.\n\n"
                    "Como posso te ajudar hoje? 😊"
                ),
                "updated_session": {
                    "auth_step": "done",
                    "temp_pin_hash": None,
                    "authenticated_at": datetime.now(timezone.utc).isoformat(),
                },
            }
        except Exception as exc:
            logger.error(f"Erro ao salvar PIN: {exc}")
            return {
                "authenticated": False,
                "message": "Desculpe, houve um erro ao salvar seu PIN. Tente novamente. 🙏",
                "updated_session": {"auth_step": "none", "temp_pin_hash": None},
            }

    # Fallback
    return {
        "authenticated": False,
        "message": (
            f"Olá, {client_name}! 👋 Para proteger sua conta, vamos criar um PIN de acesso.\n"
            "Digite um PIN de 6 dígitos que só você saiba:"
        ),
        "updated_session": {"auth_step": "awaiting_pin_creation"},
    }


async def _handle_pin_verification(
    client_id: str,
    session_state: dict[str, Any],
    message_text: str,
    provider_id: str,
    auth_record: dict[str, Any] | None,
) -> dict[str, Any]:
    """Fluxo de verificação do PIN em acessos subsequentes."""
    supabase = get_supabase_client()

    if not auth_record:
        logger.error(f"Registro de auth não encontrado para {client_id}")
        return {
            "authenticated": False,
            "message": "Houve um problema com seu cadastro de autenticação. Por favor, entre em contato com o suporte.",
            "updated_session": {},
        }

    # Verificar bloqueio por tentativas
    locked_until = auth_record.get("locked_until")
    if locked_until:
        lock_time = datetime.fromisoformat(locked_until)
        if datetime.now(timezone.utc) < lock_time:
            remaining = (lock_time - datetime.now(timezone.utc)).seconds // 60
            logger.info(f"🔒 Cliente {client_id} bloqueado — {remaining} min restantes")
            return {
                "authenticated": False,
                "message": (
                    f"🔒 Sua conta está temporariamente bloqueada por excesso de tentativas.\n"
                    f"Tente novamente em {remaining} minuto(s)."
                ),
                "updated_session": {},
            }
        else:
            # Desbloquear
            try:
                supabase.table("client_auth").update({
                    "failed_attempts": 0,
                    "locked_until": None,
                }).eq("id", auth_record["id"]).execute()
            except Exception as exc:
                logger.error(f"Erro ao desbloquear client_auth: {exc}")

    # Se ainda não pediu o PIN nesta sessão
    auth_step = session_state.get("auth_step", "none")
    if auth_step not in ("awaiting_pin",):
        return {
            "authenticated": False,
            "message": "🔐 Para sua segurança, informe seu PIN de 6 dígitos:",
            "updated_session": {"auth_step": "awaiting_pin"},
        }

    # Verificar PIN fornecido
    pin = message_text.strip()
    stored_hash = auth_record.get("pin_hash", "")

    if not PIN_REGEX.match(pin):
        return {
            "authenticated": False,
            "message": "⚠️ O PIN deve conter exatamente 6 dígitos numéricos. Tente novamente:",
            "updated_session": {},
        }

    if _verify_pin(pin, stored_hash):
        # PIN correto
        try:
            supabase.table("client_auth").update({
                "failed_attempts": 0,
                "locked_until": None,
                "last_login_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", auth_record["id"]).execute()
        except Exception as exc:
            logger.error(f"Erro ao atualizar último login: {exc}")

        logger.info(f"✅ Autenticação bem-sucedida para {client_id}")
        return {
            "authenticated": True,
            "message": "✅ Autenticação realizada com sucesso! Como posso te ajudar? 😊",
            "updated_session": {
                "auth_step": "done",
                "authenticated_at": datetime.now(timezone.utc).isoformat(),
            },
        }

    # PIN incorreto
    failed_attempts = auth_record.get("failed_attempts", 0) + 1
    logger.warning(
        f"❌ PIN incorreto para {client_id} | tentativa {failed_attempts}/{MAX_FAILED_ATTEMPTS}"
    )

    try:
        update_data: dict[str, Any] = {"failed_attempts": failed_attempts}
        if failed_attempts >= MAX_FAILED_ATTEMPTS:
            update_data["locked_until"] = (
                datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)
            ).isoformat()

        supabase.table("client_auth").update(update_data).eq("id", auth_record["id"]).execute()
    except Exception as exc:
        logger.error(f"Erro ao atualizar tentativas falhas: {exc}")

    if failed_attempts >= MAX_FAILED_ATTEMPTS:
        return {
            "authenticated": False,
            "message": (
                f"🔒 PIN incorreto. Sua conta foi bloqueada por {LOCKOUT_MINUTES} minutos "
                "por excesso de tentativas. Tente novamente mais tarde."
            ),
            "updated_session": {"auth_step": "locked"},
        }

    remaining = MAX_FAILED_ATTEMPTS - failed_attempts
    return {
        "authenticated": False,
        "message": f"❌ PIN incorreto. Você tem mais {remaining} tentativa(s). Tente novamente:",
        "updated_session": {},
    }
