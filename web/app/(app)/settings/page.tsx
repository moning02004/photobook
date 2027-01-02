"use client";

// 설정: 주제별로 한 줄씩 — 자세한 것은 하위 화면에서 (내 정보 · 그룹 · 가져오기 · 꾸미기 · 앱)
import {useQuery} from "@tanstack/react-query";
import toast from "react-hot-toast";
import {useRouter} from "next/navigation";
import {useState} from "react";
import {LuDownload, LuImages, LuLogOut, LuPlus, LuUsers} from "react-icons/lu";
import {useAppDownloadUrl} from "@/components/app_download";
import {INTEGRATIONS} from "@/components/integrations";
import {MenuList, MenuRow} from "@/components/menu_row";
import {ThemePicker} from "@/components/settings_account";
import {Button, PageHeader, SectionTitle, Sheet} from "@/components/ui";
import {api, logout} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import {checkAppUpdate, nativeApp} from "@/lib/native";
import type {Group, Me, Source} from "@/lib/types";

export default function SettingsPage() {
    const group = useCurrentGroup()!;
    const {data: me} = useQuery({queryKey: ["me"], queryFn: () => api<Me>("/users/me")});
    const {data: web} = useQuery({queryKey: ["web-config"], queryFn: () => fetch("/config.json").then((r) => r.json() as Promise<{version?: string}>)});
    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
    const app = typeof window !== "undefined" ? nativeApp() : null;
    const downloadUrl = useAppDownloadUrl();
    const photoSources = (sources ?? []).filter((s) => s.kind !== "kidsnote");
    const failed = (sources ?? []).some((s) => s.sync_status === "failed");

    return (
        <div>
            <PageHeader title="설정"/>
            <div className="px-5 pt-2 pb-6">
                <MenuList>
                    <MenuRow href="/settings/account" icon={() => <span className="text-[16px] font-extrabold">{(me?.name || "나").slice(0, 1)}</span>}
                             title={me?.name ?? "내 정보"} desc={me ? `아이디 ${me.username} · 이름·비밀번호` : "이름·비밀번호"} tone="ink"/>
                </MenuList>

                <SectionTitle>그룹</SectionTitle>
                <MenuList>
                    <MenuRow href="/settings/group" icon={LuUsers} title={group.name}
                             desc={`${group.role === "owner" ? "관리자 · 초대 코드 · " : ""}멤버 ${group.member_count}명 · 다른 그룹`}/>
                </MenuList>

                <SectionTitle>사진</SectionTitle>
                <MenuList>
                    <MenuRow href="/settings/sources" icon={LuImages} title="사진 모음" desc="가져올 앨범 · 공유 링크 · 직접 올린 사진"
                             right={failed ? <span className="text-bad font-semibold">확인 필요</span> : `${photoSources.length}개`}/>
                </MenuList>

                <SectionTitle>외부 앨범 연동</SectionTitle>
                <Integrations group={group}/>

                <SectionTitle>화면</SectionTitle>
                <ThemePicker/>

                <SectionTitle>앱</SectionTitle>
                <div className="rounded-3xl bg-surface border border-line p-5 flex flex-col gap-3 text-[13.5px]">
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
                    {!app && downloadUrl ? (
                        <a href={downloadUrl} className="flex justify-between items-center text-accent-text font-semibold">
                            안드로이드 앱 받기<LuDownload size={17}/>
                        </a>
                    ) : null}
                </div>

                <Button variant="ghost" onClick={logout} className="w-full mt-6 text-bad"><LuLogOut size={18}/>로그아웃</Button>
            </div>
        </div>
    );
}

/** 이은 것만 보이고, 맨 아래 '연동 추가'에서 나머지를 고른다 (서비스가 늘어도 설정이 길어지지 않게) */
function Integrations({group}: {group: Group}) {
    const router = useRouter();
    const [open, setOpen] = useState(false);
    const statuses = INTEGRATIONS.map((it) => it.useStatus(group)); // 목록은 고정이라 훅 순서가 바뀌지 않는다
    const loaded = statuses.every(Boolean);
    const shown = INTEGRATIONS.filter((_, i) => statuses[i]?.connected);
    const rest = INTEGRATIONS.filter((_, i) => statuses[i] && !statuses[i]!.connected);
    const isOwner = group.role === "owner";
    return (
        <>
            <MenuList>
                {shown.map((it) => {
                    const st = statuses[INTEGRATIONS.indexOf(it)]!;
                    return (
                        <MenuRow key={it.key} href={it.href} icon={it.icon} tone={it.tone} title={it.name} desc={st.detail}
                                 right={st.error ? <span className="text-bad font-semibold">확인 필요</span> : <span className="text-accent-text font-semibold">연결됨</span>}/>
                    );
                })}
                {loaded && rest.length && isOwner ? (
                    <button onClick={() => setOpen(true)} className="w-full flex items-center gap-3.5 px-4 py-3.5 text-left cursor-pointer active:bg-fill">
                        <span className="w-10 h-10 shrink-0 rounded-2xl border-2 border-dashed border-line-strong text-ink3 flex items-center justify-center"><LuPlus size={18}/></span>
                        <span className="flex-1 text-[15px] font-bold text-ink2">외부 앨범 연동 추가</span>
                    </button>
                ) : null}
                {loaded && !shown.length && !isOwner ? <p className="px-4 py-3.5 text-[13px] text-ink3">이은 외부 앨범이 없어요. 관리자가 추가할 수 있어요.</p> : null}
            </MenuList>
            <Sheet open={open} onClose={() => setOpen(false)} title="외부 앨범 연동 추가">
                <div className="flex flex-col gap-2">
                    {rest.map((it) => (
                        <button key={it.key} onClick={() => { setOpen(false); router.push(it.href); }}
                                className="w-full flex items-center gap-3.5 p-3.5 rounded-2xl bg-fill text-left cursor-pointer sm:hover:bg-fill-hover">
                            <span className={`w-11 h-11 shrink-0 rounded-2xl flex items-center justify-center ${it.tone === "gold" ? "bg-gold-soft text-gold" : "bg-accent-soft text-accent-text"}`}><it.icon size={20}/></span>
                            <span className="flex-1 min-w-0">
                                <span className="block text-[15px] font-bold text-ink">{it.name}</span>
                                <span className="block text-[12.5px] text-ink3">{it.desc}</span>
                            </span>
                        </button>
                    ))}
                </div>
            </Sheet>
        </>
    );
}
