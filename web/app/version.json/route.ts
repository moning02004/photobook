// 지금 서버에 올라간 웹 버전 (릴리스 태그, Dockerfile 의 APP_VERSION). 열린 화면이 새 버전이 나왔는지 묻는다 (components/web_update.tsx)
export const dynamic = "force-dynamic";

export function GET() {
    return Response.json({version: process.env.APP_VERSION || "dev"}, {headers: {"cache-control": "no-store"}});
}
