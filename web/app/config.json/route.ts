// 실행 때 정하는 웹 설정 (이미지를 다시 빌드하지 않고 환경변수로 바꾼다)
export const dynamic = "force-dynamic";

export function GET() {
    return Response.json({
        // 안드로이드 앱 APK 를 받는 곳 (기본: GitHub 'app-latest' 릴리스)
        appDownloadUrl: process.env.APP_DOWNLOAD_URL || "https://github.com/moning02004/photobook/releases/download/app-latest/photobook.apk",
        // 앱이 깔려 있으면 앱으로 여는 데 쓰는 안드로이드 패키지 이름
        androidPackage: process.env.ANDROID_PACKAGE || "app.photobook",
    }, {headers: {"cache-control": "public, max-age=300"}});
}
