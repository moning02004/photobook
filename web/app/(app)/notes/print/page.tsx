"use client";

// 알림장 PDF: 여러 날을 한 문서로. ?from=&to=&source=&kind= 또는 ?ids=1,2
// photos=none (사진 빼기) · text=0 (글 빼기) · book=<포토북> (AI 가 고른 사진만). 100편씩 끝까지 읽는다 (최대 1000편)
// 하루는 새 쪽에서 시작하고(.dn + .dn), 사진은 쪽을 넘지 않게 크기를 묶는다(app/daynote.css @media print).
// 사진을 다 받은 뒤에 'PDF로 저장'을 누를 수 있다 (덜 받은 채 인쇄하면 빈 칸이 찍힌다).
import {useQuery} from "@tanstack/react-query";
import {useRouter, useSearchParams} from "next/navigation";
import {Suspense, useEffect, useRef, useState} from "react";
import {LuFileDown, LuPalette} from "react-icons/lu";
import {Daynote} from "@/components/daynote/daynote";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {useDaynoteTheme} from "@/components/daynote/themes";
import {Button, Empty, Loading, PageHeader, Sheet} from "@/components/ui";
import {api} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import {nativeApp} from "@/lib/native";
import type {NotePage} from "@/lib/types";

export default function PrintPage() {
    return <Suspense fallback={<Loading/>}><Print/></Suspense>;
}

function Print() {
    const group = useCurrentGroup()!;
    const params = useSearchParams();
    const router = useRouter();
    const theme = useDaynoteTheme();
    const [themeOpen, setThemeOpen] = useState(false);
    const query = new URLSearchParams();
    for (const k of ["from", "to", "source", "kind", "ids", "photos", "text", "book"]) if (params.get(k)) query.set(k, params.get(k)!);
    query.set("order", "asc");
    query.set("limit", "100");
    const {data, isLoading} = useQuery({queryKey: ["notes-print", group.id, query.toString()], queryFn: async () => {
        const all: NotePage["items"] = [];
        let after = "", more = false;
        do {
            const page = await api<NotePage>(`/groups/${group.id}/notes?${query}${after ? `&after=${after}` : ""}`);
            all.push(...page.items);
            more = page.more && !!page.next;
            after = page.next ?? "";
        } while (more && all.length < 1000);
        return {items: all, more};
    }});
    const items = data?.items ?? [];

    // 사진을 다 받았는지
    const root = useRef<HTMLDivElement>(null);
    const [ready, setReady] = useState(false);
    useEffect(() => {
        if (!items.length || !root.current) return;
        let alive = true;
        const imgs = [...root.current.querySelectorAll("img")];
        Promise.all(imgs.map((img) => img.decode().catch(() => undefined))).then(() => { if (alive) setReady(true); });
        return () => { alive = false; };
    }, [items.length, theme.key]);

    const app = typeof window !== "undefined" ? nativeApp() : null;
    const photos = items.reduce((n, x) => n + x.photos.length, 0);
    return (
        <div>
            <div className="no-print">
                <PageHeader back={() => router.back()} title="PDF로 저장" right={
                    <button aria-label="꾸미기" onClick={() => setThemeOpen(true)} className="w-10 h-10 rounded-full flex items-center justify-center text-ink2 cursor-pointer"><LuPalette size={19}/></button>
                }/>
                {items.length ? (
                    <div className="px-5 py-3 flex items-center gap-3">
                        <p className="flex-1 text-[13px] text-ink3">
                            {items.length}일 · 사진 {photos}장{data?.more ? " (앞 1000편만)" : ""}
                            {app ? <span className="block text-bad">앱에서는 아직 PDF 저장이 안 돼요. 휴대폰 브라우저에서 열어 주세요.</span> : null}
                        </p>
                        <Button onClick={() => window.print()} disabled={!ready || !!app} busy={!ready} className="shrink-0 !h-11">
                            <LuFileDown size={17}/>PDF로 저장
                        </Button>
                    </div>
                ) : null}
            </div>
            {isLoading ? <Loading/> : !items.length ? <Empty title="이 기간에는 알림장이 없어요"/> : (
                <div ref={root} className="px-3 sm:px-5 pb-10 flex flex-col gap-4 print:block print:p-0">
                    {items.map((n) => <Daynote key={n.id} note={n} theme={theme} print/>)}
                </div>
            )}
            <Sheet open={themeOpen} onClose={() => setThemeOpen(false)} title="알림장 꾸미기"><DaynoteThemePicker/></Sheet>
        </div>
    );
}
