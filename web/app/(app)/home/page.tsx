"use client";

import {useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {LuCamera, LuChevronRight, LuPencilLine} from "react-icons/lu";
import {RecordRow} from "@/components/drink_bits";
import {GroupSwitcher} from "@/components/group_switcher";
import {Card, Empty, Loading, PageHeader, SectionTitle} from "@/components/ui";
import {api} from "@/lib/api";
import {monthLabel} from "@/lib/format";
import {useCurrentGroup} from "@/lib/group";
import type {Home} from "@/lib/types";

export default function HomePage() {
    const group = useCurrentGroup()!;
    const {data, isLoading} = useQuery({
        queryKey: ["home", group.id],
        queryFn: () => api<Home>(`/groups/${group.id}/home`),
    });

    return (
        <div>
            <PageHeader title={<GroupSwitcher/>}/>
            <div className="px-5 pt-4">
            {isLoading || !data ? <Loading/> : (
                <>
                    <Link href="/stats" className="block rounded-[28px] hero-card p-5 shadow-[0_20px_50px_-20px_rgba(142,31,58,.8)]">
                        <div className="flex items-center justify-between text-[13px] font-semibold text-ink2">
                            <span>{monthLabel(data.month)} 우리 술자리</span>
                            <LuChevronRight size={18}/>
                        </div>
                        <div className="mt-3 flex items-baseline gap-1.5">
                            <span className="text-[44px] leading-none font-extrabold tracking-tight text-ink">{data.summary.count}</span>
                            <span className="text-[16px] font-bold text-ink">번 마셨어요</span>
                        </div>
                        <div className="mt-4 grid grid-cols-3 gap-2">
                            <Stat label="마신 술" value={`${data.summary.distinct_drinks}종`}/>
                            <Stat label="많이 마신" value={data.summary.top_category ?? "-"}/>
                            <Stat label="마신 날" value={`${data.summary.drinking_days}일`}/>
                        </div>
                    </Link>

                    <div className="mt-4 grid grid-cols-2 gap-3">
                        <Link href="/record/new"
                              className="h-[104px] rounded-3xl bg-accent text-on-accent p-4 flex flex-col justify-between
                                         shadow-[0_12px_30px_-12px_rgba(142,31,58,.9)] active:scale-[0.98] transition-transform">
                            <LuCamera size={26}/>
                            <span className="text-[15.5px] font-extrabold leading-tight">사진 찍고<br/>기록하기</span>
                        </Link>
                        <Link href="/record/new?manual=1"
                              className="h-[104px] rounded-3xl bg-surface border border-line/60 text-ink p-4 flex flex-col justify-between
                                         active:scale-[0.98] transition-transform">
                            <LuPencilLine size={24} className="text-ink2"/>
                            <span className="text-[15.5px] font-extrabold leading-tight">사진 없이<br/>직접 쓰기</span>
                        </Link>
                    </div>
                    {!data.ai_enabled ? (
                        <p className="mt-3 text-[12.5px] text-ink3 px-1">AI 분석이 꺼져 있어 사진은 기록으로만 남아요.</p>
                    ) : null}

                    <SectionTitle right={<Link href="/drinks" className="text-[12.5px] text-ink3">캐비넷 보기</Link>}>
                        최근 기록
                    </SectionTitle>
                    <Card className="overflow-hidden">
                        {data.recent.length ? data.recent.map((r) => <RecordRow key={r.id} r={r}/>) : (
                            <Empty title="아직 기록이 없어요" desc="오늘 마신 술 사진을 찍어 첫 기록을 남겨 보세요."/>
                        )}
                    </Card>
                </>
            )}
            </div>
        </div>
    );
}

function Stat({label, value}: {label: string; value: string}) {
    return (
        <div className="rounded-2xl bg-black/20 px-3 py-2.5">
            <p className="text-[11.5px] font-semibold text-ink3">{label}</p>
            <p className="mt-0.5 text-[14.5px] font-bold truncate text-ink">{value}</p>
        </div>
    );
}
