"use client";

import Link from "next/link";
import {LuBookImage, LuSparkles, LuWandSparkles} from "react-icons/lu";
import {periodText} from "@/lib/format";
import type {Book, Photo} from "@/lib/types";

/** 정사각 사진 칸 (작은 사진, 늦게 불러오기) */
export function Tile({p, href, onClick, selected, badge}: {
    p: Photo; href?: string; onClick?: () => void; selected?: boolean; badge?: React.ReactNode
}) {
    const inner = (
        <span className={`relative block overflow-hidden bg-fill ${selected ? "ring-4 ring-accent ring-inset" : ""}`}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={p.thumb_url} alt={p.ai_caption || p.filename} loading="lazy" decoding="async" className="tile"/>
            {p.edited ? <span className="absolute left-1 top-1 rounded-full bg-black/55 text-white p-1"><LuWandSparkles size={11}/></span> : null}
            {badge}
        </span>
    );
    // 사진 수만큼 생기는 링크라 미리 불러오지 않는다: 화면에 보이는 /photos/<번호> 를 수십 개씩 미리 부르면
    // CrowdSec http-crawl-non_statics(20초 안에 서로 다른 주소 40개)에 걸려 차단된다
    if (href) return <Link href={href} prefetch={false} className="block active:opacity-80">{inner}</Link>;
    if (onClick) return <button type="button" onClick={onClick} className="block w-full cursor-pointer active:opacity-80">{inner}</button>;
    return inner;
}

export function BookCard({b}: {b: Book}) {
    const c = b.criteria && "start" in b.criteria ? b.criteria : null;
    return (
        <Link href={`/books/${b.id}`} prefetch={false} className="block active:scale-[0.99] transition-transform">
            <span className="relative block aspect-[4/5] rounded-2xl overflow-hidden bg-fill shadow-[0_10px_24px_-14px_rgba(var(--shadow-ink),.6)]">
                {b.cover ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={b.cover.thumb_url} alt="" loading="lazy" className="absolute inset-0 w-full h-full object-cover"/>
                ) : (
                    <span className="absolute inset-0 hero-card flex items-center justify-center text-ink2">
                        {b.status === "failed" ? <LuBookImage size={28}/> : <LuSparkles size={28} className="animate-pulse"/>}
                    </span>
                )}
                <span className="absolute inset-x-0 bottom-0 p-3 pt-10 bg-gradient-to-t from-black/75 to-transparent text-white">
                    <span className="block text-[14px] font-extrabold leading-tight line-clamp-2">{b.title}</span>
                    <span className="block text-[11.5px] opacity-80 mt-0.5">
                        {b.status === "done" ? `${b.item_count ?? 0}장` : b.status === "failed" ? "실패" : "고르는 중"}
                        {c && periodText(c.start, c.end) ? ` · ${periodText(c.start, c.end)}` : ""}{b.auto ? " · 자동" : ""}
                    </span>
                </span>
            </span>
        </Link>
    );
}
