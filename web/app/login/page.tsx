"use client";

import {useRouter} from "next/navigation";
import {type FormEvent, useEffect, useState} from "react";
import {LuKeyRound} from "react-icons/lu";
import {AppDownloadLink} from "@/components/app_download";
import {WhaleMark} from "@/components/brand";
import {Button, Field, Loading, inputClass} from "@/components/ui";
import {ApiError, api, refreshToken} from "@/lib/api";
import {useAuth} from "@/lib/auth";
import {resumeSsoAuto, type SsoConfig, ssoConfig, startSso, startSsoAutomatically} from "@/lib/sso_auto";
import type {User} from "@/lib/types";

// 통합 로그인 실패 이유 (api apps/sso/oidc.py OidcError code)
const SSO_ERRORS: Record<string, string> = {
    disabled: "통합 로그인이 꺼져 있어요.",
    unavailable: "로그인 서버에 연결하지 못했어요. 잠시 뒤에 다시 해 주세요.",
    expired: "로그인 시간이 지났어요. 다시 해 주세요.",
    denied: "로그인을 취소했어요.",
    invalid: "로그인 정보를 확인하지 못했어요.",
    inactive: "사용할 수 없는 계정이에요. 관리자에게 물어봐 주세요.",
    no_account: "술고래에 이어진 계정이 없어요. 관리자에게 물어봐 주세요.",
    failed: "통합 로그인에 실패했어요.",
};

type Check = {exists: boolean; signup_open: boolean};

export default function LoginPage() {
    const router = useRouter();
    const setAuth = useAuth((s) => s.setAuth);
    const [ready, setReady] = useState(false);
    const [sso, setSso] = useState<SsoConfig>({enabled: false, label: null});
    const [check, setCheck] = useState<Check | null>(null);
    const [mode, setMode] = useState<"login" | "signup">("login");
    const [form, setForm] = useState({username: "", password: "", name: ""});
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(() => {
        if (typeof window === "undefined") return null;
        const code = new URLSearchParams(window.location.search).get("sso_error");
        return code ? SSO_ERRORS[code] ?? SSO_ERRORS.failed : null;
    });

    useEffect(() => {
        let alive = true;
        (async () => {
            if (await refreshToken()) return router.replace("/home");
            if (await startSsoAutomatically()) return;
            const [config, c] = await Promise.all([ssoConfig(), api<Check>("/check").catch(() => null)]);
            if (!alive) return;
            setSso(config);
            setCheck(c);
            if (c && !c.exists) setMode("signup");
            setReady(true);
        })();
        return () => { alive = false; };
    }, [router]);

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
            const path = mode === "login" ? "/auth/obtain-token" : "/auth/signup";
            const data = await api<{access_token: string; user: User}>(path, {method: "POST", body: form});
            setAuth(data.access_token, data.user);
            resumeSsoAuto();
            router.replace("/home");
        } catch (err) {
            setError(err instanceof ApiError ? err.message : "로그인하지 못했어요.");
            setBusy(false);
        }
    };

    if (!ready) return <main className="mood flex-1 flex"><Loading label="잠시만요"/></main>;

    return (
        <main className="mood flex-1 flex flex-col">
            <div className="w-full max-w-[420px] mx-auto px-6 pt-[calc(var(--safe-top)+64px)] pb-10 flex-1 flex flex-col">
                <div className="text-center mb-10">
                    <div className="mx-auto w-20 h-20 rounded-[26px] hero-card flex items-center justify-center text-ink
                                    shadow-[0_18px_50px_-12px_rgba(142,31,58,.7)]">
                        <WhaleMark size={50}/>
                    </div>
                    <h1 className="mt-6 text-[30px] font-extrabold tracking-tight text-ink">술고래</h1>
                    <p className="mt-2 text-[14.5px] text-ink3 leading-relaxed">
                        사진 한 장이면 어떤 술인지 알려 드려요.<br/>오늘 마신 술, 가족과 함께 남겨요.
                    </p>
                </div>

                {sso.enabled && mode === "login" ? (
                    <>
                        <Button onClick={() => startSso()} className="w-full">
                            <LuKeyRound size={18}/>{sso.label}
                        </Button>
                        <div className="flex items-center gap-3 my-6 text-[12px] text-ink4">
                            <span className="flex-1 h-px bg-line"/>또는 아이디로<span className="flex-1 h-px bg-line"/>
                        </div>
                    </>
                ) : null}

                <form onSubmit={submit} className="flex flex-col gap-3.5">
                    {mode === "signup" ? (
                        <div className="rounded-2xl bg-accent-soft text-accent-text text-[13px] px-4 py-3 leading-relaxed">
                            {check && !check.exists ? "처음 오셨네요! 관리자 계정을 만들어 주세요." : "새 계정을 만들어요."}
                        </div>
                    ) : null}
                    {mode === "signup" ? (
                        <Field label="이름 (가족에게 보이는 이름)">
                            <input className={inputClass} value={form.name} autoComplete="nickname" required
                                   onChange={(e) => setForm({...form, name: e.target.value})} placeholder="예: 아빠"/>
                        </Field>
                    ) : null}
                    <Field label="아이디">
                        <input className={inputClass} value={form.username} autoComplete="username" required
                               autoCapitalize="none" onChange={(e) => setForm({...form, username: e.target.value})}/>
                    </Field>
                    <Field label="비밀번호">
                        <input className={inputClass} type="password" value={form.password} required
                               autoComplete={mode === "login" ? "current-password" : "new-password"}
                               onChange={(e) => setForm({...form, password: e.target.value})}/>
                    </Field>
                    {error ? <p role="alert" className="text-[13px] text-bad px-1">{error}</p> : null}
                    <Button type="submit" busy={busy} variant={sso.enabled && mode === "login" ? "secondary" : "primary"} className="mt-2">
                        {mode === "login" ? "로그인" : "만들고 시작하기"}
                    </Button>
                </form>

                {check?.signup_open && check.exists ? (
                    <button onClick={() => setMode(mode === "login" ? "signup" : "login")}
                            className="mt-5 text-[13.5px] text-ink3 underline underline-offset-4 cursor-pointer">
                        {mode === "login" ? "계정 만들기" : "이미 계정이 있어요"}
                    </button>
                ) : null}
                <AppDownloadLink/>
            </div>
        </main>
    );
}
