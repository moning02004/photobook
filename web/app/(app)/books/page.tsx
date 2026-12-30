"use client";

import {useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {useState} from "react";
import {LuSparkles} from "react-icons/lu";
import {BookCard} from "@/components/photo_bits";
import {Chip, Empty, Loading, PageHeader} from "@/components/ui";
import {api} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import type {Book} from "@/lib/types";

export default function BooksPage() {
    const group = useCurrentGroup()!;
    const [mine, setMine] = useState(true);
    const {data, isLoading} = useQuery({
        queryKey: ["books", group.id, mine],
        queryFn: () => api<Book[]>(`/groups/${group.id}/books${mine ? "?mine=1" : ""}`),
        refetchInterval: (q) => (q.state.data?.some((b) => b.status === "pending" || b.status === "running") ? 4000 : false),
    });
    return (
        <div>
            <PageHeader title="포토북" right={
                <Link href="/books/new" className="h-9 px-3 rounded-full bg-accent text-on-accent text-[13px] font-bold inline-flex items-center gap-1.5">
                    <LuSparkles size={15}/>만들기
                </Link>
            }/>
            <div className="px-5">
                <div className="flex gap-1.5 py-3">
                    <Chip active={mine} onClick={() => setMine(true)}>내가 만든</Chip>
                    <Chip active={!mine} onClick={() => setMine(false)}>그룹 전체</Chip>
                </div>
                {isLoading ? <Loading/> : !data?.length ? (
                    <Empty title={mine ? "아직 만든 포토북이 없어요" : "그룹에 포토북이 없어요"}
                           desc="'2026년 10월 베스트 뽑아줘'처럼 부탁하면 AI 가 사진을 골라 줘요."
                           action={<Link href="/books/new" className="h-11 px-4 rounded-2xl bg-accent text-on-accent font-bold text-[14px] inline-flex items-center gap-1.5"><LuSparkles size={16}/>첫 포토북 만들기</Link>}/>
                ) : (
                    <div className="grid grid-cols-2 gap-3 pb-4">{data.map((b) => <BookCard key={b.id} b={b}/>)}</div>
                )}
            </div>
        </div>
    );
}
