"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {type FormEvent, useState} from "react";
import {LuArrowUp, LuChevronRight, LuFileDown, LuImagePlus, LuNotebookPen, LuRefreshCw, LuServer, LuSparkles} from "react-icons/lu";
import {shortDate} from "@/components/daynote/text";
import {GroupSwitcher} from "@/components/group_switcher";
import {BookCard, Tile} from "@/components/photo_bits";
import {Card, Empty, Loading, PageHeader, SectionTitle} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {PROMPT_IDEAS} from "@/lib/format";
import {useCurrentGroup} from "@/lib/group";
import type {Book, Home, NotePage} from "@/lib/types";

export default function HomePage() {
    const group = useCurrentGroup()!;
    const router = useRouter();
    const qc = useQueryClient();
    const {data, isLoading} = useQuery({
        queryKey: ["home", group.id],
        queryFn: () => api<Home>(`/groups/${group.id}/home`),
        // 사진을 가져오는 중이거나 포토북을 고르는 중이면 자주 다시 본다
        refetchInterval: (q) => (q.state.data?.syncing || q.state.data?.books.some((b) => b.status === "pending" || b.status === "running") ? 4000 : 60000),
    });
    const [prompt, setPrompt] = useState("");
    const [busy, setBusy] = useState(false);

    const make = async (e?: FormEvent, text = prompt) => {
        e?.preventDefault();
        if (!text.trim()) return;
        setBusy(true);
        try {
            const b = await api<Book>(`/groups/${group.id}/books`, {method: "POST", body: {prompt: text}});
            await qc.invalidateQueries({queryKey: ["books"]});
            router.push(`/books/${b.id}`);
        } catch (err) { toastError(err); setBusy(false); }
    };

    const markSeen = async () => {
        await api(`/groups/${group.id}/home/seen`, {method: "POST"}).catch(() => null);
        router.push("/photos?new=1");
    };

    if (isLoading || !data) return <div><PageHeader title={<GroupSwitcher/>}/><Loading/></div>;
    const noSources = data.sources.length === 0;
    const hasKidsnote = data.sources.some((s) => s.kind === "kidsnote");
    const failed = data.sources.find((s) => s.sync_status === "failed");

    return (
        <div>
            <PageHeader title={<GroupSwitcher/>} right={data.syncing ? (
                <span className="text-[12px] text-ink3 inline-flex items-center gap-1 pr-2"><LuRefreshCw size={13} className="animate-spin"/>새 사진 확인 중</span>
            ) : null}/>
            <div className="px-5 pt-4">
                {data.new_count > 0 ? (
                    <button onClick={markSeen}
                            className="w-full text-left rounded-[28px] hero-card p-5 shadow-[0_20px_50px_-20px_rgba(122,63,42,.8)] cursor-pointer active:scale-[0.99] transition-transform">
                        <span className="flex items-center justify-between text-[13px] font-semibold text-ink2">
                            <span>새 사진이 등록되었어요</span><LuChevronRight size={18}/>
                        </span>
                        <span className="mt-2 block text-[26px] leading-tight font-extrabold tracking-tight text-ink">
                            {data.new_count.toLocaleString()}장이 새로 왔어요.<br/>확인해 보세요
                        </span>
                        <span className="mt-4 grid grid-cols-6 gap-1 rounded-xl overflow-hidden">
                            {data.new_photos.slice(0, 6).map((p) => (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img key={p.id} src={p.thumb_url} alt="" className="tile"/>
                            ))}
                        </span>
                    </button>
                ) : (
                    <div className="rounded-[28px] hero-card p-5">
                        <p className="text-[13px] font-semibold text-ink2">우리 사진</p>
                        <p className="mt-2 text-[26px] leading-tight font-extrabold tracking-tight text-ink">
                            {data.total_photos.toLocaleString()}장
                        </p>
                        <p className="mt-1 text-[13px] text-ink3">새 사진이 오면 여기에서 알려 드려요.</p>
                    </div>
                )}

                <form onSubmit={make} className="mt-4">
                    <label htmlFor="prompt" className="block text-[13px] font-bold text-ink3 mb-2 px-1">
                        <LuSparkles className="inline -mt-0.5 mr-1 text-accent-text" size={14}/>어떤 포토북을 만들까요?
                    </label>
                    {/* 보내기 버튼을 입력칸 안에 (좁은 화면에서 입력칸이 버튼을 밀어 찌그러뜨리지 않게) */}
                    <div className="flex items-center gap-1 h-14 pl-4 pr-1.5 rounded-full bg-surface border border-line focus-within:border-accent">
                        <input id="prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} maxLength={300}
                               placeholder="예: 2026년 10월 베스트 뽑아줘" disabled={noSources} enterKeyHint="send"
                               className="flex-1 min-w-0 h-full bg-transparent text-[16px] text-ink placeholder:text-ink4 outline-none"/>
                        <button type="submit" aria-label="만들기" disabled={busy || !prompt.trim()}
                                className="shrink-0 w-11 h-11 rounded-full bg-accent text-on-accent flex items-center justify-center cursor-pointer
                                           transition-opacity disabled:opacity-35 active:scale-95">
                            <LuArrowUp size={20}/>
                        </button>
                    </div>
                    <div className="mt-2 flex gap-1.5 overflow-x-auto no-scrollbar -mx-5 px-5">
                        {PROMPT_IDEAS().map((t) => (
                            <button key={t} type="button" disabled={busy || noSources} onClick={() => make(undefined, t)}
                                    className="shrink-0 h-8 px-3 rounded-full bg-fill text-ink2 text-[12.5px] font-semibold cursor-pointer disabled:opacity-40">
                                {t}
                            </button>
                        ))}
                    </div>
                </form>

                {noSources ? (
                    <Card className="mt-6 p-5">
                        <Empty title="사진 모음을 먼저 이어 주세요"
                               action={<div className="flex gap-2 justify-center">
                                   <Link href="/settings/sources" className="h-11 px-4 rounded-2xl bg-accent text-on-accent font-bold text-[14px] inline-flex items-center gap-1.5"><LuServer size={16}/>사진 모음 넣기</Link>
                                   <Link href="/photos?upload=1" className="h-11 px-4 rounded-2xl bg-fill text-ink font-bold text-[14px] inline-flex items-center gap-1.5"><LuImagePlus size={16}/>직접 올리기</Link>
                               </div>}/>
                    </Card>
                ) : null}

                {data.books.length ? (
                    <>
                        <SectionTitle right={<Link href="/books" className="text-[12.5px] text-ink3">모두 보기</Link>}>최근 포토북</SectionTitle>
                        <div className="grid grid-cols-2 gap-3">
                            {data.books.slice(0, 4).map((b) => <BookCard key={b.id} b={b}/>)}
                        </div>
                    </>
                ) : null}

                {hasKidsnote ? <KidsNotes groupId={group.id}/> : null}

                {data.new_photos.length && data.new_count > 6 ? null : data.new_photos.length ? (
                    <>
                        <SectionTitle right={<Link href="/photos" className="text-[12.5px] text-ink3">사진 보기</Link>}>최근 사진</SectionTitle>
                        <div className="grid grid-cols-4 gap-0.5 -mx-5">
                            {data.new_photos.slice(0, 8).map((p) => <Tile key={p.id} p={p} href={`/photos/${p.id}`}/>)}
                        </div>
                    </>
                ) : null}

                {failed ? (
                    <Link href="/settings/sources" className="mt-6 flex items-center justify-between rounded-2xl bg-bad-soft px-4 py-3 text-[13px] font-semibold text-bad">
                        <span className="truncate">{failed.name}: {failed.sync_error || "가져오지 못했어요"}</span><LuChevronRight size={17}/>
                    </Link>
                ) : null}
            </div>
        </div>
    );
}

/** 키즈노트 (이었을 때만, 포토북 다음의 덤): 최근 두 편과 알림장 PDF 만들기 */
function KidsNotes({groupId}: {groupId: number}) {
    const {data} = useQuery({queryKey: ["notes-latest", groupId], queryFn: () => api<NotePage>(`/groups/${groupId}/notes?limit=2`)});
    const rows = data?.items ?? [];
    if (!rows.length) return null;
    return (
        <>
            <SectionTitle right={<Link href="/notes" className="text-[12.5px] text-ink3">모두 보기</Link>}>키즈노트 알림장</SectionTitle>
            <div className="rounded-3xl bg-surface border border-line divide-y divide-line overflow-hidden">
                {rows.map((n) => {
                    const text = (n.title || n.content).replace(/\s+/g, " ").trim();
                    return (
                        <Link key={n.id} href={`/notes/${n.id}`} className="flex items-center gap-3 p-3 active:bg-fill">
                            {n.photos[0] ? (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img src={n.photos[0].thumb_url} alt="" className="w-14 h-14 rounded-xl object-cover shrink-0"/>
                            ) : <span className="w-14 h-14 rounded-xl bg-gold-soft text-gold flex items-center justify-center shrink-0"><LuNotebookPen size={20}/></span>}
                            <span className="flex-1 min-w-0">
                                <span className="block text-[12px] font-bold text-gold">{shortDate(n.date)}{n.photos.length ? ` · 사진 ${n.photos.length}장` : ""}</span>
                                <span className="mt-0.5 text-[14px] leading-snug text-ink line-clamp-2">
                                    {text || (n.photos.length ? "사진만 있는 날" : n.records.length ? "생활 기록만 있는 날" : "내용 없음")}
                                </span>
                            </span>
                        </Link>
                    );
                })}
                <Link href="/notes/make" className="flex items-center gap-3 px-3 py-3 active:bg-fill">
                    <span className="w-14 h-10 rounded-xl bg-gold-soft text-gold flex items-center justify-center shrink-0"><LuFileDown size={19}/></span>
                    <span className="flex-1 min-w-0">
                        <span className="block text-[14px] font-bold text-ink">알림장 PDF 만들기</span>
                        <span className="block text-[12px] text-ink3">기간 · 사진 전체 / AI 추천 · 글 넣기</span>
                    </span>
                    <LuChevronRight size={17} className="text-ink4"/>
                </Link>
            </div>
        </>
    );
}
