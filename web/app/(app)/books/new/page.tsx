"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {type FormEvent, useState} from "react";
import {LuCheck, LuSparkles} from "react-icons/lu";
import {Button, Card, Empty, Loading, PageHeader, SectionTitle} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {PROMPT_IDEAS} from "@/lib/format";
import {useCurrentGroup} from "@/lib/group";
import type {Book, Source} from "@/lib/types";

export default function NewBookPage() {
    const group = useCurrentGroup()!;
    const router = useRouter();
    const qc = useQueryClient();
    const {data: sources, isLoading} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
    const [prompt, setPrompt] = useState("");
    const [picked, setPicked] = useState<number[]>([]);
    const [busy, setBusy] = useState(false);

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            const b = await api<Book>(`/groups/${group.id}/books`, {method: "POST", body: {prompt, source_ids: picked}});
            await qc.invalidateQueries({queryKey: ["books"]});
            router.replace(`/books/${b.id}`);
        } catch (err) { toastError(err); setBusy(false); }
    };
    const toggle = (id: number) => setPicked((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]));

    return (
        <div>
            <PageHeader back title="포토북 만들기"/>
            <form onSubmit={submit} className="px-5 pt-4">
                <h1 className="text-[24px] font-extrabold tracking-tight text-ink leading-tight">어떤 사진을<br/>골라 드릴까요?</h1>
                <p className="mt-2 text-[13.5px] text-ink3">기간·장 수·주제를 말로 적어 주세요. 날짜가 없으면 모든 사진에서, 장 수가 없으면 24장을 골라요.</p>
                <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} maxLength={300} autoFocus
                          placeholder="예: 2026년 10월 베스트 뽑아줘"
                          className="mt-4 w-full p-4 rounded-2xl bg-surface border border-line text-ink text-[16px] placeholder:text-ink4 outline-none focus:border-accent resize-none"/>
                <div className="mt-2 flex flex-wrap gap-1.5">
                    {PROMPT_IDEAS().map((t) => (
                        <button key={t} type="button" onClick={() => setPrompt(t)}
                                className="h-8 px-3 rounded-full bg-fill text-ink2 text-[12.5px] font-semibold cursor-pointer">{t}</button>
                    ))}
                </div>

                <SectionTitle>어디에서 고를까요? <span className="font-medium text-ink4">(안 고르면 전부)</span></SectionTitle>
                {isLoading ? <Loading/> : !sources?.length ? (
                    <Card><Empty title="사진 모음이 없어요" desc="설정에서 공유 링크·NAS 앨범을 넣거나 사진을 올려 주세요."
                                 action={<Link href="/settings#sources" className="text-accent-text font-bold">사진 모음 넣기</Link>}/></Card>
                ) : (
                    <Card className="overflow-hidden">
                        {sources.map((s) => {
                            const on = picked.includes(s.id);
                            return (
                                <button key={s.id} type="button" onClick={() => toggle(s.id)} aria-pressed={on}
                                        className="w-full flex items-center gap-3 px-5 py-3 border-b border-line/70 last:border-0 text-left cursor-pointer">
                                    <span className={`w-6 h-6 rounded-lg border-2 flex items-center justify-center ${on ? "bg-accent border-accent text-on-accent" : "border-line-strong"}`}>
                                        {on ? <LuCheck size={15}/> : null}
                                    </span>
                                    <span className="flex-1 min-w-0">
                                        <span className="block text-[14.5px] font-bold text-ink truncate">{s.name}</span>
                                        <span className="block text-[12px] text-ink3">{s.kind_label} · {s.photo_count ?? 0}장</span>
                                    </span>
                                </button>
                            );
                        })}
                    </Card>
                )}
                <Button type="submit" busy={busy} disabled={!prompt.trim() || !sources?.length} className="w-full mt-6 mb-6">
                    <LuSparkles size={18}/>AI 에게 고르게 하기
                </Button>
            </form>
        </div>
    );
}
