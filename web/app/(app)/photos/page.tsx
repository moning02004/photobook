"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import {useRouter, useSearchParams} from "next/navigation";
import {Suspense, useEffect, useMemo, useRef, useState} from "react";
import toast from "react-hot-toast";
import {LuImagePlus} from "react-icons/lu";
import {Tile} from "@/components/photo_bits";
import {Chip, Empty, Loading, PageHeader, Spinner} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {monthKey, monthTitle} from "@/lib/format";
import {useCurrentGroup} from "@/lib/group";
import {uploadPhotos, usePhotos} from "@/lib/photos";
import type {Photo, Source} from "@/lib/types";

export default function PhotosPage() {
    return <Suspense fallback={<Loading/>}><Photos/></Suspense>;
}

function Photos() {
    const group = useCurrentGroup()!;
    const params = useSearchParams();
    const router = useRouter();
    const qc = useQueryClient();
    const [source, setSource] = useState<number | null>(null);
    const onlyNew = params.get("new") === "1";
    const {data: sources} = useQuery({
        queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`),
        refetchInterval: (q) => (q.state.data?.some((s) => s.sync_status === "running") ? 3000 : false),
    });
    const list = usePhotos(group.id, {source, onlyNew});
    const syncing = sources?.filter((s) => s.sync_status === "running") ?? [];
    const problems = sources?.filter((s) => s.sync_error && s.sync_status !== "running") ?? [];
    // 가져오기가 끝나면 사진을 다시 읽는다
    const wasSyncing = useRef(false);
    useEffect(() => {
        if (wasSyncing.current && syncing.length === 0) void qc.invalidateQueries({queryKey: ["photos", group.id]});
        wasSyncing.current = syncing.length > 0;
    }, [syncing.length, qc, group.id]);
    const fileRef = useRef<HTMLInputElement>(null);
    const [uploading, setUploading] = useState<string | null>(null);
    const more = useRef<HTMLDivElement>(null);

    useEffect(() => { if (params.get("upload") === "1") fileRef.current?.click(); }, [params]);

    // 끝에 닿으면 다음 60장
    useEffect(() => {
        const el = more.current;
        if (!el) return;
        const io = new IntersectionObserver((es) => {
            if (es[0].isIntersecting && list.hasNextPage && !list.isFetchingNextPage) void list.fetchNextPage();
        }, {rootMargin: "800px"});
        io.observe(el);
        return () => io.disconnect();
    }, [list]);

    const days = useMemo(() => {
        const out: {day: string; label: string; photos: Photo[]}[] = [];
        for (const p of list.data?.pages.flatMap((pg) => pg.items) ?? []) {
            const k = monthKey(p.taken_at);
            if (out.at(-1)?.day !== k) out.push({day: k, label: monthTitle(p.taken_at), photos: []});
            out.at(-1)!.photos.push(p);
        }
        return out;
    }, [list.data]);

    const upload = async (files: FileList | null) => {
        if (!files?.length) return;
        const arr = Array.from(files);
        setUploading(`0/${arr.length}`);
        try {
            const failed = await uploadPhotos(group.id, arr, (n) => setUploading(`${n}/${arr.length}`));
            toast.success(`${arr.length - failed.length}장을 올렸어요${failed.length ? ` (${failed.length}장은 읽지 못했어요)` : ""}`);
            await qc.invalidateQueries({queryKey: ["photos"]});
            await qc.invalidateQueries({queryKey: ["home"]});
        } catch (e) { toastError(e); } finally {
            setUploading(null);
            if (fileRef.current) fileRef.current.value = "";
        }
    };

    return (
        <div>
            <PageHeader title={onlyNew ? "새로 온 사진" : "사진"} back={onlyNew ? "/home" : undefined} right={
                <button onClick={() => fileRef.current?.click()} disabled={!!uploading} aria-label="사진 올리기"
                        className="h-9 px-3 rounded-full bg-fill text-ink text-[13px] font-bold inline-flex items-center gap-1.5 cursor-pointer">
                    {uploading ? <><Spinner className="!w-4 !h-4"/>{uploading}</> : <><LuImagePlus size={16}/>올리기</>}
                </button>
            }/>
            <input ref={fileRef} type="file" accept="image/*,.heic,.heif" multiple hidden onChange={(e) => upload(e.target.files)}/>
            {!onlyNew && sources && sources.length > 1 ? (
                <div className="flex gap-1.5 overflow-x-auto no-scrollbar px-5 py-3">
                    <Chip active={source === null} onClick={() => setSource(null)}>전체</Chip>
                    {sources.map((s) => <Chip key={s.id} active={source === s.id} onClick={() => setSource(s.id)}>{s.name}</Chip>)}
                </div>
            ) : null}
            {syncing.length > 0 ? (
                <p className="mx-5 my-2 flex items-center gap-2 text-[13px] text-ink3"><Spinner/>&apos;{syncing[0].name}&apos;에서 사진을 가져오는 중이에요…</p>
            ) : null}
            {problems.map((s) => (
                <button key={s.id} onClick={() => router.push("/settings")}
                        className="mx-5 my-1.5 block w-[calc(100%-40px)] text-left rounded-xl bg-bad-soft px-3.5 py-2.5 text-[13px] text-bad cursor-pointer">
                    <b>{s.name}</b> · {s.sync_error}
                </button>
            ))}
            {list.isLoading ? <Loading/> : days.length === 0 ? (
                <Empty title={onlyNew ? "새 사진이 없어요" : syncing.length > 0 ? "사진을 가져오고 있어요" : "아직 사진이 없어요"}
                       desc={syncing.length > 0 ? "처음에는 미리보기를 만드느라 몇 분 걸릴 수 있어요. 끝나면 바로 보여요."
                           : "설정에서 Synology Photos 공유 링크나 NAS 앨범을 넣으면 사진을 가져와요."}
                       action={onlyNew ? <button onClick={() => router.replace("/photos")} className="text-accent-text font-bold cursor-pointer">모든 사진 보기</button> : undefined}/>
            ) : days.map((d) => (
                <section key={d.day}>
                    <h2 className="sticky top-[calc(var(--safe-top)+48px)] z-10 top-bar px-5 py-2 text-[13px] font-bold text-ink2">
                        {d.label}
                    </h2>
                    <div className="grid grid-cols-3 sm:grid-cols-4 gap-0.5">
                        {d.photos.map((p) => <Tile key={p.id} p={p} href={`/photos/${p.id}`}/>)}
                    </div>
                </section>
            ))}
            <div ref={more} className="h-10 flex items-center justify-center">{list.isFetchingNextPage ? <Spinner/> : null}</div>
        </div>
    );
}
