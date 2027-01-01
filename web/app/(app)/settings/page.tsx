"use client";

import {useQuery, useQueryClient} from "@tanstack/react-query";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {LuCheck, LuChevronRight, LuCopy, LuCrown, LuDownload, LuLogOut, LuPlus, LuRefreshCw, LuShieldCheck, LuUserMinus} from "react-icons/lu";
import {ask, askText} from "@/components/dialog";
import {useAppDownloadUrl} from "@/components/app_download";
import {GroupForms} from "@/components/group_forms";
import {KidsnoteSection} from "@/components/settings_kidsnote";
import {CoverSection, NasSection, SourcesSection} from "@/components/settings_photos";
import {Button, Card, Field, PageHeader, SectionTitle, Sheet, inputClass} from "@/components/ui";
import {api, logout, toastError} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {switchGroup, useCurrentGroup, useGroups} from "@/lib/group";
import {checkAppUpdate, nativeApp} from "@/lib/native";
import {type ThemeChoice, setThemeChoice, useThemeChoice} from "@/lib/theme";
import type {Group, Me, Member} from "@/lib/types";

export default function SettingsPage() {
    const group = useCurrentGroup()!;
    const qc = useQueryClient();
    const router = useRouter();
    const {data: groups} = useGroups();
    const {data: me} = useQuery({queryKey: ["me"], queryFn: () => api<Me>("/users/me")});
    const {data: web} = useQuery({queryKey: ["web-config"], queryFn: () => fetch("/config.json").then((r) => r.json() as Promise<{version?: string}>)});
    const {data: members} = useQuery({queryKey: ["members", group.id], queryFn: () => api<Member[]>(`/groups/${group.id}/members`)});
    const myId = useAuth((s) => s.user?.id);
    const isOwner = group.role === "owner";

    const [addOpen, setAddOpen] = useState(() => typeof window !== "undefined" && window.location.hash === "#groups");
    const [pwOpen, setPwOpen] = useState(false);
    const [newMember, setNewMember] = useState("");
    const [copied, setCopied] = useState(false);
    const app = typeof window !== "undefined" ? nativeApp() : null;
    const downloadUrl = useAppDownloadUrl();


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
            <PageHeader title="설정"/>
            <div className="px-5">
            <SectionTitle>내 정보</SectionTitle>
            <Card className="p-5 flex flex-col gap-3">
                {me ? <NameField key={me.name} me={me}/> : null}
                {me?.has_password ? (
                    <button onClick={() => setPwOpen(true)} className="text-left text-[13.5px] text-ink3 underline underline-offset-4 cursor-pointer">
                        비밀번호 바꾸기
                    </button>
                ) : null}
            </Card>

            <SectionTitle right={isOwner ? <button onClick={renameGroup} className="text-[12.5px] text-ink3 cursor-pointer">이름 바꾸기</button> : null}>
                지금 그룹 · {group.name}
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

            {isOwner ? (
                <Link href="/admin" prefetch={false} className="mt-6 flex items-center gap-3 rounded-3xl bg-card border border-line px-5 py-4 active:opacity-80">
                    <span className="w-10 h-10 rounded-2xl bg-accent/12 text-accent flex items-center justify-center"><LuShieldCheck size={19}/></span>
                    <span className="flex-1 min-w-0">
                        <span className="block text-[15px] font-bold text-ink">관리자 페이지</span>
                        <span className="block text-[12.5px] text-ink3">키즈노트 알림장·앨범 글과 사진 보기</span>
                    </span>
                    <LuChevronRight size={18} className="text-ink4"/>
                </Link>
            ) : null}
            <SourcesSection group={group}/>
            <NasSection group={group}/>
            <KidsnoteSection group={group}/>
            <CoverSection group={group}/>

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

            <SectionTitle>화면</SectionTitle>
            <ThemePicker/>

            <SectionTitle>앱</SectionTitle>
            <Card className="p-5 flex flex-col gap-3 text-[13.5px]">
                <div className="flex justify-between"><span className="text-ink3">서버</span><span className="text-ink">{me?.version ?? "-"}</span></div>
                <div className="flex justify-between"><span className="text-ink3">화면</span><span className="text-ink">{web?.version ?? "-"}</span></div>
                {app ? (
                    <div className="flex justify-between items-center">
                        <span className="text-ink3">앱 버전 {app.version}</span>
                        <button onClick={async () => {
                            const r = await checkAppUpdate();
                            toast(r === "latest" ? "최신 버전이에요" : r === "update" ? "새 버전을 받고 있어요" : "확인하지 못했어요");
                        }} className="text-accent-text font-semibold cursor-pointer">업데이트 확인</button>
                    </div>
                ) : null}
            </Card>
            {!app && downloadUrl ? (
                <a href={downloadUrl}
                   className="mt-4 flex items-center gap-3.5 rounded-3xl hero-card p-4 shadow-[0_16px_40px_-18px_rgba(122,63,42,.8)]
                              active:scale-[0.99] transition-transform">
                    <span className="w-12 h-12 rounded-2xl bg-accent text-on-accent flex items-center justify-center shrink-0">
                        <LuDownload size={22}/>
                    </span>
                    <span className="flex-1 min-w-0">
                        <span className="block text-[15px] font-bold text-ink">안드로이드 앱 받기</span>
                    </span>
                </a>
            ) : null}

            <Button variant="ghost" onClick={logout} className="w-full mt-6 mb-4 text-bad"><LuLogOut size={18}/>로그아웃</Button>

            <Sheet open={addOpen} onClose={() => setAddOpen(false)} title="그룹 추가">
                <GroupForms onDone={() => { setAddOpen(false); router.push("/home"); }}/>
            </Sheet>
            <PasswordSheet open={pwOpen} onClose={() => setPwOpen(false)}/>
            </div>
        </div>
    );
}

const THEMES: {key: ThemeChoice; label: string}[] = [
    {key: "light", label: "라이트"},
    {key: "dark", label: "다크"},
    {key: "system", label: "기기 설정"},
];

/** 테마 고르기: 작은 화면 그림 + 이름. 라이트도 메뉴·요약 카드는 암실 색 그대로다 */
function ThemePicker() {
    const choice = useThemeChoice();
    return (
        <div role="radiogroup" aria-label="화면 테마" className="grid grid-cols-3 gap-2.5">
            {THEMES.map((t) => {
                const on = choice === t.key;
                return (
                    <button key={t.key} role="radio" aria-checked={on} onClick={() => setThemeChoice(t.key)}
                            className={`rounded-2xl p-2 pb-2.5 border-2 bg-surface cursor-pointer transition-colors
                                        ${on ? "border-accent" : "border-line sm:hover:border-line-strong"}`}>
                        <ThemeSwatch kind={t.key}/>
                        <span className="mt-2 flex items-center justify-center gap-1 text-[13.5px] font-bold text-ink">
                            {on ? <LuCheck size={14} className="text-accent-text"/> : null}{t.label}
                        </span>
                    </button>
                );
            })}
        </div>
    );
}

function ThemeSwatch({kind}: {kind: ThemeChoice}) {
    const half = (theme: "light" | "dark") => (
        <span className={`flex-1 flex flex-col gap-1 p-1.5 ${theme === "dark" ? "bg-[#0E1211]" : "bg-[#F4F1EA]"}`}>
            <span className="h-4 rounded-md" style={{background: "linear-gradient(140deg,#1D3B35,#3A3046 55%,#7A3F2A)"}}/>
            <span className={`h-2 rounded ${theme === "dark" ? "bg-[#161C1B]" : "bg-[#FFFEFB]"}`}/>
            <span className={`h-2 w-2/3 rounded ${theme === "dark" ? "bg-[#161C1B]" : "bg-[#FFFEFB]"}`}/>
            <span className="mt-auto h-2 rounded-full bg-[#121816]"/>
        </span>
    );
    return (
        <span aria-hidden className="flex h-[68px] rounded-xl overflow-hidden border border-line">
            {kind === "system" ? <>{half("light")}{half("dark")}</> : half(kind)}
        </span>
    );
}

function PasswordSheet({open, onClose}: {open: boolean; onClose: () => void}) {
    const [current, setCurrent] = useState("");
    const [next, setNext] = useState("");
    const [busy, setBusy] = useState(false);
    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        try {
            await api("/users/me/password", {method: "PATCH", body: {current_password: current, new_password: next}});
            toast.success("비밀번호를 바꿨어요");
            setCurrent(""); setNext("");
            onClose();
        } catch (err) { toastError(err); } finally { setBusy(false); }
    };
    return (
        <Sheet open={open} onClose={onClose} title="비밀번호 바꾸기">
            <form onSubmit={submit} className="flex flex-col gap-3">
                <Field label="지금 비밀번호"><input type="password" className={inputClass} value={current} autoComplete="current-password" onChange={(e) => setCurrent(e.target.value)} required/></Field>
                <Field label="새 비밀번호 (8자 이상)"><input type="password" className={inputClass} value={next} autoComplete="new-password" onChange={(e) => setNext(e.target.value)} required minLength={8}/></Field>
                <Button type="submit" busy={busy} className="mt-2">바꾸기</Button>
            </form>
        </Sheet>
    );
}

function NameField({me}: {me: Me}) {
    const qc = useQueryClient();
    const [name, setName] = useState(me.name);
    const save = async () => {
        try {
            await api("/users/me", {method: "PATCH", body: {name}});
            await qc.invalidateQueries({queryKey: ["me"]});
            toast.success("이름을 바꿨어요");
        } catch (e) { toastError(e); }
    };
    return (
        <Field label={`이름 (아이디 ${me.username})`}>
            <div className="flex gap-2">
                <input className={inputClass} value={name} maxLength={30} onChange={(e) => setName(e.target.value)}/>
                <Button variant="secondary" onClick={save} disabled={!name.trim() || name === me.name} className="shrink-0">저장</Button>
            </div>
        </Field>
    );
}
