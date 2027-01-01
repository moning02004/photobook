"use client";

// 설정: 주제별로 한 줄씩 — 자세한 것은 하위 화면에서 (내 정보 · 그룹 · 가져오기 · 꾸미기 · 앱)
import {useQuery} from "@tanstack/react-query";
import toast from "react-hot-toast";
import {LuDownload, LuImages, LuLogOut, LuNotebookPen, LuServer, LuUsers} from "react-icons/lu";
import {useAppDownloadUrl} from "@/components/app_download";
import {DaynoteThemePicker} from "@/components/daynote/theme_picker";
import {MenuList, MenuRow} from "@/components/menu_row";
import {ThemePicker} from "@/components/settings_account";
import {Button, PageHeader, SectionTitle} from "@/components/ui";
import {api, logout} from "@/lib/api";
import {useCurrentGroup} from "@/lib/group";
import {checkAppUpdate, nativeApp} from "@/lib/native";
import type {Kidsnote, Me, Nas, Source} from "@/lib/types";

export default function SettingsPage() {
    const group = useCurrentGroup()!;
    const {data: me} = useQuery({queryKey: ["me"], queryFn: () => api<Me>("/users/me")});
    const {data: web} = useQuery({queryKey: ["web-config"], queryFn: () => fetch("/config.json").then((r) => r.json() as Promise<{version?: string}>)});
    const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
    const {data: nas} = useQuery({queryKey: ["nas", group.id], queryFn: () => api<{nas: Nas | null}>(`/groups/${group.id}/nas`)});
    const {data: kn} = useQuery({queryKey: ["kidsnote", group.id], queryFn: () => api<{kidsnote: Kidsnote | null}>(`/groups/${group.id}/kidsnote`)});
    const app = typeof window !== "undefined" ? nativeApp() : null;
    const downloadUrl = useAppDownloadUrl();
    const photoSources = (sources ?? []).filter((s) => s.kind !== "kidsnote");
    const kids = (sources ?? []).filter((s) => s.kind === "kidsnote");
    const failed = (sources ?? []).some((s) => s.sync_status === "failed");
    const status = (ok: boolean, text: string) => <span className={ok ? "text-accent-text font-semibold" : ""}>{text}</span>;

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

                <SectionTitle>가져오기</SectionTitle>
                <MenuList>
                    <MenuRow href="/settings/sources" icon={LuImages} title="사진 모음" desc="NAS 앨범 · 공유 링크 · 직접 올리기"
                             right={failed ? <span className="text-bad font-semibold">확인 필요</span> : `${photoSources.length}개`}/>
                    <MenuRow href="/settings/nas" icon={LuServer} title="시놀로지 NAS" desc="앨범 가져오기 · 포토북 올리기"
                             right={status(!!nas?.nas, nas?.nas ? "연결됨" : "연결 안 됨")}/>
                    <MenuRow href="/settings/kidsnote" icon={LuNotebookPen} title="키즈노트" tone="gold"
                             desc={kn?.kidsnote ? `아이 ${kids.length}명 · 수집 · NAS 앨범` : "알림장·앨범 가져오기"}
                             right={status(!!kn?.kidsnote, kn?.kidsnote ? "연결됨" : "연결 안 됨")}/>
                </MenuList>

                <SectionTitle>화면</SectionTitle>
                <ThemePicker/>
                <SectionTitle>알림장 꾸미기</SectionTitle>
                <DaynoteThemePicker/>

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
