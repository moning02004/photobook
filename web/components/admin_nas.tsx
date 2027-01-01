"use client";

// 관리자 페이지: 키즈노트 사진을 NAS 앨범에 — 앨범 이름·올릴 사진 정하기, 지금 올리기, 처음부터 다시 올리기(앨범 지우고 새로)
import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useState} from "react";
import toast from "react-hot-toast";
import {LuRefreshCw, LuSquare, LuUpload} from "react-icons/lu";
import {ask} from "@/components/dialog";
import {Button, Card, Field, Sheet, Spinner, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {ago} from "@/lib/format";
import type {Group, KidsnoteNasSave} from "@/lib/types";

type NasState = {
    nas_save: KidsnoteNasSave; nas_album_name: string; nas_connected: boolean; folder: string
    total: number; uploaded: number; in_album: number; running: boolean; stop_requested: boolean; error: string; finished_at: string | null
}
const SAVE: {key: KidsnoteNasSave; label: string}[] = [
    {key: "albums", label: "앨범 사진만"}, {key: "all", label: "알림장 사진까지"}, {key: "off", label: "넣지 않기"},
];

export function AdminNas({group}: {group: Group}) {
    const qc = useQueryClient();
    const key = ["kidsnote-nas", group.id];
    const {data, error} = useQuery({
        queryKey: key, retry: false,
        queryFn: () => api<NasState>(`/groups/${group.id}/kidsnote/nas`),
        refetchInterval: (q) => (q.state.data?.running ? 3000 : false),
    });
    const [name, setName] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    const [redoOpen, setRedoOpen] = useState(false);
    if (error) return null;  // 키즈노트 연결 전
    if (!data) return <Card className="mt-2 p-4"><Spinner/></Card>;

    const shown = name ?? data.nas_album_name;
    const patch = async (body: Partial<NasState>) => {
        setBusy(true);
        try {
            qc.setQueryData(key, await api<NasState>(`/groups/${group.id}/kidsnote/nas`, {method: "PATCH", body}));
            setName(null);
            await qc.invalidateQueries({queryKey: ["kidsnote"]});
        } catch (e) { toastError(e); } finally { setBusy(false); }
    };
    const start = async (body: {redo?: boolean; delete_album?: boolean}) => {
        setBusy(true);
        try {
            qc.setQueryData(key, await api<NasState>(`/groups/${group.id}/kidsnote/nas`, {method: "POST", body}));
            toast.success(body.redo ? "처음부터 다시 올려요" : "NAS 에 올리기 시작했어요");
            setRedoOpen(false);
        } catch (e) { toastError(e); } finally { setBusy(false); }
    };
    const stop = async () => {
        if (!(await ask({title: "NAS 올리기를 멈출까요?", body: "지금 사진까지 올리고 멈춰요. 올린 사진은 남고, 나중에 이어서 올릴 수 있어요.", confirm: "멈추기", danger: true}))) return;
        try {
            qc.setQueryData(key, await api<NasState>(`/groups/${group.id}/kidsnote/nas/stop`, {method: "POST"}));
        } catch (e) { toastError(e); }
    };
    const left = data.total - data.uploaded;
    return (
        <Card className="mt-2 p-4">
            <div className="flex items-center justify-between">
                <p className="text-[13.5px] font-bold text-ink">NAS 앨범</p>
                {data.running ? (
                    <span className="flex items-center gap-2">
                        <span className="text-[12.5px] text-accent font-semibold inline-flex items-center gap-1.5"><Spinner/>{data.stop_requested ? "멈추는 중…" : "올리는 중"}</span>
                        {!data.stop_requested ? (
                            <Button variant="ghost" onClick={stop} className="!h-8 !px-2.5 !text-[12.5px] text-bad"><LuSquare size={12}/>중단</Button>
                        ) : null}
                    </span>
                ) : null}
            </div>
            {!data.nas_connected ? (
                <p className="mt-2 text-[13px] text-ink3">NAS 가 연결돼 있지 않아요. <Link href="/settings/nas" className="text-accent font-semibold">NAS 연결하기</Link></p>
            ) : (
                <>
                    <div className="mt-3 flex gap-2">
                        <input className={inputClass} value={shown} maxLength={80} aria-label="앨범 이름" onChange={(e) => setName(e.target.value)}/>
                        <Button variant="secondary" className="shrink-0" busy={busy && name !== null}
                                disabled={!shown.trim() || shown.trim() === data.nas_album_name} onClick={() => patch({nas_album_name: shown})}>바꾸기</Button>
                    </div>
                    <div className="mt-2 flex gap-1.5 flex-wrap">
                        {SAVE.map((s) => (
                            <button key={s.key} type="button" disabled={busy} onClick={() => s.key !== data.nas_save && patch({nas_save: s.key})}
                                    className={`h-8 px-3 rounded-full text-[12.5px] font-semibold cursor-pointer ${data.nas_save === s.key ? "bg-accent text-white" : "bg-fill text-ink2"}`}>
                                {s.label}
                            </button>
                        ))}
                    </div>
                    <p className="mt-3 text-[12.5px] text-ink3 break-all">
                        {data.nas_save === "off" ? "NAS 에 넣지 않아요." : <>올림 <b className="text-ink2">{data.uploaded}</b> / {data.total}장 · 앨범에 {data.in_album}장 · {data.folder}</>}
                        {!data.running && data.finished_at ? ` · ${ago(data.finished_at)} ${data.stop_requested ? "중단함" : "올림"}` : ""}
                    </p>
                    {data.error ? <p className="mt-1 text-[12.5px] text-bad">{data.error}</p> : null}
                    {data.nas_save !== "off" ? (
                        <div className="mt-3 flex gap-2">
                            <Button className="flex-1 !h-11 !text-[14px]" disabled={busy || data.running || left === 0} onClick={() => start({})}>
                                <LuUpload size={16}/>{left ? `남은 ${left}장 올리기` : "다 올렸어요"}
                            </Button>
                            <Button variant="secondary" className="flex-1 !h-11 !text-[14px]" disabled={busy || data.running} onClick={() => setRedoOpen(true)}>
                                <LuRefreshCw size={15}/>처음부터 다시
                            </Button>
                        </div>
                    ) : null}
                </>
            )}
            <RedoSheet key={String(redoOpen)} open={redoOpen} onClose={() => setRedoOpen(false)} album={data.nas_album_name} total={data.total}
                       busy={busy} onStart={(del) => start({redo: true, delete_album: del})}/>
        </Card>
    );
}

function RedoSheet({open, onClose, album, total, busy, onStart}: {
    open: boolean; onClose: () => void; album: string; total: number; busy: boolean; onStart: (deleteAlbum: boolean) => void
}) {
    const [del, setDel] = useState(true);
    return (
        <Sheet open={open} onClose={onClose} title="처음부터 다시 올리기">
            <div className="flex flex-col gap-3.5">
                <p className="text-[13.5px] text-ink2 leading-relaxed">
                    키즈노트 사진 {total}장을 찍은 날짜로 다시 올리고 &apos;{album}&apos; 앨범에 다시 넣어요. 같은 이름 파일은 덮어써서 두 장이 되지 않아요.
                </p>
                <Field label="앨범">
                    <button type="button" onClick={() => setDel((v) => !v)} className="w-full flex items-start gap-3 text-left cursor-pointer">
                        <span className={`mt-0.5 w-5 h-5 shrink-0 rounded-md border-2 flex items-center justify-center text-[12px] font-bold ${del ? "bg-accent border-accent text-white" : "border-line"}`}>{del ? "✓" : ""}</span>
                        <span className="text-[13.5px] text-ink">
                            &apos;{album}&apos; 앨범을 지우고 새로 만들기
                            <span className="block text-[12px] text-ink3">앨범만 지워요. NAS 의 사진 파일은 남아요. 앨범에 직접 넣은 다른 사진은 빠져요.</span>
                        </span>
                    </button>
                </Field>
                <Button busy={busy} onClick={() => onStart(del)} className="mt-2">다시 올리기</Button>
            </div>
        </Sheet>
    );
}
