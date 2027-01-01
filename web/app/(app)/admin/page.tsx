"use client";

// 예전 관리자 페이지 주소: 알림장은 '알림장' 탭, 수집·NAS 앨범은 설정 › 키즈노트로 옮겼다
import {useRouter} from "next/navigation";
import {useEffect} from "react";
import {Loading} from "@/components/ui";

export default function AdminRedirect() {
    const router = useRouter();
    useEffect(() => { router.replace("/settings/kidsnote"); }, [router]);
    return <Loading/>;
}
