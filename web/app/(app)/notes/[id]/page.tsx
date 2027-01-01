"use client";

// 하루의 알림장 한 편. 꾸미기(테마)를 바꾸고, 이 날만 PDF 로, 앞뒤 날로 넘어가기.
import {useQuery} from "@tanstack/react-query";
import Link from "next/link";
import {useParams} from "next/navigation";
import {useState} from "react";
import {LuChevronLeft, LuChevronRight, LuFileDown, LuPalette} from "react-icons/lu";
import {Daynote} from "@/components/daynote/daynote";
import {shortDate} from "@/components/daynote/text";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {useDaynoteTheme} from "@/components/daynote/themes";
import {Empty, Loading, PageHeader, Sheet} from "@/components/ui";
import {Viewer} from "@/components/viewer";
import {api} from "@/lib/api";
import type {DayNote} from "@/lib/types";

export default function NotePage() {
    const {id} = useParams<{id: string}>();
    const theme = useDaynoteTheme();
    const {data: note, isLoading, error} = useQuery({queryKey: ["note", id], queryFn: () => api<DayNote>(`/notes/${id}`)});
    const [viewing, setViewing] = useState<number | null>(null);
    const [themeOpen, setThemeOpen] = useState(false);

    const icon = "w-10 h-10 rounded-full flex items-center justify-center text-ink2 cursor-pointer sm:hover:bg-fill";
    return (
        <div>
            <PageHeader back="/notes" title={note ? shortDate(note.date) : "알림장"} right={note ? (
                <span className="flex items-center">
                    <button aria-label="꾸미기" onClick={() => setThemeOpen(true)} className={icon}><LuPalette size={19}/></button>
                    <Link aria-label="PDF로 저장" href={`/notes/print?ids=${note.id}`} className={icon}><LuFileDown size={19}/></Link>
                </span>
            ) : null}/>
            <div className="px-3 sm:px-5 pt-2 pb-6">
                {isLoading ? <Loading/> : error || !note ? <Empty title="알림장을 찾지 못했어요"/> : (
                    <>
                        <Daynote note={note} theme={theme} onPhoto={setViewing}/>
                        <nav className="mt-4 grid grid-cols-2 gap-2" aria-label="다른 날">
                            {note.older ? (
                                <Link href={`/notes/${note.older}`} replace className="h-12 rounded-2xl bg-surface border border-line text-[14px] font-semibold text-ink2 inline-flex items-center justify-center gap-1">
                                    <LuChevronLeft size={17}/>이전 날
                                </Link>
                            ) : <span/>}
                            {note.newer ? (
                                <Link href={`/notes/${note.newer}`} replace className="h-12 rounded-2xl bg-surface border border-line text-[14px] font-semibold text-ink2 inline-flex items-center justify-center gap-1">
                                    다음 날<LuChevronRight size={17}/>
                                </Link>
                            ) : <span/>}
                        </nav>
                    </>
                )}
            </div>
            {note && viewing !== null ? <Viewer photos={note.photos} start={viewing} onClose={() => setViewing(null)}/> : null}
            <Sheet open={themeOpen} onClose={() => setThemeOpen(false)} title="알림장 꾸미기">
                <DaynoteThemePicker/>
            </Sheet>
        </div>
    );
}
