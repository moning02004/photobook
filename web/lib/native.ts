// 어디서 열렸나: 포토북 안드로이드 앱(app/App.tsx, UA PhotobookApp/…), 투게더 연결 앱 웹뷰(UA TogetherApp/…), 브라우저.
// 앱은 페이지마다 window.PhotobookApp = {version, code, canUpdate} 를 넣고, 웹 → 앱은 ReactNativeWebView.postMessage.

export type NativeAppInfo = {version: string; code: number; canUpdate: boolean}
type AppWindow = Window & {PhotobookApp?: NativeAppInfo; ReactNativeWebView?: {postMessage: (d: string) => void}}

export const inOwnApp = () => typeof navigator !== "undefined" && /\bPhotobookApp\//.test(navigator.userAgent);
export const isAndroid = () => typeof navigator !== "undefined" && /Android/i.test(navigator.userAgent);

export function nativeApp(): NativeAppInfo | null {
    if (typeof window === "undefined") return null;
    const w = window as AppWindow;
    return w.PhotobookApp && w.ReactNativeWebView ? w.PhotobookApp : null;
}

/** 앱에 '지금 업데이트 확인'을 부탁한다 (새 버전이면 앱이 위에 설치 카드를 띄운다) */
export function checkAppUpdate(timeoutMs = 15000): Promise<"latest" | "update" | "error" | "off"> {
    const bridge = (window as AppWindow).ReactNativeWebView;
    if (!bridge) return Promise.resolve("off");
    return new Promise((resolve) => {
        const done = (r: "latest" | "update" | "error" | "off") => {
            window.removeEventListener("photobook-app", onEvent);
            clearTimeout(timer);
            resolve(r);
        };
        const onEvent = (e: Event) => {
            const d = (e as CustomEvent<{type?: string; result?: "latest" | "update" | "error"}>).detail;
            if (d?.type === "update-check" && d.result) done(d.result);
        };
        const timer = setTimeout(() => done("error"), timeoutMs);
        window.addEventListener("photobook-app", onEvent);
        bridge.postMessage(JSON.stringify({type: "update-check"}));
    });
}

/**
 * 안드로이드 브라우저에서 '앱으로 열기': 앱이 깔려 있으면 앱이 지금 화면으로 열리고,
 * 없으면 fallback(APK 받기)으로 간다 (intent:// 주소).
 */
export function openInAppUrl(path: string, androidPackage: string, fallback: string): string {
    const clean = path.replace(/^\/+/, "");
    const tail = fallback ? `;S.browser_fallback_url=${encodeURIComponent(fallback)}` : "";
    return `intent://${clean || "open"}#Intent;scheme=photobook;package=${androidPackage}${tail};end`;
}
