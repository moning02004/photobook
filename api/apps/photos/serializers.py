"""JSON 모양. 목록은 한 번에 읽은 값만 쓴다 (행마다 쿼리하지 않게)."""
from apps.files.storage import url_for
from apps.photos.models import Book, Export, Photo, Source


def photo_json(p: Photo, reason: str | None = None) -> dict:
    data = {
        "id": p.id, "filename": p.filename, "taken_at": p.taken_at.isoformat(), "width": p.width, "height": p.height,
        "url": url_for(p.edited_key or p.key), "thumb_url": url_for(p.thumb_key or p.key),
        "edited": bool(p.edited_key), "source_id": p.source_id,
        "ai_score": p.ai_score, "ai_caption": p.ai_caption, "people": p.people,
    }
    if reason is not None:
        data["reason"] = reason
    if p.note_id:
        data["note_id"] = p.note_id
    return data


def note_json(n) -> dict:
    return {"id": n.id, "kind": n.kind, "date": n.date.isoformat(), "title": n.title, "content": n.content,
            "author": n.author}


def source_json(s: Source, photo_count: int | None = None) -> dict:
    data = {"id": s.id, "kind": s.kind, "kind_label": s.get_kind_display(), "name": s.name, "album_id": s.album_id,
            "synced_at": s.synced_at.isoformat() if s.synced_at else None, "sync_status": s.sync_status,
            "sync_error": s.sync_error, "weekly_best": s.weekly_best}
    if s.kind == Source.SHARE and s.link:
        # 링크 전체는 다시 보여 주지 않는다 (열쇠라서) — 어느 NAS 인지만
        from urllib.parse import urlparse
        data["host"] = urlparse(s.link).netloc
    if photo_count is not None:
        data["photo_count"] = photo_count
    if s.remote_count is not None:
        data["remote_count"], data["video_count"] = s.remote_count, s.video_count or 0
    return data


def book_json(b: Book, cover: Photo | None = None, item_count: int | None = None) -> dict:
    return {
        "id": b.id, "title": b.title, "prompt": b.prompt, "criteria": b.criteria, "status": b.status,
        "progress": b.progress, "error": b.error, "summary": b.summary, "model": b.model, "auto": b.auto,
        "created_at": b.created_at.isoformat(), "finished_at": b.finished_at.isoformat() if b.finished_at else None,
        "created_by": (b.created_by.first_name or b.created_by.username) if b.created_by_id and b.created_by else None,
        "cover": photo_json(cover) if cover else None, "item_count": item_count,
        "nas_album_id": b.nas_album_id, "nas_folder": b.nas_folder,
        "exported_at": b.exported_at.isoformat() if b.exported_at else None,
    }


def export_json(e: Export) -> dict:
    data = {"id": e.id, "kind": e.kind, "kind_label": e.get_kind_display(), "status": e.status, "progress": e.progress,
            "error": e.error, "result": e.result, "created_at": e.created_at.isoformat(), "download_url": None}
    if e.result_key:
        from urllib.parse import quote
        url = url_for(e.result_key)
        name = (e.result or {}).get("filename") or "photobook.zip"
        data["download_url"] = f"{url}&name={quote(name)}" if url and url.startswith("/api/") else url
    return data
