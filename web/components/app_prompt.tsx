"use client";

// 안드로이드 브라우저로 열었을 때 '앱으로 열기' 한 번 묻기.
// 앱이 깔려 있으면 intent:// 로 앱이 지금 화면 그대로 열리고, 없으면 APK 받기로 간다.
// - 술고래 앱 안(UA PhotobookApp)·투게더 연결 앱 웹뷰(투게더가 직접 앱/웹뷰를 고른다)에서는 묻지 않는다
// - '웹으로 계속'을 누르면 이 기기에서 7일 동안 다시 묻지 않는다
import {usePathname} from "next/navigation";
import {useEffect, useState} from "react";
import {WhaleMark} from "@/components/brand";
import {inOwnApp, isAndroid, openInAppUrl} from "@/lib/native";
import {inTogetherApp} from "@/lib/sso_auto";

const KEY = "appPromptDismissedAt";
const WEEK = 7 * 24 * 3600 * 1000;

type Config = {appDownloadUrl: string; androidPackage: string};

export function AppPrompt() {
    const pathname = usePathname();
    const [config, setConfig] = useState<Config | null>(null);

    useEffect(() => {
        if (!isAndroid() || inOwnApp() || inTogetherApp()) return;
        try {
            const at = Number(localStorage.getItem(KEY) || 0);
            if (at && Date.now() - at < WEEK) return;
        } catch { /* 저장소를 못 쓰면 묻는다 */ }
        fetch("/config.json").then((r) => r.json()).then((c: Config) => { if (c.appDownloadUrl) setConfig(c); })
            .catch(() => null);
    }, []);

    if (!config || pathname === "/login") return null;
    const close = () => {
        try { localStorage.setItem(KEY, String(Date.now())); } catch { /* 이번만 닫는다 */ }
        setConfig(null);
    };
    const href = openInAppUrl(pathname + window.location.search, config.androidPackage, config.appDownloadUrl);

    return (
        <div className="fixed inset-x-0 bottom-0 z-50 flex justify-center px-4 pb-[calc(var(--safe-bottom)+16px)]">
            <div className="w-full max-w-[520px] night rounded-3xl bg-surface border border-line p-4 shadow-[0_18px_44px_rgba(10,14,28,.45)]">
                <div className="flex items-center gap-3">
                    <span className="w-12 h-12 rounded-2xl bg-accent text-on-accent flex items-center justify-center">
                        <WhaleMark size={30}/>
                    </span>
                    <div className="flex-1 min-w-0">
                        <p className="text-[15px] font-bold text-ink">술고래 앱으로 열기</p>
                        <p className="text-[12.5px] text-ink3">앱이 있으면 바로 열고, 없으면 받을 수 있어요.</p>
                    </div>
                </div>
                <div className="grid grid-cols-2 gap-2 mt-3.5">
                    <button onClick={close} className="h-11 rounded-2xl bg-fill text-ink2 font-semibold text-[14px] cursor-pointer">
                        웹으로 계속
                    </button>
                    <a href={href} onClick={close}
                       className="h-11 rounded-2xl bg-accent text-on-accent font-bold text-[14px] flex items-center justify-center">
                        앱으로 열기
                    </a>
                </div>
            </div>
        </div>
    );
}
