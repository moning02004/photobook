"use client";

// 설정 › 키즈노트: 관리자가 계정을 넣으면 서버가 로그인해 알림장·앨범(글과 사진)을 가져온다.
// 아이마다 사진 모음 하나. 가져온 사진은 NAS 의 '키즈노트' 앨범에도 넣을 수 있다 (있으면 거기, 없으면 만들어서).
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {LuBaby, LuNotebookPen, LuPlus} from "react-icons/lu";
import {ask} from "@/components/dialog";
import {Button, Card, Field, SectionTitle, Sheet, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {ago} from "@/lib/format";
import type {Group, Kidsnote, KidsnoteChild, KidsnoteNasSave} from "@/lib/types";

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
            toast.success(`${c.name} 알림장·앨범을 가져오기 시작했어요`);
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
                                            {c.added ? <span className="text-[12.5px] text-ink3">가져오는 중</span> : (
                                                <Button variant="secondary" busy={adding === c.id} onClick={() => addChild(c)} className="!h-9 !px-3 !text-[13px]">
                                                    <LuPlus size={15}/>가져오기
                                                </Button>
                                            )}
                                        </div>
                                    ))}
                                </div>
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
