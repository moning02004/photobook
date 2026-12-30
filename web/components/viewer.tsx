"use client";

import Link from "next/link";
import {useEffect, useRef, useState} from "react";
import {LuChevronLeft, LuChevronRight, LuSlidersHorizontal, LuX} from "react-icons/lu";
import type {Photo} from "@/lib/types";

// 고른 사진을 옆으로 넘기며 보기 (손가락으로 밀거나 ← → 키)
// 열 때 기록을 하나 쌓아 두어 휴대폰 '뒤로'를 누르면 뷰어만 닫힌다
export function Viewer({photos, start, onClose}: {photos: Photo[]; start: number; onClose: () => void}) {
    const track = useRef<HTMLDivElement>(null);
    const [index, setIndex] = useState(start);
    const target = useRef(start); // 버튼·키로 가려는 사진 (넘어가는 중에 또 눌러도 한 장씩 정확히)
    const closeRef = useRef(onClose);
    useEffect(() => { closeRef.current = onClose; }, [onClose]);

    useEffect(() => {
        const el = track.current;
        if (el) el.scrollLeft = start * el.clientWidth;
        history.pushState({viewer: true}, "");
        const onPop = () => closeRef.current();
        window.addEventListener("popstate", onPop);
        const prevOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        return () => {
            window.removeEventListener("popstate", onPop);
            document.body.style.overflow = prevOverflow;
        };
    }, [start]);

    const close = () => history.back(); // popstate 가 onClose 를 부른다
    const go = (d: number) => {
        const el = track.current;
        if (!el) return;
        target.current = Math.max(0, Math.min(photos.length - 1, target.current + d));
        el.scrollTo({left: target.current * el.clientWidth, behavior: "smooth"});
    };
    const goRef = useRef(go);
    useEffect(() => { goRef.current = go; });

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape") history.back();
            else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
                e.preventDefault();
                goRef.current(e.key === "ArrowLeft" ? -1 : 1);
            }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, []);

    const p = photos[index];
    return (
        <div className="fixed inset-0 z-[55] bg-black text-white flex flex-col" role="dialog" aria-modal aria-label="사진 보기">
            <div className="flex items-center justify-between px-2 pt-[calc(var(--safe-top)+6px)] pb-1.5">
                <button onClick={close} aria-label="닫기" className="w-11 h-11 rounded-full flex items-center justify-center cursor-pointer"><LuX size={22}/></button>
                <span className="text-[14px] font-semibold tabular-nums opacity-85">{index + 1} / {photos.length}</span>
                {p ? (
                    <Link href={`/photos/${p.id}`} prefetch={false} aria-label="보정하기"
                          className="w-11 h-11 rounded-full flex items-center justify-center"><LuSlidersHorizontal size={19}/></Link>
                ) : <span className="w-11"/>}
            </div>
            <div ref={track}
                 onScroll={(e) => {
                     const el = e.currentTarget;
                     const w = Math.max(el.clientWidth, 1);
                     const i = Math.max(0, Math.min(photos.length - 1, Math.round(el.scrollLeft / w)));
                     if (i !== index) setIndex(i);
                     if (Math.abs(el.scrollLeft - i * w) < 2) target.current = i; // 손가락으로 넘긴 뒤 멈춘 자리
                 }}
                 className="flex-1 min-h-0 flex overflow-x-auto snap-x snap-mandatory overscroll-contain [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                {photos.map((ph, i) => (
                    <div key={ph.id} className="relative w-full h-full shrink-0 snap-center snap-always flex items-center justify-center">
                        {Math.abs(i - index) <= 2 ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={ph.url} alt={ph.ai_caption || ph.filename} draggable={false}
                                 className="max-w-full max-h-full object-contain select-none"/>
                        ) : null}
                    </div>
                ))}
            </div>
            <div className="px-5 pt-3 pb-[calc(var(--safe-bottom)+16px)] min-h-[84px]">
                {p ? (
                    <>
                        <p className="text-[12.5px] opacity-65">{new Date(p.taken_at).toLocaleString("ko-KR", {dateStyle: "long", timeStyle: "short"})}</p>
                        {p.reason || p.ai_caption ? <p className="mt-1 text-[14.5px] leading-snug">{p.reason || p.ai_caption}</p> : null}
                    </>
                ) : null}
            </div>
            {index > 0 ? (
                <button onClick={() => go(-1)} aria-label="이전 사진"
                        className="hidden md:flex absolute left-3 top-1/2 -translate-y-1/2 w-11 h-11 rounded-full bg-white/15 items-center justify-center cursor-pointer"><LuChevronLeft size={22}/></button>
            ) : null}
            {index < photos.length - 1 ? (
                <button onClick={() => go(1)} aria-label="다음 사진"
                        className="hidden md:flex absolute right-3 top-1/2 -translate-y-1/2 w-11 h-11 rounded-full bg-white/15 items-center justify-center cursor-pointer"><LuChevronRight size={22}/></button>
            ) : null}
        </div>
    );
}
