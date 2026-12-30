"use client";

import {useQuery} from "@tanstack/react-query";
import {useEffect, useMemo} from "react";
import {create} from "zustand";
import {createJSONStorage, persist} from "zustand/middleware";
import {api} from "@/lib/api";
import type {Group} from "@/lib/types";

// 지금 보고 있는 그룹. 이 기기에서 고른 것을 기억하고, 없으면 서버가 마지막에 쓴 순으로 준 첫 그룹.
type GroupState = {currentId: number | null; setCurrent: (id: number | null) => void};

export const useGroupStore = create<GroupState>()(persist(
    (set) => ({currentId: null, setCurrent: (currentId) => set({currentId})}),
    {name: "photobook-group", storage: createJSONStorage(() => localStorage)},
));

export function useGroups(enabled = true) {
    return useQuery({queryKey: ["groups"], queryFn: () => api<Group[]>("/groups"), enabled});
}

/** 지금 그룹 (그룹이 없으면 null, 불러오는 중이면 undefined) */
export function useCurrentGroup(enabled = true): Group | null | undefined {
    const {data} = useGroups(enabled);
    const currentId = useGroupStore((s) => s.currentId);
    const setCurrent = useGroupStore((s) => s.setCurrent);
    const group = useMemo(() => {
        if (!data) return undefined;
        return data.find((g) => g.id === currentId) ?? data[0] ?? null;
    }, [data, currentId]);
    useEffect(() => {
        if (group && group.id !== currentId) setCurrent(group.id);
    }, [group, currentId, setCurrent]);
    return group;
}

/** 그룹 바꾸기: 이 기기에 기억 + 서버에 '마지막에 쓴 그룹'으로 (다른 기기에서 로그인해도 이 그룹으로) */
export async function switchGroup(id: number) {
    useGroupStore.getState().setCurrent(id);
    await api(`/groups/${id}/use`, {method: "POST"}).catch(() => null);
}
