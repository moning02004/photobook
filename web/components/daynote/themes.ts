// 알림장 꾸미기: 세 가지 테마. 같은 컴포넌트에 순서·색·글꼴만 다르다. 이 기기에 저장한다.
import {useSyncExternalStore} from "react";

export type SectionKey = "photos" | "letter" | "records";
export type DaynoteThemeKey = "mint" | "lilac" | "apricot";
export type DaynoteTheme = {key: DaynoteThemeKey; label: string; desc: string; order: SectionKey[]; ink: string; bg: string; paper: string}

export const DAYNOTE_THEMES: DaynoteTheme[] = [
    {key: "mint", label: "민트 앨범", desc: "사진 먼저", order: ["photos", "letter", "records"], ink: "#286854", bg: "#e3f3e9", paper: "#fffefa"},
    {key: "lilac", label: "라일락 편지", desc: "글 먼저", order: ["letter", "photos", "records"], ink: "#74539b", bg: "#f2ebfa", paper: "#ffffff"},
    {key: "apricot", label: "살구 일기", desc: "기록 먼저", order: ["records", "letter", "photos"], ink: "#ab5342", bg: "#ffe9df", paper: "#fffaf6"},
];

const KEY = "photobook.daynote-theme";
const listeners = new Set<() => void>();

export function daynoteTheme(): DaynoteThemeKey {
    if (typeof window === "undefined") return "mint";
    try {
        const v = localStorage.getItem(KEY);
        return v === "lilac" || v === "apricot" ? v : "mint";
    } catch {
        return "mint";
    }
}

export function setDaynoteTheme(key: DaynoteThemeKey) {
    try { localStorage.setItem(KEY, key); } catch { /* 저장 못 해도 이번 화면에는 바뀐다 */ }
    listeners.forEach((l) => l());
}

export function useDaynoteTheme(): DaynoteTheme {
    const key = useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, daynoteTheme, () => "mint" as const);
    return DAYNOTE_THEMES.find((t) => t.key === key)!;
}
