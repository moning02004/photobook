// 같은 주소의 /api/* 를 API 서버로 넘긴다 (docker compose 처럼 웹 포트 하나만 열 때).
// 쿠버네티스는 Ingress 가 /api 를 API 서비스로 바로 보내 이 파일을 거치지 않는다.
// - API_INTERNAL_URL: 웹 컨테이너에서 닿는 API 주소 (기본 http://localhost:8000)
// - 통합 로그인 302(→ IdP)·로그인 쿠키(Set-Cookie)를 그대로 돌려준다
import type {NextRequest} from "next/server";

export const dynamic = "force-dynamic";

const API = (process.env.API_INTERNAL_URL || "http://localhost:8000").replace(/\/+$/, "");
const MAX_BODY = 64 * 1024 * 1024;
const DROP_REQUEST = ["connection", "keep-alive", "transfer-encoding", "upgrade", "proxy-connection", "te", "trailer",
    "host", "content-length", "accept-encoding"];
const DROP_RESPONSE = ["connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length",
    "set-cookie"];

async function proxy(req: NextRequest): Promise<Response> {
    const url = new URL(req.url);
    const headers = new Headers(req.headers);
    DROP_REQUEST.forEach((h) => headers.delete(h));
    headers.set("x-forwarded-host", req.headers.get("x-forwarded-host") || req.headers.get("host") || url.host);
    headers.set("x-forwarded-proto", req.headers.get("x-forwarded-proto") || url.protocol.replace(":", ""));

    const init: RequestInit = {method: req.method, headers, redirect: "manual"};
    if (req.method !== "GET" && req.method !== "HEAD") {
        // 길이를 알려 주며 보낸다 (chunked 요청을 못 받는 서버가 있다). 사진 원본을 여러 장 올리므로 64MB 까지 (API 도 같은 한도).
        const body = await req.arrayBuffer();
        if (body.byteLength > MAX_BODY) return Response.json({detail: "파일이 너무 커요."}, {status: 413});
        init.body = body;
    }

    let res: Response;
    try {
        res = await fetch(API + url.pathname + url.search, init);
    } catch {
        return Response.json({detail: "API 서버에 연결하지 못했어요."}, {status: 502});
    }
    const out = new Headers();
    res.headers.forEach((value, key) => {
        if (!DROP_RESPONSE.includes(key.toLowerCase())) out.set(key, value);
    });
    res.headers.getSetCookie().forEach((c) => out.append("set-cookie", c));
    return new Response(res.body, {status: res.status, statusText: res.statusText, headers: out});
}

export {proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as HEAD};
