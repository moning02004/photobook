// 알림장 글 다듬기 (화면·인쇄 공통)
const WEEKDAY = ["일", "월", "화", "수", "목", "금", "토"];

export function longDate(iso: string): string {
    const [y, m, d] = iso.split("-").map(Number);
    return `${y}년 ${m}월 ${d}일 ${WEEKDAY[new Date(y, m - 1, d).getDay()]}요일`;
}

export function shortDate(iso: string): string {
    const [y, m, d] = iso.split("-").map(Number);
    return `${m}월 ${d}일 (${WEEKDAY[new Date(y, m - 1, d).getDay()]})${y !== new Date().getFullYear() ? ` · ${y}` : ""}`;
}

/** 빈 줄로 문단을 나눈다 (문단 안의 줄바꿈은 그대로). 앞뒤·연속 공백 정리, 빈 문단 없음 */
export function paragraphs(text: string): string[] {
    return (text || "").replace(/\r\n?/g, "\n").split(/\n\s*\n/).map((p) => p.replace(/[ \t]+\n/g, "\n").trim()).filter(Boolean);
}

/** 반·선생님·아이 한 줄: 겹치는 말은 한 번만 ('해님반' + '해님반 선생님' → '해님반 선생님') */
export function byline(parts: (string | null | undefined)[]): string {
    const out: string[] = [];
    for (const raw of parts) {
        const p = (raw || "").trim();
        if (!p || out.some((o) => o.includes(p))) continue;
        for (let i = out.length - 1; i >= 0; i--) if (p.includes(out[i])) out.splice(i, 1);
        out.push(p);
    }
    return out.join(" · ");
}
