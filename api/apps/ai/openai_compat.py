"""OpenAI 호환 서버(Ollama·LM Studio·mlx_lm.server) 부르기. 사진 고르기는 비전 모델이어야 한다 (예: gemma4).

.env: OPENAI_COMPAT_BASE_URL=http://<맥 주소>:11434/v1 · OPENAI_COMPAT_MODEL=gemma4 · OPENAI_COMPAT_API_KEY(Ollama 는 비움)
"""
import json
import logging
import re

import requests
from django.conf import settings

from apps.ai.errors import AIBadAnswer, AIError

log = logging.getLogger(__name__)
_http = requests.Session()  # 같은 서버에 여러 번 부르니 연결을 다시 쓴다


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.OPENAI_COMPAT_API_KEY}"} if settings.OPENAI_COMPAT_API_KEY else {}


def chat_json(system: str, user_content, *, max_tokens: int | None = None, timeout: float | None = None) -> dict:
    """JSON 객체 하나로 답을 받는다. 생각하는 모델의 <think>…</think> 같은 앞뒤 글은 걷어 낸다"""
    base, model = settings.OPENAI_COMPAT_BASE_URL, settings.OPENAI_COMPAT_MODEL
    if not base or not model:
        raise AIError("로컬 AI 주소·모델이 설정되지 않았어요 (OPENAI_COMPAT_BASE_URL·OPENAI_COMPAT_MODEL).")
    body = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
    }
    if max_tokens:
        body["max_tokens"] = max_tokens
    try:
        r = _http.post(f"{base}/chat/completions", json=body, headers=_headers(), timeout=timeout or settings.AI_TIMEOUT_SECONDS)
        r.raise_for_status()
        choice = r.json()["choices"][0]
        text = choice["message"]["content"] or ""
        cut = choice.get("finish_reason") == "length"
    except requests.Timeout:
        raise AIError("로컬 AI 가 너무 오래 걸려요. 잠시 뒤에 다시 해 주세요.") from None
    except (requests.RequestException, KeyError, IndexError, ValueError):
        raise AIError("로컬 AI 서버에 연결하지 못했어요.") from None
    text = re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(m.group(0) if m else text)
    except ValueError:
        data = salvage(text)
        if data is None:
            log.warning("AI 답을 읽지 못함 (%s, %d자): %r", "길이 제한에 잘림" if cut else "JSON 아님", len(text), text[:300])
            raise AIBadAnswer("AI 답을 읽지 못했어요. 다시 해 주세요.") from None
        log.info("잘린 AI 답에서 %d개를 살렸어요", len(next(iter(data.values()))))
    if not isinstance(data, dict):
        raise AIBadAnswer("AI 답을 읽지 못했어요. 다시 해 주세요.")
    return data


def salvage(text: str) -> dict | None:
    """끝이 잘린 JSON 에서 다 쓴 항목만 건진다: {"photos":[{…},{…},{…  → 앞의 두 개"""
    items = []
    for raw in re.findall(r"\{[^{}]*\}", text):
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            items.append(obj)
    if any("index" in o for o in items):
        return {"photos": [o for o in items if "index" in o]}
    if any("id" in o for o in items):
        summary = re.search(r'"summary"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
        return {"summary": json.loads(f'"{summary.group(1)}"') if summary else "", "picks": [o for o in items if "id" in o]}
    return None


def check() -> str:
    """서버에 닿는지, 모델이 있는지 (/v1/models). check_external 이 부른다"""
    base, model = settings.OPENAI_COMPAT_BASE_URL, settings.OPENAI_COMPAT_MODEL
    if not base or not model:
        raise AIError("OPENAI_COMPAT_BASE_URL·OPENAI_COMPAT_MODEL 을 채워 주세요.")
    try:
        r = _http.get(f"{base}/models", headers=_headers(), timeout=10)
        r.raise_for_status()
        names = [m.get("id", "") for m in r.json().get("data", [])]
    except (requests.RequestException, ValueError, AttributeError) as e:
        raise AIError(f"{base} 에 닿지 않아요 ({e.__class__.__name__}). 주소와 OLLAMA_HOST=0.0.0.0 을 확인하세요.") from None
    if names and model not in names and f"{model}:latest" not in names:
        raise AIError(f"{base} 에 모델 {model} 이 없어요. 있는 모델: {', '.join(names[:10])}")
    return f"openai_compat {base} · {model}"
