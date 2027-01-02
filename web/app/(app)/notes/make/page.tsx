"use client";

// 키즈노트 알림장을 PDF 로 만들기: 기간 · 아이 · 사진(전체 / AI 추천 / 빼기) · 글 넣기 · 꾸미기.
// 전체·빼기는 바로 미리 보기(/notes/print), AI 추천은 키즈노트 사진만으로 포토북을 하나 만들고
// 그 포토북 화면의 '알림장 PDF'에서 고른 사진으로 찍는다 (포토북 탭에 남아 여러 권 만들 수 있다).
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {useRouter, useSearchParams} from "next/navigation";
import {Suspense, useState} from "react";
import {LuFileDown, LuSparkles} from "react-icons/lu";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {Button, Chip, Field, Loading, PageHeader, SectionTitle, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import type {Book, Source} from "@/lib/types";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
type RangeKey = "month" | "last" | "3m" | "year" | "lastyear" | "custom";
const RANGES: {key: RangeKey; label: string; range: () => {start: string; end: string}}[] = [
    {key: "month", label: "이번 달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth(), 1)), end: iso(t)}; }},
    {key: "last", label: "지난달", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), end: iso(new Date(t.getFullYear(), t.getMonth(), 0))}; }},
    {key: "3m", label: "최근 3개월", range: () => { const t = new Date(); return {start: iso(new Date(t.getFullYear(), t.getMonth() - 3, t.getDate())), end: iso(t)}; }},
    {key: "year", label: "올해", range: () => { const t = new Date(); return {start: `${t.getFullYear()}-01-01`, end: iso(t)}; }},
    {key: "lastyear", label: "작년", range: () => { const y = new Date().getFullYear() - 1; return {start: `${y}-01-01`, end: `${y}-12-31`}; }},
    {key: "custom", label: "직접", range: () => ({start: "", end: ""})},
];
type PhotoMode = "all" | "ai" | "none";
const PHOTO_MODES: {key: PhotoMode; label: string; desc: string}[] = [
    {key: "all", label: "전체", desc: "알림장·앨범 사진 모두"},
    {key: "ai", label: "AI 추천", desc: "부탁한 대로 AI가 골라요"},
    {key: "none", label: "빼기", desc: "글만"},
];

export default function MakeNotesPdfPage() {
    return <Suspense fallback={<Loading/>}><Make/></Suspense>;
}

function Make() {
    const group = useCurrentGroup()!;
    const router = useRouter();
    const params = useSearchParams();
    const qc = useQueryClient();
    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
    const kids = (sources ?? []).filter((s) => s.kind === "kidsnote");
    const [key, setKey] = useState<RangeKey>("last");
    const [custom, setCustom] = useState({start: "", end: ""});
    const [child, setChild] = useState<number | null>(params.get("source") ? Number(params.get("source")) : null);
    const [photos, setPhotos] = useState<PhotoMode>("all");
    const [text, setText] = useState(true);
    const [photoDays, setPhotoDays] = useState(false);  // 사진 없는 날 빼기 (글 빼기면 늘 그렇다)
    const [wish, setWish] = useState("웃는 얼굴, 귀여운 사진");
    const {start, end} = key === "custom" ? custom : RANGES.find((r) => r.key === key)!.range();
    const badRange = !start || !end || end < start;
    const empty = photos === "none" && !text;

    const make = useMutation({
        mutationFn: () => api<Book>(`/groups/${group.id}/books`, {method: "POST", body: {
            prompt: `${wish.trim() || "잘 나온 사진"} (어린이집 알림장)`, start, end,
            source_ids: child ? [child] : kids.map((k) => k.id), notes: {text, photo_days: photoDays},
        }}),
        onSuccess: async (b) => { await qc.invalidateQueries({queryKey: ["books"]}); router.push(`/books/${b.id}`); },
        onError: toastError,
    });
    const go = () => {
        if (photos === "ai") return make.mutate();
        const p = new URLSearchParams({from: start, to: end});
        if (child) p.set("source", String(child));
        if (photos === "none") p.set("photos", "none");
        if (!text) p.set("text", "0");
        else if (photoDays && photos !== "none") p.set("photo_days", "1");
        router.push(`/notes/print?${p}`);
    };

    return (
        <div>
            <PageHeader back={() => router.back()} title="알림장 PDF 만들기"/>
            <div className="px-5 pb-10 flex flex-col">
                <SectionTitle>기간</SectionTitle>
                <div className="flex gap-1.5 flex-wrap">
                    {RANGES.map((r) => <Chip key={r.key} active={key === r.key} onClick={() => setKey(r.key)}>{r.label}</Chip>)}
                </div>
                {key === "custom" ? (
                    <div className="mt-3 grid grid-cols-2 gap-2">
                        <Field label="부터"><input type="date" className={inputClass} value={custom.start} onChange={(e) => setCustom((c) => ({...c, start: e.target.value}))}/></Field>
                        <Field label="까지"><input type="date" className={inputClass} value={custom.end} onChange={(e) => setCustom((c) => ({...c, end: e.target.value}))}/></Field>
                    </div>
                ) : !badRange ? <p className="mt-2 text-[12.5px] text-ink3">{start.replaceAll("-", ".")} ~ {end.replaceAll("-", ".")}</p> : null}

                {kids.length > 1 ? (
                    <>
                        <SectionTitle>아이</SectionTitle>
                        <div className="flex gap-1.5 flex-wrap">
                            <Chip active={child === null} onClick={() => setChild(null)}>모두</Chip>
                            {kids.map((k) => <Chip key={k.id} active={child === k.id} onClick={() => setChild(k.id)}>{k.name}</Chip>)}
                        </div>
                    </>
                ) : null}

                <SectionTitle>사진</SectionTitle>
                <div className="grid grid-cols-3 gap-2">
                    {PHOTO_MODES.map((m) => (
                        <button key={m.key} type="button" onClick={() => setPhotos(m.key)} aria-pressed={photos === m.key}
                                className={`rounded-2xl border-2 px-3 py-3 text-left cursor-pointer ${photos === m.key ? "border-accent bg-accent-soft" : "border-line bg-surface"}`}>
                            <span className="flex items-center gap-1 text-[14.5px] font-bold text-ink">{m.key === "ai" ? <LuSparkles size={14}/> : null}{m.label}</span>
                            <span className="block mt-0.5 text-[11.5px] leading-snug text-ink3">{m.desc}</span>
                        </button>
                    ))}
                </div>
                {photos === "ai" ? (
                    <div className="mt-3">
                        <Field label="어떤 사진을 고를까요?" hint="예: 웃는 얼굴, 친구들과 노는 사진 30장">
                            <input className={inputClass} value={wish} maxLength={200} onChange={(e) => setWish(e.target.value)}/>
                        </Field>
                    </div>
                ) : null}

                <SectionTitle>글</SectionTitle>
                <div className="grid grid-cols-2 gap-2">
                    {[true, false].map((v) => (
                        <button key={String(v)} type="button" onClick={() => setText(v)} aria-pressed={text === v}
                                className={`rounded-2xl border-2 px-3 py-3 text-left cursor-pointer ${text === v ? "border-accent bg-accent-soft" : "border-line bg-surface"}`}>
                            <span className="block text-[14.5px] font-bold text-ink">{v ? "글 넣기" : "글 빼기"}</span>
                            <span className="block mt-0.5 text-[11.5px] leading-snug text-ink3">{v ? "선생님 글·생활 기록까지" : "사진이 있는 날만, 사진첩처럼"}</span>
                        </button>
                    ))}
                </div>

                {text && photos !== "none" ? (
                    <label className="mt-3 flex items-center gap-3 rounded-2xl bg-surface border border-line px-4 py-3 cursor-pointer">
                        <input type="checkbox" checked={photoDays} onChange={(e) => setPhotoDays(e.target.checked)} className="w-5 h-5 accent-[var(--color-accent)]"/>
                        <span className="flex-1 min-w-0">
                            <span className="block text-[14.5px] font-bold text-ink">사진 없는 날 빼기</span>
                            <span className="block text-[12px] text-ink3">{photos === "ai" ? "AI가 고른 사진이 있는 날만" : "글만 있는 날은 넣지 않아요"}</span>
                        </span>
                    </label>
                ) : null}

                <SectionTitle>꾸미기</SectionTitle>
                <DaynoteThemePicker/>

                {empty ? <p className="mt-5 text-[13px] text-bad">사진이나 글 중 하나는 넣어 주세요.</p> : null}
                <Button onClick={go} disabled={badRange || empty || (photos === "ai" && !kids.length)} busy={make.isPending} className="mt-6">
                    {photos === "ai" ? <><LuSparkles size={17}/>AI로 사진 고르기</> : <><LuFileDown size={17}/>미리 보기</>}
                </Button>
                <p className="mt-3 text-[12.5px] text-ink3 leading-relaxed">
                    {photos === "ai"
                        ? "고른 사진은 포토북 탭에 남아요. 사진을 빼거나 더하고, 포토북 화면의 '알림장 PDF'에서 저장하세요. zip·NAS 앨범으로도 내보낼 수 있어요."
                        : "하루가 한 쪽에서 시작하고, 사진은 자르지 않아요. 미리 보기에서 'PDF로 저장'을 누르세요."}
                </p>
            </div>
        </div>
    );
}
