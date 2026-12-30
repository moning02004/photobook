import toast from "react-hot-toast";
import {useAuth} from "@/lib/auth";
import type {User} from "@/lib/types";

// 웹과 API 는 같은 주소: 늘 /api 를 부른다.
export const API = "/api";

type TokenResponse = {access_token: string; user: User}

export class ApiError extends Error {
    constructor(public status: number, message: string, public body: unknown = null) {
        super(message);
        this.name = "ApiError";
    }
}

// 동시에 여러 요청이 401 을 맞아도 재발급은 한 번만 (서버가 쓴 refresh 토큰을 바로 무효화하므로)
let refreshing: Promise<TokenResponse | null> | null = null;

export function refreshToken(): Promise<TokenResponse | null> {
    refreshing ??= fetch(`${API}/auth/refresh-token`, {method: "POST", credentials: "include"})
        .then(async (res) => {
            if (!res.ok) return null;
            const data = (await res.json()) as TokenResponse;
            useAuth.getState().setAuth(data.access_token, data.user);
            return data;
        })
        .catch(() => null)
        .finally(() => { refreshing = null; });
    return refreshing;
}

function messageOf(status: number, body: unknown): string {
    if (status >= 500) return "서버에 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.";
    if (status === 429) return "요청이 너무 많아요. 잠시 뒤에 다시 해 주세요.";
    if (status === 404) return "찾을 수 없어요. 이미 지워졌을 수 있어요.";
    if (body && typeof body === "object") {
        const first = (body as Record<string, unknown>).detail ?? Object.values(body)[0];
        const msg = Array.isArray(first) ? first[0] : first;
        if (typeof msg === "string" && msg) return msg;
        if (msg && typeof msg === "object") return messageOf(status, msg);
    }
    return "요청을 처리하지 못했어요.";
}

export const errorText = (e: unknown, fallback = "요청을 처리하지 못했어요.") =>
    e instanceof Error && e.message ? e.message : fallback;

export const toastError = (e: unknown, fallback?: string) => {
    if (e instanceof ApiError && e.status === 0) return; // 연결 끊김은 이미 알렸다
    toast.error(errorText(e, fallback));
};

type Options = {method?: string; body?: unknown; form?: FormData; signal?: AbortSignal}

export async function api<T = unknown>(path: string, {method = "GET", body, form, signal}: Options = {}): Promise<T> {
    const send = () => {
        const {token} = useAuth.getState();
        const headers: Record<string, string> = {};
        if (token) headers.Authorization = `Bearer ${token}`;
        if (body !== undefined) headers["Content-Type"] = "application/json";
        return fetch(`${API}${path}`, {
            method, headers, signal, credentials: "include",
            body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
        }).catch((e) => {
            if ((e as Error).name === "AbortError") throw e;
            toast.error("네트워크 연결이 불안정해요.", {id: "network"});
            throw new ApiError(0, "네트워크 연결이 불안정해요.");
        });
    };

    let res = await send();
    if (res.status === 401 && !path.startsWith("/auth/")) {
        if (await refreshToken()) {
            res = await send();
        } else {
            useAuth.getState().clear();
            window.location.replace("/login");
            throw new ApiError(401, "다시 로그인해 주세요.");
        }
    }
    if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new ApiError(res.status, messageOf(res.status, data), data);
    }
    if (res.status === 204) return null as T;
    return (await res.json().catch(() => null)) as T;
}

export async function logout() {
    await fetch(`${API}/auth/token`, {method: "DELETE", credentials: "include"}).catch(() => null);
    useAuth.getState().clear();
    sessionStorage.clear();
    const {pauseSsoAuto} = await import("@/lib/sso_auto");
    pauseSsoAuto();
    window.location.replace("/login");
}
