"use client";

// 설정: 주제별로 한 줄씩 — 자세한 것은 하위 화면에서 (내 정보 · 그룹 · 가져오기 · 꾸미기 · 앱)
import {useQuery} from "@tanstack/react-query";
import toast from "react-hot-toast";
import {LuDownload, LuImages, LuLogOut, LuUsers} from "react-icons/lu";
import {useAppDownloadUrl} from "@/components/app_download";
import {INTEGRATIONS, type Integration} from "@/components/integrations";
import {MenuList, MenuRow} from "@/components/menu_row";
import {ThemePicker} from "@/components/settings_account";
import {Button, PageHeader, SectionTitle} from "@/components/ui";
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
                <MenuList>
                    {INTEGRATIONS.map((it) => <IntegrationRow key={it.key} it={it} group={group}/>)}
                </MenuList>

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

function IntegrationRow({it, group}: {it: Integration; group: Group}) {
    const st = it.useStatus(group);
    return (
        <MenuRow href={it.href} icon={it.icon} tone={it.tone} title={it.name} desc={st?.detail ?? it.desc}
                 right={!st ? null : st.error ? <span className="text-bad font-semibold">확인 필요</span>
                     : <span className={st.connected ? "text-accent-text font-semibold" : ""}>{st.connected ? "연결됨" : "연결 안 됨"}</span>}/>
    );
}
