"use client";

// 알림장 탭: 키즈노트에서 모은 알림장·앨범을 날짜순으로. 누르면 하루의 알림장, 'PDF' 로 여러 날을 한 번에.
import {useInfiniteQuery, useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useEffect, useRef, useState} from "react";
import {LuFileDown, LuSearch, LuX} from "react-icons/lu";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {Button, Chip, Empty, Field, Loading, PageHeader, Sheet, Spinner, inputClass} from "@/components/ui";
import {api} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import type {DayNote, NotePage, Source} from "@/lib/types";

const WEEKDAY = ["일", "월", "화", "수", "목", "금", "토"];

export default function NotesPage() {
    const group = useCurrentGroup()!;
    const [source, setSource] = useState<number | null>(null);
    const [kind, setKind] = useState<"" | "report" | "album">("");
    const [searching, setSearching] = useState(false);
    const [typed, setTyped] = useState("");
    const [q, setQ] = useState("");
    const [pdfOpen, setPdfOpen] = useState(false);
    useEffect(() => { const t = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(t); }, [typed]);

    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
    const kids = (sources ?? []).filter((s) => s.kind === "kidsnote");
    const notes = useInfiniteQuery({
        queryKey: ["notes", group.id, source, kind, q],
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
    const total = notes.data?.pages[0]?.stats?.notes ?? 0;

    const end = useRef<HTMLDivElement>(null);
    const {hasNextPage, isFetchingNextPage, fetchNextPage} = notes;
    useEffect(() => {
        const el = end.current;
        if (!el || !hasNextPage) return;
        const io = new IntersectionObserver((es) => { if (es[0].isIntersecting && !isFetchingNextPage) void fetchNextPage(); }, {rootMargin: "600px"});
        io.observe(el);
        return () => io.disconnect();
    }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

    // 달마다 묶기
    const months: {key: string; label: string; rows: DayNote[]}[] = [];
    for (const n of items) {
        const key = n.date.slice(0, 7);
        if (months.at(-1)?.key !== key) {
            const [y, m] = key.split("-").map(Number);
            months.push({key, label: y === new Date().getFullYear() ? `${m}월` : `${y}년 ${m}월`, rows: []});
        }
        months.at(-1)!.rows.push(n);
    }

    return (
        <div>
            <PageHeader back="/home" title="어린이집 알림장" right={total ? (
                <span className="flex items-center gap-1">
                    <button aria-label="글 찾기" onClick={() => { setSearching((v) => !v); if (searching) setTyped(""); }}
                            className="w-10 h-10 rounded-full flex items-center justify-center text-ink2 cursor-pointer sm:hover:bg-fill">
                        {searching ? <LuX size={19}/> : <LuSearch size={19}/>}
                    </button>
                    <button onClick={() => setPdfOpen(true)} className="h-9 px-3 rounded-full bg-fill text-ink text-[13px] font-bold inline-flex items-center gap-1.5 cursor-pointer">
                        <LuFileDown size={15}/>PDF
                    </button>
                </span>
            ) : null}/>
            <div className="px-5">
                {searching ? (
                    <input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="글 내용 찾기 (예: 소풍, 낮잠)"
                           className="mt-2 w-full h-11 px-4 rounded-2xl bg-surface border border-line text-[15px] text-ink outline-none focus:border-accent"/>
                ) : null}
                {total ? (
                    <div className="flex gap-1.5 overflow-x-auto no-scrollbar -mx-5 px-5 py-3">
                        <Chip active={!kind} onClick={() => setKind("")}>전체</Chip>
                        <Chip active={kind === "report"} onClick={() => setKind("report")}>알림장</Chip>
                        <Chip active={kind === "album"} onClick={() => setKind("album")}>앨범</Chip>
                        {kids.length > 1 ? kids.map((k) => (
                            <Chip key={k.id} active={source === k.id} onClick={() => setSource(source === k.id ? null : k.id)}>{k.name}</Chip>
                        )) : null}
                    </div>
                ) : null}

                {notes.isLoading ? <Loading/> : notes.error ? (
                    <p className="py-10 text-center text-[13.5px] text-bad">{(notes.error as Error).message}</p>
                ) : !items.length ? (
                    q || kind || source ? <Empty title="맞는 알림장이 없어요"/> : (
                        <Empty title="아직 알림장이 없어요"
                               desc={group.role === "owner" ? "키즈노트를 연결하고 아이를 넣으면 알림장이 여기 모여요." : "관리자가 키즈노트를 연결하면 알림장이 여기 모여요."}
                               action={group.role === "owner" ? <Link href="/settings/kidsnote" className="h-11 px-4 rounded-2xl bg-accent text-on-accent font-bold text-[14px] inline-flex items-center">키즈노트 연결</Link> : undefined}/>
                    )
                ) : (
                    <div className="pb-4">
                        {months.map((m) => (
                            <section key={m.key}>
                                <h2 className="sticky top-[calc(var(--safe-top)+48px)] z-10 -mx-5 px-5 py-2 text-[13px] font-bold text-ink3 bg-bg/90 backdrop-blur">{m.label}</h2>
                                <div className="flex flex-col gap-2.5">{m.rows.map((n) => <NoteRow key={n.id} n={n} showChild={kids.length > 1 && !source}/>)}</div>
                            </section>
                        ))}
                        <div ref={end} className="h-10 flex items-center justify-center">{isFetchingNextPage ? <Spinner/> : null}</div>
                    </div>
                )}
            </div>
            <PdfSheet key={String(pdfOpen)} open={pdfOpen} onClose={() => setPdfOpen(false)} source={source} kind={kind}/>
        </div>
    );
}

function NoteRow({n, showChild}: {n: DayNote; showChild: boolean}) {
    const [y, m, d] = n.date.split("-").map(Number);
    const day = new Date(y, m - 1, d).getDay();
    const text = (n.title || n.content).replace(/\s+/g, " ").trim();
    const more = n.photos.length - 4;
    return (
        <Link href={`/notes/${n.id}`} prefetch={false} className="flex gap-3.5 rounded-3xl bg-surface border border-line p-3.5 active:opacity-80">
            <span className={`w-12 shrink-0 text-center pt-0.5 ${day === 0 ? "text-bad" : "text-ink"}`}>
                <span className="block text-[22px] leading-none font-extrabold tabular-nums">{d}</span>
                <span className="block mt-1 text-[11.5px] font-semibold text-ink3">{WEEKDAY[day]}</span>
            </span>
            <span className="flex-1 min-w-0">
                <span className="flex items-center gap-1.5 text-[11.5px] font-bold">
                    <span className={n.kind === "album" ? "text-gold" : "text-accent-text"}>{n.kind === "album" ? "앨범" : "알림장"}</span>
                    {showChild ? <span className="text-ink3">· {n.child}</span> : null}
                    {n.records.length ? <span className="text-ink3 font-semibold">· 생활 기록</span> : null}
                </span>
                <span className="mt-0.5 text-[14.5px] leading-snug text-ink line-clamp-2">{text || (n.photos.length ? "사진만 있는 날" : n.records.length ? "생활 기록만 있는 날" : "내용 없음")}</span>
                {n.photos.length ? (
                    <span className="mt-2 grid grid-cols-4 gap-1">
                        {n.photos.slice(0, 4).map((p, i) => (
                            <span key={p.id} className="relative aspect-square rounded-lg overflow-hidden bg-fill">
                                {/* eslint-disable-next-line @next/next/no-img-element */}
                                <img src={p.thumb_url} alt="" loading="lazy" decoding="async" className="absolute inset-0 w-full h-full object-cover"/>
                                {i === 3 && more > 0 ? <span className="absolute inset-0 bg-black/45 text-white text-[13px] font-bold flex items-center justify-center">+{more}</span> : null}
                            </span>
                        ))}
                    </span>
                ) : null}
            </span>
        </Link>
    );
}

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
type RangeKey = "month" | "last" | "3m" | "custom";
const RANGES: {key: RangeKey; label: string; range: () => {start: string; end: string}}[] = [
    {key: "month", label: "이번 달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth(), 1)), end: iso(t)}; }},
    {key: "last", label: "지난달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), end: iso(new Date(t.getFullYear(), t.getMonth(), 0))}; }},
    {key: "3m", label: "최근 3개월", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 3, t.getDate())), end: iso(t)}; }},
    {key: "custom", label: "직접", range: () => ({start: "", end: ""})},
];

/** 여러 날을 PDF 로: 기간·꾸미기를 고르면 인쇄 화면으로 (거기서 'PDF로 저장') */
function PdfSheet({open, onClose, source, kind}: {open: boolean; onClose: () => void; source: number | null; kind: string}) {
    const router = useRouter();
    const [key, setKey] = useState<RangeKey>("last");
    const [custom, setCustom] = useState({start: "", end: ""});
    const {start, end} = key === "custom" ? custom : RANGES.find((r) => r.key === key)!.range();
    const bad = !start || !end || end < start;
    const go = () => {
        const p = new URLSearchParams({from: start, to: end});
        if (source) p.set("source", String(source));
        if (kind) p.set("kind", kind);
        router.push(`/notes/print?${p}`);
    };
    return (
        <Sheet open={open} onClose={onClose} title="알림장 PDF로 저장">
            <div className="flex flex-col gap-4">
                <Field label="기간" hint="하루가 한 쪽에서 시작해요. 한 번에 100편까지.">
                    <div className="flex gap-1.5 flex-wrap">
                        {RANGES.map((r) => <Chip key={r.key} active={key === r.key} onClick={() => setKey(r.key)}>{r.label}</Chip>)}
                    </div>
                </Field>
                {key === "custom" ? (
                    <div className="grid grid-cols-2 gap-2">
                        <Field label="부터"><input type="date" className={inputClass} value={custom.start} onChange={(e) => setCustom((c) => ({...c, start: e.target.value}))}/></Field>
                        <Field label="까지"><input type="date" className={inputClass} value={custom.end} onChange={(e) => setCustom((c) => ({...c, end: e.target.value}))}/></Field>
                    </div>
                ) : null}
                <Field label="꾸미기"><DaynoteThemePicker/></Field>
                <Button onClick={go} disabled={bad}>미리 보기</Button>
            </div>
        </Sheet>
    );
}
