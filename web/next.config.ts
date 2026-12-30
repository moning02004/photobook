import type {NextConfig} from "next";

// API 주소는 이미지에 굽지 않는다: 웹은 늘 같은 주소의 /api 를 부르고,
// /api 는 app/api/[...path]/route.ts 가 API_INTERNAL_URL(실행 때 환경변수)로 넘긴다 (쿠버네티스는 Ingress 가 바로 보낸다).
const nextConfig: NextConfig = {
    output: "standalone",
    poweredByHeader: false,
    devIndicators: false,
};

export default nextConfig;
