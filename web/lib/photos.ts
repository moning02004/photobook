"use client";

import {useInfiniteQuery} from "@tanstack/react-query";
import {api} from "@/lib/api";
import type {PhotoPage} from "@/lib/types";

/** 사진 목록 (찍은 시각 최신순, 60장씩) */
export function usePhotos(groupId: number, opts: {source?: number | null; onlyNew?: boolean} = {}) {
    return useInfiniteQuery({
        queryKey: ["photos", groupId, opts.source ?? null, !!opts.onlyNew],
        initialPageParam: "",
        queryFn: ({pageParam}) => {
            const q = new URLSearchParams();
            if (opts.source) q.set("source", String(opts.source));
            if (opts.onlyNew) q.set("new", "1");
            if (pageParam) q.set("before", pageParam);
            return api<PhotoPage>(`/groups/${groupId}/photos?${q}`);
        },
        getNextPageParam: (last) => last.next ?? undefined,
    });
}

const BATCH_FILES = 10;
const BATCH_BYTES = 40 * 1024 * 1024; // 한 번 요청 한도(64MB) 안쪽으로

/** 여러 장 올리기: 원본 그대로 10장·40MB 씩 묶어서 (서버가 화면용을 만든다) */
export async function uploadPhotos(groupId: number, files: File[], onProgress?: (done: number) => void) {
    const tooBig = files.filter((f) => f.size > BATCH_BYTES).map((f) => f.name);
    const batches: File[][] = [];
    for (const f of files.filter((f) => f.size <= BATCH_BYTES)) {
        const last = batches.at(-1);
        if (last && last.length < BATCH_FILES && last.reduce((n, x) => n + x.size, 0) + f.size <= BATCH_BYTES) last.push(f);
        else batches.push([f]);
    }
    let done = tooBig.length;
    const failed: string[] = [...tooBig];
    for (const batch of batches) {
        const form = new FormData();
        batch.forEach((f) => form.append("files", f, f.name));
        const r = await api<{failed: string[]}>(`/groups/${groupId}/photos`, {method: "POST", form});
        failed.push(...r.failed);
        done += batch.length;
        onProgress?.(done);
    }
    return failed;
}
