"""키즈노트 글 정보(Note.raw)에서 화면에 쓸 것 뽑기: 생활 기록(기분·식사·수면 …), 공감·댓글 수, 반 이름.

키즈노트는 공개 API 가 아니라 항목 이름이 정해져 있지 않다. 그래서 이름에 든 낱말로 넓게 찾고,
값이 없거나 읽을 수 없는 항목은 버린다 (화면에서는 있는 것만 보인다). 실제 응답을 보고 여기만 고치면
이미 받은 글에도 바로 맞게 나온다 (원본을 그대로 두므로).
"""
import json

# (이름에 든 낱말, 보여 줄 이름) — 앞의 것이 먼저
LABELS = [
    ("mood", "기분"), ("feeling", "기분"), ("emotion", "기분"),
    ("health", "건강"), ("condition", "건강"),
    ("temperature", "체온"), ("fever", "체온"),
    ("meal", "식사"), ("lunch", "식사"), ("eat", "식사"),
    ("snack", "간식"),
    ("sleep", "수면"), ("nap", "수면"),
    ("poo", "배변"), ("defecation", "배변"), ("bowel", "배변"), ("stool", "배변"),
    ("pee", "소변"), ("urine", "소변"),
    ("medic", "투약"), ("weather", "날씨"),
]
SKIP = ("id", "url", "image", "picture", "video", "file", "date", "created", "modified", "num_", "count", "author",
        "title", "content", "body", "class", "child", "center", "enrollment", "comment", "like", "heart", "is_", "has_")
WORDS = {
    "good": "좋음", "great": "아주 좋음", "best": "아주 좋음", "normal": "보통", "usual": "보통", "ok": "보통", "so_so": "보통",
    "bad": "나쁨", "not_good": "좋지 않음", "poor": "좋지 않음", "sick": "아픔",
    "much": "많이", "more": "많이", "lot": "많이", "enough": "정량", "full": "정량", "all": "다 먹음", "half": "반",
    "less": "조금", "little": "조금", "few": "조금", "none": "없음", "no": "없음", "yes": "있음",
    "hard": "단단함", "soft": "무름", "watery": "묽음", "diarrhea": "설사", "sunny": "맑음", "cloudy": "흐림", "rainy": "비",
}
PICK = ("display", "label", "text", "name", "value", "status", "state", "description")


def extract(raw_text: str) -> dict:
    try:
        raw = json.loads(raw_text) if raw_text else {}
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    return {"records": records(raw), "likes": _count(raw, "num_likes", "like_count", "likes_count", "num_hearts",
                                                      "heart_count", "likes"),
            "comments": _count(raw, "num_comments", "comment_count", "comments_count", "comments"),
            "class_name": _text(raw.get("class_name") or raw.get("class") or "")}


def records(raw: dict) -> list[dict]:
    out: list[dict] = []
    seen = set()

    def visit(d: dict, depth: int):
        for key, value in d.items():
            k = str(key).lower()
            if isinstance(value, dict) and depth == 0 and not _label(k):
                visit(value, 1)  # 예: {"daily_life": {"mood": …}}
                continue
            label = _label(k)
            if not label or any(s in k for s in SKIP):
                continue
            text = _value(value, k)
            if text and (label, text) not in seen:
                seen.add((label, text))
                out.append({"label": label, "value": text})
    visit(raw, 0)
    return out[:12]


def _label(key: str) -> str | None:
    return next((label for word, label in LABELS if word in key), None)


def _value(v, key: str) -> str:
    if isinstance(v, bool) or v is None:
        return ""
    if isinstance(v, (int, float)):
        if "temperature" in key or "fever" in key:
            return f"{v:g}℃" if 30 <= float(v) <= 45 else ""
        return f"{v:g}" if not isinstance(v, bool) else ""
    if isinstance(v, dict):
        return next((t for k in PICK if (t := _value(v.get(k), key))), "")
    if isinstance(v, list):
        return ", ".join(t for t in (_value(x, key) for x in v[:5]) if t)[:60]
    return _text(v)


def _text(v) -> str:
    if isinstance(v, dict):
        v = next((v[k] for k in PICK if isinstance(v.get(k), str) and v.get(k)), "")
    s = " ".join(str(v or "").split())
    if not s or len(s) > 60 or s.startswith(("http://", "https://")):
        return ""
    return WORDS.get(s.lower(), s)


def _count(raw: dict, *keys) -> int | None:
    for k in keys:
        v = raw.get(k)
        if isinstance(v, list):
            return len(v)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            return int(v)
    return None
