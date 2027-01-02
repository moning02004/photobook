// 사진 화면의 앨범 오류 끄기: 이 기기에 '어느 앨범의 어떤 오류를 껐는지' 둔다.
// 같은 오류는 다시 안 보이고, 다른 오류가 나면(또는 고쳐졌다가 다시 나면) 다시 보인다.
import {useSyncExternalStore} from "react";

const KEY = "photobook.dismissed-errors";
const listeners = new Set<() => void>();
let cache: string | null = null;

function read(): Record<string, string> {
    try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; }
}

export function dismissError(sourceId: number, error: string) {
    const all = read();
    all[String(sourceId)] = error;
    try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* 저장 못 해도 이번 화면에서는 꺼진다 */ }
    cache = null;
    listeners.forEach((l) => l());
}

/** 지금 보여 줄 오류인지 */
export function useDismissedErrors(): (sourceId: number, error: string) => boolean {
    const raw = useSyncExternalStore(
        (l) => { listeners.add(l); return () => listeners.delete(l); },
        () => (cache ??= typeof window === "undefined" ? "{}" : (localStorage.getItem(KEY) || "{}")),
        () => "{}",
    );
    const map: Record<string, string> = (() => { try { return JSON.parse(raw); } catch { return {}; } })();
    return (sourceId, error) => map[String(sourceId)] === error;
}
