"use client";

// 설정 › 그룹: 초대 코드 · 멤버 · 그룹 이름 · 내 그룹 바꾸기·추가 · 투게더 커버
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {useRouter} from "next/navigation";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {LuCheck, LuCopy, LuCrown, LuPlus, LuRefreshCw, LuUserMinus} from "react-icons/lu";
import {ask, askText} from "@/components/dialog";
import {GroupForms} from "@/components/group_forms";
import {CoverSection} from "@/components/settings_photos";
import {Button, Card, PageHeader, SectionTitle, Sheet, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {switchGroup, useCurrentGroup, useGroups} from "@/lib/group";
import type {Group, Member} from "@/lib/types";

export default function GroupSettingsPage() {
    const group = useCurrentGroup()!;
    const qc = useQueryClient();
    const router = useRouter();
    const {data: groups} = useGroups();
    const {data: members} = useQuery({queryKey: ["members", group.id], queryFn: () => api<Member[]>(`/groups/${group.id}/members`)});
    const myId = useAuth((s) => s.user?.id);
    const isOwner = group.role === "owner";
    const [addOpen, setAddOpen] = useState(() => typeof window !== "undefined" && window.location.hash === "#add");
    const [newMember, setNewMember] = useState("");
    const [copied, setCopied] = useState(false);

    const refresh = () => Promise.all([qc.invalidateQueries({queryKey: ["groups"]}), qc.invalidateQueries({queryKey: ["members"]})]);

    const copyCode = async () => {
        if (!group.invite_code) return;
        const text = `포토북 '${group.name}' 그룹 초대 코드: ${group.invite_code}\n${window.location.origin}`;
        try {
            if (navigator.share) await navigator.share({text});
            else await navigator.clipboard.writeText(text);
            setCopied(true);
            setTimeout(() => setCopied(false), 1800);
        } catch { /* 공유를 취소했다 */ }
    };

    const newCode = async () => {
        if (!(await ask({title: "초대 코드를 바꿀까요?", body: "새 코드를 만들면 지금 코드로는 더 들어올 수 없어요.", confirm: "바꾸기"}))) return;
        try { await api(`/groups/${group.id}/invite-code`, {method: "POST"}); await refresh(); } catch (e) { toastError(e); }
    };

    const addMember = async (e: FormEvent) => {
        e.preventDefault();
        try {
            await api(`/groups/${group.id}/members`, {method: "POST", body: {username: newMember}});
            setNewMember("");
            await refresh();
            toast.success("멤버로 넣었어요");
        } catch (err) { toastError(err); }
    };

    const removeMember = async (m: Member) => {
        const self = m.user_id === myId;
        if (!(await ask({title: self ? `'${group.name}' 그룹에서 나갈까요?` : `${m.name}님을 내보낼까요?`, confirm: self ? "나가기" : "내보내기", danger: true}))) return;
        try {
            await api(`/groups/${group.id}/members/${m.user_id}`, {method: "DELETE"});
            await qc.invalidateQueries();
            if (self) router.replace("/home");
        } catch (e) { toastError(e); }
    };

    const makeOwner = async (m: Member) => {
        try {
            await api(`/groups/${group.id}/members/${m.user_id}`, {method: "PATCH", body: {role: m.role === "owner" ? "member" : "owner"}});
            await refresh();
        } catch (e) { toastError(e); }
    };

    const renameGroup = async () => {
        const next = await askText({title: "그룹 이름", value: group.name, maxLength: 40});
        if (!next || next === group.name) return;
        try { await api(`/groups/${group.id}`, {method: "PATCH", body: {name: next}}); await refresh(); } catch (e) { toastError(e); }
    };

    const pickGroup = async (g: Group) => {
        await switchGroup(g.id);
        await qc.invalidateQueries();
        router.push("/home");
    };

    return (
        <div>
            <PageHeader back="/settings" title="그룹"/>
            <div className="px-5 pb-6">
            <SectionTitle right={isOwner ? <button onClick={renameGroup} className="text-[12.5px] text-ink3 cursor-pointer">이름 바꾸기</button> : null}>
                {group.name}
            </SectionTitle>
            <Card className="overflow-hidden">
                {isOwner && group.invite_code ? (
                    <div className="p-5 border-b border-line/70">
                        <p className="text-[12.5px] font-semibold text-ink3">초대 코드</p>
                        <div className="mt-2 flex items-center gap-2">
                            <span className="flex-1 h-12 rounded-2xl bg-fill flex items-center px-4 font-mono text-[20px] tracking-[0.3em] text-ink">
                                {group.invite_code}
                            </span>
                            <button aria-label="초대 코드 보내기" onClick={copyCode}
                                    className="w-12 h-12 rounded-2xl bg-accent text-on-accent flex items-center justify-center cursor-pointer">
                                {copied ? <LuCheck size={20}/> : <LuCopy size={19}/>}
                            </button>
                            <button aria-label="새 코드 만들기" onClick={newCode}
                                    className="w-12 h-12 rounded-2xl bg-fill text-ink2 flex items-center justify-center cursor-pointer">
                                <LuRefreshCw size={18}/>
                            </button>
                        </div>
                    </div>
                ) : null}
                <ul>
                    {members?.map((m) => (
                        <li key={m.user_id} className="flex items-center gap-3 px-5 py-3 border-b border-line/70 last:border-0">
                            <span className="w-10 h-10 rounded-full bg-fill flex items-center justify-center text-[15px] font-bold text-ink2">
                                {m.name.slice(0, 1)}
                            </span>
                            <div className="flex-1 min-w-0">
                                <p className="text-[14.5px] font-bold text-ink truncate">
                                    {m.name}{m.user_id === myId ? <span className="text-ink4 font-medium"> (나)</span> : null}
                                </p>
                                <p className="text-[12px] text-ink3">{m.role === "owner" ? "관리자" : "멤버"} · {m.username}</p>
                            </div>
                            {isOwner && m.user_id !== myId ? (
                                <button aria-label={m.role === "owner" ? "관리자 해제" : "관리자로"} onClick={() => makeOwner(m)}
                                        className={`w-9 h-9 rounded-full flex items-center justify-center cursor-pointer ${m.role === "owner" ? "text-gold" : "text-ink4"}`}>
                                    <LuCrown size={17}/>
                                </button>
                            ) : null}
                            {isOwner || m.user_id === myId ? (
                                <button aria-label={m.user_id === myId ? "그룹 나가기" : "내보내기"} onClick={() => removeMember(m)}
                                        className="w-9 h-9 rounded-full flex items-center justify-center text-ink4 cursor-pointer sm:hover:text-bad">
                                    <LuUserMinus size={17}/>
                                </button>
                            ) : null}
                        </li>
                    ))}
                </ul>
                {isOwner ? (
                    <form onSubmit={addMember} className="p-5 border-t border-line/70 flex gap-2">
                        <input className={inputClass} placeholder="아이디로 멤버 넣기" value={newMember} autoCapitalize="none"
                               onChange={(e) => setNewMember(e.target.value)}/>
                        <Button type="submit" variant="secondary" disabled={!newMember.trim()} className="shrink-0">넣기</Button>
                    </form>
                ) : null}
            </Card>

            <SectionTitle>내 그룹</SectionTitle>
            <Card className="p-2" >
                <div id="groups">
                    {groups?.map((g) => (
                        <button key={g.id} onClick={() => pickGroup(g)}
                                className={`w-full flex items-center justify-between h-14 px-3 rounded-2xl cursor-pointer
                                            ${g.id === group.id ? "bg-accent-soft" : "sm:hover:bg-fill"}`}>
                            <span className="text-left">
                                <span className="block text-[14.5px] font-bold text-ink">{g.name}</span>
                                <span className="block text-[12px] text-ink3">멤버 {g.member_count}명{g.role === "owner" ? " · 관리자" : ""}</span>
                            </span>
                            {g.id === group.id ? <LuCheck className="text-accent-text" size={19}/> : null}
                        </button>
                    ))}
                    <button onClick={() => setAddOpen(true)}
                            className="w-full h-12 mt-1 rounded-2xl text-ink2 text-[14px] font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer sm:hover:bg-fill">
                        <LuPlus size={16}/>그룹 추가
                    </button>
                </div>
            </Card>

            <CoverSection group={group}/>
            <Sheet open={addOpen} onClose={() => setAddOpen(false)} title="그룹 추가">
                <GroupForms onDone={() => { setAddOpen(false); router.push("/home"); }}/>
            </Sheet>
            </div>
        </div>
    );
}
