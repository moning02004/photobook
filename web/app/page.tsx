"use client";

// 첫 주소: 로그인돼 있으면 홈, 로그인 유지 쿠키가 있으면 그것으로, 투게더 연결 앱이면 통합 로그인, 아니면 로그인 화면.
import {useRouter} from "next/navigation";
import {useEffect} from "react";
import {Loading} from "@/components/ui";
import {refreshToken} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {startSsoAutomatically} from "@/lib/sso_auto";

export default function Entry() {
    const router = useRouter();
    useEffect(() => {
        let alive = true;
        (async () => {
            if (useAuth.getState().token || await refreshToken()) {
                if (alive) router.replace("/home");
                return;
            }
            if (await startSsoAutomatically()) return;
            if (alive) router.replace("/login");
        })();
        return () => { alive = false; };
    }, [router]);
    return <main className="mood flex-1 flex"><Loading label="캐비넷 여는 중"/></main>;
}
