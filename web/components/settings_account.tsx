"use client";

// 설정 부품: 내 정보(이름·비밀번호), 화면 테마
import {useQueryClient} from "@tanstack/react-query";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {LuCheck} from "react-icons/lu";
import {Button, Field, Sheet, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {type ThemeChoice, setThemeChoice, useThemeChoice} from "@/lib/theme";
import type {Me} from "@/lib/types";

const THEMES: {key: ThemeChoice; label: string}[] = [
    {key: "light", label: "라이트"},
    {key: "dark", label: "다크"},
    {key: "system", label: "기기 설정"},
];

/** 테마 고르기: 작은 화면 그림 + 이름. 라이트도 메뉴·요약 카드는 암실 색 그대로다 */
export function ThemePicker() {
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

export function PasswordSheet({open, onClose}: {open: boolean; onClose: () => void}) {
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

export function NameField({me}: {me: Me}) {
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
