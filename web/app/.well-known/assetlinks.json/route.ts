// 안드로이드 앱 링크: 이 웹 주소(https://…)를 누르면 술고래 앱이 깔려 있을 때 앱으로 바로 열린다.
// ANDROID_CERT_SHA256 = 앱 서명 인증서 SHA-256 지문(여러 개면 쉼표). 비우면 빈 목록 → 브라우저로 열린다.
//   keytool -list -v -keystore release.keystore | grep SHA256
export const dynamic = "force-dynamic";

export function GET() {
    const fingerprints = (process.env.ANDROID_CERT_SHA256 || "").split(",").map((s) => s.trim()).filter(Boolean);
    const body = fingerprints.length ? [{
        relation: ["delegate_permission/common.handle_all_urls"],
        target: {
            namespace: "android_app",
            package_name: process.env.ANDROID_PACKAGE || "app.photobook",
            sha256_cert_fingerprints: fingerprints,
        },
    }] : [];
    return Response.json(body, {headers: {"cache-control": "public, max-age=3600"}});
}
