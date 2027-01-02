"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useParams, useRouter} from "next/navigation";
import {Fragment, useEffect, useMemo, useRef, useState} from "react";
import toast from "react-hot-toast";
import {
    LuAlbum, LuArrowLeft, LuArrowRight, LuCheck, LuChevronRight, LuDownload, LuFileArchive, LuFileDown, LuFolderUp, LuPencil, LuPlus, LuRefreshCw,
    LuStar, LuTrash2, LuX,
} from "react-icons/lu";
import {ask, askText} from "@/components/dialog";
import {Tile} from "@/components/photo_bits";
import {Viewer} from "@/components/viewer";
import {Button, Card, Loading, PageHeader, Progress, SectionTitle, Sheet, Spinner} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {ago, periodText} from "@/lib/format";
import {useCurrentGroup} from "@/lib/group";
import {usePhotos} from "@/lib/photos";
import type {BookDetail, Criteria, Export, ExportKind, Note, Photo} from "@/lib/types";

const EXPORTS: {kind: ExportKind; label: string; desc: string; icon: typeof LuAlbum; nas: boolean}[] = [
    {kind: "zip", label: "기기에 받기", desc: "zip 파일로 이 기기에 저장해요", icon: LuDownload, nas: false},
    {kind: "album", label: "Synology Photos 앨범 만들기", desc: "NAS 에 있는 사진을 새 앨범으로 묶어요", icon: LuAlbum, nas: true},
    {kind: "folder", label: "NAS 폴더에 올리기", desc: "보정본까지 사진 파일로 올려요", icon: LuFolderUp, nas: true},
    {kind: "nas_zip", label: "NAS 에 zip 올리기", desc: "한 파일로 묶어 올려요", icon: LuFileArchive, nas: true},
];

export default function BookPage() {
    const {id} = useParams<{id: string}>();
    const router = useRouter();
    const qc = useQueryClient();
    const {data: b} = useQuery({
        queryKey: ["book", id],
        queryFn: () => api<BookDetail>(`/books/${id}`),
        refetchInterval: (q) => {
            const d = q.state.data;
            const busy = d && (d.status === "pending" || d.status === "running" || d.exports.some((e) => e.status === "pending" || e.status === "running"));
            return busy ? 2500 : false;
        },
    });
    const [viewing, setViewing] = useState<number | null>(null);
    const [editing, setEditing] = useState<Photo[] | null>(null);
    const [cover, setCover] = useState<number | null>(null);
    const [addOpen, setAddOpen] = useState(false);
    const [retryOpen, setRetryOpen] = useState(false);
    const [saving, setSaving] = useState(false);
    const notified = useRef<Set<number>>(new Set());

    // 받기 zip 이 준비되면 바로 내려받기
    useEffect(() => {
        for (const e of b?.exports ?? []) {
            if (e.kind === "zip" && e.status === "done" && e.download_url && !notified.current.has(e.id) &&
                Date.now() - new Date(e.created_at).getTime() < 10 * 60 * 1000) {
                notified.current.add(e.id);
                window.location.assign(e.download_url);
            }
        }
    }, [b?.exports]);

    if (!b) return <div><PageHeader back="/books"/><Loading/></div>;
    const c = "start" in b.criteria ? b.criteria as Criteria : null;
    const working = b.status === "pending" || b.status === "running";

    const rename = async () => {
        const next = await askText({title: "포토북 이름", value: b.title, maxLength: 80});
        if (!next || next === b.title) return;
        try { await api(`/books/${b.id}`, {method: "PATCH", body: {title: next}}); await qc.invalidateQueries({queryKey: ["book", id]}); }
        catch (e) { toastError(e); }
    };
    const remove = async () => {
        if (!(await ask({title: "이 포토북을 지울까요?", body: "사진은 그대로 남아요.", confirm: "지우기", danger: true}))) return;
        try { await api(`/books/${b.id}`, {method: "DELETE"}); await qc.invalidateQueries({queryKey: ["books"]}); router.replace("/books"); }
        catch (e) { toastError(e); }
    };
    const startEdit = () => { setEditing([...b.items]); setCover(b.items.find((i) => i.is_cover)?.id ?? null); };
    const move = (i: number, d: number) => setEditing((old) => {
        if (!old) return old;
        const next = [...old];
        const j = i + d;
        if (j < 0 || j >= next.length) return old;
        [next[i], next[j]] = [next[j], next[i]];
        return next;
    });
    const saveEdit = async () => {
        if (!editing) return;
        setSaving(true);
        try {
            await api(`/books/${b.id}/items`, {method: "PUT", body: {items: editing.map((p) => ({photo_id: p.id})), cover_id: cover}});
            await qc.invalidateQueries({queryKey: ["book", id]});
            setEditing(null);
        } catch (e) { toastError(e); } finally { setSaving(false); }
    };
    const exportTo = async (kind: ExportKind) => {
        try {
            await api<Export>(`/books/${b.id}/exports`, {method: "POST", body: {kind}});
            await qc.invalidateQueries({queryKey: ["book", id]});
            toast(kind === "zip" ? "사진을 모으고 있어요. 다 되면 받기가 시작돼요." : "NAS 로 보내고 있어요.");
        } catch (e) { toastError(e); }
    };

    const items = editing ?? b.items;
    // 키즈노트 글: 그 글에 붙은 사진 중 첫 사진 앞에 한 번만
    const notesById = new Map((b.notes ?? []).map((n) => [n.id, n]));
    const noteFirst = new Map<number, number>();
    for (const p of items) if (p.note_id && !noteFirst.has(p.note_id)) noteFirst.set(p.note_id, p.id);
    return (
        <div>
            <PageHeader back="/books" title={b.title} right={
                <div className="flex">
                    <button onClick={rename} aria-label="이름 바꾸기" className="w-9 h-9 rounded-full flex items-center justify-center text-ink3 cursor-pointer"><LuPencil size={17}/></button>
                    <button onClick={remove} aria-label="지우기" className="w-9 h-9 rounded-full flex items-center justify-center text-ink3 cursor-pointer"><LuTrash2 size={17}/></button>
                </div>
            }/>
            <div className="px-5 pt-4">
                <div className="relative rounded-[28px] overflow-hidden hero-card">
                    {b.items.find((i) => i.is_cover) ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={b.items.find((i) => i.is_cover)!.url} alt="" className="absolute inset-0 w-full h-full object-cover opacity-55"/>
                    ) : null}
                    <div className="relative p-5 pt-16 bg-gradient-to-t from-black/70 via-black/20 to-transparent text-white">
                        <p className="text-[12.5px] font-semibold opacity-80">{c ? periodText(c.start, c.end) : ""}{c?.theme ? ` · ${c.theme}` : ""}</p>
                        <h1 className="mt-1 text-[26px] font-extrabold tracking-tight leading-tight">{b.title}</h1>
                        <p className="mt-1 text-[12.5px] opacity-80">{b.prompt ? `“${b.prompt}” · ` : ""}{b.created_by ?? "자동"} · {ago(b.created_at)}</p>
                        {b.summary ? <p className="mt-3 text-[14px] leading-relaxed">{b.summary}</p> : null}
                    </div>
                </div>
                {c && b.prompt ? <Understood c={c}/> : null}

                {working ? (
                    <Card className="mt-4 p-5">
                        <Progress text={b.progress || "곧 시작해요"}/>
                        <p className="mt-2 text-[12.5px] text-ink3">화면을 닫아도 계속 골라요.</p>
                    </Card>
                ) : b.status === "failed" ? (
                    <Card className="mt-4 p-5">
                        <p className="text-[14.5px] font-bold text-bad">{b.error || "사진을 고르지 못했어요."}</p>
                        <Button onClick={() => setRetryOpen(true)} variant="secondary" className="w-full mt-3"><LuRefreshCw size={17}/>다시 고르기</Button>
                    </Card>
                ) : null}

                {b.status === "done" ? (
                    <>
                        <SectionTitle right={editing ? (
                            <div className="flex gap-3 text-[13px] font-bold">
                                <button onClick={() => setEditing(null)} className="text-ink3 cursor-pointer">취소</button>
                                <button onClick={saveEdit} disabled={saving} className="text-accent-text cursor-pointer">{saving ? "저장 중" : "저장"}</button>
                            </div>
                        ) : (
                            <div className="flex gap-3 text-[12.5px]">
                                <button onClick={() => setRetryOpen(true)} className="text-ink3 cursor-pointer">다시 고르기</button>
                                <button onClick={startEdit} className="text-accent-text font-bold cursor-pointer">사진 고치기</button>
                            </div>
                        )}>
                            사진 {items.length}장
                        </SectionTitle>
                        <div className="grid grid-cols-2 gap-3">
                            {items.map((p, i) => (
                                <Fragment key={p.id}>
                                {!editing && p.note_id && noteFirst.get(p.note_id) === p.id && notesById.get(p.note_id) ? (
                                    <NoteCard note={notesById.get(p.note_id)!}/>
                                ) : null}
                                <figure className="min-w-0">
                                    <div className="relative rounded-xl overflow-hidden">
                                        {editing ? <Tile p={p}/> : <Tile p={p} onClick={() => setViewing(i)}/>}
                                        {(editing ? cover === p.id : p.is_cover) ? (
                                            <span className="absolute right-1.5 top-1.5 h-6 px-2 rounded-full bg-gold text-white text-[11px] font-bold inline-flex items-center gap-1"><LuStar size={11}/>표지</span>
                                        ) : null}
                                        {editing ? (
                                            <div className="absolute inset-x-0 bottom-0 flex justify-between p-1.5 bg-gradient-to-t from-black/60 to-transparent">
                                                <EditBtn label="앞으로" onClick={() => move(i, -1)}><LuArrowLeft size={15}/></EditBtn>
                                                <EditBtn label="표지로" onClick={() => setCover(p.id)}><LuStar size={15}/></EditBtn>
                                                <EditBtn label="빼기" onClick={() => setEditing((old) => old!.filter((x) => x.id !== p.id))}><LuX size={15}/></EditBtn>
                                                <EditBtn label="뒤로" onClick={() => move(i, 1)}><LuArrowRight size={15}/></EditBtn>
                                            </div>
                                        ) : null}
                                    </div>
                                    {p.reason && !editing ? <figcaption className="mt-1.5 text-[12px] leading-snug text-ink2 line-clamp-2">{p.reason}</figcaption> : null}
                                </figure>
                                </Fragment>
                            ))}
                            {editing ? (
                                <button onClick={() => setAddOpen(true)}
                                        className="aspect-square rounded-xl border-2 border-dashed border-line-strong text-ink3 flex flex-col items-center justify-center gap-1 cursor-pointer">
                                    <LuPlus size={22}/><span className="text-[12.5px] font-semibold">사진 넣기</span>
                                </button>
                            ) : null}
                        </div>

                        {!editing ? (
                            <>
                                {c?.notes ? (
                                    <>
                                        <SectionTitle>어린이집 알림장</SectionTitle>
                                        <Link href={`/notes/print?book=${b.id}${!c.notes.text ? "&text=0" : c.notes.photo_days ? "&photo_days=1" : ""}`}
                                              className="flex items-center gap-3.5 px-5 py-3.5 rounded-3xl bg-surface border border-line">
                                            <span className="w-10 h-10 rounded-xl bg-gold-soft text-gold flex items-center justify-center shrink-0"><LuFileDown size={19}/></span>
                                            <span className="flex-1 min-w-0">
                                                <span className="block text-[14.5px] font-bold text-ink">알림장 PDF</span>
                                                <span className="block text-[12px] text-ink3">고른 사진 {b.items.length}장{!c.notes.text ? "으로 사진첩처럼" : c.notes.photo_days ? "과 그날의 글 (사진 있는 날만)" : "과 그날의 글"}</span>
                                            </span>
                                            <LuChevronRight size={18} className="text-ink4"/>
                                        </Link>
                                    </>
                                ) : null}
                                <SectionTitle>내보내기</SectionTitle>
                                <ExportPanel b={b} onExport={exportTo}/>
                            </>
                        ) : null}
                    </>
                ) : null}
                <div className="h-6"/>
            </div>
            {editing ? <AddSheet open={addOpen} onClose={() => setAddOpen(false)} have={editing}
                                 onAdd={(ps) => setEditing((old) => [...(old ?? []), ...ps])}/> : null}
            <RetrySheet open={retryOpen} onClose={() => setRetryOpen(false)} book={b}/>
            {viewing !== null && !editing && b.items.length ? (
                <Viewer photos={b.items} start={Math.min(viewing, b.items.length - 1)} onClose={() => setViewing(null)}/>
            ) : null}
        </div>
    );
}

const UNIT = {month: "달", week: "주", day: "날"} as const;

// AI 가 부탁을 어떻게 읽었는지: 기간 · 장 수 · 단위마다 · 주제 · 흔들린 사진 빼기
function Understood({c}: {c: Criteria}) {
    const chips = [
        periodText(c.start, c.end) || "기간 전체",
        `총 ${c.count}장`,
        c.per ? `${UNIT[c.per.unit]}마다 ${c.per.n}장` : null,
        c.theme ? `“${c.theme}”` : null,
        c.sharp ? "흔들린 사진 빼기" : null,
    ].filter(Boolean) as string[];
    return (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-[12px] font-semibold text-ink3 mr-0.5">이렇게 읽었어요</span>
            {chips.map((t) => <span key={t} className="h-7 px-2.5 rounded-full bg-fill text-[12.5px] text-ink2 inline-flex items-center">{t}</span>)}
        </div>
    );
}

function EditBtn({label, onClick, children}: {label: string; onClick: () => void; children: React.ReactNode}) {
    return (
        <button type="button" aria-label={label} onClick={onClick}
                className="w-8 h-8 rounded-full bg-black/55 text-white flex items-center justify-center cursor-pointer active:scale-90">{children}</button>
    );
}

function ExportPanel({b, onExport}: {b: BookDetail; onExport: (k: ExportKind) => void}) {
    const busy = (k: ExportKind) => b.exports.some((e) => e.kind === k && (e.status === "pending" || e.status === "running"));
    return (
        <>
            <Card className="overflow-hidden">
                {EXPORTS.map((x) => (
                    <button key={x.kind} onClick={() => onExport(x.kind)} disabled={busy(x.kind)}
                            className="w-full flex items-center gap-3.5 px-5 py-3.5 border-b border-line/70 last:border-0 text-left cursor-pointer disabled:opacity-60">
                        <span className="w-10 h-10 rounded-xl bg-accent-soft text-accent-text flex items-center justify-center shrink-0">
                            {busy(x.kind) ? <Spinner className="!w-4 !h-4"/> : <x.icon size={19}/>}
                        </span>
                        <span className="flex-1 min-w-0">
                            <span className="block text-[14.5px] font-bold text-ink">{x.label}</span>
                            <span className="block text-[12px] text-ink3">{x.desc}</span>
                        </span>
                    </button>
                ))}
            </Card>
            {b.exports.length ? (
                <ul className="mt-3 flex flex-col gap-1.5">
                    {b.exports.map((e) => (
                        <li key={e.id} className="text-[12.5px] flex items-center gap-2 px-1">
                            {e.status === "done" ? <LuCheck size={14} className="text-good shrink-0"/> : e.status === "failed" ? <LuX size={14} className="text-bad shrink-0"/> : <Spinner className="!w-3.5 !h-3.5 shrink-0"/>}
                            <span className="text-ink2 min-w-0 truncate">
                                {e.kind_label} · {e.status === "done" ? exportResult(e) : e.status === "failed" ? e.error : e.progress || "준비 중"}
                            </span>
                            {e.download_url ? <a href={e.download_url} className="ml-auto text-accent-text font-bold shrink-0">받기</a> : null}
                        </li>
                    ))}
                </ul>
            ) : null}
            {b.nas_album_id || b.nas_folder ? (
                <p className="mt-2 text-[12px] text-ink3 px-1">
                    NAS: {b.nas_album_id ? `앨범 '${b.title}'` : ""}{b.nas_album_id && b.nas_folder ? " · " : ""}{b.nas_folder ? `폴더 ${b.nas_folder}` : ""}
                </p>
            ) : null}
        </>
    );
}

function exportResult(e: Export): string {
    const r = e.result;
    if (e.kind === "album") return `앨범에 ${r.in_album ?? 0}장${r.uploaded ? ` · 보정본 ${r.uploaded}장은 ${r.folder} 에 올림` : ""}`;
    if (e.kind === "folder") return `${r.folder} 에 ${r.count}장`;
    if (e.kind === "nas_zip") return `${r.folder}/${r.filename}`;
    return `${r.count ?? ""}장 zip · 하루 동안 받을 수 있어요`;
}

function AddSheet({open, onClose, have, onAdd}: {open: boolean; onClose: () => void; have: Photo[]; onAdd: (p: Photo[]) => void}) {
    const group = useCurrentGroup()!;
    const list = usePhotos(group.id);
    const [sel, setSel] = useState<Photo[]>([]);
    const haveIds = useMemo(() => new Set(have.map((p) => p.id)), [have]);
    const photos = (list.data?.pages.flatMap((p) => p.items) ?? []).filter((p) => !haveIds.has(p.id));
    const toggle = (p: Photo) => setSel((old) => (old.some((x) => x.id === p.id) ? old.filter((x) => x.id !== p.id) : [...old, p]));
    return (
        <Sheet open={open} onClose={onClose} title="사진 넣기">
            {list.isLoading ? <Loading/> : (
                <>
                    <div className="grid grid-cols-4 gap-0.5 -mx-5">
                        {photos.map((p) => <Tile key={p.id} p={p} onClick={() => toggle(p)} selected={sel.some((x) => x.id === p.id)}/>)}
                    </div>
                    {list.hasNextPage ? (
                        <button onClick={() => list.fetchNextPage()} className="w-full h-11 mt-2 text-[13px] text-ink3 cursor-pointer">
                            {list.isFetchingNextPage ? "불러오는 중" : "더 보기"}
                        </button>
                    ) : null}
                    <Button className="w-full mt-3 sticky bottom-0" disabled={!sel.length}
                            onClick={() => { onAdd(sel); setSel([]); onClose(); }}>{sel.length}장 넣기</Button>
                </>
            )}
        </Sheet>
    );
}

function RetrySheet({open, onClose, book}: {open: boolean; onClose: () => void; book: BookDetail}) {
    const qc = useQueryClient();
    const [prompt, setPrompt] = useState(book.prompt);
    const [busy, setBusy] = useState(false);
    const go = async () => {
        setBusy(true);
        try {
            await api(`/books/${book.id}/retry`, {method: "POST", body: prompt !== book.prompt ? {prompt} : {}});
            await qc.invalidateQueries({queryKey: ["book", String(book.id)]});
            onClose();
        } catch (e) { toastError(e); } finally { setBusy(false); }
    };
    return (
        <Sheet open={open} onClose={onClose} title="다시 고르기">
            <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} maxLength={300}
                      className="w-full p-4 rounded-2xl bg-fill text-ink outline-none resize-none"/>
            <Button onClick={go} busy={busy} disabled={!prompt.trim() && !!book.prompt} className="w-full mt-3"><LuRefreshCw size={17}/>다시 고르기</Button>
            <p className="mt-3 text-center text-[12px] text-ink4"><Link href="/photos">사진 보기</Link></p>
        </Sheet>
    );
}

const WEEKDAY = ["일", "월", "화", "수", "목", "금", "토"];

// 키즈노트: 그날 선생님이 쓴 글 (그 글에 붙은 첫 사진 앞에)
function NoteCard({note}: {note: Note}) {
    const [open, setOpen] = useState(false);
    const [y, m, d] = note.date.split("-").map(Number);
    const day = `${m}월 ${d}일 (${WEEKDAY[new Date(y, m - 1, d).getDay()]})`;
    const long = note.content.length > 140;
    return (
        <div className="col-span-2 rounded-2xl bg-fill px-4 py-3.5">
            <p className="text-[12.5px] font-semibold text-ink3">
                {day} · {note.kind === "album" ? "앨범" : "알림장"}{note.author ? ` · ${note.author}` : ""}
            </p>
            {note.title ? <p className="mt-1 text-[14.5px] font-bold text-ink">{note.title}</p> : null}
            {note.content ? (
                <p className={`mt-1 text-[14px] leading-relaxed text-ink2 whitespace-pre-line ${open ? "" : "line-clamp-4"}`}>{note.content}</p>
            ) : null}
            {long ? (
                <button type="button" onClick={() => setOpen((v) => !v)} className="mt-1 text-[12.5px] font-semibold text-accent cursor-pointer">
                    {open ? "접기" : "더 보기"}
                </button>
            ) : null}
        </div>
    );
}
