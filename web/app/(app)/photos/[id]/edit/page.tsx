"use client";

// 사진 보정: 조정(노출·대비·밝은/어두운 영역·채도·색온도·색조·바랜 느낌·비네팅) · 필터 · 자르기/돌리기.
// 원본을 받아 브라우저에서 그리고, 저장하면 JPEG 로 서버에 올린다 (원본은 NAS 에 그대로).
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {useParams, useRouter} from "next/navigation";
import {type PointerEvent, useCallback, useEffect, useRef, useState} from "react";
import toast from "react-hot-toast";
import {LuFlipHorizontal2, LuRotateCw, LuX} from "react-icons/lu";
import {Button, Loading, Spinner} from "@/components/ui";
import {API, api, toastError} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {ADJUSTMENTS, DEFAULT_EDIT, PRESETS, RATIOS, applyPreset, isDefault, render} from "@/lib/edit";
import type {EditParams, Photo} from "@/lib/types";

type Tab = "adjust" | "filter" | "crop";
const PREVIEW_EDGE = 1080;
const SAVE_EDGE = 4096;

async function loadSource(p: Photo): Promise<ImageBitmap> {
    // 원본 → 못 열면(HEIC 등) 화면용 사진
    try {
        const res = await fetch(`${API}/photos/${p.id}/original`, {headers: {Authorization: `Bearer ${useAuth.getState().token}`}});
        if (!res.ok) throw new Error();
        return await createImageBitmap(await res.blob(), {imageOrientation: "from-image"});
    } catch {
        const res = await fetch(p.url);
        return await createImageBitmap(await res.blob(), {imageOrientation: "from-image"});
    }
}

export default function EditPage() {
    const {id} = useParams<{id: string}>();
    const {data: photo} = useQuery({queryKey: ["photo", id], queryFn: () => api<Photo>(`/photos/${id}`)});
    if (!photo) return <div className="night fixed inset-0 z-40 bg-bg flex"><Loading/></div>;
    return <Editor key={photo.id} photo={photo} id={id}/>;
}

function Editor({photo, id}: {photo: Photo; id: string}) {
    const router = useRouter();
    const qc = useQueryClient();
    const [src, setSrc] = useState<ImageBitmap | null>(null);
    const [preview, setPreview] = useState<HTMLCanvasElement | null>(null); // 미리보기 크기로 줄인 원본 (빠르게)
    const [p, setP] = useState<EditParams>(() => ({...DEFAULT_EDIT, ...(photo.edit ?? {})}));
    const [tab, setTab] = useState<Tab>("adjust");
    const [active, setActive] = useState<keyof EditParams>("exposure");
    const [showBefore, setShowBefore] = useState(false);
    const [saving, setSaving] = useState(false);
    const canvas = useRef<HTMLCanvasElement>(null);
    const frame = useRef(0);

    useEffect(() => {
        let alive = true;
        loadSource(photo).then((bmp) => {
            if (!alive) return;
            setSrc(bmp);
            const small = document.createElement("canvas");
            const s = Math.min(1, PREVIEW_EDGE * 1.5 / Math.max(bmp.width, bmp.height));
            small.width = Math.round(bmp.width * s);
            small.height = Math.round(bmp.height * s);
            small.getContext("2d")!.drawImage(bmp, 0, 0, small.width, small.height);
            setPreview(small);
        }).catch(() => toast.error("사진을 열지 못했어요."));
        return () => { alive = false; };
    }, [photo]);

    // 값이 바뀌면 다음 프레임에 한 번만 다시 그린다
    useEffect(() => {
        if (!preview || !canvas.current) return;
        cancelAnimationFrame(frame.current);
        frame.current = requestAnimationFrame(() => {
            render(preview, showBefore ? {...DEFAULT_EDIT, rotate: p.rotate, flip: p.flip, ratio: p.ratio, zoom: p.zoom, panX: p.panX, panY: p.panY} : p,
                PREVIEW_EDGE, canvas.current!);
        });
    }, [preview, p, showBefore]);

    const set = useCallback(<K extends keyof EditParams>(k: K, v: EditParams[K]) => setP((old) => ({...old, [k]: v})), []);

    // 자르기에서 끌어 옮기기
    const drag = useRef<{x: number; y: number; panX: number; panY: number} | null>(null);
    const onDown = (e: PointerEvent) => {
        if (tab !== "crop" || p.zoom === 1 && p.ratio === "original") return;
        drag.current = {x: e.clientX, y: e.clientY, panX: p.panX, panY: p.panY};
        (e.target as Element).setPointerCapture(e.pointerId);
    };
    const onMove = (e: PointerEvent) => {
        const d = drag.current;
        if (!d || !canvas.current) return;
        const r = canvas.current.getBoundingClientRect();
        setP((old) => ({...old, panX: Math.max(-1, Math.min(1, d.panX - (e.clientX - d.x) / r.width * 2)),
            panY: Math.max(-1, Math.min(1, d.panY - (e.clientY - d.y) / r.height * 2))}));
    };

    const save = async () => {
        if (!src) return;
        setSaving(true);
        try {
            const out = render(src, p, SAVE_EDGE);
            const blob = await new Promise<Blob>((ok, bad) => out.toBlob((b) => (b ? ok(b) : bad(new Error("그리지 못했어요."))), "image/jpeg", 0.92));
            const form = new FormData();
            form.append("image", blob, "edit.jpg");
            form.append("edit", JSON.stringify(p));
            await api(`/photos/${photo.id}/edit`, {method: "PUT", form});
            await Promise.all([qc.invalidateQueries({queryKey: ["photo", id]}), qc.invalidateQueries({queryKey: ["photos"]}),
                qc.invalidateQueries({queryKey: ["book"]})]);
            toast.success("보정한 사진을 저장했어요");
            router.back();
        } catch (e) { toastError(e); } finally { setSaving(false); }
    };

    const adj = ADJUSTMENTS.find((a) => a.key === active)!;

    return (
        <div className="night fixed inset-0 z-40 bg-bg flex flex-col text-ink">
            <header className="pt-[var(--safe-top)] flex items-center justify-between h-[calc(var(--safe-top)+52px)] px-2">
                <button onClick={() => router.back()} aria-label="닫기" className="w-11 h-11 rounded-full flex items-center justify-center cursor-pointer"><LuX size={22}/></button>
                <button onPointerDown={() => setShowBefore(true)} onPointerUp={() => setShowBefore(false)} onPointerLeave={() => setShowBefore(false)}
                        className="h-9 px-4 rounded-full bg-fill text-[13px] font-bold select-none cursor-pointer">누르고 있으면 원본</button>
                <Button onClick={save} busy={saving} disabled={!src || isDefault(p) && !photo.edited} className="!h-10 !px-4 !text-[14px]">저장</Button>
            </header>

            <div className="flex-1 min-h-0 flex items-center justify-center p-3 touch-none"
                 onPointerDown={onDown} onPointerMove={onMove} onPointerUp={() => { drag.current = null; }}>
                {preview ? <canvas ref={canvas} className="max-w-full max-h-full object-contain shadow-2xl"/> : <Loading label="원본 여는 중"/>}
            </div>

            <div className="pb-[calc(var(--safe-bottom)+12px)] bg-surface border-t border-line"><div className="max-w-[560px] mx-auto">
                {tab === "adjust" ? (
                    <div className="px-5 pt-3">
                        <div className="flex items-center justify-between text-[13px]">
                            <span className="font-bold">{adj.label}</span>
                            <button onClick={() => set(active, 0 as never)} className="text-ink3 tabular-nums cursor-pointer">{String(p[active])} · 0으로</button>
                        </div>
                        <input type="range" className="slider" min={adj.min} max={adj.max} value={Number(p[active])} aria-label={adj.label}
                               onChange={(e) => set(active, Number(e.target.value) as never)}/>
                        <div className="flex gap-1.5 overflow-x-auto no-scrollbar -mx-5 px-5 pt-1">
                            {ADJUSTMENTS.map((a) => (
                                <button key={a.key} onClick={() => setActive(a.key)}
                                        className={`shrink-0 h-9 px-3 rounded-full text-[12.5px] font-semibold cursor-pointer
                                                    ${active === a.key ? "bg-ink text-bg" : Number(p[a.key]) !== 0 ? "bg-accent-soft text-accent-text" : "bg-fill text-ink2"}`}>
                                    {a.label}
                                </button>
                            ))}
                        </div>
                    </div>
                ) : tab === "filter" ? (
                    <div className="flex gap-2.5 overflow-x-auto no-scrollbar px-5 pt-3">
                        {PRESETS.map((f) => (
                            <PresetThumb key={f.key} label={f.label} on={p.preset === f.key} source={preview}
                                         params={applyPreset(DEFAULT_EDIT, f.key)} onClick={() => setP((old) => applyPreset(old, f.key))}/>
                        ))}
                    </div>
                ) : (
                    <div className="px-5 pt-3">
                        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                            {RATIOS.map((r) => (
                                <button key={r.key} onClick={() => setP((old) => ({...old, ratio: r.key, panX: 0, panY: 0}))}
                                        className={`shrink-0 h-9 px-3.5 rounded-full text-[12.5px] font-semibold cursor-pointer ${p.ratio === r.key ? "bg-ink text-bg" : "bg-fill text-ink2"}`}>
                                    {r.label}
                                </button>
                            ))}
                            <span className="flex-1"/>
                            <button aria-label="돌리기" onClick={() => setP((old) => ({...old, rotate: ((old.rotate + 90) % 360) as EditParams["rotate"], panX: 0, panY: 0}))}
                                    className="shrink-0 w-9 h-9 rounded-full bg-fill flex items-center justify-center cursor-pointer"><LuRotateCw size={17}/></button>
                            <button aria-label="좌우 뒤집기" onClick={() => set("flip", !p.flip)}
                                    className={`shrink-0 w-9 h-9 rounded-full flex items-center justify-center cursor-pointer ${p.flip ? "bg-accent-soft text-accent-text" : "bg-fill"}`}><LuFlipHorizontal2 size={17}/></button>
                        </div>
                        <div className="flex items-center gap-3 mt-1">
                            <span className="text-[12.5px] text-ink3 shrink-0">확대</span>
                            <input type="range" className="slider" min={100} max={300} value={Math.round(p.zoom * 100)} aria-label="확대"
                                   onChange={(e) => set("zoom", Number(e.target.value) / 100)}/>
                        </div>
                        <p className="text-[11.5px] text-ink4">사진을 끌어서 자를 곳을 옮겨요</p>
                    </div>
                )}
                <nav className="grid grid-cols-3 mt-3 px-5 gap-2">
                    {([["adjust", "조정"], ["filter", "필터"], ["crop", "자르기"]] as [Tab, string][]).map(([k, label]) => (
                        <button key={k} onClick={() => setTab(k)}
                                className={`h-10 rounded-xl text-[13.5px] font-bold cursor-pointer ${tab === k ? "bg-accent text-on-accent" : "text-ink3"}`}>
                            {label}
                        </button>
                    ))}
                </nav>
            </div></div>
            {saving ? <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center"><Spinner className="text-white"/></div> : null}
        </div>
    );
}

function PresetThumb({label, on, source, params, onClick}: {
    label: string; on: boolean; source: HTMLCanvasElement | null; params: EditParams; onClick: () => void
}) {
    const ref = useRef<HTMLCanvasElement>(null);
    useEffect(() => { if (source && ref.current) render(source, {...params, ratio: "1:1"}, 120, ref.current); }, [source, params]);
    return (
        <button onClick={onClick} className="shrink-0 w-[72px] cursor-pointer">
            <canvas ref={ref} className={`w-[72px] h-[72px] rounded-xl object-cover bg-fill ${on ? "ring-2 ring-accent ring-offset-2 ring-offset-surface" : ""}`}/>
            <span className={`block mt-1 text-[11.5px] font-semibold ${on ? "text-accent-text" : "text-ink3"}`}>{label}</span>
        </button>
    );
}
