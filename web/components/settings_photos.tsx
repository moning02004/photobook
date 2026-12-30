"use client";

// 설정 › NAS 연결 · 사진 모음 · 투게더 커버 주소
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {LuCopy, LuLink, LuPlus, LuRefreshCw, LuServer, LuTrash2} from "react-icons/lu";
import {ask} from "@/components/dialog";
import {Button, Card, Field, SectionTitle, Sheet, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {ago} from "@/lib/format";
import type {Group, Nas, Source} from "@/lib/types";

export function NasSection({group}: {group: Group}) {
    const qc = useQueryClient();
    const isOwner = group.role === "owner";
    const {data} = useQuery({queryKey: ["nas", group.id], queryFn: () => api<{nas: Nas | null}>(`/groups/${group.id}/nas`)});
    const [open, setOpen] = useState(false);
    const nas = data?.nas;

    const disconnect = async () => {
        if (!(await ask({title: "NAS 연결을 끊을까요?", body: "NAS 앨범·개인 공간 모음은 더 새로 가져오지 않아요.", confirm: "끊기", danger: true}))) return;
        try { await api(`/groups/${group.id}/nas`, {method: "DELETE"}); await qc.invalidateQueries({queryKey: ["nas"]}); }
        catch (e) { toastError(e); }
    };

    return (
        <>
            <SectionTitle>시놀로지 NAS</SectionTitle>
            <Card className="p-5">
                {nas ? (
                    <>
                        <p className="text-[14.5px] font-bold text-ink flex items-center gap-2"><LuServer size={16}/>{nas.account}@{new URL(nas.base_url).host}</p>
                        <p className={`text-[12.5px] mt-1 ${nas.last_error ? "text-bad" : "text-ink3"}`}>
                            {nas.last_error || `마지막 연결 ${ago(nas.last_ok_at)}`} · 올릴 폴더 {nas.upload_folder}
                        </p>
                        {isOwner ? (
                            <div className="mt-3 flex gap-2">
                                <Button variant="secondary" onClick={() => setOpen(true)} className="flex-1 !h-11 !text-[14px]">고치기</Button>
                                <Button variant="ghost" onClick={disconnect} className="!h-11 !text-[14px] text-bad">연결 끊기</Button>
                            </div>
                        ) : null}
                    </>
                ) : (
                    <>
                        <p className="text-[13.5px] text-ink2 leading-relaxed">
                            NAS 를 연결하면 Synology Photos 앨범·개인 공간에서 사진을 가져오고, 포토북을 NAS 앨범·폴더로 보낼 수 있어요.
                            공유 링크만 쓸 거면 연결하지 않아도 돼요.
                        </p>
                        {isOwner ? <Button onClick={() => setOpen(true)} className="w-full mt-3 !h-11 !text-[14px]">NAS 연결하기</Button>
                            : <p className="mt-2 text-[12.5px] text-ink4">그룹 관리자가 연결할 수 있어요.</p>}
                    </>
                )}
            </Card>
            {isOwner ? <NasSheet key={String(open)} open={open} onClose={() => setOpen(false)} group={group} nas={nas ?? null}/> : null}
        </>
    );
}

function NasSheet({open, onClose, group, nas}: {open: boolean; onClose: () => void; group: Group; nas: Nas | null}) {
    const qc = useQueryClient();
    const [form, setForm] = useState({base_url: nas?.base_url ?? "", account: nas?.account ?? "", password: "",
        verify_ssl: nas?.verify_ssl ?? true, upload_folder: nas?.upload_folder ?? "/home/Photos/Photobook"});
    const [busy, setBusy] = useState(false);
    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            await api(`/groups/${group.id}/nas`, {method: "PUT", body: form});
            await qc.invalidateQueries({queryKey: ["nas"]});
            toast.success("NAS 에 연결했어요");
            onClose();
        } catch (err) { toastError(err); } finally { setBusy(false); }
    };
    const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
        setForm((f) => ({...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value}));
    return (
        <Sheet open={open} onClose={onClose} title="NAS 연결">
            <form onSubmit={submit} className="flex flex-col gap-3">
                <Field label="NAS 주소" hint="DSM 주소 그대로. 예: https://nas.example.com:5001 (QuickConnect 주소는 안 돼요)">
                    <input className={inputClass} value={form.base_url} onChange={set("base_url")} placeholder="https://nas.example.com:5001" autoCapitalize="none" required/>
                </Field>
                <Field label="NAS 아이디" hint="2단계 인증이 꺼진 이 앱 전용 계정을 권해요 (Synology Photos·File Station 권한만).">
                    <input className={inputClass} value={form.account} onChange={set("account")} autoCapitalize="none" autoComplete="off" required/>
                </Field>
                <Field label={nas ? "비밀번호 (바꿀 때만)" : "비밀번호"} hint="암호화해서 보관하고 화면에 다시 보여 주지 않아요.">
                    <input className={inputClass} type="password" value={form.password} onChange={set("password")} autoComplete="new-password" required={!nas}/>
                </Field>
                <Field label="포토북을 올릴 폴더" hint="개인 공간이면 /home/Photos/… 아래에 올려야 Synology Photos 에 보여요.">
                    <input className={inputClass} value={form.upload_folder} onChange={set("upload_folder")} autoCapitalize="none"/>
                </Field>
                <label className="flex items-center gap-2 text-[13.5px] text-ink2 px-1">
                    <input type="checkbox" checked={!form.verify_ssl} onChange={(e) => setForm((f) => ({...f, verify_ssl: !e.target.checked}))}/>
                    자체 서명 인증서 허용 (집 안 주소로만 쓸 때)
                </label>
                <Button type="submit" busy={busy} className="mt-2">연결 확인하고 저장</Button>
            </form>
        </Sheet>
    );
}

export function SourcesSection({group}: {group: Group}) {
    const qc = useQueryClient();
    const {data: sources} = useQuery({
        queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`),
        refetchInterval: (q) => (q.state.data?.some((s) => s.sync_status === "running") ? 3000 : false),
    });
    const [open, setOpen] = useState(false);
    const refresh = () => Promise.all([qc.invalidateQueries({queryKey: ["sources"]}), qc.invalidateQueries({queryKey: ["home"]})]);

    const syncNow = async (s: Source) => {
        try { await api(`/sources/${s.id}/sync`, {method: "POST"}); toast("새 사진을 확인하고 있어요"); setTimeout(refresh, 800); }
        catch (e) { toastError(e); }
    };
    const toggleWeekly = async (s: Source) => {
        try { await api(`/sources/${s.id}`, {method: "PATCH", body: {weekly_best: !s.weekly_best}}); await refresh(); }
        catch (e) { toastError(e); }
    };
    const remove = async (s: Source) => {
        if (!(await ask({title: `'${s.name}' 모음을 뺄까요?`, body: "가져온 사진과 그 사진이 든 포토북 칸도 지워져요.\nNAS 원본은 그대로예요.", confirm: "빼기", danger: true}))) return;
        try { await api(`/sources/${s.id}`, {method: "DELETE"}); await refresh(); } catch (e) { toastError(e); }
    };

    return (
        <>
            <SectionTitle right={<button onClick={() => setOpen(true)} className="text-[12.5px] text-accent-text font-bold inline-flex items-center gap-1 cursor-pointer"><LuPlus size={14}/>넣기</button>}>
                <span id="sources">사진 모음</span>
            </SectionTitle>
            <Card className="overflow-hidden">
                {!sources?.length ? <p className="p-5 text-[13.5px] text-ink3">Synology Photos 공유 링크나 NAS 앨범을 넣어 주세요.</p> : sources.map((s) => (
                    <div key={s.id} className="px-5 py-3.5 border-b border-line/70 last:border-0">
                        <div className="flex items-center gap-2">
                            <span className="flex-1 min-w-0">
                                <span className="block text-[14.5px] font-bold text-ink truncate">{s.name}</span>
                                <span className={`block text-[12px] ${s.sync_status === "failed" ? "text-bad" : "text-ink3"}`}>
                                    {s.kind_label}{s.host ? ` · ${s.host}` : ""} · {s.photo_count ?? 0}장{s.kind === "upload" ? "" : ` · ${s.sync_status === "running" ? "가져오는 중…" : s.sync_status === "failed" ? s.sync_error : `확인 ${ago(s.synced_at)}`}`}
                                </span>
                            </span>
                            {s.kind !== "upload" ? (
                                <button aria-label="지금 확인" onClick={() => syncNow(s)} className="w-9 h-9 rounded-full flex items-center justify-center text-ink3 cursor-pointer">
                                    <LuRefreshCw size={16} className={s.sync_status === "running" ? "animate-spin" : ""}/>
                                </button>
                            ) : null}
                            {group.role === "owner" ? (
                                <button aria-label="빼기" onClick={() => remove(s)} className="w-9 h-9 rounded-full flex items-center justify-center text-ink4 cursor-pointer"><LuTrash2 size={16}/></button>
                            ) : null}
                        </div>
                        {s.kind !== "upload" ? (
                            <label className="mt-1.5 flex items-center gap-2 text-[12.5px] text-ink2">
                                <input type="checkbox" checked={s.weekly_best} onChange={() => toggleWeekly(s)}/>
                                매주 월요일 지난주 베스트 자동으로 만들기
                            </label>
                        ) : null}
                    </div>
                ))}
            </Card>
            <AddSourceSheet open={open} onClose={() => setOpen(false)} group={group} onDone={refresh}/>
        </>
    );
}

function AddSourceSheet({open, onClose, group, onDone}: {open: boolean; onClose: () => void; group: Group; onDone: () => void}) {
    const [kind, setKind] = useState<"share" | "album" | "library">("share");
    const [link, setLink] = useState("");
    const [name, setName] = useState("");
    const [albumId, setAlbumId] = useState<number | null>(null);
    const [busy, setBusy] = useState(false);
    const {data: nas} = useQuery({queryKey: ["nas", group.id], queryFn: () => api<{nas: Nas | null}>(`/groups/${group.id}/nas`), enabled: open});
    const {data: albums, isLoading: albumsLoading, error: albumsError} = useQuery({
        queryKey: ["nas-albums", group.id], enabled: open && kind === "album" && !!nas?.nas,
        queryFn: () => api<{id: number; name: string; item_count: number}[]>(`/groups/${group.id}/nas/albums`),
    });
    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            const album = albums?.find((a) => a.id === albumId);
            await api(`/groups/${group.id}/sources`, {method: "POST", body: {kind, link, album_id: albumId, name: name || album?.name || ""}});
            toast.success("넣었어요. 사진을 가져오고 있어요");
            setLink(""); setName(""); setAlbumId(null);
            onDone();
            onClose();
        } catch (err) { toastError(err); } finally { setBusy(false); }
    };
    return (
        <Sheet open={open} onClose={onClose} title="사진 모음 넣기">
            <div className="grid grid-cols-3 gap-1.5 mb-4">
                {([["share", "공유 링크"], ["album", "NAS 앨범"], ["library", "NAS 전체"]] as const).map(([k, label]) => (
                    <button key={k} type="button" onClick={() => setKind(k)}
                            className={`h-10 rounded-xl text-[13px] font-bold cursor-pointer ${kind === k ? "bg-ink text-bg" : "bg-fill text-ink2"}`}>{label}</button>
                ))}
            </div>
            <form onSubmit={submit} className="flex flex-col gap-3">
                {kind === "share" ? (
                    <Field label="Synology Photos 공유 링크" hint="앨범 › 공유 › 링크 복사. 비밀번호를 건 링크는 아직 안 돼요. 링크는 암호화해 보관해요.">
                        <div className="relative">
                            <LuLink className="absolute left-4 top-1/2 -translate-y-1/2 text-ink4" size={16}/>
                            <input className={`${inputClass} pl-10`} value={link} onChange={(e) => setLink(e.target.value)} autoCapitalize="none"
                                   placeholder="https://nas.example.com/mo/sharing/AbCd123" required/>
                        </div>
                    </Field>
                ) : !nas?.nas ? (
                    <p className="text-[13.5px] text-ink3">NAS 를 먼저 연결해 주세요 (그룹 관리자).</p>
                ) : kind === "album" ? (
                    <Field label="앨범">
                        {albumsLoading ? <p className="text-[13px] text-ink3">앨범 불러오는 중…</p> : albumsError ? <p className="text-[13px] text-bad">{(albumsError as Error).message}</p> : (
                            <div className="max-h-[40dvh] overflow-y-auto rounded-2xl bg-fill">
                                {albums?.map((a) => (
                                    <button key={a.id} type="button" onClick={() => setAlbumId(a.id)}
                                            className={`w-full text-left px-4 py-3 text-[14px] cursor-pointer ${albumId === a.id ? "bg-accent-soft text-accent-text font-bold" : "text-ink"}`}>
                                        {a.name} <span className="text-ink4 text-[12px]">{a.item_count}장</span>
                                    </button>
                                ))}
                            </div>
                        )}
                    </Field>
                ) : (
                    <p className="text-[13.5px] text-ink2">이 NAS 계정의 개인 공간 사진을 모두 가져와요. 처음에는 최근 400일만 가져와요.</p>
                )}
                <Field label="이름 (선택)">
                    <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="예: 가족 공유 앨범"/>
                </Field>
                <Button type="submit" busy={busy} disabled={kind === "share" ? !link.trim() : !nas?.nas || (kind === "album" && !albumId)}>넣기</Button>
            </form>
        </Sheet>
    );
}

export function CoverSection({group}: {group: Group}) {
    const qc = useQueryClient();
    const {data} = useQuery({queryKey: ["cover", group.id], queryFn: () => api<{url: string | null}>(`/groups/${group.id}/cover-link`)});
    if (group.role !== "owner" && !data?.url) return null;
    const make = async () => {
        if (data?.url && !(await ask({title: "커버 주소를 바꿀까요?", body: "새 주소를 만들면 지금 주소는 더 쓸 수 없어요.", confirm: "바꾸기"}))) return;
        try { await api(`/groups/${group.id}/cover-link`, {method: "POST"}); await qc.invalidateQueries({queryKey: ["cover"]}); }
        catch (e) { toastError(e); }
    };
    const off = async () => {
        try { await api(`/groups/${group.id}/cover-link`, {method: "DELETE"}); await qc.invalidateQueries({queryKey: ["cover"]}); }
        catch (e) { toastError(e); }
    };
    return (
        <>
            <SectionTitle>투게더 커버 이미지</SectionTitle>
            <Card className="p-5">
                <p className="text-[13px] text-ink2 leading-relaxed">
                    이 주소는 늘 가장 최근 포토북의 표지 사진을 보여 줘요. 투게더 그룹 커버 이미지 주소로 넣으면 주간 베스트가 나올 때마다 커버가 저절로 바뀌어요.
                </p>
                {data?.url ? (
                    <div className="mt-3 flex gap-2">
                        <input readOnly value={data.url} className={`${inputClass} !text-[12.5px]`} onFocus={(e) => e.target.select()}/>
                        <button aria-label="주소 복사" onClick={() => navigator.clipboard.writeText(data.url!).then(() => toast.success("복사했어요"))}
                                className="w-12 h-12 shrink-0 rounded-2xl bg-fill text-ink2 flex items-center justify-center cursor-pointer"><LuCopy size={18}/></button>
                    </div>
                ) : null}
                {group.role === "owner" ? (
                    <div className="mt-3 flex gap-2">
                        <Button variant="secondary" onClick={make} className="flex-1 !h-11 !text-[14px]">{data?.url ? "새 주소 만들기" : "주소 만들기"}</Button>
                        {data?.url ? <Button variant="ghost" onClick={off} className="!h-11 !text-[14px] text-bad">끄기</Button> : null}
                    </div>
                ) : null}
            </Card>
        </>
    );
}
