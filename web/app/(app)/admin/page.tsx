"use client";

// 관리자 페이지 (그룹 관리자만): 키즈노트에서 모은 알림장·앨범 글과 그 사진을 날짜순으로 본다.
// 아이·알림장/앨범으로 거르고, 글 내용을 찾고, 사진을 누르면 그 글의 사진을 옆으로 넘겨 본다.
import {useInfiniteQuery, useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {useEffect, useRef, useState} from "react";
import {LuSearch, LuX} from "react-icons/lu";
import {AdminNas} from "@/components/admin_nas";
import {Collections} from "@/components/settings_kidsnote";
import {Card, Chip, Empty, Loading, PageHeader, Spinner} from "@/components/ui";
import {Viewer} from "@/components/viewer";
import {api} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import type {Note, Photo, Source} from "@/lib/types";

type AdminNote = Note & {source_id: number; child: string; photos: Photo[]}
type Stats = {notes: number; reports: number; albums: number; photos: number; first: string | null; last: string | null}
type NotePage = {items: AdminNote[]; next: string | null; stats?: Stats}

const WEEKDAY = ["일", "월", "화", "수", "목", "금", "토"];
const dot = (d: string | null) => (d ? d.replaceAll("-", ".") : "");

export default function AdminPage() {
    const group = useCurrentGroup()!;
    const isOwner = group.role === "owner";
    const [source, setSource] = useState<number | null>(null);
    const [kind, setKind] = useState<"" | "report" | "album">("");
    const [typed, setTyped] = useState("");
    const [q, setQ] = useState("");
    useEffect(() => { const t = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(t); }, [typed]);

    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`), enabled: isOwner});
    const kids = (sources ?? []).filter((s) => s.kind === "kidsnote");
    const notes = useInfiniteQuery({
        queryKey: ["admin-notes", group.id, source, kind, q], enabled: isOwner,
        initialPageParam: "",
        queryFn: ({pageParam}) => {
            const p = new URLSearchParams();
            if (source) p.set("source", String(source));
            if (kind) p.set("kind", kind);
            if (q) p.set("q", q);
            if (pageParam) p.set("before", pageParam);
            return api<NotePage>(`/groups/${group.id}/notes?${p}`);
        },
        getNextPageParam: (last) => last.next ?? undefined,
    });
    const items = notes.data?.pages.flatMap((p) => p.items) ?? [];
    const stats = notes.data?.pages[0]?.stats;
    const [viewing, setViewing] = useState<{photos: Photo[]; start: number} | null>(null);

    // 끝에 닿으면 다음 쪽
    const end = useRef<HTMLDivElement>(null);
    const {hasNextPage, isFetchingNextPage, fetchNextPage} = notes;
    useEffect(() => {
        const el = end.current;
        if (!el || !hasNextPage) return;
        const io = new IntersectionObserver((es) => { if (es[0].isIntersecting && !isFetchingNextPage) void fetchNextPage(); }, {rootMargin: "400px"});
        io.observe(el);
        return () => io.disconnect();
    }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

    if (!isOwner) {
        return <div><PageHeader title="관리자" back="/settings"/><Empty title="그룹 관리자만 볼 수 있어요"/></div>;
    }
    return (
        <div>
            <PageHeader title="관리자" back="/settings"/>
            <div className="px-5 pb-6">
                <Card className="mt-2 p-4">
                    <Collections group={group} bare/>
                </Card>
                <AdminNas group={group}/>
                <p className="pt-5 text-[13px] font-semibold text-ink3">키즈노트 알림장·앨범</p>
                {stats ? (
                    <Card className="mt-2 px-5 py-4 grid grid-cols-3 gap-2 text-center">
                        <Stat label="알림장" value={stats.reports}/>
                        <Stat label="앨범" value={stats.albums}/>
                        <Stat label="사진" value={stats.photos}/>
                        {stats.first ? <p className="col-span-3 text-[12px] text-ink3">{dot(stats.first)} ~ {dot(stats.last)}</p> : null}
                    </Card>
                ) : null}

                <div className="mt-3 relative">
                    <LuSearch size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink4"/>
                    <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="글 내용 찾기 (예: 소풍, 낮잠)"
                           className="w-full h-11 pl-10 pr-10 rounded-2xl bg-card border border-line text-[14px] text-ink outline-none focus:border-accent"/>
                    {typed ? (
                        <button aria-label="지우기" onClick={() => setTyped("")} className="absolute right-2 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full flex items-center justify-center text-ink3 cursor-pointer">
                            <LuX size={16}/>
                        </button>
                    ) : null}
                </div>
                <div className="flex gap-1.5 flex-wrap py-3">
                    <Chip active={!kind} onClick={() => setKind("")}>전체</Chip>
                    <Chip active={kind === "report"} onClick={() => setKind("report")}>알림장</Chip>
                    <Chip active={kind === "album"} onClick={() => setKind("album")}>앨범</Chip>
                    {kids.length > 1 ? (
                        <>
                            <span className="w-px bg-line mx-1"/>
                            <Chip active={!source} onClick={() => setSource(null)}>모든 아이</Chip>
                            {kids.map((k) => <Chip key={k.id} active={source === k.id} onClick={() => setSource(k.id)}>{k.name}</Chip>)}
                        </>
                    ) : null}
                </div>

                {notes.isLoading ? <Loading/> : notes.error ? (
                    <p className="text-[13px] text-bad">{(notes.error as Error).message}</p>
                ) : !items.length ? (
                    <Empty title={q ? "찾는 글이 없어요" : "모은 알림장이 없어요"}
                           desc={q ? undefined : "설정 › 키즈노트에서 아이를 넣고 기간을 정해 수집해 보세요."}
                           action={q ? undefined : <Link href="/settings" className="h-11 px-4 rounded-2xl bg-accent text-on-accent font-bold text-[14px] inline-flex items-center">설정으로</Link>}/>
                ) : (
                    <div className="flex flex-col gap-3">
                        {items.map((n) => <NoteItem key={n.id} n={n} showChild={kids.length > 1 && !source}
                                                    onPhoto={(i) => setViewing({photos: n.photos.map((p) => ({...p, reason: n.title || undefined})), start: i})}/>)}
                        <div ref={end} className="h-8 flex items-center justify-center">{isFetchingNextPage ? <Spinner/> : null}</div>
                    </div>
                )}
            </div>
            {viewing ? <Viewer photos={viewing.photos} start={viewing.start} onClose={() => setViewing(null)}/> : null}
        </div>
    );
}

function Stat({label, value}: {label: string; value: number}) {
    return (
        <div>
            <p className="text-[20px] font-extrabold text-ink tabular-nums">{value.toLocaleString()}</p>
            <p className="text-[12px] text-ink3">{label}</p>
        </div>
    );
}

function NoteItem({n, showChild, onPhoto}: {n: AdminNote; showChild: boolean; onPhoto: (i: number) => void}) {
    const [open, setOpen] = useState(false);
    const [y, m, d] = n.date.split("-").map(Number);
    const long = n.content.length > 220 || n.content.split("\n").length > 6;
    return (
        <Card className="p-4">
            <div className="flex items-center gap-2 text-[12.5px]">
                <span className={`h-6 px-2 rounded-full font-bold inline-flex items-center ${n.kind === "album" ? "bg-gold/15 text-gold" : "bg-accent/12 text-accent"}`}>
                    {n.kind === "album" ? "앨범" : "알림장"}
                </span>
                <span className="font-semibold text-ink2">{y}.{m}.{d} ({WEEKDAY[new Date(y, m - 1, d).getDay()]})</span>
                <span className="text-ink3 truncate">{[showChild ? n.child : "", n.author].filter(Boolean).join(" · ")}</span>
            </div>
            {n.title ? <p className="mt-2 text-[15px] font-bold text-ink">{n.title}</p> : null}
            {n.content ? (
                <p className={`mt-1.5 text-[14px] leading-relaxed text-ink2 whitespace-pre-line break-words ${open ? "" : "line-clamp-6"}`}>{n.content}</p>
            ) : null}
            {long ? (
                <button type="button" onClick={() => setOpen((v) => !v)} className="mt-1 text-[12.5px] font-semibold text-accent cursor-pointer">
                    {open ? "접기" : "더 보기"}
                </button>
            ) : null}
            {n.photos.length ? (
                <div className="mt-3 grid grid-cols-3 gap-1.5">
                    {n.photos.map((p, i) => (
                        <button key={p.id} type="button" onClick={() => onPhoto(i)} aria-label={`사진 ${i + 1}`}
                                className="relative aspect-square rounded-lg overflow-hidden bg-fill cursor-pointer active:opacity-80">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img src={p.thumb_url} alt="" loading="lazy" decoding="async" className="absolute inset-0 w-full h-full object-cover"/>
                        </button>
                    ))}
                </div>
            ) : null}
        </Card>
    );
}
