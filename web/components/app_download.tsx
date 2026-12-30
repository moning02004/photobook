"use client";

// 웹(브라우저·투게더 연결 앱)에서 안드로이드 앱 APK 받기. 술고래 앱 안과 아이폰에서는 보이지 않는다.
// 주소는 /config.json 의 appDownloadUrl (기본: GitHub 'app-latest' 릴리스의 photobook.apk)
import {useEffect, useState} from "react";
import {LuDownload} from "react-icons/lu";
import {inOwnApp} from "@/lib/native";

export function useAppDownloadUrl(): string | null {
    const [url, setUrl] = useState<string | null>(null);
    useEffect(() => {
        if (inOwnApp() || /iPhone|iPad|iPod/i.test(navigator.userAgent)) return;
        fetch("/config.json").then((r) => r.json()).then((c: {appDownloadUrl?: string}) => setUrl(c.appDownloadUrl || null))
            .catch(() => null);
    }, []);
    return url;
}

/** 로그인 화면 아래의 작은 링크 */
export function AppDownloadLink() {
    const url = useAppDownloadUrl();
    if (!url) return null;
    return (
        <a href={url} className="mt-8 mx-auto inline-flex items-center gap-1.5 text-[13.5px] text-ink3 font-semibold
                                 underline underline-offset-4">
            <LuDownload size={15}/>안드로이드 앱 받기
        </a>
    );
}
