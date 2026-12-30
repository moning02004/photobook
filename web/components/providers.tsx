"use client";

import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {type ReactNode, useEffect, useState} from "react";
import {ApiError} from "@/lib/api";
import {applyTheme, watchSystemTheme} from "@/lib/theme";

export function Providers({children}: {children: ReactNode}) {
    const [client] = useState(() => new QueryClient({
        defaultOptions: {
            queries: {
                staleTime: 30_000,
                refetchOnWindowFocus: false,
                retry: (n, e) => !(e instanceof ApiError && e.status > 0 && e.status < 500) && n < 2,
            },
        },
    }));
    // 첫 스크립트가 정한 테마를 앱(상태바)에도 알리고, '기기 설정 따라'면 바뀔 때 따라간다
    useEffect(() => { applyTheme(); return watchSystemTheme(); }, []);
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
