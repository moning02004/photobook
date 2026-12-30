"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useParams, useRouter} from "next/navigation";
import {LuDownload, LuSlidersHorizontal, LuStar, LuTrash2, LuUndo2} from "react-icons/lu";
import {ask} from "@/components/dialog";
import {Loading, PageHeader} from "@/components/ui";
import {API, api, toastError} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {dateTime} from "@/lib/format";
import type {Photo} from "@/lib/types";

export default function PhotoPage() {
    const {id} = useParams<{id: string}>();
    const router = useRouter();
    const qc = useQueryClient();
    const {data: p} = useQuery({queryKey: ["photo", id], queryFn: () => api<Photo>(`/photos/${id}`)});
    if (!p) return <div><PageHeader back/><Loading/></div>;

    const download = async () => {
        // 원본은 로그인한 요청으로만 받는다 → 받아서 파일로 저장
        try {
            const res = await fetch(`${API}/photos/${p.id}/original`, {headers: {Authorization: `Bearer ${useAuth.getState().token}`}});
            if (!res.ok) throw new Error("원본을 받지 못했어요.");
            const blob = await res.blob();
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = p.filename;
            a.click();
            setTimeout(() => URL.revokeObjectURL(a.href), 5000);
        } catch (e) { toastError(e); }
    };
    const revert = async () => {
        if (!(await ask({title: "원래 사진으로 되돌릴까요?", body: "보정한 내용이 지워져요.", confirm: "되돌리기", danger: true}))) return;
        try {
            await api(`/photos/${p.id}/edit`, {method: "DELETE"});
            await qc.invalidateQueries({queryKey: ["photo", id]});
        } catch (e) { toastError(e); }
    };
    const remove = async () => {
        if (!(await ask({title: "이 사진을 지울까요?", confirm: "지우기", danger: true}))) return;
        try {
            await api(`/photos/${p.id}`, {method: "DELETE"});
            await qc.invalidateQueries({queryKey: ["photos"]});
            router.back();
        } catch (e) { toastError(e); }
    };

    return (
        <div>
            <PageHeader back title={dateTime(p.taken_at)}/>
            <div className="bg-black -mx-0">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.url} alt={p.ai_caption || p.filename} className="w-full max-h-[70dvh] object-contain mx-auto"/>
            </div>
            <div className="px-5 py-4">
                <p className="text-[13px] text-ink3 truncate">{p.filename}{p.width ? ` · ${p.width}×${p.height}` : ""}</p>
                {p.ai_caption ? (
                    <p className="mt-2 text-[14.5px] text-ink flex items-start gap-1.5">
                        {p.ai_score !== null ? <span className="shrink-0 inline-flex items-center gap-0.5 text-gold font-bold"><LuStar size={14}/>{p.ai_score.toFixed(1)}</span> : null}
                        {p.ai_caption}
                    </p>
                ) : null}
                {p.people.length ? <p className="mt-1 text-[12.5px] text-ink3">{p.people.join(", ")}</p> : null}
                <div className="mt-5 grid grid-cols-2 gap-2">
                    <Link href={`/photos/${p.id}/edit`} className="h-12 rounded-2xl bg-accent text-on-accent font-bold inline-flex items-center justify-center gap-2">
                        <LuSlidersHorizontal size={18}/>{p.edited ? "다시 보정" : "보정하기"}
                    </Link>
                    <button onClick={download} className="h-12 rounded-2xl bg-fill text-ink font-bold inline-flex items-center justify-center gap-2 cursor-pointer">
                        <LuDownload size={18}/>원본 받기
                    </button>
                    {p.edited ? (
                        <button onClick={revert} className="h-12 rounded-2xl bg-fill text-ink2 font-semibold inline-flex items-center justify-center gap-2 cursor-pointer">
                            <LuUndo2 size={17}/>원래대로
                        </button>
                    ) : null}
                    {p.deletable ? (
                        <button onClick={remove} className="h-12 rounded-2xl text-ink3 font-semibold inline-flex items-center justify-center gap-2 cursor-pointer">
                            <LuTrash2 size={17}/>지우기
                        </button>
                    ) : null}
                </div>
            </div>
        </div>
    );
}
