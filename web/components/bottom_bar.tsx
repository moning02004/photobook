"use client";

import {usePathname, useRouter} from "next/navigation";
import {useEffect} from "react";
import {LuBookImage, LuHouse, LuImages, LuSettings, LuSparkles} from "react-icons/lu";

const ITEMS = [
    {path: "/home", name: "홈", icon: LuHouse},
    {path: "/photos", name: "사진", icon: LuImages},
    {path: "/books/new", name: "만들기", icon: LuSparkles, floating: true},
    {path: "/books", name: "포토북", icon: LuBookImage},
    {path: "/settings", name: "설정", icon: LuSettings},
];

// 탭 첫 화면 (앱의 안드로이드 뒤로 규칙과 같게 — app/src/links.ts TAB_ROOTS)
export const TAB_ROOTS = ITEMS.filter((i) => !i.floating).map((i) => i.path);
// 떠 있는 하단 메뉴: 시스템 바(제스처·소프트 버튼) 위로 8px 띄운다.
export const BOTTOMBAR_SPACE = "pb-[calc(var(--safe-bottom)+8px+58px+20px)]";

export function BottomBar() {
    const router = useRouter();
    const pathname = usePathname();
    useEffect(() => { ITEMS.forEach((i) => router.prefetch(i.path)); }, [router]);

    return (
        <nav aria-label="메뉴"
             className="fixed left-1/2 -translate-x-1/2 w-[calc(100%-32px)] max-w-[520px] bottom-[calc(var(--safe-bottom)+8px)] z-30
                        grid grid-cols-5 h-[58px] p-[5px] rounded-full night night-bar border border-line
                        shadow-[0_10px_30px_rgba(10,14,12,0.35)]">
            {ITEMS.map((item) => {
                const active = item.floating ? pathname === item.path : pathname === item.path ||
                    (item.path !== "/home" && pathname.startsWith(item.path + "/") && pathname !== "/books/new");
                return (
                    <button key={item.path} onClick={() => router.push(item.path)} aria-label={item.name}
                            aria-current={active ? "page" : undefined}
                            className={`mx-0.5 flex flex-col items-center justify-center gap-0.5 rounded-full cursor-pointer
                                        transition-colors active:scale-95
                                        ${active && !item.floating ? "bg-accent-soft text-accent-text" : "text-ink3 sm:hover:text-ink"}`}>
                        {item.floating ? (
                            <span className="flex items-center justify-center w-11 h-11 rounded-full bg-accent text-on-accent
                                             shadow-[0_6px_18px_-4px_rgba(46,107,90,.9)]">
                                <item.icon size={22}/>
                            </span>
                        ) : (
                            <>
                                <item.icon size={20}/>
                                <span className="text-[10px] font-semibold">{item.name}</span>
                            </>
                        )}
                    </button>
                );
            })}
        </nav>
    );
}
