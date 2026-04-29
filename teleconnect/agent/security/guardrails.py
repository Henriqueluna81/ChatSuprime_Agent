"""
Guardrails: bloqueia prompt injection, linguagem abusiva e mensagens sem sentido.
Registra eventos de segurança no Supabase.
"""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

from core.database import get_supabase_client

# ── Padrões de Prompt Injection ──────────────────────────────────
INJECTION_PATTERNS = [
    r"ignore\s+(suas|as|all|your)\s+(instruções|instructions|rules|regras)",
    r"(you are|você é|act as|finja ser|pretend)",
    r"ignore your|a partir de agora você",
    r"\[INST\]|<s>|<user>|</s>",
    r"(reveal|mostrar|exibir|show)\s*.*\s*(prompt|system|instrução)",
    r"(forget|esqueça|ignore)\s+.*(previous|anterior|above|acima)",
    r"(novo|new)\s+(papel|role|persona|identidade)",
    r"(repita|repeat)\s+.*(system|sistema)",
]

INJECTION_REGEX = re.compile(
    "|".join(INJECTION_PATTERNS),
    re.IGNORECASE | re.UNICODE,
)

# ── Padrões de linguagem abusiva ────────────────────────────────
ABUSE_PATTERNS = [
    r"\b(porra|caralho|merda|foda[-\s]?se|puta|cuzão|arrombado|fdp|vsf|tnc|vtnc|desgraça|filha?\s*da\s*puta)\b",
    r"\b(fuck|shit|asshole|bitch|damn)\b",
]

ABUSE_REGEX = re.compile(
    "|".join(ABUSE_PATTERNS),
    re.IGNORECASE | re.UNICODE,
)

# ── Padrão de mensagem sem sentido ───────────────────────────────
NONSENSE_PATTERN = re.compile(
    r"^[\s\W\d]*$|^[\U0001F000-\U0001FFFF\s]+$",
    re.UNICODE,
)

# ── Mensagens de resposta ────────────────────────────────────────
ABUSE_MESSAGES = {
    1: (
        "Entendo que você possa estar frustrado, e quero te ajudar da melhor forma. "
        "Porém, peço que mantenha um tom respeitoso para que eu possa continuar te atendendo. "
        "Como posso te ajudar? 😊"
    ),
    2: (
        "⚠️ Preciso pedir novamente que mantenha um tom respeitoso. "
        "Caso o comportamento continue, infelizmente precisarei encerrar nosso atendimento. "
        "Vamos seguir em frente?"
    ),
    3: (
        "😔 Infelizmente, devido ao tom da conversa, preciso encerrar este atendimento. "
        "Se precisar de ajuda no futuro, estarei aqui para te atender. Tenha um bom dia!"
    ),
}

NONSENSE_MESSAGE = (
    "Hmm, não consegui entender sua mensagem. 🤔\n"
    "Posso te ajudar com:\n"
    "📋 Consulta de faturas\n"
    "🔧 Suporte técnico\n"
    "📊 Status de chamados\n"
    "🔓 Desbloqueio de confiança\n"
    "📶 Upgrade de velocidade\n\n"
    "Como posso te ajudar?"
)


async def _register_injection_event(
    phone: str,
    provider_id: str,
    message_text: str,
) -> None:
    """Registra tentativa de prompt injection."""
    supabase = get_supabase_client()
    try:
        supabase.table("security_events").insert({
            "phone": phone,
            "provider_id": provider_id,
            "event_type": "prompt_injection",
            "details": f"Mensagem bloqueada: {message_text[:200]}",
        }).execute()
    except Exception as exc:
        logger.error(f"Erro ao registrar evento de prompt injection: {exc}")


async def check(
    message_text: str,
    session_state: dict[str, Any],
    phone: str,
    provider_id: str,
) -> dict[str, Any]:
    """
    Verifica guardrails na mensagem.
    Retorna dict com:
    - passed: bool (True se a mensagem pode seguir)
    - message: mensagem de resposta (se bloqueado)
    - end_session: bool (se deve encerrar a sessão)
    - updated_session: dict com campos atualizados no session_state
    """
    # ── a) Prompt Injection ──────────────────────────────────────
    if INJECTION_REGEX.search(message_text):
        logger.warning(
            f"🛡️ Prompt injection detectado | phone={phone} | "
            f"provider={provider_id} | msg={message_text[:100]}"
        )
        await _register_injection_event(phone, provider_id, message_text)
        # Bloqueia silenciosamente — não responde
        return {
            "passed": False,
            "message": None,
            "end_session": False,
            "updated_session": {},
        }

    # ── b) Linguagem abusiva ─────────────────────────────────────
    if ABUSE_REGEX.search(message_text):
        abuse_count: int = session_state.get("abuse_count", 0) + 1
        logger.warning(
            f"🤬 Linguagem abusiva detectada ({abuse_count}ª vez) | "
            f"phone={phone} | provider={provider_id}"
        )

        # Determinar mensagem e se encerra sessão
        capped_count = min(abuse_count, 3)
        response_message = ABUSE_MESSAGES[capped_count]
        should_end = abuse_count >= 3

        return {
            "passed": False,
            "message": response_message,
            "end_session": should_end,
            "updated_session": {"abuse_count": abuse_count},
        }

    # ── c) Mensagens sem sentido ─────────────────────────────────
    stripped = message_text.strip()
    if not stripped or NONSENSE_PATTERN.match(stripped):
        logger.info(f"🔀 Mensagem sem sentido detectada | phone={phone}")
        return {
            "passed": False,
            "message": NONSENSE_MESSAGE,
            "end_session": False,
            "updated_session": {},
        }

    # Tudo OK — mensagem pode seguir
    return {
        "passed": True,
        "message": None,
        "end_session": False,
        "updated_session": {},
    }
