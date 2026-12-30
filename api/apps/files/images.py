"""사진을 다시 그려 저장한다: 방향 바로잡기, EXIF(위치 등) 지우기, webp 화면용 + 작은 사진.
고르기 전에 쓰는 값도 여기서 잰다: 선명도(흔들린 사진 거르기), dHash(연속 촬영·같은 사진 거르기)."""
import io
from dataclasses import dataclass
from datetime import UTC, datetime

from PIL import ExifTags, Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 120_000_000  # 압축 폭탄 막기

FULL_EDGE = 1600   # 화면용 긴 변
THUMB_EDGE = 480   # 목록·AI 용
AI_EDGE = 768      # AI 에 보내는 긴 변 (gemma 비전 입력 크기 근처)

try:  # HEIC(아이폰) 도 읽는다 — 없으면 그냥 넘어간다
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # pragma: no cover
    pass


class BadImage(ValueError):
    pass


@dataclass
class Processed:
    full: bytes
    thumb: bytes
    width: int
    height: int
    sharpness: float
    dhash: str
    taken_at: datetime | None


def open_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise BadImage("사진을 읽지 못했어요. JPG·PNG·WEBP·HEIC 사진을 올려 주세요.") from e
    return img


def _taken_at(img: Image.Image) -> datetime | None:
    try:
        exif = img.getexif()
        raw = exif.get_ifd(ExifTags.IFD.Exif).get(ExifTags.Base.DateTimeOriginal) or exif.get(ExifTags.Base.DateTime)
        if raw:
            # EXIF 시각에는 시간대가 없다 → 한국 시간으로 본다
            from zoneinfo import ZoneInfo
            return datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S").replace(tzinfo=ZoneInfo("Asia/Seoul")).astimezone(UTC)
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return None


def _encode(img: Image.Image, edge: int, quality: int, fmt: str = "WEBP") -> bytes:
    copy = img.copy()
    copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    if fmt == "JPEG" and copy.mode != "RGB":
        copy = copy.convert("RGB")
    out = io.BytesIO()
    copy.save(out, fmt, quality=quality, **({"method": 4} if fmt == "WEBP" else {"optimize": True}))
    return out.getvalue()


def sharpness(img: Image.Image) -> float:
    """가장자리 세기의 분산 (라플라시안 근사). 흔들리거나 초점이 나간 사진일수록 작다. 같은 크기(480px)에서 잰다"""
    g = img.convert("L")
    g.thumbnail((THUMB_EDGE, THUMB_EDGE))
    edges = g.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128))
    return round(ImageStat.Stat(edges).var[0], 2)


def dhash(img: Image.Image) -> str:
    """64비트 차이 해시 (16자리 16진수). 해밍 거리가 작으면 거의 같은 사진"""
    g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    if not a or not b:
        return 64
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def process(data: bytes) -> Processed:
    img = open_image(data)
    taken = _taken_at(img)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    full = _encode(img, FULL_EDGE, 84)
    width, height = img.size
    return Processed(full=full, thumb=_encode(img, THUMB_EDGE, 78), width=width, height=height,
                     sharpness=sharpness(img), dhash=dhash(img), taken_at=taken)


def for_ai(data: bytes) -> bytes:
    """AI 에 보낼 JPEG (작게 — 로컬 모델이 빨리 읽게)"""
    img = ImageOps.exif_transpose(open_image(data))
    return _encode(img, AI_EDGE, 82, "JPEG")


def to_jpeg(data: bytes, quality: int = 92) -> bytes:
    """보정한 사진(브라우저가 그린 것)을 다시 그려 EXIF 없이 JPEG 로"""
    img = open_image(data)
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()
