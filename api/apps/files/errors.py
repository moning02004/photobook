"""DRF 예외 처리: 사진 저장소(S3) 설정 문제는 500 대신 503 과 고칠 곳을 알려 준다"""
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler

from apps.files.storage import StorageError


def exception_handler(exc, context):
    if isinstance(exc, StorageError):
        return Response({"detail": str(exc)}, status=503)
    return drf_handler(exc, context)
