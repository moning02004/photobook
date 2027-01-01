// 설정 목록 한 줄: 아이콘 · 제목 · 한 줄 설명 · 오른쪽 상태 · >
import Link from "next/link";
import type {ReactNode} from "react";
import type {IconType} from "react-icons";
import {LuChevronRight} from "react-icons/lu";

export function MenuList({children}: {children: ReactNode}) {
    return <div className="rounded-3xl bg-surface border border-line overflow-hidden divide-y divide-line">{children}</div>;
}

export function MenuRow({href, icon: Icon, title, desc, right, tone = "accent"}: {
    href: string; icon: IconType; title: ReactNode; desc?: ReactNode; right?: ReactNode; tone?: "accent" | "gold" | "ink"
}) {
    const tint = tone === "gold" ? "bg-gold-soft text-gold" : tone === "ink" ? "bg-fill text-ink2" : "bg-accent-soft text-accent-text";
    return (
        <Link href={href} prefetch={false} className="flex items-center gap-3.5 px-4 py-3.5 active:bg-fill sm:hover:bg-fill/60">
            <span className={`w-10 h-10 shrink-0 rounded-2xl flex items-center justify-center ${tint}`}><Icon size={19}/></span>
            <span className="flex-1 min-w-0">
                <span className="block text-[15px] font-bold text-ink truncate">{title}</span>
                {desc ? <span className="block text-[12.5px] text-ink3 truncate">{desc}</span> : null}
            </span>
            {right ? <span className="shrink-0 text-[12.5px] text-ink3">{right}</span> : null}
            <LuChevronRight size={18} className="shrink-0 text-ink4"/>
        </Link>
    );
}
