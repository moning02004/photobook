"""사진 고르기 AI. AI_PROVIDER=openai_compat 이면 Ollama 같은 OpenAI 호환 서버의 비전 모델(기본 gemma4), none 이면 끔."""
from django.conf import settings

from apps.ai.errors import AIBadAnswer, AIError


def enabled() -> bool:
    return settings.AI_PROVIDER == "openai_compat"


def model_name() -> str:
    return settings.OPENAI_COMPAT_MODEL if enabled() else ""


def chat_json(system: str, user_content, *, max_tokens: int | None = None, timeout: float | None = None) -> dict:
    if not enabled():
        raise AIError("AI 가 꺼져 있어요.")
    from apps.ai import openai_compat
    return openai_compat.chat_json(system, user_content, max_tokens=max_tokens, timeout=timeout)


def check() -> str:
    from apps.ai import openai_compat
    return openai_compat.check()


__all__ = ["AIBadAnswer", "AIError", "chat_json", "check", "enabled", "model_name"]
