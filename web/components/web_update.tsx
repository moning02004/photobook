"use client";

import {useEffect, useRef, useState} from "react";
import {LuRefreshCw} from "react-icons/lu";

// 화면(웹) 새 버전 알림: 서버에 새 릴리스가 올라가도 이미 열린 화면(포토북 앱·투게더 웹뷰·브라우저 탭)은 옛 버전 그대로다.
// 처음 연 때의 버전을 기억해 두고, 다시 볼 때와 15분마다 /version.json 을 물어 달라졌으면 '새로고침'을 띄운다.
// (안드로이드 앱 자체(APK)의 새 버전은 앱이 따로 알려 준다 — app/src/updater.tsx)

const EVERY_MS = 15 * 60 * 1000;

async function serverVersion(): Promise<string | null> {
    try {
        const r = await fetch("/version.json", {cache: "no-store"});
        if (!r.ok) return null;
        const v = (await r.json()) as {version?: string};
        return v.version || null;
    } catch {
        return null; // 오프라인 등
    }
}

export function WebUpdate() {
    const loaded = useRef<string | null>(null);
    const [fresh, setFresh] = useState<string | null>(null);

    useEffect(() => {
        let last = 0;
        const check = async () => {
            last = Date.now();
            const v = await serverVersion();
            if (!v || v === "dev") return;
            if (!loaded.current) loaded.current = v;
            else if (v !== loaded.current) setFresh(v);
        };
        void check();
        const timer = setInterval(() => { void check(); }, EVERY_MS);
        const onVisible = () => {
            if (document.visibilityState === "visible" && Date.now() - last > 60_000) void check();
        };
        document.addEventListener("visibilitychange", onVisible);
        return () => { clearInterval(timer); document.removeEventListener("visibilitychange", onVisible); };
    }, []);

    if (!fresh) return null;
    return (
        <div role="status" className="fixed inset-x-0 z-50 flex justify-center px-4 pointer-events-none
                                      top-[calc(var(--safe-top)+10px)]">
            <div className="night pointer-events-auto flex items-center gap-3 pl-4 pr-1.5 py-1.5 rounded-full bg-surface border border-line
                            shadow-[0_10px_30px_rgba(10,14,28,.35)]">
                <span className="text-[13.5px] font-semibold text-ink">새 버전이 나왔어요</span>
                <button onClick={() => window.location.reload()}
                        className="h-9 px-3.5 rounded-full bg-accent text-on-accent text-[13.5px] font-bold inline-flex items-center gap-1.5 cursor-pointer">
                    <LuRefreshCw size={15}/>새로고침
                </button>
            </div>
        </div>
    );
}
