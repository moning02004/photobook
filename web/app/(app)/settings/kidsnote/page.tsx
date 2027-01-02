"use client";

// 설정 › 키즈노트: 연결·아이 넣기 · (관리자) 기간 정해 수집 · NAS 앨범 올리기
import {useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {LuChevronRight} from "react-icons/lu";
import {AdminNas} from "@/components/admin_nas";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {Collections, KidsnoteSection} from "@/components/settings_kidsnote";
import {Card, PageHeader, SectionTitle} from "@/components/ui";
import {api} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import type {Kidsnote} from "@/lib/types";

export default function KidsnoteSettingsPage() {
    const group = useCurrentGroup()!;
    const isOwner = group.role === "owner";
    const {data} = useQuery({queryKey: ["kidsnote", group.id], queryFn: () => api<{kidsnote: Kidsnote | null}>(`/groups/${group.id}/kidsnote`)});
    return (
        <div>
            <PageHeader back="/settings" title="키즈노트"/>
            <div className="px-5 pb-6">
                <KidsnoteSection group={group}/>
                {isOwner && data?.kidsnote ? (
                    <>
                        <SectionTitle>수집</SectionTitle>
                        <Card className="p-5"><Collections group={group} bare/></Card>
                        <SectionTitle>NAS 앨범</SectionTitle>
                        <AdminNas group={group}/>
                    </>
                ) : null}
                <SectionTitle>알림장 꾸미기</SectionTitle>
                <DaynoteThemePicker/>
                <Link href="/notes" className="mt-6 flex items-center justify-between rounded-3xl bg-surface border border-line px-5 py-4 text-[14.5px] font-bold text-ink">
                    모은 알림장 보기<LuChevronRight size={18} className="text-ink4"/>
                </Link>
            </div>
        </div>
    );
}
