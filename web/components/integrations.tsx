"use client";

// 외부 앨범 연동 목록. 새 서비스를 붙일 때는 여기에 한 줄 (설정 › 외부 앨범 연동에 자동으로 보인다).
// status: 그 서비스의 연결 상태를 읽는 훅 — 연결됐는지와 한 줄 설명.
import {useQuery} from "@tanstack/react-query";
import type {IconType} from "react-icons";
import {LuNotebookPen, LuServer} from "react-icons/lu";
import {api} from "@/lib/api";
import type {Group, Kidsnote, Nas, Source} from "@/lib/types";

export type IntegrationStatus = {connected: boolean; detail: string; error?: string}
export type Integration = {
    key: string; name: string; desc: string; href: string; icon: IconType; tone: "accent" | "gold" | "ink"
    useStatus: (group: Group) => IntegrationStatus | undefined
}

export const INTEGRATIONS: Integration[] = [
    {
        key: "nas", name: "시놀로지 NAS", desc: "NAS 앨범·개인 공간 사진 가져오기 · 포토북 올리기", href: "/settings/nas", icon: LuServer, tone: "accent",
        useStatus: (group) => {
            const {data} = useQuery({queryKey: ["nas", group.id], queryFn: () => api<{nas: Nas | null}>(`/groups/${group.id}/nas`)});
            if (!data) return undefined;
            return data.nas ? {connected: true, detail: `${data.nas.account}@${new URL(data.nas.base_url).host}`, error: data.nas.last_error || undefined}
                : {connected: false, detail: "NAS 앨범·개인 공간 사진 가져오기"};
        },
    },
    {
        key: "kidsnote", name: "키즈노트", desc: "어린이집 알림장·앨범 가져오기", href: "/settings/kidsnote", icon: LuNotebookPen, tone: "gold",
        useStatus: (group) => {
            const {data} = useQuery({queryKey: ["kidsnote", group.id], queryFn: () => api<{kidsnote: Kidsnote | null}>(`/groups/${group.id}/kidsnote`)});
            const {data: sources} = useQuery({queryKey: ["sources", group.id], queryFn: () => api<Source[]>(`/groups/${group.id}/sources`)});
            if (!data) return undefined;
            const kids = (sources ?? []).filter((s) => s.kind === "kidsnote").length;
            return data.kidsnote ? {connected: true, detail: `아이 ${kids}명 · 수집 · NAS 앨범`, error: data.kidsnote.last_error || undefined}
                : {connected: false, detail: "어린이집 알림장·앨범 가져오기"};
        },
    },
];
