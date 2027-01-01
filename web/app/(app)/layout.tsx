"use client";

// 로그인 + 그룹이 있어야 보는 화면들. 그룹이 없으면 그룹 만들기·들어가기(/onboarding)로.
import {usePathname, useRouter} from "next/navigation";
import {type ReactNode, useEffect} from "react";
import {BottomBar, BOTTOMBAR_SPACE} from "@/components/bottom_bar";
import {Loading} from "@/components/ui";
import {useCurrentGroup} from "@/lib/group";
import {useRequireAuth} from "@/lib/use_require_auth";

export default function AppLayout({children}: {children: ReactNode}) {
    const authed = useRequireAuth();
    const group = useCurrentGroup(authed);
    const router = useRouter();
    const pathname = usePathname();

    useEffect(() => {
        if (authed && group === null) router.replace("/onboarding");
    }, [authed, group, router]);

    if (!authed || !group) return <main className="mood flex-1 flex"><Loading/></main>;
    // 보정 화면·PDF 미리 보기는 화면 전체를 쓴다
    const hideBar = pathname.endsWith("/edit") || pathname.endsWith("/print");
    return (
        <main className={`relative flex-1 ${hideBar ? "" : BOTTOMBAR_SPACE}`}>
            {/* 배경은 화면에 고정 (스크롤해도 위 머리줄 뒤 색이 본문 배경과 같게) */}
            <div aria-hidden className="no-print mood fixed inset-0 -z-10"/>
            <div className="w-full max-w-[560px] mx-auto print:max-w-none">{children}</div>
            {hideBar ? null : <BottomBar/>}
        </main>
    );
}
