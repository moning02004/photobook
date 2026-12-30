"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {type FormEvent, useState} from "react";
import {LuCheck, LuSparkles} from "react-icons/lu";
import {Button, Card, Chip, Empty, inputClass, Loading, PageHeader, SectionTitle} from "@/components/ui";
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
    const [period, setPeriod] = useState<PeriodKey>("all");
    const [range, setRange] = useState({start: "", end: ""});
    const {start, end} = period === "custom" ? range : PERIODS.find((x) => x.key === period)!.range();
    const badRange = !!start && !!end && end < start;
    const [busy, setBusy] = useState(false);

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            const b = await api<Book>(`/groups/${group.id}/books`, {method: "POST", body: {prompt, source_ids: picked, start: start || undefined, end: end || undefined}});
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
                <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} maxLength={300} autoFocus
                          placeholder="예: 2026년 10월 베스트 뽑아줘"
                          className="mt-4 w-full p-4 rounded-2xl bg-surface border border-line text-ink text-[16px] placeholder:text-ink4 outline-none focus:border-accent resize-none"/>
                <div className="mt-2 flex flex-wrap gap-1.5">
                    {PROMPT_IDEAS().map((t) => (
                        <button key={t} type="button" onClick={() => setPrompt(t)}
                                className="h-8 px-3 rounded-full bg-fill text-ink2 text-[12.5px] font-semibold cursor-pointer">{t}</button>
                    ))}
                </div>

                <SectionTitle>기간</SectionTitle>
                <div className="flex flex-wrap gap-1.5">
                    {PERIODS.map((x) => <Chip key={x.key} active={period === x.key} onClick={() => setPeriod(x.key)}>{x.label}</Chip>)}
                </div>
                {period === "custom" ? (
                    <div className="mt-2.5 flex items-center gap-2">
                        <input type="date" aria-label="시작" className={`${inputClass} !h-11 text-[14.5px]`} value={range.start} max={range.end || undefined}
                               onChange={(e) => setRange((r) => ({...r, start: e.target.value}))}/>
                        <span className="text-ink4">~</span>
                        <input type="date" aria-label="끝" className={`${inputClass} !h-11 text-[14.5px]`} value={range.end} min={range.start || undefined}
                               onChange={(e) => setRange((r) => ({...r, end: e.target.value}))}/>
                    </div>
                ) : null}

                <SectionTitle right={<span className="text-[12px] text-ink4">안 고르면 전체</span>}>사진 모음</SectionTitle>
                {isLoading ? <Loading/> : !sources?.length ? (
                    <Card><Empty title="사진 모음이 없어요"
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
                <Button type="submit" busy={busy} disabled={(!prompt.trim() && !start && !end) || badRange || !sources?.length} className="w-full mt-6 mb-6">
                    <LuSparkles size={18}/>AI로 고르기
                </Button>
            </form>
        </div>
    );
}

type PeriodKey = "all" | "month" | "last" | "3m" | "year" | "custom";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** 빠른 기간 (기기 날짜 기준). 고르면 부탁 속 날짜보다 먼저 쓴다 */
const PERIODS: {key: PeriodKey; label: string; range: () => {start: string; end: string}}[] = [
    {key: "all", label: "전체", range: () => ({start: "", end: ""})},
    {key: "month", label: "이번 달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth(), 1)), end: iso(t)}; }},
    {key: "last", label: "지난달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), end: iso(new Date(t.getFullYear(), t.getMonth(), 0))}; }},
    {key: "3m", label: "최근 3개월", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 3, t.getDate() + 1)), end: iso(t)}; }},
    {key: "year", label: "올해", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), 0, 1)), end: iso(t)}; }},
    {key: "custom", label: "직접", range: () => ({start: "", end: ""})},
];
