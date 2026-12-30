"use client";

import {useRouter} from "next/navigation";
import {useEffect, useState} from "react";
import {refreshToken} from "@/lib/api";
import {useAuth} from "@/lib/auth";

/** 로그인이 필요한 화면: 토큰이 없으면 로그인 유지 쿠키로 한 번 받아 보고, 안 되면 로그인 화면으로 */
export function useRequireAuth(): boolean {
    const router = useRouter();
    const token = useAuth((s) => s.token);
    const [checking, setChecking] = useState(() => !token);

    useEffect(() => {
        if (token) return;
        refreshToken().finally(() => setChecking(false));
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    useEffect(() => {
        if (!checking && !token) router.replace("/login");
    }, [checking, token, router]);

    return !checking && !!token;
}
