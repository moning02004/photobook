"use client";

// 설정 › 키즈노트: 관리자가 계정을 넣으면 서버가 로그인해 알림장·앨범(글과 사진)을 가져온다.
// 아이마다 사진 모음 하나. 가져온 사진은 NAS 의 '키즈노트' 앨범에도 넣을 수 있다 (있으면 거기, 없으면 만들어서).
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {type FormEvent, useEffect, useState} from "react";
import toast from "react-hot-toast";
import {LuBaby, LuDownload, LuNotebookPen, LuPlus, LuSquare} from "react-icons/lu";
import {ask} from "@/components/dialog";
import {Button, Card, Field, SectionTitle, Sheet, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {ago} from "@/lib/format";
import type {Collection, Group, Kidsnote, KidsnoteChild, KidsnoteNasSave, Source} from "@/lib/types";

const NAS_SAVE: {key: KidsnoteNasSave; label: string}[] = [
    {key: "albums", label: "앨범 사진만"},
    {key: "all", label: "알림장 사진까지"},
    {key: "off", label: "넣지 않기"},
];

export function KidsnoteSection({group}: {group: Group}) {
    const qc = useQueryClient();
    const isOwner = group.role === "owner";
    const {data} = useQuery({queryKey: ["kidsnote", group.id], queryFn: () => api<{kidsnote: Kidsnote | null}>(`/groups/${group.id}/kidsnote`)});
    const kn = data?.kidsnote;
    const {data: children, error} = useQuery({
        queryKey: ["kidsnote-children", group.id], enabled: isOwner && !!kn, retry: false,
        queryFn: () => api<KidsnoteChild[]>(`/groups/${group.id}/kidsnote/children`),
    });
    const [open, setOpen] = useState(false);
    const [adding, setAdding] = useState<number | null>(null);

    const refresh = async () => {
        await Promise.all([qc.invalidateQueries({queryKey: ["kidsnote"]}), qc.invalidateQueries({queryKey: ["kidsnote-children"]}),
            qc.invalidateQueries({queryKey: ["sources"]})]);
    };
    const addChild = async (c: KidsnoteChild) => {
        setAdding(c.id);
        try {
            await api(`/groups/${group.id}/kidsnote/children`, {method: "POST", body: {child_id: c.id}});
            toast.success(`${c.name}: 최근 2주 것을 가져와요. 더 예전 것은 '수집'으로 가져와요.`);
            await refresh();
        } catch (e) { toastError(e); } finally { setAdding(null); }
    };
    const disconnect = async () => {
        if (!(await ask({title: "키즈노트 연결을 끊을까요?", body: "가져온 글과 사진은 남고, 새로 가져오지 않아요.", confirm: "끊기", danger: true}))) return;
        try { await api(`/groups/${group.id}/kidsnote`, {method: "DELETE"}); await refresh(); }
        catch (e) { toastError(e); }
    };

    return (
        <>
            <SectionTitle>키즈노트</SectionTitle>
            <Card className="p-5">
                {kn ? (
                    <>
                        <p className="text-[14.5px] font-bold text-ink flex items-center gap-2"><LuNotebookPen size={16}/>{kn.username}</p>
                        <p className={`text-[12.5px] mt-1 ${kn.last_error ? "text-bad" : "text-ink3"}`}>
                            {kn.last_error || `마지막 연결 ${ago(kn.last_ok_at)}`} · NAS ‘{kn.nas_album_name}’ 앨범: {NAS_SAVE.find((n) => n.key === kn.nas_save)?.label}
                        </p>
                        {isOwner ? (
                            <>
                                <div className="mt-3 divide-y divide-line">
                                    {error ? <p className="py-2 text-[12.5px] text-bad">{(error as Error).message}</p> : null}
                                    {(children ?? []).map((c) => (
                                        <div key={c.id} className="flex items-center gap-3 py-2.5">
                                            <span className="w-9 h-9 rounded-full bg-fill flex items-center justify-center text-ink2"><LuBaby size={17}/></span>
                                            <span className="flex-1 min-w-0">
                                                <span className="block text-[14px] font-semibold text-ink truncate">{c.name}</span>
                                                <span className="block text-[12px] text-ink3 truncate">{[c.center, c.class_name].filter(Boolean).join(" · ")}</span>
                                            </span>
                                            {c.added ? <span className="text-[12.5px] text-ink3">넣음</span> : (
                                                <Button variant="secondary" busy={adding === c.id} onClick={() => addChild(c)} className="!h-9 !px-3 !text-[13px]">
                                                    <LuPlus size={15}/>가져오기
                                                </Button>
                                            )}
                                        </div>
                                    ))}
                                </div>
                                <Collections group={group}/>
                                <div className="mt-3 flex gap-2">
                                    <Button variant="secondary" onClick={() => setOpen(true)} className="flex-1 !h-11 !text-[14px]">고치기</Button>
                                    <Button variant="ghost" onClick={disconnect} className="!h-11 !text-[14px] text-bad">연결 끊기</Button>
                                </div>
                            </>
                        ) : null}
                    </>
                ) : (
                    <>
                        <p className="text-[13.5px] text-ink3">알림장 글과 사진, 앨범을 가져와 포토북에 그날의 이야기로 넣어요.</p>
                        {isOwner ? <Button onClick={() => setOpen(true)} className="w-full mt-3 !h-11 !text-[14px]">키즈노트 연결하기</Button>
                            : <p className="mt-2 text-[12.5px] text-ink4">관리자만 연결할 수 있어요.</p>}
                    </>
                )}
            </Card>
            {isOwner ? <KidsnoteSheet key={String(open)} open={open} onClose={() => setOpen(false)} group={group} kn={kn ?? null} onDone={refresh}/> : null}
        </>
    );
}

function KidsnoteSheet({open, onClose, group, kn, onDone}: {
    open: boolean; onClose: () => void; group: Group; kn: Kidsnote | null; onDone: () => Promise<void>
}) {
    const [form, setForm] = useState({username: "", password: "", nas_save: kn?.nas_save ?? "albums" as KidsnoteNasSave,
        nas_album_name: kn?.nas_album_name ?? "키즈노트"});
    const [busy, setBusy] = useState(false);
    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            const r = await api<{detail?: string}>(`/groups/${group.id}/kidsnote`, {method: "PUT", body: form});
            if (r.detail) toast.error(r.detail); else toast.success("키즈노트에 연결했어요");
            await onDone();
            onClose();
        } catch (err) { toastError(err); } finally { setBusy(false); }
    };
    return (
        <Sheet open={open} onClose={onClose} title="키즈노트 연결">
            <form onSubmit={submit} className="flex flex-col gap-3.5">
                <Field label={kn ? "아이디 (바꿀 때만)" : "아이디"}>
                    <input className={inputClass} value={form.username} onChange={(e) => setForm((f) => ({...f, username: e.target.value}))}
                           autoCapitalize="none" autoComplete="off" required={!kn}/>
                </Field>
                <Field label={kn ? "비밀번호 (바꿀 때만)" : "비밀번호"} hint="암호화해 저장하고, 로그인이 끊기면 서버가 다시 로그인해요. 카카오·네이버로 가입했다면 키즈노트 앱에서 비밀번호를 먼저 만들어 주세요.">
                    <input className={inputClass} type="password" value={form.password} onChange={(e) => setForm((f) => ({...f, password: e.target.value}))}
                           autoComplete="new-password" required={!kn}/>
                </Field>
                <Field label="NAS 앨범에 넣기" hint="NAS 가 연결돼 있으면 이 이름의 앨범에 넣어요. 없으면 만들어요.">
                    <div className="flex gap-1.5 flex-wrap">
                        {NAS_SAVE.map((n) => (
                            <button key={n.key} type="button" onClick={() => setForm((f) => ({...f, nas_save: n.key}))}
                                    className={`h-9 px-3.5 rounded-full text-[13px] font-semibold cursor-pointer ${form.nas_save === n.key ? "bg-accent text-white" : "bg-fill text-ink2"}`}>
                                {n.label}
                            </button>
                        ))}
                    </div>
                </Field>
                {form.nas_save !== "off" ? (
                    <Field label="앨범 이름">
                        <input className={inputClass} value={form.nas_album_name} maxLength={80}
                               onChange={(e) => setForm((f) => ({...f, nas_album_name: e.target.value}))}/>
                    </Field>
                ) : null}
                <Button type="submit" busy={busy} className="mt-2">{kn ? "저장" : "로그인하고 저장"}</Button>
            </form>
        </Sheet>
    );
}

// ---- 수집: 기간을 정해 알림장·앨범 모으기 (알림장 사이 1분씩 쉬며 천천히, 중단 가능) ----

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
type RangeKey = "1m" | "3m" | "year" | "lastyear" | "all" | "custom";
const RANGES: {key: RangeKey; label: string; range: () => {start: string; end: string}}[] = [
    {key: "1m", label: "최근 1개월", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 1, t.getDate())), end: iso(t)}; }},
    {key: "3m", label: "최근 3개월", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 3, t.getDate())), end: iso(t)}; }},
    {key: "year", label: "올해", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), 0, 1)), end: iso(t)}; }},
    {key: "lastyear", label: "작년", range: () => { const y = new Date().getFullYear() - 1; return {start: `${y}-01-01`, end: `${y}-12-31`}; }},
    {key: "all", label: "전체", range: () => ({start: "", end: ""})},
    {key: "custom", label: "직접", range: () => ({start: "", end: ""})},
];
const STATUS: Record<Collection["status"], string> = {pending: "곧 시작해요", running: "수집 중", done: "끝났어요", stopped: "중단했어요", failed: "실패"};
const dot = (d: string | null) => (d ? d.replaceAll("-", ".") : "");

export function Collections({group, bare = false}: {group: Group; bare?: boolean}) {
    const qc = useQueryClient();
    const {data: rows} = useQuery({
        queryKey: ["kidsnote-collections", group.id],
        queryFn: () => api<Collection[]>(`/groups/${group.id}/kidsnote/collections`),
        refetchInterval: (q) => ((q.state.data ?? []).some((c) => c.status === "pending" || c.status === "running") ? 5000 : false),
    });
    const [open, setOpen] = useState(false);
    // 수집하는 동안 새로 들어온 글·사진이 관리자 페이지·사진 화면에 보이게
    const running = (rows ?? []).some((c) => c.status === "running");
    useEffect(() => {
        if (!running) return;
        const t = setInterval(() => { void qc.invalidateQueries({queryKey: ["admin-notes"]}); }, 30000);
        return () => clearInterval(t);
    }, [running, qc]);
    const stop = async (c: Collection) => {
        if (!(await ask({title: "수집을 멈출까요?", body: "지금 알림장까지만 받고 멈춰요. 받은 사진은 남아요.", confirm: "멈추기", danger: true}))) return;
        try {
            await api(`/kidsnote/collections/${c.id}/stop`, {method: "POST"});
            await qc.invalidateQueries({queryKey: ["kidsnote-collections"]});
        } catch (e) { toastError(e); }
    };
    return (
        <div className={bare ? "" : "mt-4 pt-3 border-t border-line"}>
            <div className="flex items-center justify-between">
                <p className="text-[13.5px] font-bold text-ink">수집</p>
                <Button variant="secondary" onClick={() => setOpen(true)} className="!h-9 !px-3 !text-[13px]"><LuDownload size={15}/>기간 정해 수집</Button>
            </div>
            {(rows ?? []).length === 0 ? <p className="mt-2 text-[12.5px] text-ink3">자동으로는 최근 2주 것만 가져와요. 예전 알림장은 기간을 정해 수집해요.</p> : null}
            <div className="mt-1 divide-y divide-line">
                {(rows ?? []).slice(0, bare ? 20 : 6).map((c) => {
                    const active = c.status === "pending" || c.status === "running";
                    return (
                        <div key={c.id} className="py-2.5 flex items-center gap-3">
                            <span className="flex-1 min-w-0">
                                <span className="block text-[13.5px] font-semibold text-ink truncate">
                                    {c.child} · {c.start || c.end ? `${dot(c.start) || "처음"} ~ ${dot(c.end) || "지금"}` : "전체"}
                                    {c.created_by ? <span className="font-normal text-ink3"> · {c.created_by}</span> : null}
                                </span>
                                <span className={`block text-[12px] truncate ${c.status === "failed" ? "text-bad" : "text-ink3"}`}>
                                    {c.status === "running" && c.stop_requested ? "멈추는 중…" : STATUS[c.status]}
                                    {c.status === "running" && c.current_date ? ` · ${dot(c.current_date)} 글` : ""}
                                    {` · 알림장 ${c.notes}편 · 사진 ${c.photos}장`}
                                    {c.error ? ` · ${c.error}` : ""}
                                </span>
                            </span>
                            {active && !c.stop_requested ? (
                                <Button variant="ghost" onClick={() => stop(c)} className="!h-9 !px-3 !text-[13px] text-bad"><LuSquare size={13}/>중단</Button>
                            ) : null}
                        </div>
                    );
                })}
            </div>
            <CollectSheet key={String(open)} open={open} onClose={() => setOpen(false)} group={group}/>
        </div>
    );
}

function CollectSheet({open, onClose, group}: {open: boolean; onClose: () => void; group: Group}) {
    const qc = useQueryClient();
    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`), enabled: open});
    const kids = (sources ?? []).filter((s) => s.kind === "kidsnote");
    const [sourceId, setSourceId] = useState<number | null>(null);
    const [key, setKey] = useState<RangeKey>("3m");
    const [custom, setCustom] = useState({start: "", end: ""});
    const [busy, setBusy] = useState(false);
    const picked = sourceId ?? kids[0]?.id ?? null;
    const {start, end} = key === "custom" ? custom : RANGES.find((r) => r.key === key)!.range();
    const bad = !!(start && end && end < start);
    const submit = async (e: FormEvent) => {
        e.preventDefault();
        if (!picked) return;
        setBusy(true);
        try {
            await api(`/groups/${group.id}/kidsnote/collections`, {method: "POST", body: {source_id: picked, start: start || null, end: end || null}});
            toast.success("1분 안에 수집을 시작해요");
            await qc.invalidateQueries({queryKey: ["kidsnote-collections"]});
            onClose();
        } catch (err) { toastError(err); } finally { setBusy(false); }
    };
    const chip = (active: boolean) => `h-9 px-3.5 rounded-full text-[13px] font-semibold cursor-pointer ${active ? "bg-accent text-white" : "bg-fill text-ink2"}`;
    return (
        <Sheet open={open} onClose={onClose} title="기간 정해 수집">
            <form onSubmit={submit} className="flex flex-col gap-3.5">
                {kids.length === 0 ? <p className="text-[13.5px] text-ink3">먼저 위에서 아이를 넣어 주세요.</p> : (
                    <Field label="아이">
                        <div className="flex gap-1.5 flex-wrap">
                            {kids.map((k) => <button key={k.id} type="button" onClick={() => setSourceId(k.id)} className={chip(picked === k.id)}>{k.name}</button>)}
                        </div>
                    </Field>
                )}
                <Field label="기간" hint="알림장 하나를 받고 1분씩 쉬어요. 길게 잡으면 몇 시간 걸려요. 중간에 멈춰도 받은 것은 남고, 다시 하면 이어서 받아요.">
                    <div className="flex gap-1.5 flex-wrap">
                        {RANGES.map((r) => <button key={r.key} type="button" onClick={() => setKey(r.key)} className={chip(key === r.key)}>{r.label}</button>)}
                    </div>
                </Field>
                {key === "custom" ? (
                    <div className="grid grid-cols-2 gap-2">
                        <Field label="부터"><input type="date" className={inputClass} value={custom.start} onChange={(e) => setCustom((c) => ({...c, start: e.target.value}))}/></Field>
                        <Field label="까지"><input type="date" className={inputClass} value={custom.end} onChange={(e) => setCustom((c) => ({...c, end: e.target.value}))}/></Field>
                    </div>
                ) : null}
                {bad ? <p className="text-[12.5px] text-bad px-1">끝나는 날이 시작하는 날보다 앞이에요.</p> : null}
                <Button type="submit" busy={busy} disabled={!picked || bad} className="mt-2">수집 시작</Button>
            </form>
        </Sheet>
    );
}
