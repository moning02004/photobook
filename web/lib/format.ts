const KST = "Asia/Seoul";

/** 2026. 10. 3. (토) 14:20 처럼 */
export function dateTime(iso: string): string {
    return new Date(iso).toLocaleString("ko-KR", {timeZone: KST, year: "numeric", month: "short", day: "numeric",
        weekday: "short", hour: "2-digit", minute: "2-digit"});
}

export function shortDay(iso: string): string {
    return new Date(iso).toLocaleDateString("ko-KR", {timeZone: KST, month: "long", day: "numeric", weekday: "short"});
}

/** 사진 격자를 달로 나누는 열쇠 (한국 시간, 2026-12) — 하루에 몇 장 안 되는 날이 많아 날짜보다 촘촘하다 */
export function monthKey(iso: string): string {
    return new Intl.DateTimeFormat("en-CA", {timeZone: KST}).format(new Date(iso)).slice(0, 7);
}

export function monthTitle(iso: string): string {
    return new Date(iso).toLocaleDateString("ko-KR", {timeZone: KST, year: "numeric", month: "long"});
}

export function periodText(start: string | null | undefined, end: string | null | undefined): string {
    if (!start && !end) return "";
    const f = (d: string) => {
        const [y, m, day] = d.split("-").map(Number);
        return {y, m, day};
    };
    if (start && end) {
        const a = f(start), b = f(end);
        if (a.y === b.y && a.m === b.m && a.day === 1 && new Date(b.y, b.m, 0).getDate() === b.day) return `${a.y}년 ${a.m}월`;
        return `${a.y}.${a.m}.${a.day} ~ ${a.y !== b.y ? `${b.y}.` : ""}${b.m}.${b.day}`;
    }
    return start ? `${start} 부터` : `${end} 까지`;
}

/** 몇 분 전 · 어제 · 3일 전 */
export function ago(iso: string | null): string {
    if (!iso) return "아직";
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return "방금";
    if (s < 3600) return `${Math.floor(s / 60)}분 전`;
    if (s < 86400) return `${Math.floor(s / 3600)}시간 전`;
    if (s < 86400 * 2) return "어제";
    if (s < 86400 * 30) return `${Math.floor(s / 86400)}일 전`;
    return new Date(iso).toLocaleDateString("ko-KR", {timeZone: KST});
}

export const PROMPT_IDEAS = (now = new Date()) => {
    const m = now.getMonth() + 1, y = now.getFullYear();
    const prev = m === 1 ? `${y - 1}년 12월` : `${y}년 ${m - 1}월`;
    return [`${prev} 베스트 뽑아줘`, "지난주 베스트 12장", `${y}년 가족 베스트 30장`, "작년 여름 바다 사진", "아이가 웃는 사진 20장"];
};
