from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.models import User, update_last_login
from django.core.exceptions import ValidationError
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.cookies import clear_refresh_cookie, set_refresh_cookie


def user_json(user: User) -> dict:
    return {"id": user.id, "username": user.username, "name": user.first_name or user.username,
            "is_staff": user.is_staff, "has_password": user.has_usable_password()}


def token_response(user: User, status: int = 200) -> Response:
    refresh = RefreshToken.for_user(user)
    update_last_login(None, user)
    resp = Response({"access_token": str(refresh.access_token), "user": user_json(user)}, status=status)
    set_refresh_cookie(resp, str(refresh))
    return resp


def signup_open() -> bool:
    return settings.ALLOW_SIGNUP or not User.objects.exists()


class CheckView(APIView):
    """첫 화면: 가입한 사람이 있는지, 가입을 받는지"""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"exists": User.objects.exists(), "signup_open": signup_open(),
                         "version": settings.APP_VERSION})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = authenticate(request, username=str(request.data.get("username", "")).strip(),
                            password=str(request.data.get("password", "")))
        if user is None or not user.is_active:
            return Response({"detail": "아이디 또는 비밀번호가 맞지 않아요."}, status=401)
        return token_response(user)


class SignupSerializer(serializers.Serializer):
    username = serializers.RegexField(r"^[A-Za-z0-9@.+_-]{3,40}$", error_messages={
        "invalid": "아이디는 영문·숫자 3~40자로 지어 주세요."})
    password = serializers.CharField(min_length=8, max_length=128)
    name = serializers.CharField(max_length=30)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("이미 있는 아이디예요.")
        return value

    def validate(self, attrs):
        try:
            password_validation.validate_password(attrs["password"], User(username=attrs["username"]))
        except ValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)}) from None
        return attrs


class SignupView(APIView):
    """처음 한 명은 관리자로 가입. 그 뒤로는 ALLOW_SIGNUP=true 일 때만."""
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        if not signup_open():
            return Response({"detail": "가입을 받지 않아요. 관리자에게 계정을 받거나 통합 로그인을 써 주세요."}, status=403)
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        first = not User.objects.exists()
        user = User.objects.create_user(username=s.validated_data["username"], password=s.validated_data["password"],
                                        first_name=s.validated_data["name"], is_staff=first, is_superuser=first)
        return token_response(user, status=201)


class RefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            return Response({"detail": "로그인이 필요해요."}, status=401)
        try:
            old = RefreshToken(raw)
            user = User.objects.get(id=old["user_id"], is_active=True)
            old.blacklist()
        except (TokenError, User.DoesNotExist, KeyError):
            resp = Response({"detail": "로그인이 만료됐어요."}, status=401)
            clear_refresh_cookie(resp)
            return resp
        return token_response(user)


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def delete(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        resp = Response(status=204)
        clear_refresh_cookie(resp)
        return resp


class MeView(APIView):
    def get(self, request):
        return Response({**user_json(request.user), "version": settings.APP_VERSION,
                         "released_at": settings.APP_RELEASED_AT})

    def patch(self, request):
        name = str(request.data.get("name", "")).strip()[:30]
        if not name:
            return Response({"name": ["이름을 적어 주세요."]}, status=400)
        request.user.first_name = name
        request.user.save(update_fields=["first_name"])
        return Response(user_json(request.user))


class PasswordView(APIView):
    def patch(self, request):
        user = request.user
        if user.has_usable_password() and not user.check_password(str(request.data.get("current_password", ""))):
            return Response({"current_password": ["지금 비밀번호가 맞지 않아요."]}, status=400)
        new = str(request.data.get("new_password", ""))
        try:
            password_validation.validate_password(new, user)
        except ValidationError as e:
            return Response({"new_password": list(e.messages)}, status=400)
        user.set_password(new)
        user.save(update_fields=["password"])
        return Response(status=204)
