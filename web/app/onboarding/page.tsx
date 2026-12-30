"use client";

import {useRouter} from "next/navigation";
import {useEffect} from "react";
import {BookMark} from "@/components/brand";
import {GroupForms} from "@/components/group_forms";
import {Loading} from "@/components/ui";
import {logout} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {useGroups} from "@/lib/group";
import {useRequireAuth} from "@/lib/use_require_auth";

export default function Onboarding() {
    const authed = useRequireAuth();
    const {data: groups} = useGroups(authed);
    const user = useAuth((s) => s.user);
    const router = useRouter();

    // 그룹이 이미 있으면 (다른 기기에서 들어왔거나 관리자가 넣어 줬으면) 바로 홈으로
    useEffect(() => { if (groups && groups.length) router.replace("/home"); }, [groups, router]);

    if (!authed || !groups || groups.length) return <main className="mood flex-1 flex"><Loading/></main>;
    return (
        <main className="mood flex-1">
            <div className="w-full max-w-[480px] mx-auto px-5 pt-[calc(var(--safe-top)+48px)] pb-12">
                <BookMark size={44} className="text-ink"/>
                <h1 className="mt-4 text-[26px] font-extrabold tracking-tight text-ink leading-tight">
                    {user?.name ? `${user.name}님, ` : ""}반가워요!<br/>사진을 함께 볼 그룹이 필요해요
                </h1>
                <p className="mt-2 text-[14px] text-ink3 leading-relaxed">
                    NAS 연결·사진·포토북은 그룹마다 따로 모여요. 가족 그룹을 만들거나 초대 코드로 들어가세요.
                </p>
                <div className="mt-8">
                    <GroupForms onDone={() => router.replace("/home")}/>
                </div>
                <button onClick={logout} className="mt-8 w-full text-[13px] text-ink4 underline underline-offset-4 cursor-pointer">
                    다른 계정으로 로그인
                </button>
            </div>
        </main>
    );
}
