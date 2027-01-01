"use client";

import {useQueryClient} from "@tanstack/react-query";
import {useState} from "react";
import {LuCheck, LuChevronDown, LuPlus} from "react-icons/lu";
import {useRouter} from "next/navigation";
import {Sheet} from "@/components/ui";
import {switchGroup, useCurrentGroup, useGroups} from "@/lib/group";

export function GroupSwitcher() {
    const group = useCurrentGroup();
    const {data: groups} = useGroups();
    const [open, setOpen] = useState(false);
    const qc = useQueryClient();
    const router = useRouter();
    if (!group) return null;

    const pick = async (id: number) => {
        setOpen(false);
        await switchGroup(id);
        await qc.invalidateQueries();
    };

    return (
        <>
            <button onClick={() => setOpen(true)} className="inline-flex items-center gap-1 text-ink cursor-pointer">
                <span className="text-[18px] leading-none font-extrabold tracking-tight truncate max-w-[60vw]">{group.name}</span>
                <LuChevronDown size={18} className="text-ink3"/>
            </button>
            <Sheet open={open} onClose={() => setOpen(false)} title="그룹 고르기">
                <ul className="flex flex-col gap-1.5">
                    {groups?.map((g) => (
                        <li key={g.id}>
                            <button onClick={() => pick(g.id)}
                                    className={`w-full flex items-center justify-between h-14 px-4 rounded-2xl cursor-pointer
                                                ${g.id === group.id ? "bg-accent-soft" : "bg-fill sm:hover:bg-fill-hover"}`}>
                                <span className="text-left">
                                    <span className="block text-[15px] font-bold text-ink">{g.name}</span>
                                    <span className="block text-[12px] text-ink3">멤버 {g.member_count}명{g.role === "owner" ? " · 관리자" : ""}</span>
                                </span>
                                {g.id === group.id ? <LuCheck className="text-accent-text" size={20}/> : null}
                            </button>
                        </li>
                    ))}
                </ul>
                <button onClick={() => { setOpen(false); router.push("/settings/group#add"); }}
                        className="mt-3 w-full h-12 rounded-2xl border border-dashed border-line-strong text-ink2 text-[14px]
                                   font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer">
                    <LuPlus size={16}/>그룹 추가하기
                </button>
            </Sheet>
        </>
    );
}
