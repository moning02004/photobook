"use client";

import {type ButtonHTMLAttributes, type ReactNode, useEffect} from "react";
import {LuChevronLeft, LuX} from "react-icons/lu";
import {useRouter} from "next/navigation";
import type {PriceVerdict, Rating} from "@/lib/types";
import {ratingOf, verdictLabel, verdictTone} from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger";
const VARIANTS: Record<Variant, string> = {
    primary: "bg-accent text-on-accent sm:hover:bg-accent-hover shadow-[0_8px_24px_-10px_rgba(142,31,58,.8)]",
    secondary: "bg-fill text-ink sm:hover:bg-fill-hover",
    ghost: "text-ink3 sm:hover:bg-fill",
    danger: "bg-bad-soft text-bad sm:hover:brightness-110",
};

export function Button({variant = "primary", className = "", busy, children, ...rest}:
                           ButtonHTMLAttributes<HTMLButtonElement> & {variant?: Variant; busy?: boolean}) {
    return (
        <button
            {...rest}
            disabled={rest.disabled || busy}
            className={`h-13 px-5 rounded-2xl font-bold text-[15.5px] inline-flex items-center justify-center gap-2
                        cursor-pointer transition-all active:scale-[0.98] disabled:opacity-50 disabled:cursor-default
                        ${VARIANTS[variant]} ${className}`}>
            {busy ? <Spinner/> : children}
        </button>
    );
}

export function Spinner({className = ""}: {className?: string}) {
    return <span className={`inline-block w-5 h-5 rounded-full border-2 border-current border-t-transparent animate-spin ${className}`}/>;
}

/** 한 덩어리(섹션): 상자로 감싸지 않고 화면 폭 전체의 배경 띠 + 위아래 옅은 선으로 나눈다.
 *  페이지는 px-5 로 감싸 있으므로 -mx-5 로 양옆 끝까지 편다 (안쪽은 p-5 처럼 20px 를 주면 글자 줄이 맞는다) */
export function Card({children, className = ""}: {children: ReactNode; className?: string}) {
    return <section className={`-mx-5 bg-surface border-y border-line ${className}`}>{children}</section>;
}

export function SectionTitle({children, right}: {children: ReactNode; right?: ReactNode}) {
    return (
        <div className="flex items-center justify-between mb-2.5 mt-7">
            <h2 className="text-[13px] font-bold tracking-wide text-ink3">{children}</h2>
            {right}
        </div>
    );
}

export function Chip({active, children, onClick, className = ""}:
                         {active?: boolean; children: ReactNode; onClick?: () => void; className?: string}) {
    return (
        <button type="button" onClick={onClick} aria-pressed={active}
                className={`shrink-0 h-9 px-3.5 rounded-full text-[13.5px] font-semibold transition-colors cursor-pointer
                            ${active ? "bg-ink text-bg" : "bg-fill text-ink2 sm:hover:bg-fill-hover"} ${className}`}>
            {children}
        </button>
    );
}

export function RatingBadge({rating, size = "md"}: {rating: Rating; size?: "sm" | "md"}) {
    const r = ratingOf(rating);
    return (
        <span className={`inline-flex items-center gap-1 rounded-full font-bold ${r.tone}
                          ${size === "sm" ? "h-6 px-2 text-[11.5px]" : "h-7 px-2.5 text-[12.5px]"}`}>
            <span aria-hidden>{r.emoji}</span>{r.label}
        </span>
    );
}

export function VerdictBadge({verdict}: {verdict: PriceVerdict}) {
    return (
        <span title={verdict.message}
              className={`inline-flex items-center h-6 px-2 rounded-full text-[11.5px] font-bold ${verdictTone[verdict.level]}`}>
            {verdictLabel[verdict.level]}{verdict.level !== "fair" ? ` ${Math.abs(verdict.diff_pct)}%` : ""}
        </span>
    );
}

/**
 * 화면 위에 붙은 머리줄. 본문이 스크롤돼도 남고, 아래 선으로 본문과 나뉜다.
 * back 이 있으면 뒤로 + 작은 제목, 없으면(탭 첫 화면) 큰 제목. title 에 요소(그룹 고르기 등)도 된다.
 */
export function PageHeader({title, back, right, className = ""}: {
    title?: ReactNode; back?: boolean | string | (() => void); right?: ReactNode; className?: string
}) {
    const router = useRouter();
    return (
        <header className={`sticky top-0 z-20 top-bar pt-[var(--safe-top)] ${className}`}>
            <div className={`flex items-center gap-1 h-12 ${back ? "px-1.5" : "pl-5 pr-3"}`}>
                {back ? (
                    <button aria-label="뒤로" onClick={() => (typeof back === "function" ? back() : typeof back === "string" ? router.push(back) : router.back())}
                            className="w-9 h-9 rounded-full flex items-center justify-center text-ink cursor-pointer sm:hover:bg-fill">
                        <LuChevronLeft size={22}/>
                    </button>
                ) : null}
                {typeof title === "string" || title === undefined ? (
                    <h1 className={`flex-1 min-w-0 truncate text-ink leading-none ${back ? "text-[16px] font-bold" : "text-[18px] font-extrabold tracking-tight"}`}>
                        {title}
                    </h1>
                ) : <div className="flex-1 min-w-0 flex items-center">{title}</div>}
                {right}
            </div>
        </header>
    );
}

export function Sheet({open, onClose, title, children}:
                          {open: boolean; onClose: () => void; title: string; children: ReactNode}) {
    useEffect(() => {
        if (!open) return;
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
        window.addEventListener("keydown", onKey);
        document.body.style.overflow = "hidden";
        return () => {
            window.removeEventListener("keydown", onKey);
            document.body.style.overflow = "";
        };
    }, [open, onClose]);
    if (!open) return null;
    return (
        <div className="fixed inset-0 z-50 flex items-end justify-center" role="dialog" aria-modal aria-label={title}>
            <button aria-label="닫기" className="absolute inset-0 bg-black/60 cursor-default" onClick={onClose}/>
            <div className="relative w-full max-w-[560px] max-h-[88dvh] overflow-y-auto rounded-t-[28px] bg-surface border-t border-line
                            px-5 pt-5 pb-[calc(var(--safe-bottom)+20px)]">
                <div className="flex items-center justify-between mb-4">
                    <h2 className="text-[18px] font-extrabold text-ink">{title}</h2>
                    <button aria-label="닫기" onClick={onClose}
                            className="w-9 h-9 rounded-full flex items-center justify-center text-ink3 cursor-pointer sm:hover:bg-fill">
                        <LuX size={20}/>
                    </button>
                </div>
                {children}
            </div>
        </div>
    );
}

export function Field({label, hint, children}: {label: string; hint?: ReactNode; children: ReactNode}) {
    return (
        <label className="block">
            <span className="block text-[13px] font-semibold text-ink3 mb-1.5 px-1">{label}</span>
            {children}
            {hint ? <span className="block text-[12.5px] text-ink3 mt-1.5 px-1">{hint}</span> : null}
        </label>
    );
}

export const inputClass = "w-full h-12 px-4 rounded-2xl bg-fill border border-transparent text-ink placeholder:text-ink4 " +
    "outline-none focus:border-line-strong focus:bg-surface-2 transition-colors";

export function Loading({label = "불러오는 중"}: {label?: string}) {
    return (
        <div className="flex-1 min-h-[50dvh] flex flex-col items-center justify-center gap-3 text-ink3" role="status">
            <Spinner/>
            <span className="text-[13px]">{label}</span>
        </div>
    );
}

export function Empty({title, desc, action}: {title: string; desc?: string; action?: ReactNode}) {
    return (
        <div className="py-12 px-6 text-center">
            <div className="text-4xl mb-3" aria-hidden>🫗</div>
            <p className="text-[15px] font-bold text-ink">{title}</p>
            {desc ? <p className="text-[13px] text-ink3 mt-1.5 leading-relaxed">{desc}</p> : null}
            {action ? <div className="mt-5">{action}</div> : null}
        </div>
    );
}
