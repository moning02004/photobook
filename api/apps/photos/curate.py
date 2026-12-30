"""'2026년 10월 베스트 뽑아줘' → 포토북 사진 고르기.

1. 말 읽기    날짜·장 수는 규칙으로 먼저 읽고(정확·빠름), AI 는 주제·제목만 보탠다.
2. 후보       기간 안의 사진 → 거의 같은 사진(dHash·연속 촬영)은 가장 선명한 것만 → 흐린 사진 빼기 →
              그래도 많으면 시간대별로 고르게 AI_MAX_CANDIDATES 장까지.
3. 점수       아직 이 모델이 안 본 사진만 AI_BATCH_SIZE 장씩 비전 모델에 보내 0~10점 + 한 줄 설명. DB 에 남겨 다시 쓴다.
4. 고르기     점수 높은 순으로 3배수를 AI 에 글로 보내 주제에 맞는 N 장과 이유·요약을 받는다.
              AI 가 꺼져 있거나 실패하면 점수(없으면 선명도) 순 + 비슷한 사진 피하기로 고른다.
"""
import base64
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timedelta
from time import monotonic
from zoneinfo import ZoneInfo

from django.conf import settings

from apps import ai
from apps.files import images, storage
from apps.photos.models import Photo

log = logging.getLogger(__name__)
KST = ZoneInfo("Asia/Seoul")
DEFAULT_COUNT = 24
MAX_COUNT = 100
WEEKS = ["첫", "둘", "셋", "넷", "다섯"]
SEASONS = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 2)}


# ---- 1. 말 읽기 ------------------------------------------------------------------

def _month_range(y: int, m: int) -> tuple[date, date]:
    start = date(y, m, 1)
    end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return start, end


def parse_rules(prompt: str, today: date) -> dict:
    """규칙으로 읽은 {start, end, count} (못 읽은 것은 빠진다)"""
    p = prompt.replace(" ", "")
    out: dict = {}
    m = re.search(r"(\d{1,3})(?:장|개|컷)", p)
    if m:
        out["count"] = max(1, min(MAX_COUNT, int(m.group(1))))
    year = None
    if (m := re.search(r"(20\d{2})년", p)):
        year = int(m.group(1))
    elif "작년" in p or "지난해" in p:
        year = today.year - 1
    elif "올해" in p or "올한해" in p:
        year = today.year

    if (m := re.search(r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})[~∼-](?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})", p)):
        y2 = int(m.group(4) or m.group(1))
        out["start"], out["end"] = date(int(m.group(1)), int(m.group(2)), int(m.group(3))), date(y2, int(m.group(5)), int(m.group(6)))
    elif (m := re.search(r"(\d{1,2})월(첫|둘|셋|넷|다섯|마지막)째?주", p)) and 1 <= int(m.group(1)) <= 12:
        mo = int(m.group(1))
        y = year or (today.year if mo <= today.month else today.year - 1)
        first, last = _month_range(y, mo)
        if m.group(2) == "마지막":
            out["start"], out["end"] = last - timedelta(days=6), last
        else:  # 1일부터 7일씩 (첫 주 = 1~7일)
            k = WEEKS.index(m.group(2))
            out["start"] = first + timedelta(days=7 * k)
            out["end"] = min(last, out["start"] + timedelta(days=6))
    elif (m := re.search(r"(\d{1,2})월(\d{1,2})일?[~∼-](?:(\d{1,2})월)?(\d{1,2})일", p)):
        y = year or today.year
        out["start"] = date(y, int(m.group(1)), int(m.group(2)))
        out["end"] = date(y, int(m.group(3) or m.group(1)), int(m.group(4)))
    elif (m := re.search(r"(\d{1,2})월(?:부터|~|∼|-)(\d{1,2})월", p)):
        y = year or today.year
        out["start"] = _month_range(y, int(m.group(1)))[0]
        out["end"] = _month_range(y, int(m.group(2)))[1]
    elif (m := re.search(r"(\d{1,2})월", p)) and 1 <= int(m.group(1)) <= 12:
        mo = int(m.group(1))
        y = year or (today.year if mo <= today.month else today.year - 1)
        out["start"], out["end"] = _month_range(y, mo)
    elif "이번주" in p or "이번 주" in prompt:
        out["start"], out["end"] = today - timedelta(days=today.weekday()), today
    elif "지난주" in p:
        start = today - timedelta(days=today.weekday() + 7)
        out["start"], out["end"] = start, start + timedelta(days=6)
    elif "이번달" in p:
        out["start"], out["end"] = today.replace(day=1), today
    elif "지난달" in p:
        prev = today.replace(day=1) - timedelta(days=1)
        out["start"], out["end"] = _month_range(prev.year, prev.month)
    elif (m := re.search(r"(?:최근|지난)(\d{1,3})일", p)):
        out["start"], out["end"] = today - timedelta(days=int(m.group(1)) - 1), today
    else:
        for name, (a, b) in SEASONS.items():
            if name in p:
                y = year or (today.year if a <= today.month else today.year - 1)
                out["start"] = date(y, a, 1)
                out["end"] = _month_range(y + 1 if b < a else y, b)[1]
                break
        else:
            if year:
                out["start"], out["end"] = date(year, 1, 1), date(year, 12, 31)
    return out


PARSE_SYSTEM = """너는 가족 사진첩 도우미다. 사용자의 부탁 한 줄에서 포토북 조건을 읽는다.
오늘은 {today} 이다. 아래 키를 가진 JSON 객체 하나로만 답한다.
{{"start": "YYYY-MM-DD 또는 null", "end": "YYYY-MM-DD 또는 null", "count": 정수 또는 null,
  "theme": "날짜·장 수를 뺀 주제 (예: '아이가 웃는 사진', '바다'). 그냥 베스트면 빈 문자열",
  "title": "포토북 제목 (한국어 20자 이내, 예: '2026년 10월 베스트')"}}"""


TIME_WORDS = re.compile(r"\d|년|월|주|어제|오늘|그제|작년|올해|재작년|지난|이번|요즘|최근|봄|여름|가을|겨울|설날|추석|연말|방학")


def parse_prompt(prompt: str, today: date | None = None, period: dict | None = None) -> dict:
    """period: 화면에서 고른 기간 {"start","end"} — 부탁 속 날짜보다 먼저"""
    today = today or datetime.now(KST).date()
    rules = parse_rules(prompt, today)
    llm: dict = {}
    if ai.enabled() and prompt.strip():
        try:
            llm = ai.chat_json(PARSE_SYSTEM.format(today=today.isoformat()), prompt, max_tokens=1500)
        except ai.AIError as e:
            log.info("프롬프트 읽기 AI 실패: %s", e)

    def as_date(v):
        try:
            return date.fromisoformat(str(v)[:10]) if v else None
        except ValueError:
            return None

    # AI 가 정한 날짜는 부탁에 때를 가리키는 말이 있을 때만 (없는데 '이번 달' 로 지어내는 일이 있다)
    llm_dates = bool(TIME_WORDS.search(prompt))
    start = rules.get("start") or (as_date(llm.get("start")) if llm_dates else None)
    end = rules.get("end") or (as_date(llm.get("end")) if llm_dates else None)
    if period and (period.get("start") or period.get("end")):
        start, end = as_date(period.get("start")), as_date(period.get("end"))
    if start and end and end < start:
        start, end = end, start
    # 기간이 없으면 기간 없이 (고른 사진 모음 전체에서)
    count = rules.get("count") or llm.get("count") or DEFAULT_COUNT
    try:
        count = max(1, min(MAX_COUNT, int(count)))
    except (TypeError, ValueError):
        count = DEFAULT_COUNT
    theme = str(llm.get("theme") or "").strip()[:100]
    if re.fullmatch(r"(베스트|best|좋은 ?사진|잘 나온 ?사진)?", theme, re.I):
        theme = ""
    title = str(llm.get("title") or "").strip()[:40] or default_title(start, end)
    return {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None,
            "count": count, "theme": theme, "title": title}


def default_title(start: date | None, end: date | None) -> str:
    if start and end and start.day == 1 and start.month == end.month and start.year == end.year:
        return f"{start.year}년 {start.month}월 베스트"  # 한 달 전부 또는 이번 달(오늘까지)
    if start and end and (start.month, start.day) == (1, 1) and start.year == end.year and end.month == 12 and end.day == 31:
        return f"{start.year}년 베스트"
    if start and end:
        return f"{start.month}.{start.day} ~ {end.month}.{end.day} 베스트"
    if start:
        return f"{start.year}.{start.month}.{start.day} 부터 베스트"
    if end:
        return f"{end.year}.{end.month}.{end.day} 까지 베스트"
    return "우리 가족 베스트"


# ---- 2. 후보 --------------------------------------------------------------------

def visible(group_id: int, source_ids: list[int] | None = None):
    qs = Photo.objects.filter(group_id=group_id).exclude(key="")
    return qs.filter(source_id__in=source_ids) if source_ids else qs


def empty_reason(group_id: int, criteria: dict, source_ids: list[int] | None = None) -> str:
    """후보가 없을 때: 사진이 언제부터 언제까지 있는지 알려 준다"""
    from django.db.models import Max, Min
    r = visible(group_id, source_ids).aggregate(first=Min("taken_at"), last=Max("taken_at"))
    if not r["first"]:
        return "가져온 사진이 아직 없어요. 사진 모음을 넣었다면 다 가져온 뒤에 다시 해 보세요."
    span = f"{r['first'].astimezone(KST):%Y.%m.%d} ~ {r['last'].astimezone(KST):%Y.%m.%d}"
    period = f"{criteria.get('start') or '처음'} ~ {criteria.get('end') or '지금'}"
    return f"{period} 에 찍은 사진이 없어요. 사진은 {span} 에 찍혀 있어요. 기간을 바꿔 보세요."


def pool_size(count: int) -> int:
    """AI 에게 보여 줄 후보 수: 고를 장 수의 몇 배만 (사진을 다 보면 로컬 모델이 오래 걸린다)"""
    return min(settings.AI_MAX_CANDIDATES, max(count * settings.AI_POOL_FACTOR, 36))


def candidates(group_id: int, criteria: dict, source_ids: list[int] | None = None, limit: int | None = None) -> list[Photo]:
    qs = visible(group_id, source_ids)
    if criteria.get("start"):
        qs = qs.filter(taken_at__gte=datetime.combine(date.fromisoformat(criteria["start"]), time.min, KST))
    if criteria.get("end"):
        qs = qs.filter(taken_at__lt=datetime.combine(date.fromisoformat(criteria["end"]) + timedelta(days=1), time.min, KST))
    # 고르기에 쓰는 칸만 (큰 JSON·키는 빼고)
    photos = list(qs.order_by("taken_at").only("id", "taken_at", "sharpness", "dhash", "ai_score", "ai_caption",
                                               "ai_model", "key", "thumb_key", "people", "tags", "filename"))
    return prefilter(photos, limit or settings.AI_MAX_CANDIDATES)


def prefilter(photos: list[Photo], limit: int) -> list[Photo]:
    """거의 같은 사진은 가장 선명한 것만, 아주 흐린 것은 빼고, 많으면 시간대별로 고르게"""
    kept: list[Photo] = []
    for p in photos:  # 찍은 순서 — 연속 촬영은 붙어 있다
        twin = next((k for k in reversed(kept[-8:])
                     if abs((p.taken_at - k.taken_at).total_seconds()) < 600 and images.hamming(p.dhash, k.dhash) <= 10), None)
        if twin is None:
            kept.append(p)
        elif (p.sharpness or 0) > (twin.sharpness or 0):
            kept[kept.index(twin)] = p
    sharp = sorted(p.sharpness for p in kept if p.sharpness is not None)
    if len(sharp) >= 20:
        floor = sharp[len(sharp) // 10]  # 가장 흐린 10% 빼기
        kept = [p for p in kept if p.sharpness is None or p.sharpness >= floor]
    if len(kept) <= limit:
        return kept
    # 시간대별 칸으로 나눠 칸마다 가장 선명한 것부터
    buckets = [kept[i * len(kept) // limit:(i + 1) * len(kept) // limit] for i in range(limit)]
    return [max(b, key=lambda p: (p.ai_score or 0, p.sharpness or 0)) for b in buckets if b]


# ---- 3. 점수 --------------------------------------------------------------------

SCORE_SYSTEM = """너는 가족 사진첩 편집자다. 사진 {n}장을 받는다 (보내는 순서대로 1번부터).
각 사진을 포토북에 넣을 만한지 0~10점으로 매긴다. 기준: 표정·순간(웃음, 눈 뜸), 구도, 초점·노출, 이야기가 있는지.
흔들리거나 눈 감았거나 영수증·스크린샷·문서 사진은 낮게.
JSON 객체 하나로만 답한다: {{"photos": [{{"index": 1, "score": 7.5, "caption": "한국어 한 줄 설명 (무엇이 보이는지, 40자 이내)"}}]}}"""


def _b64(photo: Photo) -> str | None:
    try:
        return base64.standard_b64encode(images.for_ai(storage.get_bytes(photo.key))).decode()
    except Exception:
        return None


def _ask_scores(photos: list[Photo]) -> tuple[list[tuple[Photo, str]], dict]:
    """한 묶음: 사진을 작게 줄여 보내고 답을 받는다 (일꾼 스레드에서 — DB 는 건드리지 않는다)"""
    batch = [(p, b) for p in photos if (b := _b64(p))]
    if not batch:
        return [], {}
    content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for _, b in batch]
    content.append({"type": "text", "text": f"사진 {len(batch)}장에 점수를 매겨 줘."})
    # 답 길이·기다릴 시간에 상한: 모델이 JSON 을 못 끝내고 계속 쓰면 그 묶음만 건너뛴다.
    # 한국어 설명은 토큰을 많이 쓰고 생각하는 모델은 생각한 글도 여기에 들어가니 넉넉히
    return batch, ai.chat_json(SCORE_SYSTEM.format(n=len(batch)), content, max_tokens=1500 + 250 * len(batch),
                               timeout=settings.AI_BATCH_TIMEOUT_SECONDS)


def _eta(seconds: float) -> str:
    if seconds < 60:
        return "곧 끝나요"
    return f"약 {round(seconds / 60)}분 남음"


def score(photos: list[Photo], progress=None) -> None:
    """이 모델로 아직 안 본 사진만 점수 매기기 (결과는 DB 에 바로 남긴다 — 중간에 끊겨도 다음에 이어서).
    AI_CONCURRENCY 묶음씩 동시에 보낸다 (Ollama 는 OLLAMA_NUM_PARALLEL 만큼 함께 처리)."""
    model = ai.model_name()
    todo = [p for p in photos if p.ai_model != model or p.ai_score is None]
    if not todo:
        return
    size = settings.AI_BATCH_SIZE
    batches = [todo[i:i + size] for i in range(0, len(todo), size)]
    if progress:
        progress(f"사진 보는 중 0/{len(todo)}")
    started, seen, failed = monotonic(), 0, 0
    with ThreadPoolExecutor(max_workers=settings.AI_CONCURRENCY) as pool:
        futures = [pool.submit(_ask_scores, b) for b in batches]
        for fut in as_completed(futures):
            try:
                batch, data = fut.result()
            except ai.AIError as e:
                log.warning("점수 매기기 실패: %s", e)
                failed += 1
                if failed == len(futures) or (seen == 0 and failed >= settings.AI_CONCURRENCY):
                    for f in futures:
                        f.cancel()
                    raise  # 처음 묶음들부터 안 되면 서버 문제 — 사용자에게 알린다
                continue
            seen += len(batch)
            _save_scores(batch, data, model)
            if progress:
                left = (monotonic() - started) / max(seen, 1) * (len(todo) - seen)
                progress(f"사진 보는 중 {seen}/{len(todo)} · {_eta(left)}")


def _save_scores(batch: list[tuple[Photo, str]], data: dict, model: str) -> None:
    by_index = {}
    for row in data.get("photos") or []:
        try:
            by_index[int(row.get("index"))] = row
        except (TypeError, ValueError, AttributeError):
            continue
    changed = []
    for n, (p, _) in enumerate(batch, 1):
        row = by_index.get(n)
        if not row:
            continue
        try:
            p.ai_score = max(0.0, min(10.0, float(row.get("score"))))
        except (TypeError, ValueError):
            continue
        p.ai_caption, p.ai_model = str(row.get("caption") or "")[:300], model
        changed.append(p)
    Photo.objects.bulk_update(changed, ["ai_score", "ai_caption", "ai_model"])


# ---- 4. 고르기 ------------------------------------------------------------------

PICK_SYSTEM = """너는 가족 포토북 편집자다. 후보 사진 목록(번호, 찍은 때, 점수, 설명)을 받는다.
주제에 맞고 잘 나온 사진 {count}장을 고른다. 같은 장면만 몰리지 않게 기간 전체에서 고르게, 점수가 높은 것을 먼저.
주제: {theme}
JSON 객체 하나로만 답한다:
{{"summary": "이 포토북 한두 문장 소개 (한국어)", "picks": [{{"id": 번호, "reason": "고른 이유 한 줄 (한국어, 40자 이내)"}}]}}"""


def _spread_pick(pool: list[Photo], count: int) -> list[Photo]:
    """점수 순으로, 이미 고른 것과 너무 비슷하거나(dHash) 30초 안에 찍힌 것은 건너뛴다"""
    picked: list[Photo] = []
    for p in sorted(pool, key=lambda p: (-(p.ai_score if p.ai_score is not None else -1), -(p.sharpness or 0))):
        if any(images.hamming(p.dhash, q.dhash) <= 12 or abs((p.taken_at - q.taken_at).total_seconds()) < 30 for q in picked):
            continue
        picked.append(p)
        if len(picked) >= count:
            break
    if len(picked) < count:  # 너무 깐깐했으면 남은 것으로 채운다
        rest = [p for p in pool if p not in picked]
        picked += rest[:count - len(picked)]
    return picked


def pick(pool: list[Photo], criteria: dict) -> tuple[list[tuple[Photo, str]], str]:
    count = min(criteria.get("count") or DEFAULT_COUNT, len(pool))
    shortlist = _spread_pick(pool, min(len(pool), max(count * 3, count + 10)))
    if ai.enabled() and shortlist and any(p.ai_caption for p in shortlist):
        lines = [f"{p.id} | {p.taken_at.astimezone(KST):%Y-%m-%d %H:%M} | {p.ai_score if p.ai_score is not None else '-'} | "
                 f"{p.ai_caption or p.filename}{' | 인물: ' + ', '.join(p.people) if p.people else ''}" for p in shortlist]
        try:
            data = ai.chat_json(PICK_SYSTEM.format(count=count, theme=criteria.get("theme") or "그 기간의 베스트"),
                                "번호 | 찍은 때 | 점수 | 설명\n" + "\n".join(lines), max_tokens=2000 + 150 * count)
            by_id = {p.id: p for p in shortlist}
            chosen, seen = [], set()
            for row in data.get("picks") or []:
                try:
                    pid = int(row.get("id"))
                except (TypeError, ValueError, AttributeError):
                    continue
                if pid in by_id and pid not in seen:
                    seen.add(pid)
                    chosen.append((by_id[pid], str(row.get("reason") or by_id[pid].ai_caption)[:300]))
            if len(chosen) >= math.ceil(count / 2):
                for p in _spread_pick([p for p in shortlist if p.id not in seen], count - len(chosen)):
                    chosen.append((p, p.ai_caption))
                return chosen[:count], str(data.get("summary") or "")[:1000]
        except ai.AIError as e:
            log.info("고르기 AI 실패, 점수 순으로: %s", e)
    return [(p, p.ai_caption) for p in shortlist[:count]], ""
