"""모든 API 는 /api/ 아래. 웹과 같은 주소에서 /api 만 이 서버로 온다."""
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

from apps.accounts import views as accounts
from apps.files.views import serve_file
from apps.groups import views as groups
from apps.kidsnote import views as kidsnote
from apps.photos import views as photos
from apps.sso import oidc


def healthz(request):
    # 쿠버네티스 probe·docker healthcheck. DB 를 건드리지 않는다.
    return HttpResponse("ok", content_type="text/plain")


api = [
    path("healthz", healthz),
    path("check", accounts.CheckView.as_view()),

    path("auth/obtain-token", accounts.LoginView.as_view()),
    path("auth/signup", accounts.SignupView.as_view()),
    path("auth/refresh-token", accounts.RefreshView.as_view()),
    path("auth/token", accounts.LogoutView.as_view()),
    path("auth/oidc/config", oidc.oidc_config, name="oidc-config"),
    path("auth/oidc/start", oidc.oidc_start, name="oidc-start"),
    path("auth/oidc/callback", oidc.oidc_callback, name="oidc-callback"),
    path("users/me", accounts.MeView.as_view()),
    path("users/me/password", accounts.PasswordView.as_view()),

    path("groups", groups.GroupListView.as_view()),
    path("groups/join", groups.JoinView.as_view()),
    path("groups/<int:group_id>", groups.GroupDetailView.as_view()),
    path("groups/<int:group_id>/use", groups.GroupUseView.as_view()),
    path("groups/<int:group_id>/invite-code", groups.InviteCodeView.as_view()),
    path("groups/<int:group_id>/members", groups.MemberListView.as_view()),
    path("groups/<int:group_id>/members/<int:user_id>", groups.MemberDetailView.as_view()),

    path("groups/<int:group_id>/home", photos.HomeView.as_view()),
    path("groups/<int:group_id>/home/seen", photos.SeenView.as_view()),
    path("groups/<int:group_id>/nas", photos.NasView.as_view()),
    path("groups/<int:group_id>/nas/albums", photos.NasAlbumsView.as_view()),
    path("groups/<int:group_id>/kidsnote", kidsnote.KidsnoteView.as_view()),
    path("groups/<int:group_id>/kidsnote/children", kidsnote.KidsnoteChildrenView.as_view()),
    path("groups/<int:group_id>/kidsnote/collections", kidsnote.CollectionListView.as_view()),
    path("kidsnote/collections/<int:collection_id>/stop", kidsnote.CollectionStopView.as_view()),
    path("groups/<int:group_id>/notes", kidsnote.NoteListView.as_view()),
    path("notes/<int:note_id>", kidsnote.NoteDetailView.as_view()),
    path("groups/<int:group_id>/kidsnote/nas", kidsnote.KidsnoteNasView.as_view()),
    path("groups/<int:group_id>/kidsnote/nas/stop", kidsnote.KidsnoteNasStopView.as_view()),
    path("groups/<int:group_id>/sources", photos.SourceListView.as_view()),
    path("sources/<int:source_id>", photos.SourceDetailView.as_view()),
    path("sources/<int:source_id>/sync", photos.SourceSyncView.as_view()),
    path("groups/<int:group_id>/photos", photos.PhotoListView.as_view()),
    path("photos/<int:photo_id>", photos.PhotoDetailView.as_view()),
    path("photos/<int:photo_id>/original", photos.PhotoOriginalView.as_view()),
    path("photos/<int:photo_id>/edit", photos.PhotoEditView.as_view()),
    path("groups/<int:group_id>/books", photos.BookListView.as_view()),
    path("books/<int:book_id>", photos.BookDetailView.as_view()),
    path("books/<int:book_id>/items", photos.BookItemsView.as_view()),
    path("books/<int:book_id>/retry", photos.BookRetryView.as_view()),
    path("books/<int:book_id>/exports", photos.ExportCreateView.as_view()),
    path("exports/<int:export_id>", photos.ExportDetailView.as_view()),
    path("groups/<int:group_id>/cover-link", photos.CoverLinkView.as_view()),
    path("public/cover/<str:token>", photos.PublicCoverView.as_view()),

    path("files/<path:key>", serve_file),
    path("admin/", admin.site.urls),
]

urlpatterns = [path("api/", include(api))]
