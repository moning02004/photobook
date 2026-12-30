// 화면 테마: 라이트(기본) · 다크 · 기기 설정 따라. 이 기기(브라우저)에 저장한다.
// 첫 화면이 번쩍이지 않게 layout.tsx 의 THEME_BOOT 스크립트(lib/theme_boot.ts)가 그리기 전에 html[data-theme] 을 먼저 정한다.
import {useSyncExternalStore} from "react";
import {THEME_COLOR, THEME_KEY as KEY, type Theme} from "./theme_boot";

export type {Theme};

export type ThemeChoice = "light" | "dark" | "system";

const listeners = new Set<() => void>();

export function themeChoice(): ThemeChoice {
    if (typeof window === "undefined") return "light";
    try {
        const v = localStorage.getItem(KEY);
        return v === "dark" || v === "system" ? v : "light";
    } catch {
        return "light";
    }
}

function systemDark() {
    return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function resolveTheme(choice: ThemeChoice): Theme {
    return choice === "dark" || (choice === "system" && systemDark()) ? "dark" : "light";
}

/** html[data-theme]·상태바 색을 맞추고, 포토북 앱이면 앱 상태바도 맞춰 달라고 알린다 */
export function applyTheme(choice: ThemeChoice = themeChoice()) {
    const theme = resolveTheme(choice);
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", THEME_COLOR[theme]);
    const bridge = (window as Window & {ReactNativeWebView?: {postMessage: (d: string) => void}}).ReactNativeWebView;
    bridge?.postMessage(JSON.stringify({type: "theme", theme}));
}

export function setThemeChoice(choice: ThemeChoice) {
    try {
        localStorage.setItem(KEY, choice);
    } catch { /* 저장이 막힌 브라우저: 이번 화면에만 */ }
    applyTheme(choice);
    listeners.forEach((l) => l());
}

/** '기기 설정 따라'일 때 기기 테마가 바뀌면 따라간다. providers 에서 한 번 부른다 */
export function watchSystemTheme(): () => void {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => { if (themeChoice() === "system") applyTheme("system"); };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
}

export function useThemeChoice(): ThemeChoice {
    return useSyncExternalStore(
        (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
        themeChoice,
        () => "light",
    );
}
