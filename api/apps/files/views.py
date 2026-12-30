from django.http import Http404, StreamingHttpResponse

from apps.files import storage


def serve_file(request, key: str):
    """서명된 사진 주소 (/api/files/<키>?exp&sig). 로그인 없이 열리지만 서명 없이는 못 연다. 내용은 바뀌지 않으므로 오래 캐시."""
    try:
        exp = int(request.GET.get("exp", "0"))
    except ValueError:
        raise Http404 from None
    if not storage.signature_ok(key, exp, request.GET.get("sig", "")):
        raise Http404
    try:
        chunks, size, content_type = storage.open_stream(key)
    except Exception:
        raise Http404 from None
    resp = StreamingHttpResponse(chunks, content_type=content_type or storage.content_type_of(key))
    if request.GET.get("name"):  # zip·원본 받기: 저장할 파일 이름
        from urllib.parse import quote
        resp["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(request.GET['name'][:120])}"
    if size:
        resp["Content-Length"] = str(size)
    resp["Cache-Control"] = "private, max-age=86400, immutable"
    return resp
